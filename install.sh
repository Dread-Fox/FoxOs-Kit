#!/usr/bin/env bash
# FoxOS kit installer — sets up an independent DreadFox on Kali, or on Debian/Ubuntu (apt), Fedora (dnf),
# Arch (pacman) or openSUSE (zypper). Kali is the tested platform; the others are best-effort.
#   ./install.sh                 everything (tools, h1/recon, websec, toolkit, Claude skills+memory seed,
#                                timers, Remote Control service, FoxOS look on Kali)
#   ./install.sh --no-rice       skip the FoxOS cosmetics
#   ./install.sh --rice          apply the FoxOS look even when this isn't Kali (rebrands boot/login/GRUB)
#   ./install.sh --all-tools     also install the extra DreadFox tools individually (see: foxos-tools check)
#   ./install.sh --container     run DreadFox inside an official Kali container (distrobox). Automatic on immutable
#                                systems (Silverblue, Bazzite, MicroOS, SteamOS), NixOS and unsupported package managers.
#   ./install.sh --toolkit SET   security toolset. auto (default): keep any recognised toolset (Kali, Parrot, BackBox,
#                                BlackArch, Fedora Security Lab, Pentoo, REMnux, Exegol, or a big hand-built one) and
#                                otherwise install Kali's headless set. headless|default|large|everything: make sure
#                                that Kali set is present. none: skip. Updated weekly (new tools included).
#   ./install.sh --no-timers     don't enable the H1 sync/recon timers
#   ./install.sh --no-rc         don't install the Claude Remote Control service
#   ./install.sh --no-foxworx    don't install the bundled FoxWorx workbench (the companion widget still installs)
# Afterwards it offers the guided setup (foxos-setup): LM Studio, models, AI hookup, DreadFox, HackerOne, Claude.
# Run as your normal user (not root) from a terminal inside the desktop session. Uses sudo when needed.
# Safe to re-run: existing creds, memory and backups are never overwritten.
set -euo pipefail
KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RICE=1 RICE_FORCED=0 TIMERS=1 RC=1 FOXWORX=1 ALL_TOOLS=0 TOOLKIT=auto CONTAINER=0 INSIDE=0
PREV=""
for a in "$@"; do [ "$PREV" = --toolkit ] && { TOOLKIT=$a; PREV=""; continue; }; PREV=$a; case "$a" in
  --no-rice) RICE=0 ;; --rice) RICE=1 RICE_FORCED=1 ;; --all-tools) ALL_TOOLS=1 ;; --toolkit) ;; --toolkit=*) TOOLKIT=${a#--toolkit=} ;; --container) CONTAINER=1 ;; --inside-container) INSIDE=1 ;; --no-timers) TIMERS=0 ;; --no-rc) RC=0 ;; --no-foxworx) FOXWORX=0 ;;
  -h|--help) sed -n 2,20p "$0"; exit 0 ;; *) echo "unknown option $a"; exit 1 ;; esac; done
case "$TOOLKIT" in auto|headless|default|large|everything|none) ;; *) echo "--toolkit must be auto, headless, default, large, everything or none"; exit 1 ;; esac
[ "$(id -u)" -eq 0 ] && { echo "run as your normal user, not root"; exit 1; }
say() { printf '\033[38;5;160m[foxos]\033[0m %s\n' "$*"; }
tmpl() { sed -e "s#@HOME@#$HOME#g" -e "s#@UID@#$(id -u)#g" "$1"; }
# shellcheck source=bin/foxos-pkg.sh
. "$KIT/bin/foxos-pkg.sh"
foxos_detect
say "machine: $(uname -m) · $FOXOS_NAME · packages: $FOXOS_PM · user: $USER"

# ------------------------------------------------------------------ container mode (immutable / unsupported hosts)
IMMUTABLE=0
{ [ -e /run/ostree-booted ] || [ "$FOXOS_ID" = nixos ] || [ "$FOXOS_ID" = steamos ] || command -v transactional-update >/dev/null; } && IMMUTABLE=1
if [ $INSIDE = 0 ] && { [ $CONTAINER = 1 ] || [ $IMMUTABLE = 1 ] || [ "$FOXOS_PM" = unknown ]; }; then
  BOXNAME=foxos
  say "container mode: DreadFox will run inside an official Kali container ($BOXNAME) that shares your home folder."
  [ $IMMUTABLE = 1 ] && say "  (this system is immutable/declarative, so the host's packages are left untouched)"
  if ! command -v distrobox >/dev/null; then
    say "distrobox is needed. Install it, then re-run ./install.sh:"
    say "  Silverblue/Kinoite:  rpm-ostree install distrobox  (then reboot)   ·  Bazzite/SteamOS: already included"
    say "  NixOS: add distrobox + podman to your configuration   ·  anywhere: see https://distrobox.it"
    exit 1
  fi
  grep -qw "$BOXNAME" <<< "$(distrobox list 2>/dev/null)" || distrobox create --yes --name "$BOXNAME" --image docker.io/kalilinux/kali-rolling:latest
  ARGS=(); for a in "$@"; do [ "$a" = --container ] || ARGS+=("$a"); done
  distrobox enter "$BOXNAME" -- bash -lc "cd '$KIT' && ./install.sh --inside-container --no-rice --no-rc ${ARGS[*]}" || exit 1
  # Host side: launchers, autostart and commands run inside the container.
  for f in "$HOME"/.local/share/applications/{bounty-radar,dreadfox-companion,foxworx}.desktop "$HOME"/Desktop/{bounty-radar,dreadfox-companion,foxworx}.desktop "$HOME/.config/autostart/foxworx.desktop"; do
    [ -f "$f" ] && ! grep -q '^Exec=distrobox enter' "$f" && sed -i "s#^Exec=#Exec=distrobox enter $BOXNAME -- #" "$f"
  done
  # ~/.local/bin is shared with the container, so each command checks where it runs: inside the container it
  # runs the real tool, on the host it hops into the container first.
  REAL="$HOME/.local/share/foxos/bin"; mkdir -p "$REAL" "$HOME/.local/bin"
  for c in foxos-setup foxos-tools foxworx-api foxworx-launch h1; do
    if [ -f "$HOME/.local/bin/$c" ] && ! grep -q 'foxos-container-wrapper' "$HOME/.local/bin/$c"; then mv -f "$HOME/.local/bin/$c" "$REAL/$c"; fi
    target="$REAL/$c"; [ "$c" = h1 ] && target=/usr/local/bin/h1
    cat > "$HOME/.local/bin/$c" <<WRAP
#!/bin/sh
# foxos-container-wrapper: runs $c inside the '$BOXNAME' container
if [ -f /run/.containerenv ] || [ -f /.dockerenv ]; then exec $target "\$@"; fi
exec distrobox enter $BOXNAME -- $target "\$@"
WRAP
    chmod +x "$HOME/.local/bin/$c"
  done
  say "done. Desktop icons start DreadFox inside the '$BOXNAME' container; 'distrobox enter $BOXNAME' opens a shell there."
  exit 0
fi
[ "$FOXOS_PM" = unknown ] && { say "no supported package manager found (apt, dnf, pacman, zypper, apk or xbps)"; exit 1; }
[ "$FOXOS_KALI" = 1 ] || say "not Kali: best-effort install. Kali's standard toolset will come from an official Kali container."
if [ $RICE = 1 ] && [ "$FOXOS_KALI" != 1 ] && [ $RICE_FORCED = 0 ]; then
  RICE=0; say "skipping the FoxOS look on $FOXOS_NAME (it rebrands the system, login, boot splash and GRUB). Force it with --rice."
fi

# ------------------------------------------------------------------ packages
say "installing base packages ($FOXOS_PM)…"
pm_update
BASE="python3 python3-tk python3-yaml python3-pil python3-venv git curl jq whois dig libnotify xdotool xdg-utils figlet
      imagemagick font-dejavu font-fira ca-certificates aria2 zenity libfuse2 tor unzip"
# Boot splash packages only where there is a boot to theme (not ChromeOS's Linux container or other containers).
if [ $RICE = 1 ] && [ ! -e /dev/.cros_milestone ] && [ ! -d /opt/google/cros-containers ] \
   && ! systemd-detect-virt --container --quiet 2>/dev/null; then BASE="$BASE plymouth plymouth-themes"; fi
# shellcheck disable=SC2086
pkg_ensure $BASE
[ -n "${FOXOS_SKIPPED:-}" ] && say "  not packaged by $FOXOS_NAME (skipped):${FOXOS_SKIPPED}"
# FoxWorx needs Python 3.11+. Older distros (Ubuntu 22.04, Debian 11, RHEL 8/9) get a private Python 3.12
# from uv (Astral's official tool) for FoxWorx only; the system Python is never touched.
FW_PY=python3
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  say "system Python is $(python3 -V 2>&1 | cut -d' ' -f2); fetching a private Python 3.12 for FoxWorx (uv)…"
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1
  if command -v uv >/dev/null && uv python install 3.12 >/dev/null 2>&1; then
    FW_PY=$(uv python find 3.12)
    say "  using $FW_PY"
  else
    say "  could not get Python 3.12 automatically — FoxWorx will be skipped (install Python 3.11+ and re-run)"
  fi
fi
# Start/restart FoxWorx with systemd when there's a user session, otherwise with its own serve.sh.
fw_restart() {
  if systemctl --user show-environment >/dev/null 2>&1 && systemctl --user cat foxworx-workbench.service >/dev/null 2>&1; then
    systemctl --user restart foxworx-workbench.service
  else
    bash "$HOME/FoxWorx-DreadFoxHacker/scripts/serve.sh" restart >/dev/null
  fi
}

# security tools DreadFox depends on (distro packages, verified release binaries, or pipx)
mkdir -p "$HOME/.local/share/foxos" && cp "$KIT/bin/foxos-pkg.sh" "$HOME/.local/share/foxos/foxos-pkg.sh"
say "security tools…"
bash "$KIT/bin/foxos-tools" install "$([ $ALL_TOOLS = 1 ] && echo --all || echo --core)" --yes || say "  some tools could not be installed — see: foxos-tools check"

# ------------------------------------------------------------------ Claude Code
if [ "${FOXOS_NO_CLAUDE:-0}" != 1 ] && ! command -v claude >/dev/null && [ ! -x "$HOME/.local/bin/claude" ]; then
  say "installing Claude Code (official installer)…"
  curl -fsSL https://claude.ai/install.sh | bash
fi
export PATH="$HOME/.local/bin:$PATH"

# ------------------------------------------------------------------ code
say "installing h1 / websec / toolkit into $HOME…"
for d in h1 websec toolkit; do
  mkdir -p "$HOME/$d"
  for f in "$KIT/$d"/*; do
    if [ -d "$f" ]; then cp -r "$f" "$HOME/$d/"; continue; fi        # binary assets (icons, art) are copied as-is
    tmpl "$f" > "$HOME/$d/$(basename "$f")"
  done
done
chmod +x "$HOME/h1/h1.py" "$HOME/websec/websec.py" "$HOME/toolkit/refresh.py"
mkdir -p "$HOME/websec/profiles" "$HOME/websec/loot" && chmod 700 "$HOME/websec/profiles"
sudo ln -sf "$HOME/h1/h1.py" /usr/local/bin/h1
sudo ln -sf "$HOME/websec/websec.py" /usr/local/bin/websec
sudo ln -sf "$HOME/toolkit/refresh.py" /usr/local/bin/toolkit

# HackerOne API creds — prompted, never shipped
C="$HOME/.config/hackerone/creds"
if [ ! -s "$C" ]; then
  mkdir -p "$(dirname "$C")"
  read -rp "Your HackerOne API username (blank = skip for now): " U || U=""
  if [ -n "$U" ]; then
    read -rsp "HackerOne API token (hidden): " T || T=""; echo
    umask 077; printf 'H1_USER=%s\nH1_TOKEN=%s\n' "$U" "$T" > "$C"; chmod 600 "$C"
  else say "  skipped — add $C later (H1_USER=… / H1_TOKEN=…)"; fi
fi

mkdir -p "$HOME/h1/data" && chmod 700 "$HOME/h1/data"

# Zenko (local abliterated models via LM Studio) helper scripts
mkdir -p "$HOME/zenko-scripts"
cp "$KIT/zenko/"* "$HOME/zenko-scripts/" && chmod +x "$HOME/zenko-scripts/"*.sh

# FoxWorx launcher (starts the workbench if needed, then opens it)
mkdir -p "$HOME/.local/bin"
for b in foxworx-launch foxworx-api foxos-setup foxos-tools; do install -m 755 "$KIT/bin/$b" "$HOME/.local/bin/$b"; done

# desktop entries: Bounty Radar, DreadFox Companion, FoxWorx
mkdir -p "$HOME/.local/share/applications" "$HOME/Desktop"
for e in bounty-radar dreadfox-companion foxworx; do
  tmpl "$KIT/desktop/$e.desktop" > "$HOME/.local/share/applications/$e.desktop"
  cp "$HOME/.local/share/applications/$e.desktop" "$HOME/Desktop/" && chmod +x "$HOME/Desktop/$e.desktop"
done

# ------------------------------------------------------------------ Claude skills + memory seed
say "installing Claude skills + memory seed…"
mkdir -p "$HOME/.claude/skills"
cp -rn "$KIT/claude/skills/"* "$HOME/.claude/skills/"
SLUG="$(printf '%s' "$HOME" | sed 's#/#-#g')"
MEM="$HOME/.claude/projects/$SLUG/memory"
if [ ! -f "$MEM/MEMORY.md" ]; then
  mkdir -p "$MEM"
  for f in "$KIT/claude/memory-seed/"*.md; do tmpl "$f" > "$MEM/$(basename "$f")"; done
  cat > "$MEM/this-machine.md" <<EOF
---
name: this-machine
description: "Which DreadFox this is — independent from the Raspberry Pi DreadFox; seeded from its kit $(date +%F)"
metadata:
  type: project
---
This box ($(uname -n), $(uname -m)) is an INDEPENDENT DreadFox, set up from foxos-kit on $(date +%F).
It has its own HackerOne DB, timers, recon history and memory; the Raspberry Pi DreadFox is separate and
keeps its own. Seeded notes describe the Pi's original setup — verify paths/state here before relying on them.
Related: [[foxos-rice]], [[hackerone-api]].
EOF
  { echo "- [This machine](this-machine.md) — independent DreadFox on $(uname -n), seeded $(date +%F)"
    echo "- [FoxOS rice](foxos-rice.md) — crimson+steel FoxOS look; revert via ~/foxos/revert-foxos.sh"
    echo "- [websec framework](websec-framework.md) — headless authz testing toolkit at ~/websec"
    echo "- [Kali tool catalog](kali-tool-catalog.md) — rolling CLI tool catalog, run \`toolkit\` to refresh"
    echo "- [DreadFox companion + Zenko](dreadfox-companion-zenko.md) — desktop pet widget, FoxWorx link, LM Studio models"
    echo "- [HackerOne toolkit](hackerone-api.md) — \`h1\` CLI, Bounty Radar, sync + recon timers at ~/h1"; } > "$MEM/MEMORY.md"
else say "  memory already exists at $MEM — left untouched"; fi

# ------------------------------------------------------------------ timers (this box's own schedule)
sudo loginctl enable-linger "$USER" || true
if [ $TIMERS = 1 ]; then
  if [ -s "$C" ]; then
    say "enabling H1 sync (every 30 min) + daily recon (04:13)…"
    h1 timer --every 30 >/dev/null
    h1 recon --timer -n 10 --at 04:13 >/dev/null
    say "  first sync running in background (builds this box's own baseline)…"
    systemctl --user start --no-block h1-sync.service || true
  else say "  no H1 creds yet — run later:  h1 timer --every 30 && h1 recon --timer --at 04:13"; fi
fi

# ------------------------------------------------------------------ Remote Control
if [ $RC = 1 ]; then
  mkdir -p "$HOME/Zenko_Agent" "$HOME/.config/systemd/user"
  tmpl "$KIT/systemd/claude-rc.service" > "$HOME/.config/systemd/user/claude-rc.service"
  systemctl --user daemon-reload
  if [ -f "$HOME/.claude/.credentials.json" ]; then
    systemctl --user enable --now claude-rc.service && say "Remote Control service running"
  else say "Remote Control installed but not started: run \`claude\` once to log in, then
         systemctl --user enable --now claude-rc.service"; fi
fi

# ------------------------------------------------------------------ FoxWorx workbench + companion link
if [ $FOXWORX = 1 ]; then
  FW="$HOME/FoxWorx-DreadFoxHacker"
  if [ ! -e "$FW" ]; then
    say "installing FoxWorx workbench from the kit → $FW"
    cp -a "$KIT/FoxWorx-DreadFoxHacker" "$FW"
    (cd "$FW" && sha256sum -c --quiet MANIFEST.sha256) || say "  warning: FoxWorx files don't match MANIFEST.sha256"
  else say "FoxWorx already at $FW — left as is (to update: cp -a $KIT/FoxWorx-DreadFoxHacker/. $FW/)"; fi
  if [ ! -x "$FW/.venv/bin/python" ]; then
    LOGD="$HOME/.local/state/foxos"; mkdir -p "$LOGD"
    say "installing FoxWorx (Python packages; a few minutes — log: $LOGD/foxworx-install.log)…"
    if (cd "$FW" && FOXWORX_PYTHON="$FW_PY" bash scripts/install.sh --no-start $([ "$FOXOS_PM" = apt ] || echo --skip-apt)) > "$LOGD/foxworx-install.log" 2>&1; then
      # Local-only workbench: no login wall. Loopback listener only; tunnels/proxies stay refused.
      (cd "$FW" && bash scripts/configure.sh --insecure-open-mode) >> "$LOGD/foxworx-install.log" 2>&1 \
        && say "  FoxWorx set to no-login local mode (http://127.0.0.1:8765, this machine only)"
      FW_NEW=1
    else
      say "  FoxWorx install failed — last lines:"; tail -n 15 "$LOGD/foxworx-install.log"
      say "  fix the problem above, then rerun: cd $FW && bash scripts/install.sh"
    fi
  fi
  # Rabbit Hole admin policy: installed CLI + all built-in workflows (only if none exists yet)
  if [ ! -f /etc/foxworx/adapter-policy.json ] && [ -f "$FW/policy/adapter-policy.v3.all-builtins.example.json" ]; then
    say "installing Rabbit Hole admin policy → /etc/foxworx/adapter-policy.json"
    sudo install -d -o root -g root -m 0755 /etc/foxworx
    sudo install -o root -g root -m 0644 "$FW/policy/adapter-policy.v3.all-builtins.example.json" /etc/foxworx/adapter-policy.json
  fi
  # Desktop companion: FoxWorx exports the pet's aggregate state for ~/h1/dreadfox_widget.py
  SE="$HOME/.config/foxworx-workbench/settings.env"
  if [ -f "$SE" ] && ! grep -q '^FOXWORX_COMPANION_FILE=' "$SE"; then
    printf 'FOXWORX_COMPANION_FILE=%s/h1/data/pet.json\nFOXWORX_COMPANION_OWNER=local-operator\n' "$HOME" >> "$SE"
    say "linked the DreadFox desktop companion to FoxWorx"
  fi
  # Tools exposed from the Kali toolkit container live in ~/.local/bin: let FoxWorx's agent find them.
  if [ -f "$SE" ]; then
    cur=$(sed -n 's/^FOXWORX_EXTRA_TOOL_PATHS="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' "$SE" | tail -1)
    case ":$cur:" in
      *":$HOME/.local/bin:"*) ;;
      *) new="${cur:+$cur:}$HOME/.local/bin"
         if grep -q '^FOXWORX_EXTRA_TOOL_PATHS=' "$SE"; then sed -i "s#^FOXWORX_EXTRA_TOOL_PATHS=.*#FOXWORX_EXTRA_TOOL_PATHS=\"$new\"#" "$SE"
         else printf 'FOXWORX_EXTRA_TOOL_PATHS="%s"\n' "$new" >> "$SE"; fi ;;
    esac
  fi
  if [ -x "$FW/.venv/bin/python" ]; then
    if ! systemctl --user show-environment >/dev/null 2>&1; then
      # No systemd user session (Alpine, Void, Devuan, Artix, containers): start FoxWorx at desktop login.
      mkdir -p "$HOME/.config/autostart"
      printf '[Desktop Entry]\nType=Application\nName=FoxWorx\nExec=bash %s/scripts/serve.sh start\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n' "$FW" \
        > "$HOME/.config/autostart/foxworx.desktop"
    fi
    fw_restart >/dev/null 2>&1 && say "FoxWorx is running: http://127.0.0.1:8765" || say "  FoxWorx didn't start yet — foxos-setup will retry"
  fi
fi

# ------------------------------------------------------------------ FoxOS look
# The look is cosmetic: if any part fails (unusual hardware, a container), keep installing.
if [ $RICE = 1 ]; then bash "$KIT/foxos/apply-foxos.sh" "$KIT" || say "  the FoxOS look didn't fully apply (cosmetic only) — retry later: bash ~/foxos-kit/foxos/apply-foxos.sh"; fi

# ------------------------------------------------------------------ standard security toolset (last: it's big)
if [ "$TOOLKIT" != none ]; then
  say "security toolset ($TOOLKIT)…"
  if [ "$TOOLKIT" = auto ]; then bash "$KIT/bin/foxos-tools" toolkit --yes
  else bash "$KIT/bin/foxos-tools" toolkit --set "$TOOLKIT" --yes; fi \
    || say "  toolset not installed now — run later: foxos-tools toolkit"
  bash "$KIT/bin/foxos-tools" timer >/dev/null 2>&1 && say "  weekly toolset updates on (new Kali tools are added automatically)"
fi
# Let FoxWorx's agent use tools in folders outside the system PATH (~/go/bin, ~/.cargo/bin, /snap/bin, …).
[ "$FOXWORX" = 1 ] && bash "$KIT/bin/foxos-tools" expose 2>/dev/null | sed 's/^/  /' || true

say "toolkit catalog…"; toolkit >/dev/null 2>&1 || true
say "base install done. Desktop: FoxWorx · DreadFox Companion · Bounty Radar"
if [ -t 0 ]; then
  read -rp "Run the guided setup now (LM Studio, models, AI hookup, DreadFox, HackerOne, Claude)? [Y/n] " a || a=""
  [[ "$a" =~ ^[Nn] ]] || exec "$HOME/.local/bin/foxos-setup"
fi
say "finish setup any time with:  foxos-setup      (status: foxos-setup --check)"
