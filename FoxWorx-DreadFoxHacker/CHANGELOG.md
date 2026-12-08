## Unreleased — Campaign: where the contract stands and what to do next

- **🧭 Campaign** at the top of the Debrief tab: the six stages of a bounty engagement (recon, mapping, surface analysis, vulnerability testing, verification, reporting), each marked done, partly done or not started with a plain detail ("probed 27 of 582 hosts"), and the stage this contract is in now.
- **Next moves from the evidence:** verify the strongest leads quietly, map unprobed hosts (grouped by domain), discover content on live hosts, run safe low-rate template checks, plan logged-in testing by hand, follow the last hunt's own advice, write up what you verify. Each says why.
- **One button per move:** "▶ Set up this hunt" fills in the Hunt form (objective, target, installed tools, carrying the last hunt's leads) and stops at the authorization box; nothing runs until you tick it and press Authorize & run. "💬 Plan it with the Fox" asks in chat. Programs that restrict automation get plan options only.
- **Campaign banner on the Fox tab** (Hunt and chat modes) with the stage and the moves; it folds away after you pick one. **↻ Continue this hunt** now sits in the run's title row.
- The Fox's chat context includes the campaign, so "where are we and how do we continue?" gets the stage and the options.
- API: `GET /api/engagements/{id}/campaign` (also in the debrief). Tests in `tests/test_debrief.py`.

## Unreleased — Contract Debrief

- **🧾 Debrief tab:** everything every tool found on the selected contract, combined: leads from every hunt plus leads parsed from the operator's own jobs, grouped by host (ports, HTTP, DNS, endpoints, failed requests, tools, hunts), totals, and each hunt's conclusion and next steps. Every item links to the job and step that produced it.
- **Worth a look**, ranked by plain rules: CNAMEs to outside services, names that do not resolve, template matches, admin/login/debug/config/API-doc paths, console-style hosts, uncommon ports, auth walls and server errors. Static assets and CDN bot challenges are not flagged; repeats are grouped per host.
- **Combined evidence:** a CNAME to an outside service plus a name that does not resolve, or plus failed requests to that host, becomes one "Possible dangling record" item citing both.
- **The Fox knows it:** chat (Lore and Scheme) receives a compact debrief, so "what did we find overall?" is answered from all tools and hunts with job ids. **🦊 Ask the Fox to sum it up** sends that question.
- **Tools used and what each found:** every tool with its method (subdomain discovery, DNS, HTTP probing, scanning, content discovery, vulnerability checks, TLS), runs, failures, guardrail blocks, runs that found nothing, lead counts by kind, hosts and examples.
- **How the Fox worked:** each hunt's goal, result, duration and decisions; a per-method summary; and its stages in order (the domain or branch it worked on, the methods used there, its aim, what it found, and which earlier results led it there), plus guardrail blocks and tool research. Your own runs are summarized the same way.
- **📝 The Fox's debrief:** on request the Fox writes a full report (overview, what was found, tools and what they found, how it worked, what to do next) from the combined record and the contract scope, citing steps and job ids (shown as buttons). Saved on the contract, marked when newer runs exist, and copyable as Markdown.
- API: `GET /api/engagements/{id}/debrief`, `POST /api/engagements/{id}/debrief/report`. Tests: `tests/test_debrief.py`.

## Unreleased — Hunt evidence chains and parallel branches

- **Leads from every tool:** each successful Hunt job is parsed into numbered, in-scope leads (hosts, open ports, URLs, paths, template matches, HTTP/DNS/TLS lines). Out-of-scope names are dropped and counted. Each step records a one-line result saying what it found, shown in the Hunt panel and on the map instead of a bare "succeeded".
- **Chaining:** the agent sees an evidence board every turn (all leads, open leads, hosts connected across steps and branches) and names the leads a step `follows` and its `branch`.
- **Parallel branches:** `background: true` starts a branch and keeps deciding (up to 3 at once, within the node job limit); `wait_for_results` collects them; finishing waits for every branch.
- **Treasure Map:** chain layout (tool → leads → next tool), lead nodes, "fed into" links, dashed same-host links across branches, results on tool nodes, and an inspector showing what a lead fed and what it connects to.
- Hunt panel: the step list and evidence box no longer collapse when the run panel is short.
- **Old runs backfilled:** leads, results and inferred chains are rebuilt from saved logs the first time an older run is listed. `dig` answers are credited to their own names; NXDOMAIN/SERVFAIL answers become leads.
- **📚 Hunts on this contract:** a picker at the top of the Hunt panel lists every hunt (date, status, leads, decisions, objective); pick one to see its steps, results and leads.
- **↻ Continue this hunt:** a new run can carry an earlier run's leads, conclusion and next steps (`continue_from`).
- Tests: `tests/test_hunt_chain.py`.

## Unreleased — Easier Hunt on bounty contracts

- **Hunt panel filled from the contract:** "Any installed tool" is the default when the administrator policy allows it (workflow checklist hidden), the budget starts at the policy ceiling, and the target is picked from the contract's borders, defaulting to the new **🗺 Whole contract scope**. A custom exact target is still available.
- **Whole-scope grants** (`target: "*"`, installed CLI only): the agent chooses among in-scope assets; every command argument is still checked against the include/exclude rules.
- **Bounty programs:** at run start the Hunt reads the program's full policy text, per-asset instructions and non-bounty assets from the h1 toolkit, and gets the in-scope asset list each step. The research header and rate limit are enforced for common web tools (`rabbit_guard.bounty_rule_problems`), with the exact flag to add in the block message. Scheme-only programs still refuse Rabbit Hole.
- Tests: `tests/test_hunt_bounty.py`.

## Unreleased — The Fox can prepare quests and reports from chat

- **Quest functions for the Fox:** `find_quests` (read only, Lore and Scheme) searches the Quest Board; `propose_accept_quest` (Scheme) returns a confirmation card with the program's borders, exclusions and rules; `propose_quest_report` (Scheme, quest contracts only) opens the Report Forge with title, asset, severity, notes and up to four of the quest's battles filled in, then runs the existing grounded draft. Nothing is accepted, saved or submitted by the agent: accepting is the operator's click on the card, saving is **Save draft**, submitting stays `h1 report submit`.
- The Fox's context now includes the current quest (handle, rules, assets) and the contract's 15 most recent battles, so it can cite real job ids. Report evidence must belong to the current quest.
- Fixed: in the Report Forge, evidence checkboxes were stretched to full width and hid their labels.
- Tests: `tests/test_fox_quest_actions.py`.

## v3.8.2 — Tool store downloads avoid GitHub's API rate limit

- ProjectDiscovery installs find the latest version through the `releases/latest` redirect instead of the GitHub API (60 calls/hour per IP, easily exhausted on shared networks); the API remains the fallback. Downloads are still checked against each release's checksums.

## v3.8.1 — Runs on systems without systemd or with an older Python

- `scripts/install.sh` no longer stops without a systemd user session (Alpine, Void, Devuan, Artix, containers): it installs normally, skips the service unit and starts FOXWORX with the new `scripts/serve.sh start|stop|status|restart` (PID file and log in `~/.local/state/foxworx/`).
- `FOXWORX_PYTHON` selects the interpreter for the virtualenv, so distros with Python older than 3.11 (Ubuntu 22.04, Debian 11, RHEL 8/9) can use a separately installed Python 3.11+ (the FoxOS kit provides one via uv) without touching the system Python.

## v3.8.0 — Tool store: find and add security tools by keyword

- **Tool store** (Tool Intelligence tab, `/api/store/*`): search by a cyber keyword ("subdomain", "wifi", "jwt", "active directory") across the distro's repositories (apt/pacman/dnf, with security toolset categories; library, debug and firmware packages filtered out) and a vetted catalog of ProjectDiscovery, pipx and Go tools. User-level tools install directly (ProjectDiscovery binaries SHA-256 checked against each release's checksums); system packages are typed into the terminal as the exact sudo command for the operator to review. Installed tools are recognised immediately (registry rescan), with the catalog's category and description.
- **Trusted toolset repositories:** shows Kali (Debian/Ubuntu, pinned), BlackArch (Arch) and Wazuh status, and launches `foxos-tools repo add …` (FoxOS kit) in the terminal; keys are fingerprint-pinned there.
- Operator-only: the agent has no access to the store. Installs are audited (`tool-store-install`).
- Tests: `tests/test_tool_store.py`.

## v3.7.0 — Full tool catalog on any distro and any toolkit

All v3.6.0 behaviour is unchanged; the catalog is richer and searches more places.

- **Toolkit-aware catalog (new `foxworx/toolsets.py`):** every installed executable gets its owning package, version, description, origin and security toolset + category, read from the package database (nothing is executed). Recognises Kali (category metapackages, installed or merely available, plus the Kali menu's ATT&CK-style categories, which win for a tool's main purpose), Parrot (`parrot-tools-*`), BlackArch (`blackarch-*` pacman groups) and Fedora Security Lab (dnf group). Works on dpkg, pacman and rpm systems; symlinked commands (e.g. `msfconsole`) resolve to their real package. Cached until the package database changes.
- **Searches more places automatically:** `~/.local/bin`, `~/go/bin`, `~/.cargo/bin`, `~/.pdtm/go/bin`, `/snap/bin`, `/usr/local/go/bin` and the FoxOS pipx folder are included when they exist (`FOXWORX_AUTO_TOOL_PATHS`, default on), always after the system folders so nothing shadows a system tool. Jobs get the same PATH, so the agent can run these tools.
- **`GET /api/tools/inventory`** and a **Tool inventory** panel in Tool Intelligence: toolsets with per-category installed/listed counts, totals by origin, searched folders, clickable categories, and tool projects in `/opt` and `~/tools`.
- **Better agent shortlists on large toolkits:** light stemming (cracking→crack, scanning→scan, inspection→inspect), ranking by how many of the request's words a tool matches, a small preference for curated, toolset and Kali Top 10 tools, a package's main command, and at most two commands per package near the top (e.g. John's `*2john` helpers no longer crowd out `john` and `hashcat`). Category lists keep up to 80 categories.
- Tests: `tests/test_toolsets.py` (dpkg/Kali incl. menu and symlinks, pacman/BlackArch, rpm/Fedora Security Lab, origins, projects, registry + inventory API, auto tool paths). The test suite no longer reads the host's package database.

## v3.6.0 — Dens: encrypted peer-to-peer workspaces between DreadFox installs

All v3.5.0 behaviour is unchanged; dens are additive and can be turned off (`FOXWORX_DEN_ENABLED=0`).

- **Dens (new Dens tab):** two or more FOXWORX installs form an end-to-end encrypted shared workspace with no server. Each install runs its own Tor onion service (as the service user, separate from system Tor); members connect peer-to-peer over Tor. Group chat, shared notes and findings, command proposals for human review, and encrypted file sharing (10 MB, SHA-256 verified).
- **Verification without a central authority:** Ed25519 node identities, self-signed cards, invite-based signed membership chain (any member or admins only), one-time expiring invite codes, and six safety words per pair for out-of-band checks.
- **Mesh sync:** per-member signed, hash-chained logs; new entries are forwarded to other connected members, so offline members catch up from anyone. Causal membership replay tolerates clock skew; removal rotates the den key and rejects the removed member's later (even backdated) entries.
- **Light agent collaboration:** partner requests are Recall (answered from shared notes, zero tokens) or one short question. Requests wait in an inbox unless auto-answers are enabled per den; questions use the local model by default; cloud answers are opt-in and capped (≤ 600 tokens); daily per-partner limits. Nothing from a den is ever executed: proposals go to your own Copilot for review.
- New modules `den_crypto.py`, `den_store.py`, `den_net.py`, `den.py`; API under `/api/dens`; `static/dens.js`. `ModelGateway.complete` accepts an optional `max_tokens`.
- DreadFox earns a little XP for founding/joining dens, welcoming members and sharing knowledge.
- Fixed: the header and sign-in page still showed v3.4.0.
- Tests: `tests/test_dens.py` (verification, mesh relay, files, agent limits, removal/rotation, tampering, clock skew, handshake) and `tests/test_dens_api.py` (two full workbenches over the HTTP API). Also verified manually over the real Tor network.

## v3.5.0 — DreadFox redesign, desktop companion, Zenko memory and local LM Studio models

All v3.4.0 behaviour, security controls and APIs are unchanged; everything below is additive or opt-in.

### DreadFox art redesign
- New `static/fox-art.js` draws the sanctuary portrait from the DreadFox redesign: nine evolution stages (1 to 9 tails, per-stage palette and forehead marks, orbiting spirit orbs) and eight moods with their own eyes and effects. Each render uses unique gradient ids.
- `static/pet.js` delegates the portrait to `DreadFoxArt.render`; the old inline SVG and `drawTails` helper are removed. New CSS animations: `fx-sway`, `fx-orb`, `fx-twinkle`, `fx-shake`, `fx-zzz` (respect `prefers-reduced-motion`).

### One pet, three views (web sanctuary, pet chat, desktop widget)
- `DreadFoxPet.mood_source`: optional hook merged into every hatched snapshot so the sanctuary, pet chat and desktop widget show one mood. Failures fall back to the care-based mood.
- `DreadFoxPet.on_change`: optional best-effort hook after any pet change. Failures are logged and never affect the workbench.
- New `foxworx/companion_bridge.py`: derives a memory-driven mood (wary after a blocked Rabbit Hole command, determined, remembering, confident, frustrated, dreaming) and atomically writes an allow-listed state file for the FoxOS desktop widget (`FOXWORX_COMPANION_FILE`, `FOXWORX_COMPANION_OWNER`). Only numbers, timestamps, mood words and the pet name are exported; lesson text, targets, commands and output never are. CLI: `python -m foxworx.companion_bridge --owner ID --file PATH`.
- Snapshots now include `last_active_at`.
- New pet activities: `zenko-lesson-learned` (wisdom), `zenko-engagement-completed` (craft), `zenko-memory-consolidated` (stewardship). `rabbit-command-blocked` is observed without XP so the companion can turn wary.

### Zenko self-improving memory
- New `foxworx/zenko_memory.py`: episodic capture and distilled lessons stored actor-bound in the records store, recalled by in-process cosine similarity weighted by outcome, consolidated to merge duplicates and stay bounded. `vitals()` exposes aggregate counters only. Embeddings come from a loopback LM Studio server (`nomic-embed-text-v1.5`); an Ollama embedder is also provided.

### AI modes and Rabbit Hole
- Copilot modes renamed in the UI: **Chat** (answers and explains, never runs anything), **Copilot** (proposes commands, you approve each one), **Rabbit Hole** (keeps adapting until solved or blocked). Mode values are unchanged.
- Rabbit Hole: parameters sent to a fixed built-in workflow now return feedback to the model instead of aborting the run (two in a row still stop it). Only consecutive invalid decisions end a run; the counter resets whenever a command launches.
- Installed-CLI runs default to the administrator policy ceiling (`max_steps` / `max_minutes`); the inputs are capped at those ceilings.
- New example policy `policy/adapter-policy.v3.all-builtins.example.json` (installed CLI plus all 17 built-in workflows, 500 decisions / 480 minutes).

### Local abliterated models (LM Studio)
- Documented LM Studio 0.4.x as the local inference server for Zenko on a multi-GPU desktop, using the built-in `lmstudio-local` endpoint (`http://127.0.0.1:1234/v1`). See docs/AI-PROVIDERS.md.

### Tests
- New `tests/test_companion_bridge.py`, `tests/test_zenko_memory.py`; two new Rabbit Hole tests. `tests/conftest.py` now points the adapter policy at a temp path so tests never read the host's `/etc/foxworx` policy.

## v3.4.0 — Authentication by default and Rabbit Hole guardrails

### Security: authentication on by default (critical)

- **Breaking:** sign-in is now required for the web UI, every `/api/*` route and every terminal WebSocket. `FOXWORX_AUTH_MODE=local` is the default. Authentication and CSRF are also enforced centrally in middleware, so a handler that forgets its own check is still protected.
- New per-operator accounts (`scripts/operator.sh add|passwd|remove|logout|list`) with scrypt password hashes. The installer's setup token is shown once and stored only as a SHA-256 hash; it maps to the existing `local-operator` identity so pre-3.4 data stays reachable.
- Server-side sessions (8 hours, or 7 days when remembered) that are revoked on sign-out, password change, operator removal and `--rotate-token`. Cookies are `HttpOnly`, `SameSite=Strict`, and `Secure` over HTTPS. CSRF tokens are bound to the session.
- Sign-in throttling per client address, per operator name and globally. Failed attempts are logged (never the secret) and audited under `system:auth`; successful sign-ins and sign-outs are audited per operator.
- Open (no-login) mode now requires `FOXWORX_OPEN_MODE_ACK=I_UNDERSTAND_NO_LOGIN`. It refuses to start on a non-loopback `FOXWORX_BIND_HOST` or with a public origin, and rejects proxied/tunnelled requests.
- Fixed: open mode did not validate the `Host` header, so a DNS-rebinding web page could act same-origin against `127.0.0.1:8765`, read the CSRF token and open a terminal. Every mode now enforces the Host allowlist.
- **Upgrade behaviour:** `scripts/install.sh` now runs `configure --upgrade`, which preserves existing `local`, `proxy` and `cloudflare` settings exactly (v3.3.3 migrated them to token-free mode). An unacknowledged v3.3.x `open` configuration is moved to `local` with a backup at `settings.env.before-v3.4.0` and a newly printed setup token. `scripts/local-service.sh` never selects open mode.
- New `configure` flags: `--upgrade`, `--insecure-open-mode`, `--require-login`. `--rotate-token` now revokes all sessions. `--show-token` only works for legacy plaintext tokens.

### Security: Rabbit Hole guardrails (important)

- New `foxworx/rabbit_guard.py` checks every model-constructed command in installed-CLI mode. It is enforced in the job layer at delegation, approval and launch, so a blocked command never runs.
- Scope enforcement on arguments: every IP, CIDR, `host:port`, `user@host`, URL and domain-like argument must be inside the engagement's include rules and outside its exclusions. CIDRs must be fully contained. IP range syntax and the workbench's own listener are always blocked.
- Deny lists for interpreters/launchers, destructive, privilege, system-configuration, package-manager and remote-shell executables; per-tool options that read target files, execute code or write files (for example `nmap -iL/-iR`, `sqlmap --os-shell/--eval`, `curl -K/-T`); `file://` URLs and credential/config/state paths.
- Every autonomous command is audited (`rabbit-auto-job`, with run, step and redacted command line) and logged; blocked attempts are audited as `rabbit-command-blocked` with the reason. Human-reviewed proposals show the same findings as `Guardrail:` warnings.
- Documented why full sandboxing is out of scope for this release and what would be required (docs/RABBIT-HOLE.md).
- Hardened during review: scheme-less `host/path` arguments and decimal/hex/octal/shortened IPv4 encodings (for example `2130706433:8765`) are now checked or blocked; `0.0.0.0` and IPv4-mapped loopback count as the workbench listener.

### Security review, dependencies and CI

- Full-repository review published in `verification/SECURITY-REVIEW.md` (findings, severities, fixes and recommendations).
- Dependency upgrades to clear pip-audit advisories: FastAPI 0.165.0 / Starlette 1.10.0 (now pinned), PyJWT 2.15.1, uvicorn 0.54.0, LiteLLM 1.110.1 with filelock 4.2.12, pytest 9.0.3.
- Added HSTS (HTTPS origins only), `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy` headers. `.gitignore` now covers `settings.env` and its backups.
- New GitHub Actions CI: tests on Python 3.11 and 3.13, Ruff, Bandit and pip-audit on every push. Added `ruff.toml` and `bandit.yaml` with documented exceptions; removed unused imports and variables.
- `docs/SECURITY.md` now has a private vulnerability reporting process, response targets and a prompt-injection section. README has a project overview, CI badge, architecture diagram, screenshots and a security-model summary.
- Updated live and browser smoke tests for sign-in; regenerated UI screenshots; replaced a real tunnel hostname in tests with `example.com`.

## v3.3.3 — Token-free workbench and tunnel-independent operation

- Removed mandatory FOXWORX setup-token login from the default installation. Fresh installs open directly on `http://127.0.0.1:8765`; the UI suppresses the login/logout workflow.
- A self-managed Cloudflare Tunnel can route any configured public hostname to the service without a FOXWORX public-hostname allowlist, Cloudflare JWT/AUD setup, login cookie, or other application-level proxy registration.
- Installer migrates previous local, proxy or Cloudflare-only settings to `FOXWORX_AUTH_MODE=open` while backing up the original config and preserving secrets, model settings, Discord and persistent data. Old setup tokens are unused and never regenerated.
- Kept user-service binding to localhost, same-origin browser request checks, CSRF header, short-lived WebSocket tickets, administrator execution policies and bounded jobs. Those checks are **not** login restrictions or protection against a visitor already able to access the app.
- **Security tradeoff:** Anyone who can reach the app (including through a tunnel the operator exposes) can interact with the shell as the FOXWORX Linux account. No multi-user identity separation in open mode. Operator-managed Cloudflare Access can be added independently if desired.
- Added regression tests for anonymous local/remote sessions, tunnel Host rewriting, migration, and no-token startup. Updated install and user documentation.

## v3.3.2 — Previous dual-host login release

- Support a second, strictly allowlisted HTTPS hostname while keeping local http://127.0.0.1:8765 working without changing authentication modes.
- New `bash scripts/configure.sh --public-origin https://host.example` command and `--clear-public-origin` revert; no Cloudflare SDK/JWT/AUD configuration required.
- Reject unlisted Host, cross-origin mutations, non-loopback peers and forwarded-to-localhost requests; bind secure cookies to HTTPS ingress.
- First login still requires the local token to protect the real Kali shell; optional trusted-device login remains signed for 30 days and survives restarts.
- Added regression tests for dual ingress, cookie security, same-origin protection, public hostname validation, and admin CLI configuration.

## v3.3.1 — Local-first systemd service (port 8765)

- New default: non-root user service on `127.0.0.1:8765`, authenticated with a local setup token. No Cloudflare account, tunnel, domain, Access AUD or permitted-email allowlist required for installation or operation.
- Installer migrates earlier auth/port settings to local-only mode after backing up private config; preserves all other configuration, secrets and persistent state.
- Optional `proxy` auth mode uses exact HTTPS Origin/Host checks, Secure session cookies and loopback-only proxy access, without an application-level Cloudflare dependency. Legacy Cloudflare JWT mode remains only for compatibility.
- `scripts/local-service.sh` and `foxworx.cli configure --local-service` allow returning to local operation. OS packages already installed on Kali are reused without apt/sudo.
- Updated UI sign-in and operator docs; retained all v3.3 Codex, Discord, Hardware Intelligence, Graph, Rabbit Hole and evidence workflows.

## v3.3.0 — Discord Team Intelligence

- Added optional official Discord Bot API channel polling and human-reviewed summaries; per-engagement team keys isolate shared operational context across independent FOXWORX installations.
- Added authenticated Team / Discord workspace with channel history, operator and AI drafts, publish/reject controls, sync button and source links.
- Added read-only, explicitly untrusted Discord intelligence in Copilot, Rabbit Hole and Codex; no Discord-to-command execution path.
- Bot token and channel configuration stay on host only; all posting uses disabled mentions and bounded, redacted summaries.
- Added dedicated Discord setup, operator, and security documentation.

## v3.2.0 — Hardware Intelligence / Device Role Assignment (2026-10-11)

- Added bounded read-only sysfs/procfs inventory for CPU/RAM, network/Wi-Fi interfaces, PCI, USB, DRM GPU render nodes, kernel accelerator devices and other visible Linux hardware classes. Kept existing NVIDIA GPU metrics.
- Added explicit **unverified** capability labels for NPU/PCI candidates and wireless packet injection. Optional `iw phy info` query reports advertised monitor mode without changing device state.
- Added authenticated Hardware API, new responsive Hardware tab and role labeling (Management, Assessment, Reserved). Default-route and loopback interfaces remain protected; role assignments are per-operator and invalidate when hardware identity changes.
- Guided Curl HTTP proposals can optionally bind to a nominated Assessment interface; the exact argv requires human approval and the link/role/default-route status is revalidated before launch. There is no automated WLAN mode switch or arbitrary CLI device binding.
- Added read-only Copilot hardware lookup and Rabbit Hole planning context. Existing adapter policy, Codex constraints, engagement input validation, DreadFox and OS permissions remain unchanged.
- Added Hardware Intelligence operator guide and Linux verification steps; added hardware backend tests and desktop/mobile UI fixture coverage.
- Known limits: hardware not exposed by Linux is not discoverable, no proof of NPU readiness, no packet injection testing, no driver installation, no network namespace or firewall isolation.

# FOXWORX v3.1.0 — Native Codex Agent

- Added Codex app-server JSON-RPC client, per-operator isolated `CODEX_HOME`, Codex-managed ChatGPT device-code sign-in/sign-out, owner-scoped status, events, user-requested turn interruption, and saved per-engagement threads.
- Codex runs as the unprivileged FOXWORX service account, using a read-only sandbox configuration, denied app-server approval requests, and a dedicated workspace; no FOXWORX user password, cookies, raw tokens, or API keys are forwarded to the browser.
- Added Codex Agent mode and device code, connection status, optional model ID, activity stream and separate history to the browser AI sidebar.
- Preserves v3.0 investigation graph, v2.9 tool intelligence, all existing provider modes, Cloudflare Access and Rabbit Hole policy.
- Does not enable the separate SIWC open-source OAuth token sharing integration; FOXWORX remains proprietary to FoxWorx LLC. The official Codex-managed login is used instead. ChatGPT eligibility and usage limits are controlled by OpenAI.

---

# FOXWORX v3.0.0 — Investigation Graph Engine

- New center-workspace Graph tab: pan/zoom SVG execution map and investigation-with-observations mode; filter by time/status/text; responsive operation index and node details.
- Persistent, actor/engagement-scoped projection of existing managed jobs and Rabbit Hole execution history; running job updates appear without running additional scans.
- Distinct source labels for operator-managed jobs, Rabbit Hole automated operations, and parser-derived unverified output observations; connect retries and reference saved evidence.
- Guided jobs can be grouped by their *approved target* from the preserved proposal. No inferred attack paths or vulnerability claims.
- Version-independent private annotations stored in existing SQLite, bounded output parsers, direct links to actual job output, and JSON/SVG/PNG export.
- No new Python runtime dependency, external browser CDN, migration, change to the DreadFox pet, tool inventory, user shell, universal AI providers, or administrator Rabbit Hole policy.
- Safety: view-only graph, no script execution based on log content, no model-generated verified findings. Full terminal command streams still not captured. Read `docs/INVESTIGATION-GRAPH.md`.

---

# v2.9.0 — Host-aware Tool Intelligence and persistent CLI knowledge (2026-10-11)

- Added separate Python-managed SQLite knowledge database keyed to executable identity and package version; no change to prior app state tables or default state directory.
- Tool Intelligence workspace supports actual installed-executable search, cached man/package docs, long-flag hints, manual refresh, and authenticated operator-isolated usage notes.
- Added optional administrator-controlled official Kali documentation lookup and Brave Search API source links, HTTPS/domain restricted and disabled by default.
- Copilot/Tutor get read-only documentation functions; Rabbit Hole can inspect documentation as bounded steps but cannot turn learned usage into an unapproved command.
- Fixed permission and note boundary tests; preserved schema-2 root-owned adapter policies, the manual toolbox, terminals, DreadFox, Cloudflare identity, engagements and AI provider selection.
- Included offline desktop/mobile browser fixtures, real authenticated API tests, cache invalidation tests, and archive-level distribution checks. ARM64, provider and Cloudflare live acceptance tests remain target-side.

# v2.8.0 — Extensible command templates and model-selected bounded parameters (2026-10-11)

- Added administrator-registered, noninteractive CLI adapters under a strict, root-owned **schema-2** policy. The original schema-1 policy remains valid, without a permission change.
- Included **19 curated example templates** for commonly requested web discovery, TLS, OSINT, network and vulnerability-assessment utilities (not automatically enabled).
- Added structured model-controlled **enum and integer parameters**, rejecting free-form argv, shell syntax, new targets, and unnamed tools in Rabbit Hole.
- Added review-only template proposals to the normal immutable approval flow. Risk-labeled intrusive adapters cannot be delegated to Rabbit Hole.
- Autonomous **registered** templates require a code-reviewed executable allowlist; other noninteractive CLIs remain review-only even if administrators mislabel them.
- Added a real localhost execution test for registered Curl argv after explicit approval; no tool runs when a proposal is merely prepared.
- Added enabled/installed/review-only status, a searchable adapter inventory and one-click command previews.
- Preserved Rabbit Hole budgets, operator-specific authorization, root policy revocation and managed job timeouts.
- Manual terminal, Toolbox, Tutor, Copilot, models, evidence, Cloudflare integration and DreadFox remain on their original paths.
- Added policy examples, administrator setup instructions, and dedicated security regression tests.
- This release does **not** provide kernel egress confinement, target-side Kali validation, or automatic execution of every discovered CLI.

# FOXWORX v2.7.0 — Administrator Tool Adapters

- Added eight new fixed-purpose recipes (DNS CAA/NS/SOA/CNAME, TLS certificate, HTTP status, limited HTTP GET, conservative WhatWeb), 17 total.
- Added read-only administrator policy loader with root ownership and trusted parent-directory verification, exact schema and fail-closed behavior.
- Rabbit Hole start, decision, managed job and active-job checks now bind to policy revision, so revoked permissions stop further unattended activity.
- The web UI discovers administrator-enabled and installed adapters dynamically; disabled/missing profiles cannot be selected.
- Added local, no-elevation policy validation/check/list helper and install instructions that use only trusted OS privileged commands.
- Preserved v2.6 iterative loop, manual terminal/toolbox workflows, cloud/local AI, companion, Cloudflare support and existing state.
- Known limit: no OS-level process isolation or destination-level network firewall; live Kali deployment remains to be verified.

---

# FOXWORX v2.6.0 — Rabbit Hole

- Optional operator-approved **Rabbit Hole** multi-iteration AI tool mode. One scoped target + selected typed guided profiles + 1–16 action decisions + 1–30 minute budget; no human confirmation required per permitted job.
- Nine bounded workflows: nmap TCP inventory and web ports; curl HEAD and OPTIONS; dig A, AAAA, MX and TXT; whois. The model cannot send arbitrary argv, run a shell, install tools or change targets.
- Saved owner-specific run state, managed-job references, failure/exit-status feedback, bounded/redacted output-tail context, cancellation, stale-authorization checks, restart recovery, and explicit `rabbit-auto-job` audit events.
- Model function-call support and strict JSON fallback for supported non-tool-calling models. Up to two node-wide active runs; one per operator.
- Copilot sidebar mode chooser, scope/authorization panel, progress and stop controls, responsive layouts and task summary.
- Retains all v2.5 features, model providers, terminal/toolbox workflows, evidence store, Cloudflare access, and DreadFox. **Not** an unrestricted execution shell or enforced egress sandbox.

# Changelog

## 2.5.0 — DreadFox Workbench Pulse

- Added separately consented, seven-day operations summaries for companion conversations: terminal sessions, reviewed/completed/unfinished managed jobs, copilot learning, workspace planning and evidence organization. It never reads audit details, tools, targets, command text, file paths, or tool results.
- Retains only fixed category/day/saturated counts; only approximate frequency bands are visible in UI, offline reply or AI prompt. No backfill, and expired rows are pruned.
- Added GET/PUT/DELETE owner-bound, CSRF-protected companion context APIs and a responsive preview, enable/erase controls, and clear AI-provider transmission disclosure. Off by default.
- Separate AI chat-history epochs across context-setting changes to avoid silently re-forwarding old contextual conversations; full chat erasure remains independent.
- Preserved the existing pet, SVG nine-tail artwork, universal AI providers, terminal/toolbox and strict tool-approval isolation.
- Added context privacy, bounded-retention, cross-operator, offline and AI isolation, API and real audit-event observer tests; offline Chromium desktop/mobile checks.


## 2.4.0 — DreadFox Whispers / optional model-powered conversations

- Added a distinct conversation module, offline deterministic fox responses, and explicit opt-in for the user's currently selected OpenAI, Anthropic, Gemini, xAI, DeepSeek, Mistral, Ollama, LM Studio, vLLM, or approved compatible provider.
- Added evolving personality labels derived only from safe pet affinities, age and progress, plus an optional user-chosen favorite affinity. A fox develops temperament without reading targets, terminal data, evidence or main copilot chat.
- Added separated, bounded local chat persistence with per-operator ownership and pet-generation deletion. Only the 12 most recent pet messages from the same provider, model and approved inference-server URL are forwarded for AI chats.
- Preserved strict isolation: no tool definitions are supplied, attempted model tool calls are rejected, and no chat request earns XP or affects approvals.
- Added browser-based memory theme, conversation transcript, offline/AI mode selector, explicit transmission disclosure, loading/failure states and independent conversation erasure.
- Added backend privacy/isolation tests, mobile/desktop browser fixture checks and non-root local-service acceptance. No new mandatory dependencies: AI remains optional.

## 2.3.0 — DreadFox Sanctuary / deterministic digital pet

- Added an opt-in, per-operator DreadFox pet with original locally rendered fox portrait, 1–9 tails, growth stages, level/XP, offline recovery, moods, affinity scores, keepsakes, and a private bounded journal.
- Uses only a hardcoded allowlist of **generic workbench audit action names**. Never copies audit details, command text, target identifiers, tool output, or AI messages into pet state.
- Asynchronous, bounded (1,024) observer queue: optional pet telemetry never gates managed jobs, terminal sessions, model inference, or authorizations. No models are used by the pet.
- Includes hatching/opt-in, play/snack/rest, name change, pause/resume tracking, restart-safe persistence, per-user isolation, and full data erasure/reset.
- Dedicated responsive sanctuary tab plus a header companion, in-app information, lifecycle tests, and offline Chromium UI verification.
- Pet storage errors during initialization degrade only the optional companion, not the terminal/toolbox/AI service.
- Upgrade maintains the existing v2 SQLite database and systemd service; new pet tables are created automatically. No new Python packages or GPU requirement.

## 2.2.0 — Universal ARM64/x86-64 Kali nodes

Added normalized Linux ARM64/x86-64 host support, read-only preflight, per-host first-run presets (Pi and workstation), bounded optional NVIDIA inventory, Ollama executable discovery, multi-GPU Node UI, revised packaging/docs, and regression/browser/live-service tests. Existing v2/v2.1 config and evidence are preserved; GPU drivers, CUDA, model servers, remote multi-node orchestration and GUI desktop are not bundled. Actual Kali ARM64/x86-64 systemd installation and RTX 3060 Ti inference require testing on the user's machines.

## 2.1.0 — Universal AI Engine

Added model-agnostic LiteLLM adapter for OpenAI, Anthropic, Gemini, xAI, DeepSeek, Mistral, Ollama, LM Studio, vLLM and admin-approved OpenAI-compatible endpoints. Added operator-specific model selection, encrypted per-provider keys (independent key for login-token rotation), server-approved local inference targets, bounded local model discovery, explicit test requests, privacy-conscious model-history separation and model-compatibility messaging. AI tool calls remain proposals only: existing reviewed, immutable human approval and Tutor-mode enforcement are unchanged.

Installer optionally installs LiteLLM by default; `--without-ai` retains terminal/toolbox function. Preserved the v2 SQLite database and existing config. Added new AI API and offline UI regression checks. Actual cloud billing accounts, GPU endpoints, Kali ARM64 wheel installation and Cloudflare configuration require validation on the operator's target environment.


## 2.0.0 — development distribution

Rebuilt the supplied v0.1 into modular configuration/auth/scope/state/inventory/jobs/terminal/AI/evidence services and a new responsive local-asset web interface. Added persistent browser-detachable PTYs, dynamic inventory beyond 72 curated entries, four guided recipes, explicit immutable single-use approvals, live job logs and truthful statuses, API-driven AI proposals without approval privileges, privacy opt-in, engagement workspaces, evidence exports, local wizard/doctor, install/uninstall/service scripts and regression tests.

Review corrections include server-side Tutor-mode non-dispatch, scope/authorization-note staleness checks, UTF-8 output paging and history filtering before recent-item limits. V1 is not overwritten or automatically migrated.

Not included: GUI desktop, OS/user/egress sandbox, autonomous scope sync, automatic HackerOne reporting, signed audit, terminal recording, arbitrary-tool typed forms, paid live AI verification or deployment onto the user's Pi. See the verification report for actual tests, including offline UI fixture limitations.
