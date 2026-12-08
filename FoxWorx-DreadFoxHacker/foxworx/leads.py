"""Hunt evidence board: turn each tool's output into numbered leads that later tools can follow.

Every finding is a parsed claim from untrusted tool output, never a verified vulnerability. Hosts, IPs and URLs
only become leads when they are inside the contract scope (exclusions win), so output can never widen the scope:
an out-of-scope name is counted and dropped. Findings that more than one step reports, or that several branches
report about the same host, are "connected" so the Hunt can join evidence across branches.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from .graph_extractors import DNS, PORT, parse_observations
from .scope import allowed

MAX_PER_STEP = 25
MAX_FINDINGS = 400
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
URL = re.compile(r'\bhttps?://[^\s"\'<>\[\]{}|\\^`]{1,400}', re.I)
HOSTNAME = re.compile(r'(?<![\w.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?![\w-])', re.I)
IPV4 = re.compile(r'(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])')
NMAP_HOST = re.compile(r'^Nmap scan report for (\S+)(?: \(([\d.:a-f]+)\))?', re.I)
HOST_PORT = re.compile(r'^([a-z0-9.-]+|\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})$', re.I)
NUCLEI = re.compile(r'^\[([\w.:/-]{1,120})\]\s+\[([\w-]{1,20})\]\s+\[(info|low|medium|high|critical|unknown)\]\s+(\S+)', re.I)
FFUF = re.compile(r'^(\S{1,300})\s+\[Status:\s*(\d{3}),\s*Size:\s*(\d+)', re.I)
HTTPX = re.compile(r'^(https?://\S+)\s+((?:\[[^\]]{0,120}\]\s*){1,8})$', re.I)
DIG_STATUS = re.compile(r'status:\s*(NXDOMAIN|SERVFAIL|REFUSED)\b')
DIG_QUESTION = re.compile(r'^;([^\s;]+)\s+IN\s+([A-Z]+)\s*$')
PRIORITY = {'template-match': 0, 'dns-status': 1, 'open-port': 1, 'path': 2, 'url': 3, 'http-status': 4, 'host': 5}


def _host_of(value: str) -> str:
    if '://' in value:
        return (urlsplit(value).hostname or '').lower()
    return value.rstrip('.').lower()


def _in_scope(value: str, include, exclude) -> bool:
    return bool(value) and allowed(value, include, exclude)


def arg_hosts(args: list[str], include, exclude) -> list[str]:
    """In-scope hosts named in a command's arguments: the context the command was aimed at."""
    found = []
    for a in args:
        for part in re.split(r'[\s,=]', a):
            h = _host_of(part) if '://' in part else part.split(':')[0] if part.count(':') == 1 else part
            if h and h not in found and _in_scope(h, include, exclude):
                found.append(h)
    return found


def extract(tool: str, output: str, args: list[str], include, exclude) -> tuple[list[dict], int]:
    """Parse leads from one step's output. Returns (findings, out_of_scope_names_ignored)."""
    name = (tool or '').rsplit('/', 1)[-1].lower()
    context = arg_hosts(args, include, exclude)
    own = set(context)
    here = context[0] if context else ''
    out, seen, ignored = [], set(), set()

    def add(kind, value, label, host=''):
        key = (kind, value.lower())
        if key in seen:
            return
        seen.add(key)
        out.append({'kind': kind, 'value': value[:300], 'label': label[:140], 'host': host or here})

    nmap_host = ''
    dig_status = ''
    for raw in output[:262144].splitlines()[:6000]:
        line = ANSI.sub('', raw).strip()
        if not line:
            continue
        m = NMAP_HOST.match(line)
        if m:
            nmap_host = m[1].lower()
            if nmap_host not in own and _in_scope(nmap_host, include, exclude):
                add('host', nmap_host, f'host {nmap_host} is up', nmap_host)
            continue
        m = PORT.match(line)
        if m and 0 < int(m[1]) <= 65535 and (nmap_host or here):
            h = nmap_host or here
            add('open-port', f'{h}:{m[1]}/{m[2].lower()}', f'{m[1]}/{m[2].lower()} open on {h}', h)
            continue
        m = DIG_STATUS.search(line)
        if m:
            dig_status = m[1]
            continue
        m = DIG_QUESTION.match(line)
        if m:
            n = m[1].rstrip('.').lower()
            if dig_status and _in_scope(n, include, exclude):
                # A name that does not resolve can be a dangling record: worth a follow-up, not proof of anything.
                add('dns-status', f'{n} {dig_status}', f'{n} {m[2]} → {dig_status}', n)
            dig_status = ''
            continue
        m = DNS.match(line)
        if m:
            # A DNS answer belongs to the name it answers for (dig often looks up several names at once).
            n = m[1].rstrip('.').lower()
            if _in_scope(n, include, exclude):
                add('dns-record', f'{n} {m[2].upper()} {m[3].rstrip(".")}', f'{n} {m[2].upper()} {m[3].rstrip(".")}', n)
            continue
        m = NUCLEI.match(line)
        if m and _in_scope(m[4], include, exclude):
            h = _host_of(m[4])
            add('template-match', f'{m[1]} {m[4]}', f'{m[1]} [{m[3].lower()}, unverified] on {m[4]}', h)
            continue
        m = HTTPX.match(line)
        if m:
            url, tags = m[1], re.findall(r'\[([^\]]*)\]', m[2])
            if _in_scope(url, include, exclude):
                add('url', url, f'{url} ' + ' '.join(f'[{t}]' for t in tags[:4]), _host_of(url))
            else:
                ignored.add(_host_of(url))
            continue
        m = FFUF.match(line)
        if m:
            path = m[1] if m[1].startswith('/') or '://' in m[1] else '/' + m[1]
            add('path', f'{here}{path}' if '://' not in path else path,
                f'{path} → HTTP {m[2]} ({m[3]} bytes)' + (f' on {here}' if here else ''), here)
            continue
        m = HOST_PORT.match(line)
        if m and 0 < int(m[2]) <= 65535 and _in_scope(m[1], include, exclude):
            h = m[1].lower()
            add('open-port', f'{h}:{m[2]}', f'port {m[2]} open on {h}', h)
            continue
        rest = line
        for url in URL.findall(line):
            url = url.rstrip('.,;:)')
            rest = rest.replace(url, ' ')
            if _in_scope(url, include, exclude):
                if _host_of(url) not in own or urlsplit(url).path not in ('', '/'):
                    add('url', url, url, _host_of(url))
            else:
                ignored.add(_host_of(url))
        for candidate in HOSTNAME.findall(rest) + IPV4.findall(rest):
            h = candidate.rstrip('.').lower()
            if h in own:
                continue
            if _in_scope(h, include, exclude):
                add('host', h, f'host {h}', h)
            elif not re.fullmatch(r'[\w-]+\.(?:py|sh|txt|json|ya?ml|xml|html?|js|conf|log|md|go|cfg|ini|so)', h):
                ignored.add(h)
    # Status/DNS/TLS recognizers shared with the Treasure Map, attributed to the host the command named.
    for obs in parse_observations(name, output, max_items=MAX_PER_STEP):
        if obs['kind'] in ('open-port', 'dns-record'):
            continue                                   # handled above, per host
        label = f"{obs['label']} on {here}" if here else obs['label']
        add(obs['kind'], f"{here} {obs['value']}".strip(), label, here)
    out.sort(key=lambda f: PRIORITY.get(f['kind'], 9))
    return out, len(ignored)


def merge(record: dict, step: dict, found: list[dict]) -> tuple[list[dict], list[str]]:
    """Add a step's findings to the run's board. Returns (new findings, ids of earlier findings it corroborated)."""
    board = record.setdefault('findings', [])
    index = {(f['kind'], f['value'].lower()): f for f in board}
    new, again = [], []
    for item in found:
        known = index.get((item['kind'], item['value'].lower()))
        if known:
            if step['number'] not in known['seen_by']:
                known['seen_by'].append(step['number'])
                again.append(known['id'])
            continue
        if len(new) >= MAX_PER_STEP or len(board) >= MAX_FINDINGS:
            break
        entry = {'id': f'F{len(board) + 1}', **item, 'step': step['number'], 'tool': step.get('tool') or step.get('profile', ''),
                 'branch': step.get('branch', 'main'), 'seen_by': [step['number']], 'led_to': []}
        board.append(entry)
        index[(item['kind'], item['value'].lower())] = entry
        new.append(entry)
    return new, again


def connections(record: dict, limit: int = 15) -> list[dict]:
    """Hosts that more than one step (often on different branches or tools) has evidence about."""
    groups: dict[str, list[dict]] = {}
    for f in record.get('findings', []):
        if f.get('host'):
            groups.setdefault(f['host'], []).append(f)
    out = []
    for host, items in groups.items():
        steps = sorted({s for f in items for s in f['seen_by']})
        if len(steps) < 2:
            continue
        out.append({'host': host, 'findings': [f['id'] for f in items][:12], 'steps': steps[:12],
                    'branches': sorted({f['branch'] for f in items}), 'tools': sorted({f['tool'] for f in items if f['tool']})})
    out.sort(key=lambda g: (-len(g['branches']), -len(g['steps'])))
    return out[:limit]


def board(record: dict, running: list[dict]) -> dict:
    """What the Hunt sees each turn: numbered leads, which ones nothing has followed yet, and joined evidence."""
    findings = record.get('findings', [])
    compact = [{'id': f['id'], 'lead': f['label'], 'host': f['host'], 'from_step': f['step'], 'tool': f['tool'],
                'branch': f['branch'], **({'also_seen_by_steps': f['seen_by'][1:]} if len(f['seen_by']) > 1 else {}),
                **({'followed_by_steps': f['led_to']} if f['led_to'] else {})} for f in findings[-60:]]
    open_leads = [f['id'] for f in sorted((f for f in findings if not f['led_to']),
                                          key=lambda f: (PRIORITY.get(f['kind'], 9), -f['step']))][:25]
    return {'total_findings': len(findings), 'findings': compact, 'open_leads': open_leads,
            'connected_evidence': connections(record), 'running_branches': running,
            'note': 'Findings are parsed from untrusted tool output and are unverified. Only in-scope hosts become leads.'}


def describe(step: dict, new: list[dict], again: list[str], ignored: int, error: str = '', output: str | None = None) -> str:
    """One line for the operator: what this step actually found, not just that it exited 0."""
    status, code = step.get('status'), step.get('returncode')
    if status != 'succeeded':
        why = (error or '').strip().splitlines()[-1][:160] if error else ''
        return f"{status or 'failed'}{f' (exit {code})' if code not in (None, 0) else ''}{': ' + why if why else ''}"
    parts = []
    if new:
        shown = ', '.join(f"{f['id']} {f['label']}" for f in new[:4])
        parts.append(f"found {len(new)} new lead{'s' if len(new) != 1 else ''}: {shown}" + (f' (+{len(new) - 4} more)' if len(new) > 4 else ''))
    if again:
        parts.append('confirmed ' + ', '.join(again[:6]) + (' …' if len(again) > 6 else ''))
    if ignored:
        parts.append(f'ignored {ignored} out-of-scope name{"s" if ignored != 1 else ""}')
    if not parts and output is not None and not output.strip():
        return 'ran cleanly; the tool printed nothing (no answer or nothing matched)'
    return '; '.join(parts) if parts else 'ran cleanly; no recognizable leads in the output (open the job to read it)'
