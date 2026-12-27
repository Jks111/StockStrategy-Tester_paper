'use strict';
const $ = s => document.querySelector(s),
  $$ = s => [...document.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
} [c]));
const num = (v, d = 2) => v == null || !Number.isFinite(v) ? '—' : Number(v).toLocaleString('en-US', {
  maximumFractionDigits: d,
  minimumFractionDigits: d
});
const pct = v => v == null ? '—' : `${num(v*100)}%`;
const names = {
  SPY: 'SPDR S&P 500 ETF · market reference',
  QQQ: 'Invesco Nasdaq 100 ETF',
  AAPL: 'Apple',
  MSFT: 'Microsoft',
  NVDA: 'NVIDIA',
  AMZN: 'Amazon'
};
const defaults = {
  capital: 10000,
  max_positions: 4,
  position_fraction: .2,
  risk_fraction: .01,
  spread_bps: 4,
  slippage_bps: 2,
  commission: 0,
  borrow_apr: .03,
  max_drawdown: .2,
  risk_free: 0,
  share_mode: 'fractional'
};
const riskLabels = {
  capital: 'Starting capital (USD)',
  max_positions: 'Maximum simultaneous positions',
  position_fraction: 'Position allocation (fraction)',
  risk_fraction: 'Risk per entry (fraction)',
  spread_bps: 'Full spread (basis points)',
  slippage_bps: 'Slippage per side (basis points)',
  commission: 'Commission per order (USD)',
  borrow_apr: 'Annual short borrow rate (fraction)',
  max_drawdown: 'Drawdown entry halt (fraction)',
  risk_free: 'Annual risk-free rate (fraction)',
  share_mode: 'Share sizing'
};
const paramLabels = {
  fixed_target: 'Keep profit target fixed when trailing',
  confirm_bounce: 'Wait for a close back above the lower quarter',
  min_target_cost_multiple: 'Minimum target move as a multiple of round-trip costs',
  require_retest: 'Wait for the breakout to retest and hold',
  purchase_eur: 'Purchase amount (€; 0 uses portfolio sizing)',
  stop_range_fraction: 'Stop distance below the old high (fraction of range)',
  moving_exits: 'Raise stop and profit target on new closing highs',
  require_mobius: 'Require 10 consecutive CHOP readings above 61.8',
  require_box: 'Require a single premarket consolidation',
  ema_length: 'EMA length',
  atr_multiple: 'ATR multiple',
  allow_short: 'Allow simulated short positions',
  lookback: 'Lookback bars',
  min_r2: 'Minimum regression R²',
  hold_bars: 'Maximum bars held',
  entry_z: 'Entry z-score',
  exit_z: 'Exit z-score',
  weekday: 'Entry day',
  event_days: 'Public event window (days)',
  min_value: 'Minimum purchase value (USD)',
  min_insiders: 'Distinct buyers',
  target_multiple: 'Range target multiple',
  target_cash: 'Cash target (USD)'
};
let boot, runs = [],
  events = [],
  chosen, range = 252,
  chartRequest = 0,
  toastTimer, activeTab = 'charts',
  charts = new Map(),
  pollBusy = false;
let finalHoldoutBusy = false;
let savedRisk;
try {
  savedRisk = {
    ...defaults,
    ...JSON.parse(localStorage.getItem('quantlab-risk') || '{}')
  };
  if (localStorage.getItem('quantlab-capital-version') !== '10000-v2') {
    savedRisk.capital = defaults.capital;
    localStorage.setItem('quantlab-risk', JSON.stringify(savedRisk));
    localStorage.setItem('quantlab-capital-version', '10000-v2');
  }
} catch {
  savedRisk = {
    ...defaults
  }
}
async function api(path, data) {
  const options = data === undefined ? {} : {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Quantlab-Token': boot.token
    },
    body: JSON.stringify(data)
  };
  const response = await fetch('/api/' + path, options);
  const body = await response.json();
  if (!response.ok) {
    if (response.status === 404 &&
        ['recent-batch', 'dataroma/stock-backtest'].includes(path.split('?')[0])) {
      throw Error('This QuantLab server is missing the stock backtest endpoint. Open the current dashboard on port 8765 and reload.');
    }
    const error = Error(body.error || 'Request failed');
    error.status = response.status;
    throw error;
  }
  return body;
}

function toast(message, error = false) {
  clearTimeout(toastTimer);
  const node = $('#toast');
  node.textContent = message;
  node.classList.remove('hidden');
  node.classList.toggle('error', error);
  toastTimer = setTimeout(() => node.classList.add('hidden'), error ? 10000 : 5500);
}
async function safely(action) {
  try {
    await action()
  } catch (error) {
    toast(error.message, true)
  }
}

function tab(name, remember = true) {
  const buttons = $$('nav [data-tab]');
  if (!buttons.some(button => button.dataset.tab === name)) name = 'charts';
  activeTab = name;
  // An older running server can serve the updated HTML before it knows the new routes.
  if (typeof liveWorker !== 'undefined') liveWorker.setActive(name === 'live-worker');
  else if (name === 'live-worker') {
    $('#lw-status').textContent = 'Update required';
    $('#lw-summary').textContent = 'Restart the QuantLab server when safe, then reload to enable Live Worker.';
    $('#lw-pause').disabled = true;
  }
  $$('.page').forEach(p => p.classList.toggle('active', p.id === name));
  buttons.forEach(b => {
    b.classList.toggle('active', b.dataset.tab === name);
    b.setAttribute('aria-current', b.dataset.tab === name ? 'page' : 'false')
    if (b.dataset.tab === name) b.scrollIntoView({block: 'nearest', inline: 'nearest'});
  });
  const hash = '#' + name;
  if (location.hash !== hash) {
    if (remember) history.pushState(null, '', hash);
    else history.replaceState(null, '', hash);
  }
  requestAnimationFrame(() => charts.forEach(c => c.draw()));
  if (name === 'experiments') safely(refreshRuns);
  if (name === 'insiders') safely(refreshInsiders);
  if (name === 'data') safely(refreshTasks);
  if (name === 'worker') {
    safely(() => loadDailyReport());
    safely(() => refreshWorker(true));
    safely(refreshResearchStatus);
    safely(dataromaPage.loadPaperEntries);
  }
  if (name === 'replay') { safely(refreshReplay); safely(() => refreshObservation(true)); }
  if (name === 'database') safely(refreshDatabase);
  if (name === 'network') companyNetwork.open();
  if (name === 'research') researchCatalog.open();
  if (name === 'dataroma') dataromaPage.open();
}
window.addEventListener('hashchange', () => tab(location.hash.slice(1), false));
$$('nav [data-tab]').forEach(button => button.addEventListener('click', () => tab(button.dataset.tab)));
$('.brand').addEventListener('click', e => {
  e.preventDefault();
  tab('charts')
});

class Chart {
  constructor(canvas, series, options = {}) {
    this.canvas = canvas;
    this.series = series;
    this.options = options;
    this.pointer = null;
    this.listeners = new AbortController();
    const listenerOptions = {signal: this.listeners.signal};
    canvas.addEventListener('pointermove', event => {
      const r = canvas.getBoundingClientRect();
      this.pointer = event.clientX - r.left;
      this.draw()
    }, listenerOptions);
    canvas.addEventListener('pointerleave', () => {
      this.pointer = null;
      this.draw()
    }, listenerOptions);
    this.observer = new ResizeObserver(() => this.draw());
    this.observer.observe(canvas);
    charts.set(canvas, this);
    this.draw();
  }
  destroy() {
    this.listeners.abort();
    this.observer.disconnect();
    charts.delete(this.canvas)
  }
  draw() {
    const canvas = this.canvas,
      w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const ratio = devicePixelRatio || 1;
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.clearRect(0, 0, w, h);
    const flat = this.series.flatMap(s => s.points.map(p => p.value)).filter(Number.isFinite);
    if (!flat.length) {
      ctx.fillStyle = '#95959c';
      ctx.font = '12px Segoe UI';
      ctx.fillText('No observations', 10, 30);
      return
    }
    let lo = Math.min(...flat),
      hi = Math.max(...flat);
    if (hi === lo) {
      lo -= Math.abs(lo) * .01 || 1;
      hi += Math.abs(hi) * .01 || 1
    }
    const pad = (hi - lo) * .08;
    lo -= pad;
    hi += pad;
    const left = 3,
      right = w - 64,
      top = 16,
      bottom = h - 28,
      base = this.series[0].points;
    const x = i => left + (right - left) * (base.length > 1 ? i / (base.length - 1) : .5),
      y = value => bottom - (bottom - top) * (value - lo) / (hi - lo);
    ctx.font = '10px Consolas,monospace';
    ctx.textAlign = 'left';
    for (let i = 0; i < 4; i++) {
      const v = lo + (hi - lo) * i / 3,
        Y = y(v);
      ctx.strokeStyle = '#1c1c20';
      ctx.beginPath();
      ctx.moveTo(left, Y);
      ctx.lineTo(right, Y);
      ctx.stroke();
      ctx.fillStyle = '#85858f';
      ctx.fillText(this.options.percent ? num(v * 100, 1) + '%' : num(v, Math.abs(v) > 100 ? 0 : 2), right + 9, Y + 3)
    }
    for (const series of this.series) {
      if (!series.points.length) continue;
      ctx.beginPath();
      series.points.forEach((point, i) => {
        const index = point.index ?? i;
        const X = x(index),
          Y = y(point.value);
        i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y)
      });
      ctx.strokeStyle = series.color || '#a6c8db';
      ctx.lineWidth = 1.5;
      ctx.stroke();
      if (series === this.series[0]) {
        const last = series.points.at(-1);
        ctx.fillStyle = series.color || '#a6c8db';
        ctx.beginPath();
        ctx.arc(x(last.index ?? series.points.length - 1), y(last.value), 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.fillStyle = '#777781';
    ctx.font = '10px Consolas,monospace';
    [0, Math.floor((base.length - 1) / 2), base.length - 1].forEach((i, k) => {
      ctx.textAlign = k === 0 ? 'left' : k === 2 ? 'right' : 'center';
      ctx.fillText(String(base[i]?.date || '').slice(0, 10), x(i), h - 7)
    });
    if (this.pointer != null && base.length) {
      const index = Math.max(0, Math.min(base.length - 1, Math.round((this.pointer - left) / (right - left) * (base.length - 1))));
      const p = base[index];
      ctx.strokeStyle = '#53535b';
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      ctx.moveTo(x(index), top);
      ctx.lineTo(x(index), bottom);
      ctx.stroke();
      ctx.setLineDash([]);
      const text = String(p.date) + '  ' + (this.options.percent ? pct(p.value) : num(p.value));
      ctx.font = '11px Consolas,monospace';
      const tw = ctx.measureText(text).width + 14,
        tx = Math.min(Math.max(x(index) - tw / 2, 0), w - tw);
      ctx.fillStyle = '#202025';
      ctx.fillRect(tx, 0, tw, 20);
      ctx.fillStyle = '#ececee';
      ctx.textAlign = 'left';
      ctx.fillText(text, tx + 7, 14);
    }
  }
}

function plot(id, series, options = {}) {
  const node = $(id);
  if (charts.has(node)) charts.get(node).destroy();
  return new Chart(node, series, options)
}

function datasetOptions(filter = () => true) {
  return boot.datasets.filter(filter).map(d => `<option value="${esc(d.id)}">${esc(d.name)}${d.source==='synthetic'?' [SYNTHETIC]':''}</option>`).join('')
}
const allocations = [];

function renderAllocations() {
  $('#allocation-list').innerHTML = '<table><thead><tr><th>Strategy</th><th>Symbols / dates</th><th>Weight %</th><th></th></tr></thead><tbody>' + allocations.map((c, i) => `<tr><td>${esc(c.spec.strategy)}<small>${esc(c.spec.risk.share_mode)}</small></td><td>${esc(c.spec.symbols.join(', '))}<small>${esc(c.spec.start)} — ${esc(c.spec.end)}</small></td><td><input aria-label="Allocation ${i+1} weight" data-weight="${i}" type="number" min="1" max="100" value="${c.weight*100}"></td><td><button data-remove="${i}">Remove</button></td></tr>`).join('') + '</tbody></table>';
  $$('[data-weight]').forEach(el => el.addEventListener('change', () => allocations[+el.dataset.weight].weight = Number(el.value) / 100));
  $$('[data-remove]').forEach(el => el.addEventListener('click', () => {
    allocations.splice(+el.dataset.remove, 1);
    renderAllocations();
  }));
}
$('#add-allocation').addEventListener('click', () => safely(async () => {
  if (allocations.length >= 5) throw Error('Maximum five allocations');
  allocations.push({
    spec: spec(),
    weight: .5
  });
  renderAllocations();
  toast('Strategy setup added. Add another, then open Portfolio.');
}));
$('#run-portfolio').addEventListener('click', () => safely(async () => {
  const result = await api('portfolio', {
    capital: Number($('#portfolio-capital').value),
    label: $('#portfolio-label').value,
    components: allocations
  });
  $('#portfolio-note').textContent = `Saved experiment ${result.run_id}. View its result in Experiments.`;
  await refreshRuns();
  tab('experiments');
}));
let stockHistory = [], stockHistoryLimit = 25;
const strategyName = id => boot?.paper_strategy_names?.[id] || boot?.strategies.find(s => s.id === id)?.name || id;
const strategyUsageLabel = (id, name = strategyName(id)) => {
  const count = boot?.paper_strategy_usage?.[id] || 0;
  return count ? `${name} (in use ${count})` : name;
};

function renderStockHistory() {
  const search = $('#stock-history-search').value.trim().toLowerCase();
  const key = $('#stock-history-sort').value;
  const matches = stockHistory.filter(row => `${row.symbol} ${row.name}`.toLowerCase().includes(search));
  matches.sort((a, b) => {
    if ((a[key] == null) !== (b[key] == null)) return a[key] == null ? 1 : -1;
    const strict = key === 'created' ? b.created.localeCompare(a.created)
      : key === 'drawdown' ? a.drawdown - b.drawdown : b[key] - a[key];
    return strict || a.symbol.localeCompare(b.symbol) || a.name.localeCompare(b.name)
      || b.created.localeCompare(a.created);
  });
  const visible = matches.slice(0, stockHistoryLimit);
  $('#stock-history-status').textContent = !stockHistory.length ? 'Completed stock backtests will appear here.'
    : !matches.length ? 'No saved backtests match your search.'
    : `Showing ${visible.length} of ${matches.length} matching backtests · ${matches.filter(row => row.net_pnl > 0).length} profitable after costs`;
  $('#stock-history-table').hidden = !visible.length;
  $('#stock-history-more').hidden = visible.length >= matches.length;
  $('#stock-history-rows').innerHTML = visible.map(row => `
    <tr><td><button type="button" class="link" data-stock-history-result="${esc(row.run_id)}">${esc(row.symbol)} · ${esc(row.name)}</button>
    <small>Saved ${esc(row.created.slice(0, 10))}${row.feed ? ' · ' + esc(row.feed.toUpperCase()) : ''}</small></td>
    <td>${esc(row.start)} to ${esc(row.end)}</td><td class="number ${row.net_pnl < 0 ? 'down' : row.net_pnl > 0 ? 'up' : ''}">${usd.format(row.net_pnl)}</td>
    <td class="number">${row.trades}</td><td class="number">${row.wins}</td><td class="number">${pct(row.win_rate)}</td>
    <td class="number">${pct(row.drawdown)}</td></tr>`).join('');
}

async function refreshDatabase() {
  const [history, data, batches] = await Promise.all([
    api('stock-backtest-history'), api('database'), api('stock-backtest-batches')
  ]);
  const select = $('#stock-batch-list');
  const previous = select.value;
  select.innerHTML = batches.map(batch => `<option value="${esc(batch.id)}">${esc(batch.created.slice(0, 16).replace('T', ' '))} UTC · ${batch.mode === 'deep' ? 'Deep test' : 'Standard test'} · ${batch.symbols} tickers · ${batch.strategies} strategies · ${esc(batch.feed.toUpperCase())}</option>`).join('')
    || '<option value="">No saved batch reports yet</option>';
  if (batches.some(batch => batch.id === previous)) select.value = previous;
  $('#stock-batch-open').disabled = !batches.length;
  stockHistory = history.map(row => ({...row, name: strategyName(row.strategy)}));
  renderStockHistory();
  $('#database-path').textContent = data.path;
  $('#database-stats').innerHTML = '<div class="metric-strip">' + metric('Experiments', data.counts.runs || 0) + metric('Insider records', data.counts.insider_events || 0) + metric('Price datasets', data.counts.datasets || 0) + metric('Price bars', num(data.bars, 0)) + metric('Result files', data.result_files) + metric('Daily Worker reports', data.counts.worker_daily_reports || 0) + metric('SQLite size · MB', num(data.database_bytes / 1048576)) + '</div><p class="muted">' + Object.entries(data.statuses).map(([k, v]) => `${esc(k)}: ${v}`).join(' · ') + '</p>';
}
$('#refresh-database').addEventListener('click', () => safely(refreshDatabase));
$('#recent-history').addEventListener('click', () => tab('database'));
$('#stock-batch-open').addEventListener('click', () => safely(async () => {
  const report = await api(`stock-backtest-batches/${encodeURIComponent($('#stock-batch-list').value)}`);
  tab('recent');
  $('#recent-progress-panel').hidden = !recentBusy;
  renderRecentBatch(report);
  $('#recent-results-title').scrollIntoView({block: 'start'});
}));
for (const id of ['stock-history-search', 'stock-history-sort']) {
  $(`#${id}`).addEventListener('input', () => {
    stockHistoryLimit = 25;
    renderStockHistory();
  });
}
$('#stock-history-more').addEventListener('click', () => {
  stockHistoryLimit += 25;
  renderStockHistory();
});
$('#stock-history-rows').addEventListener('click', event => {
  const button = event.target.closest('[data-stock-history-result]');
  if (button) safely(() => showResult(button.dataset.stockHistoryResult));
});
$('#audit-data').addEventListener('click', () => safely(async () => {
  const button = $('#audit-data');
  button.disabled = true;
  try {
    const report = await api('audit', {
      dataset: $('#audit-dataset').value
    });
    $('#audit-output').innerHTML = `<h3>${esc(report.status)}</h3><p class="muted">Saved ${esc(report.created)} · ${esc(report.calendar)} calendar ${esc(report.calendar_version)}</p><div class="table-wrap"><table><thead><tr><th>Symbol</th><th>Bars</th><th>Missing sessions</th><th>Unexpected sessions</th><th>Timestamp errors</th><th>Incomplete sessions</th></tr></thead><tbody>${report.symbols.map(r=>`<tr><td>${esc(r.symbol)}</td><td>${r.bars}</td><td>${r.missing_sessions}</td><td>${r.unexpected_sessions}</td><td>${r.boundary_errors}</td><td>${r.incomplete_sessions}</td></tr>`).join('')}</tbody></table></div><ul>${report.notes.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`;
  } finally {
    button.disabled = false;
  }
}));

let recentBusy = false;
const recentChecked = kind => $$(`#recent-${kind} input:checked:not(:disabled)`).map(input => input.value);
const recentTicker = /^[A-Z][A-Z0-9.\-]{0,14}$/;
const recentVenueName = {nasdaq: 'Nasdaq', nyse_arca: 'NYSE Arca'};

function recentSelection() {
  const extras = $('#recent-extra').value.toUpperCase().split(',').map(s => s.trim()).filter(Boolean);
  const venue = $('#recent-session').value;
  return {
    symbols: [...new Set([...recentChecked('symbols'), ...extras])],
    strategies: recentChecked('strategies'),
    period: $('#recent-period').value,
    feed: venue ? 'sip' : $('#recent-feed').value,
    ...(venue ? {session_mode: '23_5', venue} : {})
  };
}

function recentWarning() {
  const venue = $('#recent-session').value;
  $('#recent-regular-feed').hidden = Boolean(venue);
  $('#recent-period').options[0].textContent = venue ? 'Current New York trade date' : "Today's US open to now";
  for (const checkbox of $$('#recent-strategies input')) {
    const strategy = boot?.strategies.find(s => s.id === checkbox.value);
    checkbox.disabled = venue
      ? strategy?.family !== 'overnight_sip' && checkbox.value !== 'buy_hold'
      : strategy?.family === 'overnight_sip';
    checkbox.parentElement.hidden = checkbox.disabled;
  }
  const {symbols, strategies, period, feed} = recentSelection();
  const messages = [];
  if (venue) messages.push('Uses delayed SIP trades from the selected venue from the Dec 7, 2026 trade date onward. Short windows download faster.');
  if (strategies.includes('highest_volume_day') && feed !== 'sip') {
    messages.push('Select SIP for Highest Volume Day. Its one-million-share screen uses consolidated premarket volume.');
  }
  const invalid = symbols.some(s => !recentTicker.test(s));
  if (invalid) messages.push('Enter valid US tickers separated by commas.');
  if (period === 'today' && boot?.strategies.some(s => strategies.includes(s.id) && s.timeframe === '1Day')) {
    messages.push('Daily strategies need completed daily bars and will be skipped for today’s window.');
  }
  if (symbols.includes('SPY') && strategies.includes('residual_reversion') && period !== 'today') {
    messages.push('Residual reversion uses SPY as its benchmark and will be skipped for SPY.');
  }
  if (symbols.some(s => s !== 'SPY') && boot?.strategies.some(s => strategies.includes(s.id) && s.family === 'spy_timing')) {
    messages.push('The SPY open-to-close models run on SPY. Other selected stocks are skipped for those models.');
  }
  $('#recent-warning').textContent = messages.join(' ');
  $('#recent-run').disabled = recentBusy || invalid || !symbols.length || !strategies.length;
  $('#recent-deep').disabled = $('#recent-run').disabled;
  $$('[data-recent-remove]').forEach(button => {
    button.setAttribute('aria-disabled', String(!strategies.includes(button.dataset.recentRemove)));
  });
}

function recentOptions(kind, options, initial) {
  const list = $(`#recent-${kind}`);
  const signature = JSON.stringify(options);
  if (list.dataset.options === signature) return;
  list.dataset.options = signature;
  const selected = list.children.length ? recentChecked(kind) : [initial];
  list.innerHTML = options.map(([value, label]) => `<label><input type="checkbox" value="${esc(value)}" ${selected.includes(value) ? 'checked' : ''}>${esc(label)}</label>`).join('');
}

$('#recent-form').addEventListener('input', recentWarning);
$$('[data-recent-all], [data-recent-clear]').forEach(button => {
  button.addEventListener('click', () => {
    const kind = button.dataset.recentAll || button.dataset.recentClear;
    $$(`#recent-${kind} input:not(:disabled)`).forEach(input => { input.checked = Boolean(button.dataset.recentAll); });
    recentWarning();
  });
});

const usd = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});
let recentTradeHighlights = new Map();

function recentTradeList(trades, title) {
  if (!trades.length) return '';
  return `<div><strong>${title}</strong><ul>${trades.map(({trade, run_id}) =>
    `<li><button type="button" class="link" data-recent-result="${esc(run_id)}">${esc(trade.symbol)} · ${esc(trade.exit_trade_date || trade.exit_time.slice(0, 10))} · ${usd.format(trade.net_pnl)}</button></li>`
  ).join('')}</ul></div>`;
}

function sortRecentCards() {
  const list = $('#recent-cards');
  const key = $('#recent-sort').value;
  const cards = [...list.querySelectorAll('.recent-result')].sort((a, b) => {
    const x = a.dataset[key], y = b.dataset[key];
    if ((x === '') !== (y === '')) return x === '' ? 1 : -1;
    return Number(y) - Number(x) || a.dataset.symbol.localeCompare(b.dataset.symbol)
      || Number(a.dataset.window) - Number(b.dataset.window);
  });
  const groups = new Map();
  for (const card of cards) {
    const name = card.dataset.strategy;
    if (!groups.has(name)) groups.set(name, {name, cards: [], wins: 0, trades: 0, net: 0});
    const group = groups.get(name);
    group.cards.push(card);
    group.wins += Number(card.dataset.wins);
    group.trades += Number(card.dataset.trades);
    group.net += Number(card.dataset.net_pnl);
  }
  for (const group of groups.values()) {
    group.net_pnl = group.net / group.cards.length;
    group.win_rate = group.trades ? group.wins / group.trades : -1;
  }
  const ranked = [...groups.values()].sort((a, b) => b[key] - a[key] || a.name.localeCompare(b.name));
  list.replaceChildren(...ranked.map(group => {
    const section = document.createElement('section');
    section.className = 'recent-group';
    const heading = document.createElement('h3');
    heading.textContent = group.name;
    const summary = document.createElement('p');
    summary.className = 'muted';
    const color = value => value > 0 ? 'up' : value < 0 ? 'down' : 'recent-neutral';
    const metrics = [
      [usd.format(group.net), 'total net P/L', color(group.net)],
      [usd.format(group.net_pnl), 'average net P/L', color(group.net_pnl)],
      [group.wins, 'winning trades', color(group.wins)],
      [pct(group.trades ? group.win_rate : null), 'win rate', color(group.trades ? group.win_rate - .5 : 0)],
      [group.cards.length, 'completed runs', 'recent-neutral']
    ];
    summary.innerHTML = metrics.map(([value, label, tone]) =>
      `<strong class="${tone}">${esc(value)}</strong> ${label}`
    ).join(' · ');
    section.append(heading, summary);
    const highlights = recentTradeHighlights.get(group.name);
    if (highlights) {
      const details = document.createElement('details');
      details.className = 'recent-highlights';
      details.innerHTML = `<summary>Best and worst trades</summary><div class="recent-pickers">
        ${recentTradeList(highlights.wins, 'Top winning trades')}${recentTradeList(highlights.losses, 'Largest losses')}</div>`;
      section.append(details);
    }
    section.append(...group.cards);
    return section;
  }));
}
$('#recent-sort').addEventListener('change', sortRecentCards);

function removeStrategyButton(row) {
  const label = `Deselect ${row.name} for the next batch`;
  return `<button type="button" class="recent-remove" data-recent-remove="${esc(row.strategy)}" aria-label="${esc(label)}" title="${esc(label)}">×</button>`;
}

function comparisonText(reference, label, link = false) {
  const title = esc(label);
  if (reference?.net_pnl == null) {
    return `${title} unavailable${link && reference?.message ? ' · ' + esc(reference.message) : ''}`;
  }
  const text = `${title} ${usd.format(reference.net_pnl)}`;
  return link ? `<button type="button" class="link" data-recent-result="${esc(reference.run_id)}">${text}</button>` : text;
}

function renderRecentBatch({outcomes, feed, mode, batch_id, venue}) {
  const completed = outcomes.filter(row => row.status === 'complete');
  const skipped = outcomes.filter(row => row.status === 'skipped');
  const failed = outcomes.filter(row => row.status === 'failed');
  recentTradeHighlights = new Map();
  for (const row of completed) {
    if (!row.top_trades?.length && !row.bottom_trades?.length) continue;
    if (!recentTradeHighlights.has(row.name)) recentTradeHighlights.set(row.name, {wins: [], losses: []});
    const group = recentTradeHighlights.get(row.name);
    group.wins.push(...(row.top_trades ?? []).map(trade => ({trade, run_id: row.run_id})));
    group.losses.push(...(row.bottom_trades ?? []).map(trade => ({trade, run_id: row.run_id})));
  }
  for (const group of recentTradeHighlights.values()) {
    group.wins = group.wins.sort((a, b) => b.trade.net_pnl - a.trade.net_pnl).slice(0, 5);
    group.losses = group.losses.sort((a, b) => a.trade.net_pnl - b.trade.net_pnl).slice(0, 5);
  }
  $('#recent-status').textContent = `${completed.length} completed · ${skipped.length} skipped · ${failed.length} failed · ${feed.toUpperCase()} feed`;
  $('#recent-selection-status').textContent = '';
  $('#recent-results-title').textContent = (mode === 'deep' ? 'Deep test results' : 'Batch results') +
    (venue ? ` · 23/5 ${recentVenueName[venue]}` : '');
  const report = $('#recent-report-download');
  report.hidden = !batch_id;
  if (batch_id) report.href = `/api/stock-backtest-batches/${encodeURIComponent(batch_id)}?format=json`;
  $('#recent-cards').innerHTML = completed.map(row => `
    <div class="recent-result" data-net_pnl="${row.net_pnl}" data-wins="${row.wins}" data-win_rate="${row.win_rate ?? ''}"
      data-symbol="${esc(row.symbol)}" data-strategy="${esc(row.name)}" data-trades="${row.trades}" data-window="${row.window}">
    <details class="recent-card">
      <summary><span><strong>${esc(row.symbol)}</strong>${mode === 'deep' ? ` · ${esc(row.start)} to ${esc(row.end)}` : ''}
        <small>${comparisonText(row.comparisons?.[0], 'Stock buy & hold')}${venue ? '' : ' · ' + comparisonText(row.comparisons?.[1], 'SPY')}</small></span>
        <span class="${row.net_pnl < 0 ? 'down' : row.net_pnl > 0 ? 'up' : ''}">${usd.format(row.net_pnl)} net P/L</span>
        <span>${row.trades} ${row.trades === 1 ? 'trade' : 'trades'}</span>
        <span>${row.win_rate == null ? 'Win rate unavailable' : pct(row.win_rate) + ' win rate'}</span></summary>
      <div class="recent-detail">
        <p>${esc(row.start)} to ${esc(row.end)} · ${usd.format(row.risk.capital)} starting capital</p>
        <p>${usd.format(row.costs)} trading costs · ${pct(row.drawdown)} maximum drawdown</p>
        <p>${row.wins} wins · ${row.losses} losses · ${row.trades - row.wins - row.losses} break-even${row.trades ? '' : ' · No closed trades'}</p>
        <p>${comparisonText(row.comparisons?.[0], `${row.symbol} buy & hold`, true)}${venue ? '' : ' · ' + comparisonText(row.comparisons?.[1], 'SPY buy & hold', true)}</p>
        ${row.hvd_control ? `<p>${comparisonText(row.hvd_control, 'Same screen without consolidation', true)} · ${num(row.hvd_control.trades,0)} trades</p>` : ''}
        <p>Cost model uses ${row.risk.spread_bps} bps full spread, ${row.risk.slippage_bps} bps slippage per side, ${usd.format(row.risk.commission)} per order, and ${pct(row.risk.borrow_apr)} annual short borrow.</p>
        <ul>${row.assumptions.map(note => `<li>${esc(note)}</li>`).join('')}</ul>
        <button type="button" data-recent-result="${esc(row.run_id)}">Open full saved result</button>
      </div>
    </details>${removeStrategyButton(row)}</div>`).join('');
  sortRecentCards();
  $('#recent-issues').innerHTML = [...skipped, ...failed].map(row => `
    <div class="recent-result"><p class="recent-issue down"><strong>${row.status === 'skipped' ? 'Skipped' : 'Failed'} · ${esc(row.symbol)} · ${esc(row.name)}${mode === 'deep' ? ` · Window ${row.window}` : ''}</strong><br>${esc(row.message)}
    ${row.comparisons ? `<br>${comparisonText(row.comparisons[0], 'Stock buy & hold', true)}${venue ? '' : ' · ' + comparisonText(row.comparisons[1], 'SPY', true)}` : ''}</p>
    ${removeStrategyButton(row)}</div>`).join('');
  recentWarning();
  $('#recent-results').hidden = false;
}

$('#recent-results').addEventListener('click', event => {
  const button = event.target.closest('[data-recent-result]');
  if (button) safely(() => showResult(button.dataset.recentResult));
  const remove = event.target.closest('[data-recent-remove]');
  if (!remove || remove.getAttribute('aria-disabled') === 'true') return;
  const strategy = remove.dataset.recentRemove;
  const checkbox = $$('#recent-strategies input').find(input => input.value === strategy);
  if (!checkbox) return;
  checkbox.checked = false;
  $('#recent-selection-status').textContent = `${strategyName(strategy)} deselected for the next batch.`;
  recentWarning();
});

function renderRecentProgress(task = {}) {
  const bar = $('#recent-progress');
  const {processed, total} = task.progress || {};
  const done = task.status === 'complete';
  const processedAll = done || (total > 0 && processed === total);
  if (total > 0 || done) {
    bar.max = total || 1;
    bar.value = done ? bar.max : processed;
  } else {
    bar.removeAttribute('value');
  }
  $('#recent-progress-count').textContent = total > 0 ? `${processed} of ${total}` : '';
  const stages = [Boolean(task.status), processedAll, done];
  $$('.recent-progress-steps li').forEach((step, i) => {
    step.classList.toggle('done', stages[i]);
    step.firstElementChild.textContent = stages[i] ? '✓' : '○';
    const label = step.lastChild.textContent;
    step.setAttribute('aria-label', `${label}, ${stages[i] ? 'complete' : 'pending'}`);
  });
}

$('#recent-form').onsubmit = async event => {
  event.preventDefault();
  recentWarning();
  const button = event.submitter || $('#recent-run');
  if (button.disabled) return;
  const label = button.textContent;
  const mode = button.id === 'recent-deep' ? 'deep' : 'standard';
  recentBusy = true;
  recentWarning();
  button.textContent = 'Downloading and testing…';
  $('#recent-results').hidden = true;
  $('#recent-progress-panel').hidden = false;
  renderRecentProgress();
  $('#recent-status').textContent = 'Submitting batch…';
  let errorMessage;
  try {
    const {task_id} = await api('recent-batch', {...recentSelection(), mode});
    for (;;) {
      const task = await api(`tasks/${task_id}`);
      renderRecentProgress(task);
      if (task.status === 'complete') {
        renderRecentBatch(task.result);
        break;
      }
      if (task.status === 'failed') throw Error(task.error);
      const status = task.status === 'queued' ? 'Waiting in the backtest queue…'
        : task.progress && task.progress.processed === task.progress.total ? 'Saving the batch report…'
        : 'Downloading prices and running stock backtests…';
      if ($('#recent-status').textContent !== status) $('#recent-status').textContent = status;
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  } catch (error) {
    $('#recent-progress-panel').hidden = true;
    $('#recent-status').textContent = '';
    errorMessage = error.message;
  } finally {
    button.textContent = label;
    recentBusy = false;
    recentWarning();
    if (errorMessage) $('#recent-warning').textContent = errorMessage;
  }
};
async function refreshBoot() {
  const previous = boot;
  boot = await api('bootstrap');
  $('#development-banner').hidden = boot.paper_enabled === true;
  updateWorkerControls();
  const symbols = [...new Set(['AAPL', ...boot.datasets.flatMap(d => d.symbols)])].filter(s => recentTicker.test(s)).sort();
  recentOptions('symbols', symbols.map(s => [s, s]), 'AAPL');
  // This dialog runs each ticker separately. Monthly rankings need the shared universe.
  const individual = boot.strategies.filter(s => s.id !== 'range_leaders');
  recentOptions('strategies', individual.map(s => [s.id, strategyUsageLabel(s.id, s.name)]), individual[0]?.id);
  if (JSON.stringify(previous?.paper_strategy_usage) !== JSON.stringify(boot.paper_strategy_usage)) {
    if (chosen) $('#strategy-name').textContent = strategyUsageLabel(chosen.id, chosen.name);
    if (activeTab === 'strategies') renderStrategyList();
    dataromaPage.refreshStrategyUsage();
  }
  recentWarning();
  const hours = boot.market_hours;
  $('#market-hours').innerHTML = hours.markets.map(m => `<div class="market-hour"><a href="${esc(m.source)}" target="_blank" rel="noopener noreferrer">${esc(m.name)}</a><strong>${esc(m.today)}</strong><span>${esc(m.status)}${m.early_close?' · early close':''}</span><small>${esc(m.exchange)} · regular ${esc(m.local)} local</small><small>Next open ${esc(m.next_open||'unavailable')}</small></div>`).join('');
  $('#market-date').textContent = `Helsinki time · DST conversion for ${hours.date}`;
  const changedDatasets = !previous || previous.datasets.length !== boot.datasets.length ||
    boot.datasets.some((d, index) => d.id !== previous.datasets[index].id);
  if (changedDatasets) {
    const auditId = $('#audit-dataset').value;
    $('#audit-dataset').innerHTML = datasetOptions();
    if (boot.datasets.some(d => d.id === auditId)) $('#audit-dataset').value = auditId;
    const old = $('#chart-dataset').value;
    $('#chart-dataset').innerHTML = datasetOptions();
    $('#chart-dataset').value = boot.datasets.some(d => d.id === old) ? old : (boot.datasets.find(d => d.timeframe === '1Day')?.id || boot.datasets[0]?.id || '');
    if (chosen) setRunDatasets(false);
    safely(renderCharts);
  }
  if (chosen) updateHoldoutControls();
  renderData();
  $('#connection-status').innerHTML = `<p>Alpaca credentials: <strong>${boot.connections.alpaca?'configured':'not configured'}</strong></p><p>Trading 212 demo credentials: <strong>${boot.connections.trading212?'configured':'not configured'}</strong></p><p>SEC contact: <strong>${boot.connections.sec?'configured':'not configured'}</strong></p>`;
}
async function renderCharts() {
  const request = ++chartRequest;
  const id = $('#chart-dataset').value,
    d = boot.datasets.find(d => d.id === id);
  const grid = $('#chart-grid');
  const status = $('#chart-status');
  grid.querySelectorAll('canvas').forEach(c => charts.get(c)?.destroy());
  status.textContent = '';
  if (!d) {
    $('#source-label').textContent = '';
    $('#chart-caption').textContent = '';
    grid.innerHTML = '<div class="empty">Import a dataset or create synthetic examples in Data.</div>';
    return;
  }
  $('#source-label').textContent = d.source === 'synthetic' ? 'SYNTHETIC · NOT MARKET DATA' : `${d.source.toUpperCase()} · ${d.feed||'IMPORT'}`;
  $('#source-label').classList.toggle('real', d.source !== 'synthetic');
  $('#chart-caption').textContent = `${d.timeframe==='1Day'?'Daily':'Intraday '+d.timeframe} · ${d.currency||'USD'} · ${d.start} — ${d.end} · ${d.adjustment} adjustment · ${d.symbols.length} symbols`;
  grid.innerHTML = d.symbols.map(s => `<article class="chart-panel"><div class="chart-head"><button class="enlarge" disabled>${esc(s)}</button><span class="chart-value"></span></div><div class="chart-name">${esc(names[s]||s)}</div><canvas aria-label="${esc(s)} ${esc(d.timeframe)} historical price chart"></canvas></article>`).join('');
  status.textContent = 'Loading charts…';
  const loaded = await Promise.allSettled(d.symbols.map(symbol => api(
    'bars?' + new URLSearchParams({dataset: id, symbol, sessions: range})
  )));
  if (request !== chartRequest) return;
  const unavailable = [];
  loaded.forEach((r, index) => {
    const s = d.symbols[index];
    const panel = grid.children[index];
    const head = panel.querySelector('.chart-value');
    if (r.status !== 'fulfilled') {
      unavailable.push(s);
      head.textContent = 'Unavailable';
      return;
    }
    const rows = r.value;
    const first = rows[0],
      last = rows.at(-1),
      change = first && last ? last.close / first.close - 1 : null;
    head.innerHTML = change == null ? 'No data' : `${num(last.close)} <span class="chart-change ${change>=0?'up':'down'}">${change>=0?'+':''}${pct(change)}</span>`;
    const series = [{
      points: rows.map(b => ({
        date: d.timeframe === '1Day' ? b.session : b.time.replace('T', ' ').slice(0, 16) + ' UTC',
        value: b.close
      })),
      color: change >= 0 ? '#a6c8b0' : '#d19b96'
    }];
    new Chart(panel.querySelector('canvas'), series);
    if (!first) return;
    const button = panel.querySelector('.enlarge');
    button.disabled = false;
    button.addEventListener('click', () => {
      $('#dialog-title').textContent = s + ' / ' + (names[s] || 'Price');
      $('#dialog-caption').textContent = `${d.name} · ${d.currency||'USD'} · ${first.session} — ${last.session}`;
      $('#chart-dialog').showModal();
      plot('#dialog-chart', series);
    });
  });
  status.textContent = unavailable.length ? `Could not load ${unavailable.join(', ')}. Select a range to retry.` : '';
}
$('#chart-dataset').addEventListener('change', () => safely(renderCharts));
$$('[data-range]').forEach(b => b.addEventListener('click', () => {
  range = +b.dataset.range;
  $$('[data-range]').forEach(other => {
    other.classList.toggle('selected', other === b);
    other.setAttribute('aria-pressed', other === b);
  });
  safely(renderCharts)
}));
$('#close-dialog').addEventListener('click', () => $('#chart-dialog').close());

function renderStrategyList() {
  const query = $('#strategy-filter').value.toLowerCase();
  $('#strategy-count').textContent = `${boot.strategies.length} strategy modules · 1 comparison`;
  $('#strategy-list').innerHTML = boot.strategies.filter(s => `${s.name} ${s.family}`.toLowerCase().includes(query)).map(s => `<button class="strategy-item ${chosen?.id===s.id?'active':''}" data-id="${s.id}"><span>${esc(strategyUsageLabel(s.id, s.name))}</span><small>${s.timeframe==='any'?'ANY':s.timeframe.toUpperCase()}</small></button>`).join('');
  $$('.strategy-item').forEach(b => b.addEventListener('click', () => selectStrategy(b.dataset.id)));
  const terms = query.trim().split(/[\s-]+/);
  if (terms.every(term => 'spy open to close comparison linear regression random forest machine learning'.includes(term))) {
    const link = document.createElement('button');
    link.className = 'strategy-item';
    link.innerHTML = '<span>SPY open-to-close comparison</span><small>STOCK BACKTEST</small>';
    link.onclick = () => {
      tab('recent');
      $('#spy-comparison').open = true;
      $('#spy-comparison summary').focus();
      $('#spy-comparison').scrollIntoView({block: 'start'});
    };
    $('#strategy-list').append(link);
  }
}

let spyReport, spyBusy = false;
function showSpyPeriod() {
  if (!spyReport) return;
  const period = spyReport.periods[$('#spy-period').value];
  $('#spy-assumptions').textContent = `${period.start} to ${period.end} · ${period.arms.every_open.sessions} sessions · ${usd.format(spyReport.capital)} starting capital · ${pct(spyReport.allocation)} per entry · ${spyReport.per_side_bps} bps and ${usd.format(spyReport.fee_per_fill)} per fill.`;
  const arms = {every_open: 'Buy every open', linear: 'Linear regression', forest: 'Random forest'};
  $('#spy-rows').innerHTML = Object.entries(arms).map(([key, name]) => {
    const m = period.arms[key];
    const delta = key === 'every_open' ? 'Baseline' : usd.format(m.net_pnl - period.arms.every_open.net_pnl);
    return '<tr>' + [name, usd.format(m.net_pnl), delta, pct(m.max_drawdown), m.trades,
      num(m.average_hold_hours), usd.format(m.costs)].map(v => '<td>' + esc(v) + '</td>').join('') + '</tr>';
  }).join('');
}
async function loadSpyReport() {
  spyReport = await api('spy-open-close');
  $('#spy-results').hidden = $('#spy-export').hidden = !spyReport;
  $('#spy-status').textContent = spyReport ? '' : 'No saved comparison. The first run uses cached SPY history or downloads it from Alpaca.';
  if (spyReport) {
    $('#spy-export').href = '/api/spy-open-close/report?dataset=' + encodeURIComponent(spyReport.dataset);
    showSpyPeriod();
  }
}
async function updateSpyComparison(rerun) {
  if (spyBusy) return;
  spyBusy = true;
  $('#spy-run').disabled = true;
  try {
    if (rerun) {
      $('#spy-status').textContent = 'Running the SPY simulation…';
      const {task_id} = await api('spy-open-close', {});
      for (;;) {
        const task = await api('tasks/' + task_id);
        if (task.status === 'failed') throw Error(task.error);
        if (task.status === 'complete') break;
        await new Promise(resolve => setTimeout(resolve, 750));
      }
    }
    await loadSpyReport();
    if (rerun) $('#spy-status').textContent = 'Simulation complete. Report saved.';
  } catch (error) {
    $('#spy-status').textContent = error.message;
  } finally {
    spyBusy = false;
    $('#spy-run').disabled = false;
  }
}
$('#spy-comparison').ontoggle = () => {
  if ($('#spy-comparison').open) updateSpyComparison(false);
};
$('#spy-period').onchange = showSpyPeriod;
$('#spy-run').onclick = () => updateSpyComparison(true);

function field(key, value, prefix, labels) {
  if (key === 'target_rule') return `<label>Profit target<select id="${prefix}-target_rule">${Object.entries({measured:'Measured move',five_percent:'5% from fill',three_r:'3× initial risk'}).map(([k,v])=>`<option value="${k}" ${k===value?'selected':''}>${v}</option>`).join('')}</select></label>`;
  if (key === 'share_mode') return `<label>Share sizing<select id="${prefix}-${key}"><option value="fractional" ${value==='fractional'?'selected':''}>Fractional shares (6 decimals)</option><option value="whole" ${value==='whole'?'selected':''}>Whole shares only</option></select></label>`;
  if (typeof value === 'boolean') return `<label class="checkbox"><input id="${prefix}-${key}" type="checkbox" ${value?'checked':''}>${labels[key]||key}</label>`;
  if (key === 'weekday') return `<label>${labels[key]}<select id="${prefix}-${key}">${['all','weekdays','friday'].map(v=>`<option ${v===value?'selected':''}>${v}</option>`).join('')}</select></label>`;
  return `<label>${labels[key]||key}<input id="${prefix}-${key}" type="number" step="any" value="${value}" required></label>`;
}

function riskForm(id, prefix) {
  $(id).innerHTML = Object.entries(savedRisk).filter(([k]) => k in defaults).map(([k, v]) => field(k, v, prefix, riskLabels)).join('')
}

function setRunDatasets(reset = true) {
  const previous = $('#run-dataset').value;
  const eligible = d => (chosen.timeframe === 'any' || d.timeframe === chosen.timeframe)
    && d.session_mode !== '23_5'
    && (chosen.id !== 'range_leaders' || (d.symbols.length >= 3 && (d.currency || 'USD') === 'USD'))
    && (chosen.id !== 'highest_volume_day' || Boolean(d.hvd))
    && (chosen.family !== 'spy_timing' || (d.symbols.includes('SPY') && d.end >= '2024-01-01'));
  $('#run-dataset').innerHTML = datasetOptions(eligible);
  if (boot.datasets.some(d => d.id === previous && eligible(d))) $('#run-dataset').value = previous;
  else if (chosen.id === 'highest_volume_day') {
    const withHistory = boot.datasets.find(d => eligible(d) && d.holdout.start > d.start);
    if (withHistory) $('#run-dataset').value = withHistory.id;
  }
  if (reset || $('#run-dataset').value !== previous) runDatasetChanged();
}

function runDatasetChanged() {
  const d = boot.datasets.find(d => d.id === $('#run-dataset').value);
  updateHoldoutControls();
  if (!d) {
    for (const id of ['run-symbols', 'run-start', 'run-end']) document.getElementById(id).value = '';
    return;
  }
  const spyTiming = chosen.family === 'spy_timing';
  $('#run-symbols').value = spyTiming ? 'SPY' : d.symbols.join(', ');
  $('#run-start').value = spyTiming && d.start < '2024-01-01' ? '2024-01-01' : d.start;
  const cutoff = new Date(d.holdout.start + 'T12:00:00Z');
  cutoff.setUTCDate(cutoff.getUTCDate() - 1);
  const end = cutoff.toISOString().slice(0, 10);
  $('#run-end').value = end >= $('#run-start').value ? end : '';
}

function updateHoldoutControls() {
  const d = boot.datasets.find(d => d.id === $('#run-dataset').value);
  const earliest = d && (chosen.family === 'spy_timing' && d.start < '2024-01-01' ? '2024-01-01' : d.start);
  const exploratory = d && earliest < d.holdout.start;
  for (const id of ['run-backtest', 'walk-forward', 'to-replay', 'add-allocation', 'run-batch']) {
    document.getElementById(id).disabled = !exploratory;
  }
  $('#final-holdout').disabled = !d || Boolean(d.holdout.final_run) || finalHoldoutBusy;
  if (!d) {
    $('#holdout-note').textContent = chosen.family === 'overnight_sip'
      ? 'Run this strategy from Stock backtest with a 23/5 SIP venue selected.'
      : chosen.id === 'highest_volume_day'
      ? 'Create a Highest Volume Day dataset in Stock backtest using the SIP feed.'
      : chosen.timeframe === 'any' ? 'Import a dataset to run this strategy.' : `Import ${chosen.timeframe} bars to run this strategy.`;
    return;
  }
  $('#holdout-note').textContent = [
    `Reserved holdout starts ${d.holdout.start}.`,
    exploratory ? 'Exploratory runs stay before this date.' : 'This dataset has no eligible dates before the holdout.',
    d.holdout.final_run ? 'Final evaluation already consumed.' : '',
    d.source === 'synthetic' ? 'These are synthetic examples.' : ''
  ].filter(Boolean).join(' ');
}

function selectStrategy(id) {
  chosen = boot.strategies.find(s => s.id === id);
  const familyLabels = {spy_timing: 'SPY market timing', overnight_sip: '23/5 SIP'};
  $('#strategy-family').textContent = familyLabels[chosen.family] || chosen.family;
  $('#strategy-name').textContent = strategyUsageLabel(chosen.id, chosen.name);
  $('#strategy-description').textContent = chosen.description;
  $('#parameter-fields').innerHTML = Object.entries(chosen.defaults).map(([k, v]) => field(k, v, 'param', paramLabels)).join('') || '<p class="muted">No strategy parameters.</p>';
  riskForm('#run-risk-fields', 'risk');
  if (chosen.id === 'range_leaders') {
    $('#risk-capital').value = 10000;
    $('#risk-max_positions').value = 10;
    $('#risk-spread_bps').value = 8;
    $('#risk-slippage_bps').value = 4;
    $('#risk-commission').value = 0.01;
  }
  if (chosen.id === 'highest_volume_day') {
    $('#risk-spread_bps').value = 40;
    $('#risk-slippage_bps').value = 20;
    $('#risk-commission').value = 0.01;
  }
  setRunDatasets();
  renderStrategyList();
  let grid = {};
  if (chosen.id.includes('regression') || chosen.id === 'insider_trend') grid = {
    lookback: [20, 30, 40, 60, 80],
    min_r2: [.3, .4, .5, .6, .7],
    atr_multiple: [1.5, 2, 2.5, 3, 4]
  };
  else {
    const candidate = Object.entries(chosen.defaults).find(([k, v]) => typeof v === 'number' && k !== 'min_value');
    if (candidate) {
      const [k, v] = candidate;
      grid[k] = Number.isInteger(v) && !['atr_multiple', 'target_multiple'].includes(k) ? [Math.max(2, Math.round(v * .8)), v, Math.round(v * 1.2)] : [Number((v * .8).toFixed(2)), v, Number((v * 1.2).toFixed(2))]
    }
  }
  $('#grid-json').value = JSON.stringify(grid, null, 2);
  gridCount();
}
$('#strategy-filter').addEventListener('input', renderStrategyList);
$('#run-dataset').addEventListener('change', runDatasetChanged);

function spec() {
  const params = {};
  for (const [k, v] of Object.entries(chosen.defaults)) {
    const el = $('#param-' + k);
    params[k] = typeof v === 'boolean' ? el.checked : typeof v === 'string' ? el.value : Number(el.value)
  }
  const risk = {};
  for (const k of Object.keys(defaults)) risk[k] = k === 'share_mode' ? $('#risk-' + k).value : Number($('#risk-' + k).value);
  return {
    strategy: chosen.id,
    dataset: $('#run-dataset').value,
    symbols: $('#run-symbols').value.split(',').map(v => v.trim().toUpperCase()).filter(Boolean),
    start: $('#run-start').value,
    end: $('#run-end').value,
    params,
    risk,
    label: $('#run-label').value
  };
}

function gridCount() {
  try {
    const grid = JSON.parse($('#grid-json').value),
      count = Object.values(grid).reduce((a, v) => a * (Array.isArray(v) ? v.length : NaN), 1);
    $('#grid-count').textContent = Number.isFinite(count) ? `${count} variants` : 'Invalid grid'
  } catch {
    $('#grid-count').textContent = 'Invalid JSON'
  }
}
$('#grid-json').addEventListener('input', gridCount);
$('#run-form').addEventListener('submit', e => {
  e.preventDefault();
  safely(async () => {
    await api('run', spec());
    toast('Backtest queued');
    tab('experiments');
    await refreshRuns()
  })
});
$('#run-batch').addEventListener('click', () => safely(async () => {
  const r = await api('batch', {
    spec: spec(),
    grid: JSON.parse($('#grid-json').value)
  });
  toast(`${r.count} variants queued · ${r.batch_id}`);
  tab('experiments');
  await refreshRuns()
}));
$('#walk-forward').addEventListener('click', () => safely(async () => {
  await api('walk-forward', spec());
  toast('Three nonoverlapping evaluation folds queued, with fixed parameters');
  tab('experiments');
  await refreshRuns()
}));
$('#final-holdout').addEventListener('click', () => safely(async () => {
  finalHoldoutBusy = true;
  updateHoldoutControls();
  try {
    await api('run', {...spec(), split: 'final_holdout'});
    toast('One final holdout evaluation queued');
    await refreshBoot();
    tab('experiments');
  } finally {
    finalHoldoutBusy = false;
    updateHoldoutControls();
  }
}));
$('#to-replay').addEventListener('click', () => safely(async () => {
  const r = await api('replay', {
    spec: spec()
  });
  renderReplay(r);
  tab('replay');
  toast('Replay starts with one revealed session')
}));
async function refreshRuns() {
  runs = await api('runs');
  renderRuns();
}

function renderRuns() {
  const status = $('#run-status').value,
    sort = $('#run-sort').value;
  let list = runs.filter(r => !status || r.status === status);
  if (sort !== 'recent') {
    const key = sort === 'return' ? 'net_return' : sort === 'sharpe' ? 'sharpe' : 'max_drawdown';
    list.sort((a, b) => {
      const x = a.metrics?.[key],
        y = b.metrics?.[key];
      if (x == null) return y == null ? 0 : 1;
      if (y == null) return -1;
      return sort === 'drawdown' ? x - y : y - x
    })
  }
  const pending = runs.filter(r => ['queued', 'running'].includes(r.status)).length;
  $('#run-count').textContent = pending || '';
  $('#trials-note').textContent = `${runs.length} recorded trials in the recent history (up to 500 shown). All variants persist in SQLite. Review costs, exposure, drawdowns and separate evaluation windows before ranking candidates.`;
  $('#runs-table').innerHTML = list.map(r => {
    const s = boot.strategies.find(s => s.id === r.spec.strategy),
      d = boot.datasets.find(d => d.id === r.spec.dataset),
      m = r.metrics;
    return `<tr><td>${r.status==='complete'?`<button class="link result-link" data-id="${r.id}">${esc(r.spec.label||s?.name||r.spec.strategy)}</button>`:esc(r.spec.label||s?.name||r.spec.strategy)}<small>${esc(r.batch_id||r.spec.split)} · ${esc(JSON.stringify(r.spec.params))}</small></td><td>${esc(d?.source)} · ${esc(d?.timeframe)}<small>${esc(r.spec.start)} — ${esc(r.spec.end)}</small></td><td class="status-${esc(r.status)}">${esc(r.status)}${r.status==='running'?' '+num(r.progress*100,0)+'%':''}<small>${esc(r.message)}</small></td><td class="number ${m?.net_return>=0?'up':'down'}">${pct(m?.net_return)}</td><td class="number">${pct(m?.max_drawdown)}</td><td class="number">${m?.trades??'—'}</td><td class="number">${num(m?.sharpe)}</td><td>${esc(r.created.slice(0,16).replace('T',' '))}</td></tr>`
  }).join('') || '<tr><td colspan="8" class="muted">No experiments yet.</td></tr>';
  $$('.result-link').forEach(b => b.addEventListener('click', () => safely(() => showResult(b.dataset.id))));
  $('#footer-status').textContent = pending ? `${pending} queued or running · local research` : 'Local workspace · paper only';
}
$('#refresh-runs').addEventListener('click', () => safely(refreshRuns));
$('#run-status').addEventListener('change', renderRuns);
$('#run-sort').addEventListener('change', renderRuns);

function metric(label, value) {
  return `<div class="metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
}
async function showResult(id) {
  const r = await api('results/' + id),
    m = r.metrics,
    d = r.manifest.dataset;
  tab('results');
  $('#result-empty').classList.add('hidden');
  $('#result-content').classList.remove('hidden');
  $('#result-title').textContent = r.spec.label || boot.strategies.find(s => s.id === r.spec.strategy)?.name || r.spec.strategy;
  $('#result-meta').textContent = `${d.source==='synthetic'?'SYNTHETIC EXAMPLE · ':''}${d.name} · ${r.spec.start} — ${r.spec.end} · ${r.spec.symbols.join(', ')} · ${r.spec.split} · Starting balance $${num(r.spec.risk.capital)}`;
  if (d.recent?.latest_bar_end) {
    const ended = new Date(d.recent.latest_bar_end).toLocaleString('en-GB', {timeZone:'America/New_York'});
    $('#result-meta').textContent += ` · Latest ${d.feed.toUpperCase()} bar ended ${ended} New York time`;
  }
  $('#metric-strip').innerHTML = metric('Net return', pct(m.net_return)) + metric('Maximum drawdown', pct(m.max_drawdown)) + metric('Trades', m.trades) + metric('Win rate', pct(m.win_rate)) + metric('Profit factor', num(m.profit_factor)) + metric('Sharpe · daily', num(m.sharpe));
  $('#secondary-metrics').innerHTML = metric('Ending equity · USD', num(m.end_equity)) + metric('Trading costs · USD', num(m.costs)) + metric('Avg holding hours', num(m.average_hold_hours, 1)) + metric('Market beta', num(m.beta)) + metric('Realized alpha / year', pct(m.annualized_alpha)) + metric('Recovered losing trades', pct(m.recovery_fraction));
  if (r.components) $('#secondary-metrics').innerHTML += metric('Peak stock exposure · daily', pct(m.peak_symbol_exposure)) + r.components.map(c => metric(`${c.spec.strategy} · ${num(c.weight*100,0)}% allocation`, `$${num(c.metrics.end_equity)}`)).join('');
  const benchmark = new Map(r.benchmark.map(b => [b.session, b.close])),
    base = r.benchmark[0]?.close,
    equity = r.equity.map(p => ({
      date: p.session,
      value: p.equity
    }));
  const reference = r.equity.flatMap((p, i) => benchmark.has(p.session) && base ? [{
    date: p.session,
    value: r.spec.risk.capital * benchmark.get(p.session) / base,
    index: i
  }] : []);
  plot('#equity-chart', [{
    points: equity,
    color: '#a6c8db'
  }, {
    points: reference,
    color: '#5f636d'
  }]);
  let peak = r.spec.risk.capital;
  plot('#drawdown-chart', [{
    points: r.equity.map(p => {
      peak = Math.max(peak, p.equity);
      return {
        date: p.session,
        value: p.equity / peak - 1
      }
    }),
    color: '#d19b96'
  }], {
    percent: true
  });
  $('#result-warnings').innerHTML = r.warnings.map(w => `<li>${esc(w)}</li>`).join('');
  $('#result-manifest').textContent = `Run ${id} · dataset hash ${d.hash.slice(0,16)} · code ${r.manifest.code_hash.slice(0,16)} · ${m.capm_observations} aligned CAPM observations · rejected entries ${m.rejected_entries} · entry halt ${m.drawdown_halt?'triggered':'not triggered'}. SPY chart is a normalized price reference, not an executable benchmark.`;
  const trades = r.spec.split === 'recent'
    ? r.trades.slice().sort((a, b) => b.net_pnl - a.net_pnl || b.exit_time.localeCompare(a.exit_time))
    : r.trades.slice().reverse();
  const fill = (time, price, tradeDate) => `${esc(time.slice(0,16).replace('T',' '))}${tradeDate ? ' UTC' : ''}<small>${num(price)} USD${tradeDate ? ' · Trade date ' + esc(tradeDate) : ''}</small>`;
  $('#trades-table').innerHTML = trades.slice(0, 1000).map(t => `<tr><td>${esc(t.symbol)}</td><td>${t.side}</td><td>${fill(t.entry_time, t.entry_price, t.entry_trade_date)}</td><td>${fill(t.exit_time, t.exit_price, t.exit_trade_date)}</td><td class="number ${t.net_pnl>=0?'up':'down'}">${num(t.net_pnl)}</td><td class="number">${num(t.total_cost)}</td><td class="number">${num(t.hold_hours,1)}</td><td class="number">${num(t.recovery_hours,1)}</td><td>${esc(t.exit_reason)}</td></tr>`).join('') || '<tr><td colspan="9">No completed trades.</td></tr>';
  $('#annual-table').innerHTML = (r.annual || []).map(a => `<tr><td>${a.year}</td><td>${pct(a.net_return)}</td><td>${pct(a.max_drawdown)}</td><td>${a.trades}</td><td>${pct(a.win_rate)}</td><td>${num(a.costs)}</td></tr>`).join('') || '<tr><td colspan="6">Re-run this experiment to generate yearly metrics.</td></tr>';
  $('#export-json').href = '/api/results/' + id;
  $('#export-csv').href = '/api/results/' + id + '?format=csv';
  $('#export-json').classList.remove('hidden');
  $('#export-csv').classList.remove('hidden');
}
async function refreshInsiders() {
  events = await api('insiders');
  renderInsiders()
}

function renderInsiders() {
  const query = $('#insider-filter').value.toLowerCase(),
    source = $('#insider-source').value;
  let list = events.filter(e => (source === 'all' || (source === 'synthetic' ? e.source === 'synthetic' : e.source !== 'synthetic')) && `${e.symbol} ${e.insider}`.toLowerCase().includes(query));
  list.sort((a, b) => (b.available_at || b.observed_at).localeCompare(a.available_at || a.observed_at));
  $('#insider-note').textContent = `${list.length} transactions · unknown availability and amended filings are excluded from strategies. Public acceptance time is the earliest assumed availability; production ingestion delay may be longer.`;
  $('#insiders-table').innerHTML = list.slice(0, 1000).map(e => `<tr><td>${esc(e.symbol)}</td><td>${esc(e.insider)}<small>${esc(e.role)}</small></td><td>${esc(e.transaction_date)}${e.snapshot_date?`<small>Snapshot ${esc(e.snapshot_date)}</small>`:""}</td><td>${e.available_at?esc(e.available_at.slice(0,16).replace('T',' '))+' UTC':'Unknown'}<small>Observed ${esc(e.observed_at.slice(0,10))}</small></td><td>${esc(e.code)}${e.amended?' / amended':''}</td><td class="number">${num(e.price*e.shares)}</td><td>${esc(e.source)}</td><td>${e.available_at&&e.code==='P'&&!e.amended?'Yes*':'No'}<small>*Strategy filters still apply</small></td></tr>`).join('') || '<tr><td colspan="8" class="muted">No imported transactions. Fetch SEC filings or import a CSV below.</td></tr>'
}
$('#refresh-insiders').addEventListener('click', () => safely(refreshInsiders));
$('#insider-filter').addEventListener('input', renderInsiders);
$('#insider-source').addEventListener('change', renderInsiders);

function renderData() {
  $('#datasets-table').innerHTML = `<table><thead><tr><th>Dataset</th><th>Source / feed</th><th>Bars</th><th>Symbols</th><th>Dates</th><th>Holdout</th></tr></thead><tbody>${boot.datasets.map(d=>`<tr><td>${esc(d.name)}<small>${esc(d.id)} · ${esc(d.adjustment)}</small></td><td>${esc(d.source)} / ${esc(d.feed||'—')}<small>${esc(d.currency||'USD')}</small></td><td>${esc(d.timeframe)}<small>${d.bars.toLocaleString()} observations</small></td><td>${esc(d.symbols.join(', '))}</td><td>${d.start} — ${d.end}</td><td>From ${d.holdout.start}<small>${d.holdout.final_run?'Final consumed':'Reserved'}</small></td></tr>`).join('')}</tbody></table>`;
}
async function refreshTasks() {
  const tasks = await api('tasks');
  $('#task-list').innerHTML = tasks.slice().reverse().map(t => `<div class="task"><span>${esc(t.kind)}</span><small class="status-${t.status}">${esc(t.status)}</small><small>${esc(t.error||'')}</small>${t.result?`<details><summary>Task output</summary><pre>${esc(JSON.stringify(t.result,null,2))}</pre></details>`:''}</div>`).join('') || '<p class="muted">No background tasks.</p>';
  return tasks;
}

function formValues(form) {
  return Object.fromEntries(new FormData(form).entries())
}

function taskForm(id, endpoint, transform = v => v) {
  $(id).addEventListener('submit', e => {
    e.preventDefault();
    const button = e.currentTarget.querySelector('button');
    safely(async () => {
      button.disabled = true;
      try {
        const data = transform(formValues(e.currentTarget));
        await api(endpoint, data);
        toast('Import queued; progress is shown in Data');
        tab('data');
        await refreshTasks()
      } finally {
        button.disabled = false
      }
    })
  })
}
taskForm('#alpaca-form', 'import/alpaca');
taskForm('#sec-form', 'import/sec', v => ({
  ...v,
  limit: Number(v.limit)
}));
$('#legacy-form').addEventListener('submit', e => {
  e.preventDefault();
  safely(async () => {
    const r = await api('import/legacy', formValues(e.currentTarget));
    toast(`${r.added} legacy snapshots imported; original database unchanged`);
    await refreshInsiders()
  })
});

function csvForm(id, endpoint) {
  $(id).addEventListener('submit', e => {
    e.preventDefault();
    const form = e.currentTarget;
    safely(async () => {
      const values = formValues(form),
        file = values.file;
      if (file.size > 19000000) throw Error('File must be under 19 MB');
      delete values.file;
      const r = await api(endpoint, {
        ...values,
        text: await file.text()
      });
      toast(r.added != null ? `${r.added} insider rows imported` : 'Dataset imported');
      await refreshBoot();
      await refreshInsiders()
    })
  })
}
csvForm('#bar-csv-form', 'import/bars');
csvForm('#insider-csv-form', 'import/insiders');
$('#generate-sample').addEventListener('click', () => safely(async () => {
  await api('sample', {});
  toast('Sample generation queued');
  await refreshTasks()
}));

function download(text, name, mime) {
  const url = URL.createObjectURL(new Blob([text], {
      type: mime
    })),
    link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
$('#sample-csv').addEventListener('click', () => download('symbol,time,open,high,low,close,volume,session,session_end\nSPY,2026-10-05T13:30:00+00:00,570,575,568,574,12345678,2026-10-05,2026-10-05T20:00:00+00:00\n', 'bar-format-example.csv', 'text/csv'));
async function refreshReplay() {
  renderReplay(await api('replay'))
}

function renderReplay(state) {
  $('#replay-empty').classList.toggle('hidden', !!state);
  $('#replay-content').classList.toggle('hidden', !state);
  $('#advance-replay').disabled = !state || state.index >= state.dates.length - 1;
  if (!state) return;
  const r = state.result;
  $('#replay-caption').textContent = `${boot.strategies.find(s=>s.id===state.spec.strategy)?.name} · ${state.dates[state.index]} · ${state.index+1} / ${state.dates.length} sessions revealed · equity ${num(r.metrics.end_equity)} USD`;
  plot('#replay-chart', [{
    points: r.equity.map(p => ({
      date: p.session,
      value: p.equity
    }))
  }]);
  $('#replay-positions').innerHTML = `<h3>Open positions</h3><div class="table-wrap"><table><thead><tr><th>Symbol</th><th>Side</th><th>Quantity</th><th>Entry price</th><th>Entry time</th><th>Stop</th></tr></thead><tbody>${r.open_positions.map(p=>`<tr><td>${esc(p.symbol)}</td><td>${p.side===1?'long':'short'}</td><td>${num(p.quantity,4)}</td><td>${num(p.entry)}</td><td>${esc(p.entry_time)}</td><td>${num(p.stop)}</td></tr>`).join('')||'<tr><td colspan="6">No open positions.</td></tr>'}</tbody></table></div><p class="footnote">${r.trades.length} closed trades. Each step recomputes the revealed prefix deterministically; hidden future sessions cannot supply signals.</p>`
}
$('#advance-replay').addEventListener('click', () => safely(async () => {
  const button = $('#advance-replay');
  button.disabled = true;
  try {
    renderReplay(await api('replay', {
      advance: true
    }))
  } catch (error) {
    button.disabled = false;
    throw error;
  }
}));
async function readConnection(endpoint, data = {}) {
  const r = await api(endpoint, data);
  $('#connection-result').textContent = 'Request queued…';
  let found;
  for (let i = 0; i < 40; i++) {
    await new Promise(resolve => setTimeout(resolve, 1000));
    const tasks = await api('tasks');
    found = tasks.find(t => t.id === r.task_id);
    if (found && ['complete', 'failed'].includes(found.status)) break
  }
  $('#connection-result').textContent = found?.status === 'complete' ? JSON.stringify(found.result, null, 2) : found?.error || 'Still queued; see Data tasks.'
}
$('#paper-account').addEventListener('click', () => safely(() => readConnection('paper-account')));
$('#latest-quotes').addEventListener('click', () => safely(() => readConnection('quotes', {
  symbols: spec().symbols
})));
$('#settings-form').addEventListener('submit', e => {
  e.preventDefault();
  safely(async () => {
    const values = {};
    for (const k of Object.keys(defaults)) {
      values[k] = k === 'share_mode' ? $('#setting-' + k).value : Number($('#setting-' + k).value);
      if (k !== 'share_mode' && !Number.isFinite(values[k])) throw Error('Enter finite values')
    }
    savedRisk = values;
    localStorage.setItem('quantlab-risk', JSON.stringify(values));
    riskForm('#run-risk-fields', 'risk');
    toast('Default execution settings saved')
  })
});
$('#reset-settings').addEventListener('click', () => {
  savedRisk = {
    ...defaults
  };
  localStorage.removeItem('quantlab-risk');
  riskForm('#settings-fields', 'setting');
  riskForm('#run-risk-fields', 'risk');
  toast('Defaults reset')
});
let budgetPreview;

function draftPaperPairs(b, includeStaged = $('#basket-include-research').checked) {
  const defaults = b?.default_strategies || [];
  const strategies = [...defaults];
  const symbols = b?.default_symbols || ['AAPL', 'AMZN', 'SPY'];
  const weekly = b?.weekly?.enabled ? Object.entries(b.weekly.plan?.picks || {})
    .flatMap(([s, names]) => names.map(t => [s, t])) : [];
  const insiders = b?.insiders?.enabled ? b.insiders.picks.map(p=>[p.strategy,p.ticker]) : [];
  return [
    ...(includeStaged && $('#basket-research-only').checked ? [] : [...strategies.flatMap(s => symbols.map(t => [s, t])), ...weekly, ...insiders]),
    ...(includeStaged ? dataromaPage.paperEntries().map(item => [item.strategy, item.symbol]) : []),
  ];
}

function draftBudget(b) {
  const rules = b?.budget_rules || {default_reserve: 10,
    minimum_order: 1, maximum_fraction: .10, ticker_fraction: .20};
  const percent = b?.running ? b.reserve :
    Math.max(rules.default_reserve, Math.min(90, Number($('#basket-reserve').value) || rules.default_reserve));
  const account = (b?.running && b.account) || budgetPreview || b?.account;
  const capital = Math.min(rules.capital_limit ?? defaults.capital, Math.max(0, account?.equity ?? defaults.capital));
  const reserve = capital * percent / 100;
  const pool = capital - reserve;
  const invested = (b?.performance || []).flatMap(row => row.holdings)
    .reduce((sum, h) => sum + Number(h.qty) * h.entry, 0);
  const remaining = Math.max(0, pool - invested);
  const available = b?.running && b.account ? b.account.available :
    account ? Math.min(remaining, Math.max(0, account.cash - reserve)) : remaining;
  const minimum = rules.minimum_order ?? Math.max(1, capital * (rules.minimum_fraction ?? 0));
  const maximum = capital * rules.maximum_fraction;
  const cap = Math.floor(Math.min(maximum, available) * 100) / 100;
  return {capital, invested, pool, minimum, maximum, tickerCap: capital * rules.ticker_fraction,
    reserve, percent, available, planned: cap >= minimum ? cap : 0, sample: !account};
}

function draftOrder(b, budget, strategy, symbol) {
  const rules = b?.budget_rules;
  const shared = b?.insiders?.enabled && b.insiders.pool.includes(strategy);
  let room = shared ? b.insiders.cap : rules?.strategy_limits?.[strategy] ?? 0;
  let count = 0;
  let tickerRoom = budget.tickerCap;
  for (const row of b?.performance || []) {
    for (const holding of row.holdings) {
      const cost = Number(holding.qty) * holding.entry;
      if (shared ? b.insiders.pool.includes(row.strategy) : row.strategy === strategy) {
        if (holding.symbol === symbol) return 0;
        count++;
        room -= cost;
      }
      if (holding.symbol === symbol) tickerRoom -= cost;
    }
  }
  if (shared && count >= 3) return 0;
  const cap = Math.min(budget.planned, shared ? b.insiders.slots[strategy] : rules?.slot_limits?.[strategy] ?? 0, room, tickerRoom);
  return cap >= (shared ? 150 : budget.minimum) ? Math.floor(cap * 100 + 1e-8) / 100 : 0;
}

function sizingBar(amount, total, label, caption) {
  if (!Number.isFinite(amount) || !Number.isFinite(total)) return '—';
  return `<strong>${usd.format(amount)}</strong> <span>${esc(label)}</span>
    <meter min="0" max="${Math.max(1, total, amount)}" value="${amount}" aria-label="${esc(label)}"></meter>
    <small>${esc(caption)}</small>`;
}

function basketBudget() {
  const b = workerOverview;
  renderAccountFunds(b);
  const budget = draftBudget(b);
  const range = `${usd.format(budget.minimum)}–${usd.format(budget.maximum)} per buy`;
  $('#basket-size-bar').innerHTML = sizingBar(budget.available, budget.pool, 'available for new buys',
    `${usd.format(budget.pool)} shared · ${range} · ${usd.format(budget.tickerCap)} max per ticker`);
  $('#basket-budget').textContent = (budget.sample ? 'Planned budget' : b?.running && b.account ? 'Latest Worker check' :
    budgetPreview ? `Paper balance read ${workerTime(budgetPreview.readAt)} Helsinki` : 'Last Worker balance snapshot') +
    ` · ${usd.format(budget.capital)} worker capital · ${usd.format(budget.reserve)} minimum reserve · ${usd.format(budget.invested)} held at cost. ` +
    (budget.invested > budget.pool ? 'Over budget. New buys wait for confirmed exits.' :
      'Unused strategy allocations stay in cash. Broker cash and risk limits may reduce buys.');
  for (const element of document.querySelectorAll('[data-staged-sizing]')) {
    const {stagedSizing, stagedSymbol} = element.dataset;
    element.innerHTML = sizingBar(draftOrder(b, budget, stagedSizing, stagedSymbol), budget.pool,
      budget.sample ? 'example buy from the shared budget' : 'estimated buy from the shared budget',
      'Before stop risk and other pending buys');
  }
}
function renderAccountFunds(b) {
  const account = budgetPreview && (!b?.account?.readAt ||
    Date.parse(budgetPreview.readAt) >= Date.parse(b.account.readAt)) ? budgetPreview : b?.account;
  const valid = Number.isFinite(account?.equity) && Number.isFinite(account?.cash);
  const equity = account?.equity, cash = account?.cash;
  const {percent, reserve: target, capital, available} = draftBudget(b);
  const reserve = Math.min(Math.max(0, cash), target);
  const values = [equity - cash, reserve, Math.max(0, cash - reserve), cash, equity];
  $$('.funds-values strong').forEach((el, i) => { el.textContent = valid ? usd.format(values[i]) : '—'; });
  $$('.funds-track i').forEach((el, i) => {
    el.style.width = valid && equity > 0 && cash >= 0 && cash <= equity ? (100 * values[i] / equity) + '%' : '0%';
  });
  $('#worker-funds-note').textContent = valid
    ? [account.readAt ? 'Balance as of ' + workerTime(account.readAt) + ' Helsinki' : 'Last Worker balance snapshot',
      'Worker capital ' + usd.format(capital), 'Available to worker ' + usd.format(available),
      (b?.running ? 'Reserve target ' : 'Planned reserve target ') + percent + '% (' + usd.format(target) + ')',
      reserve < target ? usd.format(target - reserve) + ' below target' : '',
      'Net invested = equity less cash'].filter(Boolean).join(' · ')
    : 'Read the paper balance to see account funds.';
}
$('#basket-reserve').oninput = () => renderWorkerOverview(workerOverview);
$('#basket-read-budget').onclick = async () => {
  const button = $('#basket-read-budget');
  const status = $('#worker-balance-status');
  button.disabled = true;
  status.className = 'muted';
  status.textContent = 'Reading Alpaca Paper balance…';
  try {
    budgetPreview = {...await api('paper-basket/budget-preview'), readAt: new Date().toISOString()};
    renderWorkerOverview(workerOverview);
    status.textContent = 'Alpaca Paper balance refreshed.';
  } catch (error) {
    status.className = 'down';
    status.textContent = 'Could not refresh Alpaca Paper balance. ' + error.message;
  } finally { button.disabled = false; }
};
let workerAlertCursor, workerAlerts = [], legacyAlertOrders, nextAlertsProbe = 0;
let dailyRequest = 0, lastDailyPoll = 0, dailyToday;
const dailyDate = $('#worker-daily-day');
const dailyArchive = $('#worker-daily-archive');
const dailyMoney = amount => amount == null ? '—' : usd.format(amount);
const helsinkiToday = () => new Date().toLocaleDateString('sv-SE', {timeZone: 'Europe/Helsinki'});

function dailyRows(id, rows, columns, select, profit = -1) {
  $('#' + id).innerHTML = rows.map(row => '<tr>' +
    select(row).map((value, i) => {
      const tone = i === profit && row.realized ? (row.realized > 0 ? 'up' : 'down') : '';
      return `<td class="${tone}">${esc(value)}</td>`;
    }).join('') + '</tr>').join('') ||
    `<tr><td colspan="${columns}">No entries for this date.</td></tr>`;
}

function renderDailyReport({report, today, saved}, week) {
  const day = report?.day || dailyDate.value;
  dailyArchive.replaceChildren(new Option('Choose a saved date', ''),
    ...saved.map(row => new Option(row.day, row.day)));
  if (saved.some(row => row.day === day)) dailyArchive.value = day;
  dailyDate.max = today;
  $('#worker-daily-content').hidden = !report;
  if (!report) return;
  const summary = report.summary;
  if (typeof workerReports !== 'undefined') workerReports.daily(report, week);
  else $('#worker-daily-summary').textContent = 'Realized after estimated fees · ' + dailyMoney(summary.net);
  const activity = report.summary.checks || summary.buys || summary.sells || summary.signals || summary.submitted;
  const incomplete = summary.net == null ? ' · P/L unavailable because a sell has incomplete cost history' : '';
  $('#worker-daily-status').textContent =
    `${day === today ? 'Today' : day} · Saved ${workerTime(report.generated_at)} Helsinki · ${activity ? `${summary.checks} stock decisions` : 'No recorded activity'}${incomplete}`;
  dailyRows('worker-daily-strategies', report.strategies, 7, row => [row.name, row.signals, row.submitted,
    row.buys, row.sells, dailyMoney(row.realized), dailyMoney(row.fees)], 5);
  dailyRows('worker-daily-fills', report.fills, 9, row => [
    row.time ? workerTime(row.time) + (row.source === 'broker observation' ? ' · observed' : '') : 'Time unavailable',
    row.symbol, strategyName(row.strategy), row.side.toUpperCase(), row.quantity, dailyMoney(row.price),
    dailyMoney(row.value), dailyMoney(row.realized), row.reason,
  ], 7);
  dailyRows('worker-daily-holdings', report.holdings, 4,
    row => [row.symbol, strategyName(row.strategy), row.quantity, dailyMoney(row.cost)]);
  dailyRows('worker-daily-decisions', report.decisions, 2, row => row);
  dailyRows('worker-daily-activity', report.activity, 5, row => [workerTime(row.time),
    row.kind === 'signal' ? 'Signal' : 'Order submitted', row.symbol, strategyName(row.strategy), row.message]);
  $('#worker-daily-journal').href = `/api/worker-journal?day=${encodeURIComponent(day)}`;
}

async function loadDailyReport(force = false) {
  const request = ++dailyRequest;
  const today = helsinkiToday();
  const day = !dailyDate.value || dailyDate.value === dailyToday ? today : dailyDate.value;
  dailyToday = today;
  dailyDate.max = today;
  dailyDate.value = day;
  lastDailyPoll = Date.now();
  const button = $('#worker-daily-save');
  const status = $('#worker-daily-status');
  button.disabled = true;
  const returns = api(`paper-basket/returns?day=${encodeURIComponent(day)}`).catch(() => null).then(periods => {
    if (request === dailyRequest) {
      if (typeof workerReports !== 'undefined') workerReports.periods(periods, day);
      else $('#wr-version').textContent = $('#wr-week').textContent = 'Restart QuantLab to load the updated Worker reports.';
    }
    return periods;
  });
  try {
    const path = 'paper-basket/daily-report';
    let response = !force && await api(`${path}?day=${encodeURIComponent(day)}`);
    if (!response?.report) response = await api(path, {day});
    const periods = await returns;
    if (request === dailyRequest) renderDailyReport(response, periods?.week);
  } catch (error) {
    if (request === dailyRequest) status.textContent = `Report unavailable · ${error.message}`;
  } finally { if (request === dailyRequest) button.disabled = false; }
}

dailyDate.onchange = () => {
  $('#worker-daily-content').hidden = true;
  loadDailyReport();
};
dailyArchive.onchange = () => {
  if (dailyArchive.value) {
    dailyDate.value = dailyArchive.value;
    dailyDate.onchange();
  }
};
$('#worker-daily-save').onclick = () => loadDailyReport(true);
$('#wr-week').onclick = event => {
  const day = event.target.closest('button[data-day]')?.dataset.day;
  if (!day) return;
  dailyDate.value = day;
  dailyDate.onchange();
  dailyDate.focus({preventScroll:true});
  $('#worker-daily-title').scrollIntoView({block:'start'});
};

const workerAlertStages = {
  signal: 'Signal', submitted: 'Order submitted', filled: 'Order filled', partial_fill: 'Partial fill',
  order_rejected: 'Order rejected', order_unconfirmed: 'Order awaiting confirmation',
  order_canceled: 'Order canceled', order_expired: 'Order expired',
};
const workerAlertName = event => `${workerAlertStages[event.stage] || event.stage}${event.side ? ` · ${event.side.toUpperCase()}` : ''}`;

function renderWorkerAlerts() {
  $('#worker-alert-rows').innerHTML = workerAlerts.slice().reverse().map(event => {
    const fill = event.quantity && event.price ? ` · ${event.quantity} shares filled at ${usd.format(event.price)} average` : '';
    return `<tr><td>${esc(workerTime(event.time))}</td><td>${esc(workerAlertName(event))}</td>
      <th scope="row">${esc(event.symbol)}</th><td>${esc(strategyName(event.strategy))}</td>
      <td>${esc(event.reason + fill)}</td></tr>`;
  }).join('') || '<tr><td colspan="5">No signal or order alerts recorded yet.</td></tr>';
}

function announceWorkerAlerts(events) {
  if (!events.length) return;
  const latest = events.at(-1);
  const format = event => `${workerAlertName(event)} ${event.symbol} · ${strategyName(event.strategy)} · ${event.reason}`;
  toast(format(latest) + (events.length > 1 ? ` · ${events.length} new alerts in Worker` : ''),
    ['order_rejected', 'order_unconfirmed'].includes(latest.stage));
  if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
    for (const event of events) {
      try {
        new Notification(`${workerAlertName(event)} ${event.symbol}`, {
          body: `${strategyName(event.strategy)} · ${event.reason}`, tag: `quantlab-worker-${event.id}`,
        });
      } catch {
        $('#worker-desktop-alerts').textContent = 'Desktop alerts unavailable';
      }
    }
  }
}

function legacyOrderAlerts(orders) {
  const alerts = [];
  for (const order of orders.slice().reverse()) {
    const previous = legacyAlertOrders?.get(order.cid);
    const filled = Number(order.qty) > 0 && (!previous || Number(order.qty) > Number(previous.qty) ||
      (order.status === 'filled' && previous.status !== 'filled'));
    const submitted = !previous && ['accepted', 'new', 'pending_new'].includes(order.status);
    if (filled || submitted) {
      alerts.push({id: `${order.cid}-${order.status}-${order.qty}`, time: order.executed_at || order.observed_at,
        symbol: order.symbol, side: order.side, strategy: order.strategy, reason: order.reason,
        stage: filled ? order.status === 'filled' ? 'filled' : 'partial_fill' : 'submitted',
        quantity: filled ? order.qty : null, price: filled ? order.avg : null});
    }
  }
  return alerts;
}

async function refreshWorkerAlerts() {
  const status = $('#worker-alert-status');
  if (Date.now() >= nextAlertsProbe) {
    try {
      const {alerts} = await api(`paper-basket/alerts${workerAlertCursor === undefined ? '' : `?after=${workerAlertCursor}`}`);
      const first = workerAlertCursor === undefined;
      workerAlertCursor = alerts.at(-1)?.id ?? workerAlertCursor ?? 0;
      if (first) workerAlerts = alerts;
      else if (alerts.length) {
        workerAlerts = [...workerAlerts, ...alerts].slice(-50);
        announceWorkerAlerts(alerts);
      }
      if (first || alerts.length) renderWorkerAlerts();
      status.textContent = 'Signal, order status, and fill alerts update while QuantLab is open.';
      return;
    } catch (error) {
      if (error.status !== 404) throw error;
      nextAlertsProbe = Date.now() + 60000;
    }
  }
  const {orders} = await api('paper-basket');
  const alerts = legacyOrderAlerts(orders);
  if (!legacyAlertOrders) workerAlerts = alerts;
  else if (alerts.length) {
    workerAlerts = [...workerAlerts, ...alerts].slice(-50);
    announceWorkerAlerts(alerts);
  }
  legacyAlertOrders = new Map(orders.map(order => [order.cid, order]));
  renderWorkerAlerts();
  status.textContent = 'Order alerts are available in this session. Signal alerts will appear after the dashboard restarts.';
}

const workerDesktop = $('#worker-desktop-alerts');
if ('Notification' in window) {
  workerDesktop.hidden = false;
  const showDesktopPermission = () => {
    const permission = Notification.permission;
    workerDesktop.disabled = permission !== 'default';
    workerDesktop.textContent = permission === 'granted' ? 'Desktop alerts enabled'
      : permission === 'denied' ? 'Desktop alerts blocked by browser' : 'Enable desktop alerts';
  };
  workerDesktop.onclick = async () => {
    await Notification.requestPermission();
    showDesktopPermission();
  };
  showDesktopPermission();
}
let workerOverview, workerCommandBusy = false;
const workerStates = {
  signal: ['Waiting for signal', 'watch'], window: ['Outside entry window', 'neutral'],
  data: ['Waiting for data', 'watch'], blocked: ['Entry blocked', 'alert'],
  holding: ['Monitoring position', 'good'], order: ['Order submitted', 'good'],
  recorded: ['Order already recorded', 'neutral'], closed: ['Market closed', 'neutral'],
  orders: ['Waiting on orders', 'watch'], exits: ['Managing exits', 'watch'],
  starting: ['Connecting', 'watch'], checking: ['Checking account', 'watch'],
  active: ['Online', 'good'], pending: ['Awaiting first check', 'watch'],
  offline: ['Configured · stopped', 'neutral'], late: ['Check overdue', 'alert'],
  stopping: ['Stopping', 'watch'], error: ['Monitoring stopped after error', 'alert'],
  retrying: ['Retrying Alpaca connection', 'alert'], rejected: ['Order rejected', 'alert'],
  unknown: ['Status unavailable', 'alert'], disabled: ['Exit only', 'neutral'],
  unselected: ['Not enabled', 'neutral'],
};
const workerPill = state => {
  const [label, tone] = workerStates[state] || workerStates.unknown;
  return `<span class="worker-pill worker-pill-${tone}">${label}</span>`;
};
const workerClock = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Helsinki', day: 'numeric', month: 'short',
  hour: '2-digit', minute: '2-digit', second: '2-digit',
});
const workerTime = value => value && Number.isFinite(Date.parse(value)) ? workerClock.format(new Date(value)) : '—';
const workerName = id => strategyUsageLabel(id, workerOverview?.insiders?.names?.[id] || workerOverview?.weekly?.names?.[id] || strategyName(id));
const entryTiming = {
  overnight: '5 min to 30 sec before close',
  overnight_weekend: 'Friday, 5 min to 30 sec before close',
  opening_ema: '09:35–09:40 · opening candle',
  opening_ema_trailing: '09:35–09:36 · opening candle',
  opening_ema_atr_trailing: '09:35–09:36 · opening candle',
  fast_dollar_exit: '09:35–09:36 · opening candle',
  mean_reversion: '09:30–09:35 · prior daily bars',
  insider_pullback: '09:31–09:45 · scheduled on filing plan',
  insider_distress_recovery: '09:31–09:45 · recovery priority',
  profit_target: '09:30–09:35 · prior daily bars',
  buy_hold: 'First eligible regular-session check · one entry',
};
const paperEntryTiming = strategy => strategy.startsWith('weekly_')
  ? (workerOverview?.weekly?.entry_minutes === 15 ? 'First session · after 09:30 bar closes, before 09:45' : 'First session · after 09:30 bar closes, before 09:35') :
  entryTiming[strategy] || 'Completed five-minute bars · ends 30 min before close';

function workerFilterOptions(id, choices, placeholder) {
  const control = $(id);
  const selected = control.value;
  const signature = JSON.stringify(choices);
  if (control.dataset.choices === signature) return;
  control.dataset.choices = signature;
  control.replaceChildren(new Option(placeholder, ''), ...choices.map(([value, name]) => new Option(name, value)));
  if (choices.some(([value]) => value === selected)) control.value = selected;
}

function renderWorkerStocks(rows) {
  const stock = $('#worker-filter-stock').value, strategy = $('#worker-filter-strategy').value;
  const state = $('#worker-filter-state').value;
  $('#worker-stock-status').innerHTML = rows.filter(row => (!stock || row.symbol === stock) &&
    (!strategy || row.strategy === strategy) && (!state || row.state === state))
    .map(row => `<tr><th scope="row">${esc(row.symbol)}</th><td>${esc(workerName(row.strategy))}</td>
      <td>${esc(row.scope)}</td><td>${workerPill(row.state)}</td><td class="worker-sizing">${row.sizing}</td>
      <td>${esc(row.detail)}</td><td>${esc(workerTime(row.time))}</td></tr>`).join('')
    || '<tr><td colspan="7">No stock checks match these filters.</td></tr>';
}

function renderWorkerOverview(b) {
  basketBudget();
  if (!b?.default_strategies) {
    ['online-count', 'scope-count', 'signal-count', 'market-state', 'market-next'].forEach(id => {
      $('#worker-' + id).textContent = id === 'market-next' ? '' : '—';
    });
    $('#worker-strategy-status').innerHTML = '<tr><td colspan="4">Strategy status is unavailable.</td></tr>';
    $('#worker-stock-status').innerHTML = '<tr><td colspan="7">Stock checks are unavailable.</td></tr>';
    return;
  }
  const late = b.heartbeat && Date.now() - Date.parse(b.heartbeat) > 90000;
  const gate = b.entry_gate || {};
  const effective = b.running
    ? b.stopping ? 'stopping' : gate.state === 'retrying' ? 'retrying' : late ? 'late' : gate.state || 'starting'
    : gate.state === 'error' ? 'error' : 'offline';
  const useStaged = $('#basket-include-research').checked;
  const staged = b.running ? b.research_pairs : useStaged
    ? dataromaPage.paperEntries().map(row => [row.strategy, row.symbol]) : [];
  const preset = b.running ? b.entry_pairs : draftPaperPairs(b);
  const preview = draftBudget(b);
  const key = (strategy, symbol) => `${strategy}/${symbol}`;
  const stagedKeys = new Set(staged.map(pair => key(...pair)));
  const checks = new Map((b.pairs || []).map(row => [key(row.strategy, row.symbol), row]));
  const holdings = new Set((b.performance || []).flatMap(row => row.holdings.map(h => key(row.strategy, h.symbol))));
  const plan = new Map(preset.map(pair => [key(...pair), pair]));
  const entryKeys = new Set(plan.keys());
  for (const id of holdings) {
    if (!plan.has(id)) plan.set(id, id.split('/'));
  }
  const rows = [...plan].map(([id, [strategy, symbol]]) => {
    const check = checks.get(id), inScope = entryKeys.has(id);
    const current = check && Date.parse(check.time) === Date.parse(b.market?.timestamp);
    const canReport = effective === 'active' || effective === 'exits' && current;
    const state = canReport && current ? check.state : canReport && holdings.has(id) ? 'holding' :
      canReport ? 'pending' : effective;
    const detail = canReport && current ? check.detail : holdings.has(id) && !b.running ? 'Open paper position' :
      effective === 'offline' ? 'Included in the next start with these settings' :
      effective === 'late' ? 'Last check is over 90 seconds old' :
      gate.detail || (canReport ? 'Waiting for an evaluation' : b.message);
    const actual = canReport && current ? check.allocation : null;
    const buyOrder = state === 'order' && Boolean(actual?.from_signal);
    const zero = !inScope || holdings.has(id) && !buyOrder || state === 'order' && !buyOrder ||
      ['blocked', 'recorded', 'closed', 'orders', 'exits', 'stopping', 'error', 'late', 'retrying', 'rejected'].includes(state);
    const amount = zero ? 0 : actual?.budget ?? draftOrder(b, preview, strategy, symbol);
    const label = zero ? 'new buy at this check' : buyOrder ? 'submitted' :
      actual?.from_signal ? 'sized at signal' : preview.sample && !actual ? 'example' : 'before a signal';
    const sizing = sizingBar(amount, preview.pool, label, actual
      ? `${usd.format(actual.remaining)} shared room · ${usd.format(actual.ticker_room)} ticker room${actual.risk_cap == null ? '' : ` · ${usd.format(actual.risk_cap)} risk cap`}`
      : 'Before stop risk and other pending buys');
    return {strategy, symbol, state, detail, sizing, time: check?.time,
      scope: !inScope ? 'Existing position only' : stagedKeys.has(id) ? 'Research selection' : 'Default basket'};
  });
  const strategies = [...new Set(rows.map(row => row.strategy))];
  const stocks = [...new Set(rows.map(row => row.symbol))].sort();
  const plannedStrategies = new Set(preset.map(([strategy]) => strategy));
  $('#worker-online-count').textContent = b.running && b.heartbeat && !b.stopping && !late && effective !== 'retrying' ? plannedStrategies.size : '0';
  $('#worker-scope-count').textContent = new Set(preset.map(([, symbol]) => symbol)).size;
  $('#worker-signal-count').textContent = rows.filter(row => row.state === 'signal').length;
  const liveMarket = b.running && !late && b.market && Date.now() - Date.parse(b.market.timestamp) < 90000;
  const market = liveMarket ? b.market : b.scheduled_market;
  $('#worker-market-state').textContent = market ? `${market.is_open ? 'Open' : 'Closed'}${liveMarket ? '' : ' · scheduled'}` : '—';
  const marketChange = market?.is_open ? market.next_close : market?.next_open;
  $('#worker-market-next').textContent = marketChange ? `${market.is_open ? 'Closes' : 'Opens'} ${workerTime(marketChange)} Helsinki` : '';
  const availableStrategies = [...new Set([...strategies, ...b.default_strategies, 'buy_hold'])];
  $('#worker-strategy-status').innerHTML = availableStrategies.map(strategy => {
    const pairs = rows.filter(row => row.strategy === strategy);
    const scope = pairs.filter(row => row.scope !== 'Existing position only').map(row => row.symbol).join(', ');
    const awaiting = pairs.filter(row => row.state === 'signal').length;
    return `<tr><th scope="row">${esc(workerName(strategy))}</th>
      <td>${workerPill(scope ? effective : !pairs.length ? 'unselected' : b.running ? 'disabled' : effective)}
      ${awaiting ? `<small>${awaiting} waiting for signal</small>` : ''}</td>
      <td>${usd.format(b.budget_rules?.strategy_limits?.[strategy] ?? 0)}</td>
      <td>${esc(scope || '—')}</td><td>${esc(b.budget_rules?.exit_only?.includes(strategy) ? 'Existing positions only' : paperEntryTiming(strategy))}</td></tr>`;
  }).join('') || '<tr><td colspan="5">No strategies selected for new entries.</td></tr>';
  workerFilterOptions('#worker-filter-stock', stocks.map(symbol => [symbol, symbol]), 'All stocks');
  workerFilterOptions('#worker-filter-strategy', strategies.map(id => [id, workerName(id)]), 'All strategies');
  workerFilterOptions('#worker-filter-state', [...new Set(rows.map(row => row.state))].map(s => [s, (workerStates[s] || workerStates.unknown)[0]]), 'All statuses');
  renderWorkerStocks(rows);
}

for (const id of ['worker-filter-stock', 'worker-filter-strategy', 'worker-filter-state', 'basket-include-research',
  'basket-research-only']) {
  $('#' + id).addEventListener('change', () => renderWorkerOverview(workerOverview));
}
$('#worker-show-controls').onclick = () => $('#worker-session-controls').focus();
function renderPerformance(rows) {
  const tr = (cells, profits = {}) => '<tr>' + cells.map((v, i) => {
    const tone = profits[i] ? (profits[i] > 0 ? 'up' : 'down') : '';
    return `<td class="${tone}">${esc(v)}</td>`;
  }).join('') + '</tr>';
  $('#strategy-performance').innerHTML = rows.map(r => tr([strategyUsageLabel(r.strategy, r.name), num(r.realized), num(r.unrealized),
    num(r.fees), num(r.net)], {1:r.realized, 2:r.unrealized, 4:r.net})).join('');
  $('#strategy-holdings').innerHTML = rows.flatMap(r => r.holdings.map(h => {
    const minutes = Math.max(0, Math.floor((Date.now() - Date.parse(h.opened)) / 60000));
    const held = h.opened ? Math.floor(minutes / 1440) + 'd ' + Math.floor(minutes / 60) % 24 +
      'h ' + minutes % 60 + 'm' : 'Since ' + h.day;
    const stamp = h.mark ? new Date(h.mark.t).toLocaleString('en-GB', {timeZone:'Europe/Helsinki'}) : 'No valid quote after entry';
    const stale = h.mark && Date.now() - Date.parse(h.mark.t) > 60000;
    return tr([strategyUsageLabel(r.strategy, r.name), h.symbol, h.qty, num(h.entry), num(h.mark?.bp), stamp + (stale ? ' · stale' : ''),
      held, num(h.pnl)], {7:h.pnl});
  })).join('') || '<tr><td colspan="8">No open worker holdings.</td></tr>';
}
function updateWorkerControls() {
  const running = workerOverview?.running;
  const locked = boot?.paper_enabled !== true;
  $('#basket-reserve').disabled = locked || workerCommandBusy || Boolean(running);
  $('#basket-include-research').disabled = locked;
  $('#basket-start').disabled = locked || workerCommandBusy || running !== false;
  $('#basket-start').textContent = locked ? 'Trading disabled on this PC' : 'Start automatic paper trading';
  $('#basket-stop').disabled = workerCommandBusy || !running || workerOverview.stopping;
}

let recoveryHealthNext = 0, recoveryHealthLoading = false;
async function recoveryHealth() {
  if (recoveryHealthLoading || Date.now() < recoveryHealthNext) return;
  recoveryHealthLoading = true;
  recoveryHealthNext = Date.now() + 30000;
  const warnings = $('#recovery-warnings');
  const warn = message => {
    const p = document.createElement('p');
    p.textContent = message;
    warnings.append(p);
  };
  try {
    const data = await api('paper-basket/insider-health');
    const last = data.success, scan = data.latest;
    const errors = Object.entries(scan?.errors || {});
    warnings.replaceChildren();
    $('#recovery-success').textContent = last ?
      workerTime(last.completed) + (last.legacy ? ' (start)' : '') : 'No successful scan recorded';
    $('#recovery-coverage').textContent = scan ? scan.covered + ' / ' + scan.total + ' symbols' : 'No scan recorded';
    $('#recovery-errors').textContent = scan ? (scan.issue ? 'Scan failed' : String(errors.length)) : '—';
    if (data.configured === false) warn('Check SEC_USER_AGENT in the local .env file.');
    if (data.scan_issue) warn(data.scan_issue);
    if (data.window_issue) warn(data.window_issue);
    if (scan?.issue || errors.length) {
      const details = errors.slice(0, 6).map(([ticker, reason]) => ticker + ' (' + reason + ')');
      if (errors.length > 6) details.push('and ' + (errors.length - 6) + ' more');
      warn('Latest scan · ' + workerTime(scan.completed) + ' Helsinki · ' + (scan.issue || details.join(', ')));
    }
    for (const missed of data.missed || []) {
      const reason = missed.first_check ? 'First recorded check after 09:31 New York was ' +
        workerTime(missed.first_check) + ' Helsinki.' : 'No worker check recorded during the entry window.';
      warn('Missed insider window · ' + missed.day + ' · ' + missed.ticker + ' · ' +
        workerName(missed.strategy) + ' · Cutoff ' + workerTime(missed.cutoff) + ' Helsinki. ' + reason +
        ' No buy order recorded.');
    }
  } catch {
    for (const id of ['success', 'coverage', 'errors']) $('#recovery-' + id).textContent = '—';
    warnings.replaceChildren();
    warn('SEC scan and missed window history unavailable. Retrying…');
  } finally {
    recoveryHealthLoading = false;
  }
}

function renderRecovery(b) {
  const box = $('#recovery-panel'), x = b.insiders;
  if (!box) return;
  box.hidden = !x?.enabled;
  if (box.hidden) return;
  const plan = x.plan || {}, positions = Object.values(x.positions || {});
  void recoveryHealth();
  const cost = positions.reduce((v, p) => v + p.cost, 0);
  const free = Math.max(0, Math.min(x.cap - cost, b.account?.available ?? x.cap));
  $('#recovery-stamp').textContent = x.scanning ? 'Checking SEC filings' :
    plan.entry ? 'Paper · ' + plan.entry : 'Waiting for a dated plan';
  $('#recovery-state').textContent = [
    x.issue, plan.generated && (plan.coverage + ' symbols checked · ' + workerTime(plan.generated) + ' Helsinki'),
    usd.format(cost) + ' of ' + usd.format(x.cap) + ' shared with mean reversion',
    usd.format(free) + ' before pending orders · ' + positions.length + ' of 3 places used',
    'Only a fading Pullback can be sold for Recovery'
  ].filter(Boolean).join(' · ');
  $('#recovery-positions').textContent = positions.map(p =>
    p.ticker + ' · ' + workerName(p.strategy) + ' · ' + usd.format(p.cost) +
    (p.exit ? ' · exit ' + p.exit + ' · ' + p.sessions_left + ' sessions left' : '') + (p.replaceable ? ' · eligible for replacement' : '')
  ).concat((x.picks || []).filter(p=>p.replaces).map(p=>p.ticker+' queued after sale of '+p.replaces)).join('  |  ');
  const events = $('#recovery-events');
  events.replaceChildren();
  for (const p of plan.candidates || []) {
    const row = events.insertRow();
    const values = [p.ticker, p.filed, usd.format(p.value),
      p.relative20 == null ? '—' : pct(p.relative20),
      p.available ? p.red + ' of ' + p.available : '—',
      p.strategy ? x.names[p.strategy] : p.reason];
    for (const text of values) row.insertCell().textContent = text;
  }
  if (!events.rows.length) {
    const cell = events.insertRow().insertCell();
    cell.colSpan = 6;
    cell.textContent = plan.entry ? 'No qualifying direct purchases for this session.' : 'Waiting for completed data.';
  }
  const shadow = x.shadow || {};
  $('#recovery-asof').textContent = shadow.asof ?
    'Through ' + shadow.asof + ' · ' + shadow.sessions + ' completed sessions · $900 per insider simulation · no broker orders. Includes modeled costs and open positions.' +
    (shadow.gaps?.length ? ' Restarted ' + shadow.start + ' after a data gap.' : '') :
    'Waiting for the first simulation snapshot.';
  const models = $('#recovery-models');
  models.replaceChildren();
  const baseline = shadow.rows?.find(r => r.mode === 'hold');
  for (const r of shadow.rows || []) {
    const item = document.createElement('div'), label = document.createElement('strong');
    label.textContent = r.name;
    item.append(label, document.createTextNode(usd.format(r.net)+' net · '+usd.format(r.drawdown)+' drawdown'),
      document.createTextNode(r.open+' open · '+r.trades+' closed'));
    if (baseline && ['selective','aggressive'].includes(r.mode)) {
      item.append(document.createTextNode(usd.format(r.net-baseline.net)+' vs no switching'));
    }
    models.append(item);
  }
}

async function refreshBasket() {
  const b = await api('paper-basket');
  if (typeof weeklyObservation !== 'undefined') void weeklyObservation.refresh(b);
  else if ($('#wo-state')) $('#wo-state').textContent = 'Restart QuantLab when safe to load observation support.';
  workerOverview = b;
  renderRecovery(b);
  renderPerformance(b.performance || []);
  if (typeof workerReports !== 'undefined') workerReports.holdings(b);
  else $('#wr-stocks').textContent = 'Restart QuantLab to load the holdings summary.';
  if (b.running) $('#basket-reserve').value = b.reserve;
  updateWorkerControls();
  renderWorkerOverview(b);
  const age = b.heartbeat ? Math.max(0, Math.floor((Date.now()-Date.parse(b.heartbeat))/1000)) : null;
  const late = b.running && age !== null && age > 90;
  const gate = b.entry_gate?.state;
  const state = b.running
    ? (b.stopping ? 'STOPPING' : gate === 'retrying' ? 'RECONNECTING TO ALPACA'
      : gate === 'rejected' ? 'ORDER REJECTED' : late ? 'CHECK OVERDUE' : age === null ? 'STARTING' : 'RUNNING')
    : 'STOPPED';
  const status = $('#basket-status');
  const monthly = b.monthly_strategy;
  const weekly = b.weekly;
  const weeklyBox = $('#weekly-basket-status');
  if (weeklyBox) {
    weeklyBox.replaceChildren();
    if (weekly?.enabled) {
      const {plan, names, issue} = weekly;
      const lines = [
        weekly.entry_minutes
          ? `Weekly paper baskets · First ${weekly.entry_minutes} minutes of the first session · Ask within ±${pct(weekly.max_open_move)} of the 09:30 IEX open`
          : 'Weekly paper baskets · First five minutes · Restart QuantLab to load updated rules',
        plan.entry ? 'Entry date ' + plan.entry + ' · Signals from ' + plan.signal : 'Waiting for weekly selection',
        plan.adaptive && ('Four-week selection · ' + (plan.adaptive.choice === 'vote' ? 'Peer and leader voting' : 'Pairs held to week-end')),
        ...Object.entries(names).map(([id, name]) =>
          name + ' · ' + usd.format(b.budget_rules.slot_limits[id]) + ' per stock · ' + (plan.picks?.[id]?.join(', ') || 'No selections')),
        issue
      ];
      for (const text of lines.filter(Boolean)) {
        const row = document.createElement('div');
        row.textContent = text;
        weeklyBox.append(row);
      }
    }
  }
  $('#monthly-basket-status').textContent = monthly?.enabled
    ? 'Range Leaders · First session each month · Up to 10 stocks · 1% of equity per stock, capped at $100. ' +
      (monthly.symbols.length ? 'Selected ' + monthly.symbols.join(', ') : 'Waiting for monthly selection.')
    : '';
  status.className = ['error', 'retrying', 'rejected'].includes(gate) || late ? 'down'
    : state === 'RUNNING' ? 'up' : 'muted';
  const message = b.message === 'Stopped' || b.stopping ? '' : ' · ' + b.message;
  status.textContent = (state === 'STOPPED' && gate === 'error' ? b.message : state + message)
    + (age === null ? '' : ' · Last completed check ' + age + 's ago (' + workerTime(b.heartbeat) + ' Helsinki)');
  const total = b.recent_realized_pnl;
  $('#basket-orders-pnl').innerHTML = total == null ? 'No realized P/L on the recent orders.'
    : `Realized P/L on recent orders before fees · <strong class="${total < 0 ? 'down' : total > 0 ? 'up' : ''}">${usd.format(total)}</strong>`;
  const expanded = new Set([...$('#basket-orders').querySelectorAll('details[open]')].map(d => d.dataset.order));
  $('#basket-orders').innerHTML = b.orders.map(o => {
    const timestamp = o.executed_at || o.observed_at;
    const time = timestamp ? new Date(timestamp).toLocaleString('en-GB', {timeZone: 'Europe/Helsinki'}) : '—';
    const fillValue = Number(o.qty) * Number(o.avg);
    const fillText = Number(o.qty) > 0 && Number(o.avg) > 0 && Number.isFinite(fillValue)
      ? usd.format(fillValue) + (o.side === 'sell' ? ' received' : ' spent') : '—';
    const pnl = o.realized_pnl;
    const issue = o.issue && o.issue !== 'rejected' ? `<small class="down">${esc(o.issue)}${o.status === 'intent' ? ' · ' + esc(o.cid) : ''}</small>` : '';
    const why = issue + (o.evidence ? `<details data-order="${esc(o.cid)}" ${expanded.has(o.cid) ? 'open' : ''}><summary>${esc(o.reason)}</summary><dl>${Object.entries(o.evidence).map(([k,v]) =>
      '<dt>'+esc(k.replaceAll('_',' '))+'</dt><dd>'+esc(typeof v === 'object' && v !== null ? JSON.stringify(v) : v ?? '—')+'</dd>').join('')}</dl></details>` : esc(o.reason));
    const orderStatus = o.status === 'intent' ? 'Awaiting Alpaca confirmation' : o.status === 'prepared' ? 'Local intent' : o.status.replaceAll('_', ' ');
    const cells = [workerName(o.strategy), o.symbol, o.side, orderStatus, o.qty, o.avg].map(v => `<td>${esc(v)}</td>`).join('');
    return `<tr><td>${esc(o.day)}</td><td>${esc(time)}${!o.executed_at && timestamp ? '<small>Observed by worker</small>' : ''}</td>
      ${cells}<td class="number">${fillText}</td><td class="number ${pnl < 0 ? 'down' : pnl > 0 ? 'up' : ''}">${pnl == null ? '—' : usd.format(pnl)}</td><td>${why}</td></tr>`;
  }).join('') || '<tr><td colspan="11">No paper orders recorded yet.</td></tr>';
}
for (const action of ['start','stop']) $('#basket-'+action).onclick = async () => {
  if (workerCommandBusy || (action === 'start' && boot?.paper_enabled !== true)) return;
  const reserve = $('#basket-reserve');
  if (action === 'start' && !reserve.reportValidity()) return;
  const status = $('#worker-command-status');
  workerCommandBusy = true;
  updateWorkerControls();
  status.className = 'muted';
  status.textContent = action === 'start' ? 'Requesting Worker start…' : 'Checking for open positions or orders…';
  try {
    if (action === 'start' && $('#basket-include-research').checked) await dataromaPage.loadPaperEntries();
    if (action === 'stop') {
      let warnings;
      try { warnings = (await api('paper-basket/stop-check')).warnings; }
      catch { warnings = ['Could not verify market or order status.']; }
      if (warnings.length && !window.confirm(warnings.join('\n') + '\n\nStop automatic monitoring anyway?')) {
        status.textContent = '';
        return;
      }
    }
    await api('paper-basket', {action, reserve:Number(reserve.value),
      research_pairs: action === 'start' && $('#basket-include-research').checked ? dataromaPage.paperEntries() : [],
      research_only: action === 'start' && $('#basket-include-research').checked && $('#basket-research-only').checked});
    status.textContent = '';
    await refreshWorker(false);
  } catch (error) {
    status.className = 'down';
    status.textContent = `Worker ${action} request could not be verified. ${error.message}`;
  } finally {
    workerCommandBusy = false;
    updateWorkerControls();
  }
};
function showFactorComparison(report) {
  $('#factor-status').textContent = report ? report.start + ' to ' + report.end + ' · ' +
    report.paired_entries + ' matched entries · includes open positions at last modeled bid' : 'No saved replay yet.';
  $('#factor-results').innerHTML = (report?.rows || []).map(r => '<tr>' + [r.rule, num(r.net),
    num(r.fees), pct(r.drawdown), num(r.mean_hours,1), r.trades.length,
    r.open.map(p => p.symbol + ' ' + num(p.pnl)).join(', ') || 'None'].map(v => '<td>'+esc(v)+'</td>').join('') + '</tr>').join('');
}
$('#factor-run').onclick = async () => {
  $('#factor-run').disabled = true;
  $('#factor-status').textContent = 'Loading price history and replaying both portfolios…';
  try { showFactorComparison(await api('factor-comparison', {})); }
  catch (error) { $('#factor-status').textContent = 'Replay failed · ' + error.message; }
  finally { $('#factor-run').disabled = false; }
};
async function refreshWorker(loadForm) {
  try { await refreshBasket(); } catch (error) {
    workerOverview = null;
    $('#wr-stocks').textContent = 'Holdings unavailable. Retrying…';
    $('#wr-open-total').replaceChildren();
    renderWorkerOverview(null);
    updateWorkerControls();
    $('#basket-status').textContent = 'Local dashboard could not read Worker status. Retrying…';
    $('#basket-status').className = 'down';
    throw error;
  }
  if (loadForm && !$('#factor-run').disabled) showFactorComparison(await api('factor-comparison'));
}
async function refreshObservation(loadForm) {
  const w = await api('worker');
  if (loadForm) {
    $('#worker-symbols').value = w.rows.map(r => r.symbol).join(', ');
    $('#worker-feed').value = w.feed;
    $('#worker-start').value = w.start || new Date().toLocaleDateString('en-CA', {timeZone:'America/New_York'});
  }
  $('#worker-state').textContent = (w.running ? 'Active' : 'Stopped') + ' · ' + w.message;
  $('#worker-save').disabled = w.running;
  $$('[data-worker]').forEach(b => b.disabled = b.dataset.worker === 'stop'
    ? !w.running : boot?.paper_enabled !== true || w.running || !w.rows.length);
  $('#worker-rows').innerHTML = w.rows.map(r => `<tr><td>${esc(r.symbol)}</td><td>${esc(r.bar?.bar_end || '—')}</td><td>${esc(r.bar?.outcome || 'Awaiting bars')}</td><td>${r.signal ? esc(JSON.parse(r.signal.signal).reason) + ' · ' + esc(r.signal.bar_end) : '—'}</td></tr>`).join('');
}
$('#worker-form').onsubmit = e => {
  e.preventDefault();
  safely(async () => {
    await api('worker', {action:'configure', symbols:$('#worker-symbols').value, start:$('#worker-start').value, feed:$('#worker-feed').value});
    await refreshObservation(true);
  });
};
async function refreshResearchStatus() {
  const task = await api('research-refresh');
  const button = $('#research-refresh');
  button.disabled = ['queued', 'running'].includes(task?.status);
  const progress = task?.progress;
  $('#research-refresh-status').textContent = !task ? '' : task.status === 'failed'
    ? task.error : task.status === 'complete' ? 'Research refresh finished.'
      : `Refreshing research sources · ${progress.processed} of ${progress.total} finished`;
  $('#research-refresh-results').replaceChildren(...(task?.result || []).map(result => {
    const item = document.createElement('li');
    item.textContent = `${result.source} · ${result.status}`;
    return item;
  }));
}

$('#research-refresh').onclick = async () => {
  const button = $('#research-refresh');
  button.disabled = true;
  try {
    await api('research-refresh', {});
    await refreshResearchStatus();
  } catch (error) {
    $('#research-refresh-status').textContent = error.message;
    button.disabled = false;
  }
};

$$('[data-worker]').forEach(b => b.onclick = () => safely(async () => {
  await api('worker', {action:b.dataset.worker});
  await refreshObservation(false);
}));

async function poll() {
  if (pollBusy || $('#dashboard-closed').open) return;
  pollBusy = true;
  try {
    if (activeTab === 'worker') await refreshWorker(false).catch(() => {});
    try { await refreshWorkerAlerts(); }
    catch { $('#worker-alert-status').textContent = 'Alert connection interrupted. Retrying…'; }
    const tasks = await api('tasks');
    const before = boot.datasets.length;
    await refreshBoot();
    if (activeTab === 'experiments' || runs.some(r => ['running', 'queued'].includes(r.status))) await refreshRuns();
    if (activeTab === 'worker') {
      if (Date.now() - lastDailyPoll >= 60000) await loadDailyReport();
      await dataromaPage.loadPaperEntries();
      await refreshResearchStatus();
    }
    if (activeTab === 'replay') await refreshObservation(false);
    if (activeTab === 'data') await refreshTasks();
    if (activeTab === 'research') await researchCatalog.updateJob();
    if (activeTab === 'dataroma') await dataromaPage.load();
    if (tasks.some(t => t.status === 'complete') && events.length === 0) await refreshInsiders();
    if (boot.datasets.length !== before) toast('Dataset ready')
  } catch {
    // The next poll retries the dashboard requests.
  } finally {
    pollBusy = false
  }
}
safely(async () => {
  await refreshBoot();
  selectStrategy('regression_trend');
  riskForm('#settings-fields', 'setting');
  $('#alpaca-form input[name=end]').value = new Date().toISOString().slice(0, 10);
  tab(location.hash.slice(1), false);
  safely(refreshWorkerAlerts);
  await refreshRuns();
  await refreshInsiders();
  setInterval(poll, 4000)
});

$('#trading212-demo').addEventListener('click', () => safely(() => readConnection('trading212-demo')));
