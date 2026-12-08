"""JSON interface to the HackerOne intel for FoxWorx Bounty Quests (`h1 quest ...`).

Same data as the Bounty Radar (data/h1.db) and the same rules as `h1 hunt`/`h1 recon`
(policy analysis: automation ban, rate cap, research header). Read-only except for report
drafts under ~/h1/reports/. Nothing here submits to HackerOne: submission stays with
`h1 report submit`, which previews the report and asks for a typed confirmation.

  h1 quest board [-n 60] [--all] [--closed] [-q TEXT]
  h1 quest show <handle>
  h1 quest weaknesses <handle>
  h1 quest reports [--handle H]
  h1 quest report-read <path>
  h1 quest report-new          (JSON on stdin)
  h1 quest report-save <path>  (report markdown on stdin)
"""
import json
import os
import re
import sys
from datetime import datetime

import h1lib as L

HANDLE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
SEVERITIES = ("none", "low", "medium", "high", "critical")
REPORTS = os.path.join(L.HOME, "reports")
MAX_REPORT = 200_000


def out(obj):
    json.dump(obj, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


def fail(msg, code=2):
    out({"error": msg})
    sys.exit(code)


def _handle(h):
    if not h or not HANDLE.match(h):
        fail("invalid program handle")
    return h


_POLICY_CACHE = {}


def policy_rules(policy):
    """The same analysis `h1 hunt` and `h1 recon` use. Never raises."""
    key = hash(policy or "")
    if key in _POLICY_CACHE:
        return _POLICY_CACHE[key]
    try:
        import hunt
        pol = hunt.analyze_policy(policy)
        rules = {"automation": "restricted" if pol["mode"] == "passive" else "allowed", "rps": pol["rps"],
                 "header": list(pol["header"]) if pol.get("header") else None, "notes": pol["notes"]}
    except Exception as e:  # noqa: BLE001 - e.g. no H1 username configured yet
        ban = None
        try:
            import hunt
            ban = next((m.group(0) for r in hunt.BAN_RE for m in [r.search(policy or "")] if m), None)
        except Exception:  # noqa: BLE001
            pass
        rules = {"automation": "restricted" if ban else "allowed", "rps": None, "header": None,
                 "notes": [f"policy analysis incomplete: {e}"] + ([f"automation restricted: “{ban[:120]}”"] if ban else [])}
    _POLICY_CACHE[key] = rules
    return rules


def _row(r):
    d = {k: r[k] for k in r.keys() if k not in ("policy", "raw")}
    try:
        d["reasons"] = json.loads(r["reasons"] or "[]")
    except ValueError:
        d["reasons"] = []
    age = L.days_ago(r["started_at"])
    d["fresh"] = age is not None and age <= 60
    d["automation"] = policy_rules(r["policy"])["automation"]
    return d


def board(a):
    c = L.db()
    rows = L.ranked(c, bounty_only=not a.all, open_only=not a.closed, query=a.query, limit=a.n)
    changes = [dict(ch) for ch in c.execute("SELECT ts, kind, handle, detail FROM changes ORDER BY id DESC LIMIT 40")]
    allb = L.ranked(c, bounty_only=True, open_only=True)
    stats = {"open_bounty": len(allb),
             "fresh": sum(1 for r in allb if (L.days_ago(r["started_at"]) or 999) <= 60),
             "new_assets_30d": sum(r["new_assets_30d"] or 0 for r in allb)}
    out({"last_sync": L.meta_get(c, "last_sync"), "stats": stats, "programs": [_row(r) for r in rows], "changes": changes})


def show(a):
    h = _handle(a.handle)
    c = L.db()
    p = c.execute("SELECT p.*, s.score, s.reasons, s.web_assets, s.wildcards, s.bounty_assets, s.max_sev, s.pay_count, "
                  "s.pay_median, s.pay_max, s.new_assets_30d FROM programs p LEFT JOIN scores s USING(handle) "
                  "WHERE handle=?", (h,)).fetchone()
    if not p:
        fail("unknown program")
    prog = _row(p)
    prog["policy"] = (p["policy"] or "")[:20000]
    scopes = [dict(s) for s in c.execute(
        "SELECT id, asset_type, identifier, bounty, submission, max_severity, instruction, created_at FROM scopes "
        "WHERE handle=? ORDER BY submission DESC, bounty DESC, CASE max_severity WHEN 'critical' THEN 0 WHEN 'high' "
        "THEN 1 WHEN 'medium' THEN 2 ELSE 3 END", (h,))]
    for s in scopes:
        s["instruction"] = (s["instruction"] or "")[:600]
    hunt = c.execute("SELECT run_at, mode, dir, hosts, live, findings, leads, status FROM hunts WHERE handle=? "
                     "ORDER BY run_at DESC LIMIT 1", (h,)).fetchone()
    recon = c.execute("SELECT run_at, dir, stats FROM recon WHERE handle=? ORDER BY run_at DESC LIMIT 1", (h,)).fetchone()
    payouts = [dict(x) for x in c.execute("SELECT amount, severity, title, cwe, disclosed_at, url FROM payouts "
                                          "WHERE handle=? ORDER BY disclosed_at DESC LIMIT 12", (h,))]
    rec = dict(recon) if recon else None
    if rec:
        try:
            rec["stats"] = json.loads(rec["stats"] or "{}")
        except ValueError:
            rec["stats"] = {}
    out({"program": prog, "rules": policy_rules(p["policy"]), "scopes": scopes, "payouts": payouts,
         "hunt": dict(hunt) if hunt else None, "recon": rec, "last_sync": L.meta_get(c, "last_sync")})


def weaknesses(a):
    h = _handle(a.handle)
    items = []
    try:
        for w in L.Client().paginate(f"/hackers/programs/{h}/weaknesses"):
            at = w.get("attributes", {})
            items.append({"id": w.get("id"), "external_id": at.get("external_id"), "name": at.get("name")})
    except Exception as e:  # noqa: BLE001
        fail(f"could not load weaknesses from HackerOne: {e}")
    out({"weaknesses": items})


def _report_path(p):
    real = os.path.realpath(p)
    if not real.startswith(os.path.realpath(REPORTS) + os.sep) or not real.endswith(".md"):
        fail("report path must be a .md file under ~/h1/reports")
    return real


def _front(txt):
    fm = {}
    m = re.match(r"---\n(.*?)\n---\n", txt, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip()
    return fm


def reports(a):
    items = []
    base = REPORTS
    if a.handle:
        base = os.path.join(REPORTS, _handle(a.handle))
    for root, _, fs in os.walk(base):
        for f in sorted(fs):
            if f.endswith(".md"):
                p = os.path.join(root, f)
                try:
                    fm = _front(open(p).read(4000))
                except OSError:
                    continue
                items.append({"path": p, "program": fm.get("program", ""), "title": fm.get("title", ""),
                              "severity": fm.get("severity", ""), "status": fm.get("status", ""),
                              "report_id": fm.get("report_id", ""), "created": fm.get("created", ""),
                              "modified": datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec="seconds")})
    items.sort(key=lambda x: x["modified"], reverse=True)
    out({"reports": items})


def report_read(a):
    p = _report_path(a.path)
    if not os.path.exists(p):
        fail("report not found")
    txt = open(p).read()
    out({"path": p, "front": _front(txt), "markdown": txt})


def _clean(v, n):
    v = str(v or "").replace("\r", "")
    return v[:n]


def _one_line(v, n):
    return re.sub(r"\s+", " ", _clean(v, n)).strip()


def report_new(a):
    try:
        spec = json.loads(sys.stdin.read(MAX_REPORT))
    except ValueError:
        fail("expected JSON on stdin")
    h = _handle(spec.get("handle"))
    c = L.db()
    p = c.execute("SELECT * FROM programs WHERE handle=?", (h,)).fetchone()
    if not p:
        fail("unknown program")
    title = _one_line(spec.get("title"), 200)
    if not title:
        fail("a report needs a title")
    sev = spec.get("severity") if spec.get("severity") in SEVERITIES else "medium"
    weakness = str(spec.get("weakness_id") or "").strip()
    if weakness and not weakness.isdigit():
        fail("weakness_id must be a number")
    asset = _one_line(spec.get("asset"), 500)
    scope = None
    if asset:
        scope = c.execute("SELECT * FROM scopes WHERE handle=? AND identifier=? AND submission=1", (h, asset)).fetchone() or \
            c.execute("SELECT * FROM scopes WHERE handle=? AND identifier LIKE ? AND submission=1 ORDER BY bounty DESC",
                      (h, f"%{asset}%")).fetchone()
    rules = policy_rules(p["policy"])
    hdr = rules.get("header")
    header_note = f"Program requires header {hdr[0]}: {hdr[1]}" if hdr else "No research header found in policy — check it manually"
    body = {k: _clean(spec.get(k), 40000).strip() for k in ("summary", "steps", "supporting", "impact")}
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "finding"
    d = os.path.join(REPORTS, h)
    os.makedirs(os.path.join(d, "evidence"), exist_ok=True)
    path = os.path.join(d, f"{datetime.now():%Y%m%d-%H%M%S}-{slug}.md")
    txt = (f"---\nprogram: {h}\ntitle: {title}\nasset: {scope['identifier'] if scope else asset}\n"
           f"structured_scope_id: {scope['id'] if scope else ''}\nweakness_id: {weakness}\nseverity: {sev}\n"
           f"status: draft\ncreated: {L.now()}\nsource: foxworx\n---\n"
           "<!-- Everything above `## Impact` becomes `vulnerability_information`; the Impact section becomes `impact`. -->\n"
           f"<!-- {header_note} -->\n\n"
           f"## Summary\n{body['summary'] or '...'}\n\n## Steps To Reproduce\n{body['steps'] or '1. ...'}\n\n"
           f"## Supporting Material / References\n{body['supporting'] or '- ...'}\n\n## Impact\n{body['impact'] or '...'}\n")
    with open(path, "x") as fh:
        fh.write(txt)
    out({"path": path, "scope_matched": bool(scope)})


def report_save(a):
    p = _report_path(a.path)
    if not os.path.exists(p):
        fail("report not found")
    txt = sys.stdin.read(MAX_REPORT + 1)
    if len(txt) > MAX_REPORT:
        fail("report too long")
    old = _front(open(p).read())
    new = _front(txt)
    if old.get("status") == "submitted":
        fail("this report was already submitted; edit it on HackerOne")
    if new.get("program") != old.get("program") or new.get("status", "draft") != "draft" or new.get("report_id"):
        fail("keep the front matter's program and 'status: draft' (submission sets the status)")
    tmp = p + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(txt.replace("\r", ""))
    os.replace(tmp, p)
    out({"path": p, "saved": True})


def add_parser(sp):
    q = sp.add_parser("quest", help="JSON interface for FoxWorx Bounty Quests")
    qs = q.add_subparsers(dest="quest_cmd", required=True)
    b = qs.add_parser("board")
    b.add_argument("-n", type=int, default=60)
    b.add_argument("-q", "--query")
    b.add_argument("--all", action="store_true")
    b.add_argument("--closed", action="store_true")
    s = qs.add_parser("show")
    s.add_argument("handle")
    w = qs.add_parser("weaknesses")
    w.add_argument("handle")
    r = qs.add_parser("reports")
    r.add_argument("--handle")
    rr = qs.add_parser("report-read")
    rr.add_argument("path")
    qs.add_parser("report-new")
    rs = qs.add_parser("report-save")
    rs.add_argument("path")


def run(a):
    {"board": board, "show": show, "weaknesses": weaknesses, "reports": reports, "report-read": report_read,
     "report-new": report_new, "report-save": report_save}[a.quest_cmd](a)
