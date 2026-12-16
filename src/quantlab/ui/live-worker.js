// Read-only monitor. Pausing or leaving this page only stops its HTTP requests.
const liveWorker = (() => {
  const byId = id => document.getElementById('lw-' + id);
  const stages = [
    ['account', 'Account', 'balance'], ['ledger', 'Order fills', 'ledger'],
    ['session', 'Session', 'clock'], ['positions', 'Positions', 'positions'],
    ['data', 'Market data', 'quotes'], ['rules', 'Rules & orders', 'strategy']
  ];
  const icons = {
    balance: 'M3 9h18L12 3 3 9Zm2 3v6m5-6v6m4-6v6m5-6v6M3 21h18',
    ledger: 'M6 3h12v18H6zM9 8h6m-6 4h6m-6 4h3',
    clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2',
    positions: 'M3 7h18v13H3zM9 7V4h6v3M3 12h18m-10 0v2h2v-2',
    quotes: 'M2 17l6-7 5 4 8-10m-6 0h6v6',
    strategy: 'M7 6l-5 6 5 6m10-12 5 6-5 6m-3-15-4 18'
  };
  const names = {
    holding: 'Holding', data: 'Data check', window: 'Waiting', recorded: 'Recorded',
    blocked: 'Blocked', rejected: 'Rejected', orders: 'Pending', order: 'Submitted',
    signal: 'No signal', decision: 'Decision', worker: 'System', intent: 'Intent',
    submitted: 'Submitted', broker: 'Broker', order_rejected: 'Rejected', order_unconfirmed: 'Unconfirmed'
  };
  const group = e => ['decision', 'worker', 'signal'].includes(e.kind) ? e.kind : 'order';
  const badge = e => {
    const side = e.values.side || '';
    const label = e.kind === 'signal' ? `${side} signal`.trim() : names[e.state || e.kind] || e.kind;
    const tone = ['Rejected', 'Blocked', 'Unconfirmed'].includes(label) || e.message === 'rejected' ? 'bad'
      : ['Waiting', 'Pending', 'Data check'].includes(label) ? 'wait'
      : e.kind === 'signal' || e.message === 'filled' ? 'good' : group(e);
    return `<span class="lw-badge lw-${tone}">${esc(label)}</span>`;
  };
  const duration = ms => ms < 1000 ? ms + ' ms' : (ms / 1000).toFixed(1) + ' s';
  const displayName = id => id ? strategyName(id) : '';
  const empty = text => `<p class="lw-empty">${esc(text)}</p>`;
  let active = false, paused = false, timer, request, snapshot, cursor = '', events = [];
  let filter = 'all', selected = null, visible = [], lastDetail = '', lastSync = '';

  function showCheck() {
    const {running, stopping, message, gate, market, check} = snapshot;
    const busy = running && check.started && !check.finished;
    const status = byId('status');
    status.textContent = stopping ? 'Stopping' : gate.state === 'error' ? 'Stopped · error'
      : !running ? 'Stopped' : busy ? 'Checking' : gate.state === 'retrying' ? 'Retrying'
      : snapshot.next_in != null ? 'Running · waiting' : check.finished ? 'Running' : 'Connecting';
    status.className = gate.state === 'error' ? 'lw-bad' : running ? 'lw-good' : 'lw-worker';
    byId('check').textContent = busy ? 'Check in progress' : check.failed ? 'Interrupted check' : 'Latest check';
    byId('when').textContent = check.started ? workerTime(check.started) + ' Helsinki' : 'No check in this session';
    const last = check.steps.at(-1);
    byId('summary').textContent = busy ? last?.detail || 'Starting check…'
      : ['error', 'retrying'].includes(gate.state) ? message
      : check.result || (running ? message : 'Worker is stopped. Start it from Worker controls to trace the next check.');
    const next = market && (market.is_open ? market.next_close : market.next_open);
    byId('next').textContent = next ? `Last market clock · ${market.is_open ? 'Closes' : 'Opens'} ${workerTime(next)} Helsinki`
      : 'Select a completed or active step to inspect its code.';
    const countdown = !stopping && snapshot.next_in != null ? `Next check in ${snapshot.next_in}s · ` : '';
    byId('sync').textContent = countdown + 'Updated ' + lastSync + ' Helsinki';
    const flow = byId('stages');
    if (!flow.children.length) {
      flow.innerHTML = stages.map(([key, title, icon]) => `<button data-step="${key}">
        <span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[icon]}"/></svg>${title}</span>
        <small></small><strong></strong></button>`).join('');
    }
    for (const button of flow.children) {
      const step = check.steps.find(s => s.key === button.dataset.step);
      const state = !step ? '' : step !== last ? 'done' : check.failed ? 'failed' : busy ? 'active' : 'done';
      button.disabled = !step;
      button.className = state;
      button.querySelector('small').textContent = step?.detail || (check.finished ? 'Skipped' : 'Not reached');
      button.querySelector('strong').textContent = !step ? '—' :
        `${{done:'✓', failed:'Failed', active:'Running'}[state]} ${duration(step.ms)}`;
    }
  }

  function source(code) {
    if (!code) return empty('No matching source location was recorded for this event.');
    const indent = Math.min(...code.lines.filter(s => s.trim()).map(s => s.search(/\S/)));
    const lines = code.lines.map((s, i) => {
      const n = code.start + i;
      return `<span class="${n === code.line ? 'current' : ''}"><i>${n}</i>${esc(s.slice(indent))}</span>`;
    }).join('');
    return `<div class="lw-file">paper_basket.py · line ${code.line}</div><pre tabindex="0"><code>${lines}</code></pre>`;
  }

  function facts(values) {
    const entries = Object.entries(values);
    if (!entries.length) return '';
    const labels = {bp:'Bid', ap:'Ask', atr14:'ATR 14', ema12:'EMA 12', gross_pnl_at_bid:'Gross P/L at bid',
      quote_age_seconds:'Quote age (s)', reserve_pct:'Reserve (%)', fill_delta:'Newly filled', filled_qty:'Total filled'};
    return '<h3>Recorded inputs &amp; results</h3><dl>' + entries.map(([k, v]) => {
      const label = labels[k] || (k[0].toUpperCase() + k.slice(1)).replaceAll('_', ' ');
      const value = ['quote_time', 'executed_at', 'exit_deadline'].includes(k) ? workerTime(v) + ' Helsinki'
        : typeof v === 'number' && !Number.isInteger(v) ? Number(v.toFixed(6)) : v;
      return `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`;
    }).join('') + '</dl>';
  }

  function inspect() {
    const step = selected?.step;
    const event = selected?.event || (!step && (visible.find(e => e.kind !== 'worker') || visible[0]));
    byId('follow').hidden = !selected;
    for (const b of byId('stages').children)
      b.setAttribute('aria-pressed', String(b.dataset.step === step?.key));
    for (const b of byId('events').querySelectorAll('button'))
      b.setAttribute('aria-pressed', String(Number(b.dataset.id) === event?.id));
    let html;
    if (step) {
      const title = stages.find(([key]) => key === step.key)[1];
      html = `<div class="lw-caption">${esc(workerTime(selected.time))} Helsinki · ${duration(step.ms)} elapsed</div>
        <h3>${title}</h3><p>${esc(step.detail)}</p>${source(step.code)}`;
    } else if (event) {
      const title = [event.symbol, displayName(event.strategy)].filter(Boolean).join(' · ');
      html = `<div class="lw-caption">${badge(event)} ${esc(workerTime(event.time))} Helsinki</div>
        ${title ? `<h3>${esc(title)}</h3>` : ''}<p>${esc(event.message)}</p>
        ${source(event.code)}${facts(event.values)}`;
    } else html = empty('Select a step or activity to see the code and recorded values.');
    if (html !== lastDetail) {
      byId('detail').innerHTML = lastDetail = html;
      byId('detail').scrollTop = 0;
    }
  }

  function renderEvents() {
    const query = byId('search').value.toLowerCase().trim();
    // Keep repeated heartbeat messages from crowding stock decisions out of All.
    // The System filter retains each individual check.
    const seen = new Set();
    visible = events.filter(e => (filter === 'all' || group(e) === filter) &&
      [e.symbol, e.strategy, displayName(e.strategy), e.message, e.values.side, e.kind, e.state]
        .join(' ').toLowerCase().includes(query)).filter(e => {
          if (filter !== 'all' || e.kind !== 'worker') return true;
          if (seen.has(e.message)) return false;
          seen.add(e.message);
          return true;
        });
    for (const b of byId('filters').children)
      b.setAttribute('aria-pressed', String(b.dataset.filter === filter));
    const feed = byId('events');
    const focus = document.activeElement?.dataset.id;
    const top = selected ? feed.scrollTop : 0;
    feed.innerHTML = visible.map(e => {
      const text = e.kind === 'broker' ? [e.values.side, e.message, e.values.filled_qty && `${e.values.filled_qty} filled`]
        .filter(Boolean).join(' · ') : e.message;
      return `<button data-id="${e.id}">
        <time>${esc(workerTime(e.time))}</time>${badge(e)}<b>${esc(e.symbol)}</b>
        <span class="lw-strategy">${esc(displayName(e.strategy))}</span>
        <span class="lw-reason">${esc(text)}</span></button>`;
    }).join('') || empty(events.length ? 'No matching activity. Try another filter.' : 'No saved activity yet.');
    if (focus) feed.querySelector(`[data-id="${focus}"]`)?.focus({preventScroll:true});
    feed.scrollTop = top;
    byId('scope').textContent = `${visible.length} recent events · ${snapshot?.scoped ? 'Current account & system' : 'Local history'} · Helsinki`
      + (filter === 'all' ? ' · Repeated system messages hidden' : '');
    inspect();
  }

  function reset() {
    selected = null;
    renderEvents();
  }
  function pin(item) {
    selected = item;
    inspect();
    if (matchMedia('(max-width: 860px)').matches)
      byId('detail').parentElement.scrollIntoView({block:'start'});
  }
  byId('follow').onclick = reset;
  byId('search').oninput = reset;
  byId('filters').onclick = e => {
    if (e.target.dataset.filter) {
      filter = e.target.dataset.filter;
      reset();
    }
  };
  byId('events').onclick = e => {
    const id = Number(e.target.closest('button')?.dataset.id);
    if (id) pin({event: visible.find(row => row.id === id)});
  };
  byId('stages').onclick = e => {
    const key = e.target.closest('button')?.dataset.step;
    if (key) pin({step: snapshot.check.steps.find(s => s.key === key), time: snapshot.check.started});
  };

  async function update() {
    const controller = request = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch('/api/paper-basket/activity?cursor=' + encodeURIComponent(cursor),
        {signal: controller.signal, cache: 'no-store'});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (request !== controller) return;
      byId('notice').textContent = '';
      lastSync = workerTime(new Date().toISOString());
      snapshot = data;
      showCheck();
      if (data.events) {
        if (cursor && cursor.split('-')[1] !== data.cursor.split('-')[1]) selected = null;
        events = data.events;
        renderEvents();
        cursor = data.cursor;
      }
    } catch {
      if (request !== controller) return;
      byId('status').className = 'lw-bad';
      byId('status').textContent = 'Disconnected';
      byId('notice').textContent = 'Cannot reach the local activity feed. Displayed data may be stale. Retrying…';
    } finally {
      clearTimeout(timeout);
      if (request === controller) timer = setTimeout(update, snapshot?.running ? 1000 : 4000);
    }
  }

  function sync() {
    clearTimeout(timer);
    request?.abort();
    request = null;
    if (active && !paused && !document.hidden) update();
  }
  byId('pause').onclick = () => {
    paused = !paused;
    byId('pause').textContent = paused ? 'Resume updates' : 'Pause updates';
    byId('pause').setAttribute('aria-pressed', String(paused));
    byId('notice').textContent = paused ? 'Display paused. Worker operation is unchanged.' : '';
    sync();
  };
  document.addEventListener('visibilitychange', sync);
  return {setActive(value) {
    active = value;
    if (value) document.getElementById('journal-day').value ||= new Date().toLocaleDateString('sv-SE', {timeZone:'Europe/Helsinki'});
    sync();
  }};
})();
