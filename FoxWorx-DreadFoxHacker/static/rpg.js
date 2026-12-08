/* FOXWORX RPG layer: DreadFox-style camp, status line, banners and the docked Fox (copilot).
 *
 * Read-only: it only issues GET requests and never runs, approves or changes anything.
 * Every value shown is a real reading from this node:
 *   HP    = memory available on the node (the stronghold's health)
 *   mana  = free managed-job slots (each battle = one job costs 1)
 *   XP    = the companion's experience, earned by reviewed work and never by scan volume
 * All text is set with textContent; nothing from the API is parsed as HTML.
 */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const el = (tag, cls, value) => { const x = document.createElement(tag); if (cls) x.className = cls; if (value != null) x.textContent = value; return x; };
  const get = async path => {
    const r = await fetch(path, {credentials: 'same-origin', cache: 'no-store'});
    if (!r.ok || !r.headers.get('content-type')?.includes('application/json')) throw new Error(String(r.status));
    return r.json();
  };
  const pct = (a, b) => b > 0 ? Math.max(0, Math.min(100, a / b * 100)) : 0;
  const gib = n => (n / 1073741824).toFixed(1) + ' GiB';
  const ACTIVE = ['queued', 'running', 'stopping'];
  const WON = ['succeeded'];
  const FELL = ['failed'];
  const RETREAT = ['stopped', 'timed_out', 'output_limit', 'interrupted'];
  const R = {pet: null, diag: null, jobs: [], proposals: [], rabbit: [], files: 0, busy: false, drawn: ''};

  // ---------------------------------------------------------------- the docked Fox (one copilot, moved, never copied)
  function dock() {
    const fox = document.querySelector('.copilot');
    if (!fox) return;
    const view = [...document.querySelectorAll('.workspace-view')].find(v => !v.hidden);
    const slot = view?.querySelector('[data-dock]');
    const target = slot || $('copilot-home');
    if (fox.parentElement !== target) {
      target.append(fox);
      requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));  // let xterm refit
    }
  }

  // ---------------------------------------------------------------- data
  const engId = () => $('engagement-select')?.value || '';
  const engName = () => { const s = $('engagement-select'); return s?.selectedOptions?.[0]?.textContent || 'no contract'; };

  async function load() {
    if (R.busy || $('workbench')?.hidden || document.hidden) return;
    R.busy = true;
    try {
      const id = engId();
      const tasks = [get('/api/pet').catch(() => null), get('/api/diagnostics').catch(() => null)];
      if (id) {
        const q = 'engagement_id=' + encodeURIComponent(id);
        tasks.push(get('/api/jobs?' + q).catch(() => []), get('/api/proposals?' + q).catch(() => []),
                   get('/api/rabbit-runs?' + q).catch(() => []),
                   get('/api/engagements/' + encodeURIComponent(id) + '/files').catch(() => null));
      }
      const [pet, diag, jobs = [], proposals = [], rabbit = [], files = null] = await Promise.all(tasks);
      Object.assign(R, {pet, diag, jobs: jobs || [], proposals: (proposals || []).filter(p => p.status === 'pending'),
                        rabbit: rabbit || [], files: files?.files?.length || 0});
      render();
    } finally { R.busy = false; }
  }

  // ---------------------------------------------------------------- rendering
  function bar(id, value) { const f = $(id); if (f) f.style.width = value.toFixed(1) + '%'; }

  function stats() {
    const d = R.diag, p = R.pet;
    const mem = d?.memory || {};
    const hpPct = pct(mem.MemAvailable || 0, mem.MemTotal || 0);
    const manaMax = d?.max_jobs || 0, mana = Math.max(0, manaMax - (d?.active_jobs || 0));
    const hatched = !!p?.hatched;
    const span = hatched ? Math.max(1, (p.xp_next || 0) - (p.xp_level_start || 0)) : 1;
    const into = hatched ? (p.xp || 0) - (p.xp_level_start || 0) : 0;
    return {hpPct, mem, mana, manaMax, hatched, xpPct: hatched ? pct(into, span) : 0};
  }

  function header(s) {
    const p = R.pet, t = $('rpg-title'), sub = $('rpg-sub');
    if (!t || !sub) return;
    t.textContent = s.hatched ? `🦊 ${p.name} · Lv${p.level} ${p.stage}` : '🦊 FoxWorx · a fox waits to hatch';
    const parts = ['📜 ' + engName(), `HP ${s.hpPct.toFixed(0)}%`, `mana ${s.mana}/${s.manaMax}`];
    if (s.hatched) parts.push(`XP ${p.xp}/${p.xp_next}`, (p.mood || '').toLowerCase());
    sub.textContent = parts.filter(Boolean).join(' · ');
  }

  function spriteState() {
    if (R.rabbit.some(r => ACTIVE.includes(r.status))) return ['raid', 'On the hunt · Rabbit Hole running'];
    if (R.proposals.length) return ['review', `${R.proposals.length} order${R.proposals.length > 1 ? 's' : ''} await your seal`];
    if (R.jobs.some(j => ACTIVE.includes(j.status))) return ['research', 'In battle'];
    if (document.querySelector('#send-chat')?.disabled) return ['ponder', 'Thinking…'];
    const last = R.jobs[0];
    if (last && WON.includes(last.status) && Date.now() - Date.parse(last.created || 0) < 10 * 60 * 1000) return ['done', 'Victory'];
    return ['idle', R.pet?.hatched ? (R.pet.mood || 'At camp') : 'At camp'];
  }

  function banners(s) {
    const box = $('rpg-banners');
    if (!box) return;
    const out = [];
    if (s.mem.MemTotal && s.hpPct < 10) out.push(['danger', `⚠ Stronghold low on HP: ${gib(s.mem.MemAvailable)} of ${gib(s.mem.MemTotal)} memory left. New battles may fail.`, 'node']);
    if (R.diag && s.mana === 0) out.push(['danger', '⚠ No mana: every managed-job slot is in use. Wait for a battle to finish or retreat one.', 'jobs']);
    if (R.proposals.length) out.push(['run', `✦ ${R.proposals.length} order${R.proposals.length > 1 ? 's' : ''} await your seal. Nothing runs until you review and approve it.`, 'jobs']);
    const hunt = R.rabbit.find(r => ACTIVE.includes(r.status));
    if (hunt) out.push(['run', '🐇 On the hunt: a Rabbit Hole run is working inside its authorized target and budget.', 'fox']);
    box.replaceChildren(...out.map(([kind, msg, page]) => {
      const b = el('button', 'rpg-banner ' + kind, msg);
      b.type = 'button';
      b.onclick = () => window.foxworxSwitchTab?.(page);
      return b;
    }));
  }

  function battleIcon(status) {
    if (WON.includes(status)) return ['⚔', 'won', 'good'];
    if (FELL.includes(status)) return ['✖', 'fell', 'bad'];
    if (RETREAT.includes(status)) return ['⚑', status.replaceAll('_', ' '), 'warn'];
    if (ACTIVE.includes(status)) return ['⏳', 'fighting', 'gold'];
    return ['·', status, 'muted'];
  }

  function camp(s) {
    const p = R.pet;
    // FoxWorx's own evolving kitsune (fox-art.js): its tails and face follow the companion's real stage and mood.
    const [, doing] = spriteState();
    const model = s.hatched ? p : {tails: 1, mood: 'Unhatched', foxfire: 0.5};
    const key = `${model.tails}|${model.mood}|${model.foxfire}`;
    const svg = $('camp-portrait');
    if (svg && window.DreadFoxArt && R.drawn !== key) {
      window.DreadFoxArt.render(svg, model);
      svg.setAttribute('aria-label', s.hatched ? `${p.name}, a ${String(p.mood).toLowerCase()} fox spirit with ${p.tails} tail${p.tails > 1 ? 's' : ''}` : 'An unhatched fox spirit');
      R.drawn = key;
    }
    $('camp-mood').textContent = doing;
    bar('camp-hp-fill', s.hpPct); bar('camp-mana-fill', pct(s.mana, s.manaMax)); bar('camp-xp-fill', s.xpPct);
    $('camp-hp').textContent = s.mem.MemTotal ? `${gib(s.mem.MemAvailable)} / ${gib(s.mem.MemTotal)}` : '–';
    $('camp-mana').textContent = R.diag ? `${s.mana} / ${s.manaMax}` : '–';
    $('camp-xp').textContent = s.hatched ? `${p.xp} / ${p.xp_next}` : 'hatch your fox to earn XP';
    $('camp-level').textContent = s.hatched ? `Lv ${p.level}` : 'Lv –';
    $('camp-stage-name').textContent = s.hatched ? `${p.stage} · ${p.tails} tail${p.tails > 1 ? 's' : ''}` : 'unhatched';
    $('camp-wins').textContent = String(R.jobs.filter(j => WON.includes(j.status)).length);
    $('camp-fallen').textContent = String(R.jobs.filter(j => FELL.includes(j.status) || RETREAT.includes(j.status)).length);
    $('camp-loot').textContent = String(R.files);
    $('camp-contract').textContent = engName();
    $('camp-borders').textContent = 'Borders: ' + ($('scope-summary')?.textContent || '–');

    const list = $('camp-battles');
    if (R.jobs.length) {
      list.replaceChildren(...R.jobs.slice(0, 6).map(j => {
        const [icon, word, cls] = battleIcon(j.status);
        const row = el('button', 'camp-battle');
        row.type = 'button';
        row.append(el('span', 'camp-battle-ic ' + cls, icon), el('span', 'camp-battle-tool', j.tool || 'job'),
                   el('span', 'camp-battle-word ' + cls, word), el('span', 'muted small', (j.created || '').replace('T', ' ').slice(5, 16)));
        row.onclick = () => {
          window.foxworxSwitchTab?.('jobs');
          const btn = [...document.querySelectorAll('#job-list .job-row button')].find(b => b.textContent.endsWith(String(j.id).slice(0, 6)));
          btn?.click();
        };
        return row;
      }));
    } else {
      list.replaceChildren(el('p', 'hint', 'No battles yet. Pick a tool from the Arsenal or ask the Fox to prepare one.'));
    }

    const journal = $('camp-journal');
    const mem = s.hatched ? (p.memories || []).slice(0, 6) : [];
    journal.replaceChildren(...(mem.length ? mem.map(m => {
      const row = el('div', 'camp-journal-row');
      row.append(el('span', 'muted small', (m.at || '').slice(0, 10)), el('span', '', m.note || ''), el('span', 'gold small', m.xp ? `+${m.xp} XP` : ''));
      return row;
    }) : [el('p', 'hint', s.hatched ? 'Nothing written yet.' : 'Hatch your fox on the Fox Spirit page to start a field journal.')]));
  }

  function render() {
    const s = stats();
    header(s);
    banners(s);
    if ($('view-camp') && !$('view-camp').hidden) camp(s);
  }

  // ---------------------------------------------------------------- wiring
  function wire() {
    document.addEventListener('foxworx:view', e => {
      if (e.detail && location.hash.slice(1) !== e.detail) history.replaceState(null, '', '#' + e.detail);  // pages are linkable, like DreadFox
      dock();
      document.body.classList.remove('tools-open');
      load().catch(() => {});
    });
    document.querySelectorAll('[data-goto]').forEach(b => { b.onclick = () => window.foxworxSwitchTab?.(b.dataset.goto); });
    $('camp-scope')?.addEventListener('click', () => $('edit-engagement')?.click());
    $('engagement-select')?.addEventListener('change', () => setTimeout(() => load().catch(() => {}), 400));
    // first paint: wait for app.js to unhide the workbench and pick the engagement
    const start = setInterval(() => {
      if ($('workbench')?.hidden || !engId()) return;
      clearInterval(start);
      const want = location.hash.slice(1);
      if (want && $('tab-' + want) && want !== 'camp') window.foxworxSwitchTab?.(want);
      dock();
      load().catch(() => {});
    }, 250);
    setInterval(() => load().catch(() => {}), 5000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wire); else wire();
})();
