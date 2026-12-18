// Presentation only. The Worker ledger supplies fills, bid marks and period returns.
const workerReports = (() => {
  const tone = n => !Number.isFinite(n) || Math.abs(n) < 0.005 ? '' : n > 0 ? 'up' : 'down';
  const cash = n => Number.isFinite(n) ? usd.format(n) : '—';
  const shares = n => n.toLocaleString('en-US', {maximumFractionDigits:9});
  const count = (n, name) => `<b>${num(n, 0)}</b> ${name}${n === 1 ? '' : 's'}`;
  const signed = (n, percent = false) => {
    if (!Number.isFinite(n)) return '<span class="muted">Unavailable</span>';
    const color = tone(n);
    const value = color ? n : 0;
    const text = percent ? value.toFixed(2) + '%' : cash(value);
    return `<span class="${color}">${value > 0 ? '+' : ''}${text}</span>`;
  };
  const dateLabel = day => new Date(day + 'T12:00:00Z').toLocaleDateString('en-GB', {
    timeZone:'Europe/Helsinki', day:'numeric', month:'short', year:'numeric',
  });
  const metric = (label, text) => `<div><span>${label}</span><strong>${text}</strong></div>`;
  const metrics = items => `<div class="wr-metrics">${items.join('')}</div>`;

  function holdings(basket) {
    const stocks = new Map();
    const decisions = new Map(basket.pairs.map(row => [row.strategy + '/' + row.symbol, row.detail]));
    for (const strategy of basket.performance) {
      for (const h of strategy.holdings) {
        const stock = stocks.get(h.symbol) || {
          symbol:h.symbol, qty:0, cost:0, pnl:0, mark:h.mark, details:new Set()
        };
        stock.qty += Number(h.qty);
        stock.cost += Number(h.qty) * h.entry;
        if (h.pnl == null || !h.mark) stock.mark = null;
        else stock.pnl += h.pnl;
        const detail = decisions.get(strategy.strategy + '/' + h.symbol);
        stock.details.add(detail || strategy.name);
        stocks.set(h.symbol, stock);
      }
    }
    const rows = [...stocks.values()].sort((a,b) => Math.abs(b.pnl) - Math.abs(a.pnl));
    const total = rows.every(s => s.mark) ? rows.reduce((sum,s) => sum + s.pnl, 0) : null;
    $('#wr-open-total').innerHTML = rows.length ? `${rows.length} ${rows.length === 1 ? 'stock' : 'stocks'} · Open P/L <strong>${signed(total)}</strong>` : '';
    const table = $('#wr-stocks');
    if (!rows.length) {
      table.textContent = 'No open positions in the Worker ledger.';
      return;
    }
    const html = `<div class="wr-stock-wrap"><table><thead><tr>
      <th>Stock</th><th>Open P/L</th><th>Return</th><th>Shares</th>
      <th>Avg. entry</th><th>Last bid</th><th>Value</th><th>Last decision or strategy</th>
      </tr></thead><tbody>${rows.map(s => {
        const pnl = s.mark ? s.pnl : null;
        const old = s.mark && Date.now() - Date.parse(s.mark.t) > 60000;
        const quote = s.mark ? (old ? 'Last saved · ' : '') + workerTime(s.mark.t) : 'No valid bid after fill';
        return `<tr><th scope="row">${esc(s.symbol)}</th><td><strong>${signed(pnl)}</strong></td>
          <td>${signed(s.mark && s.cost ? s.pnl / s.cost * 100 : null, true)}</td>
          <td>${shares(s.qty)}</td><td>${cash(s.cost / s.qty)}</td>
          <td>${cash(s.mark?.bp)}<small>${esc(quote)}</small></td>
          <td>${s.mark ? cash(s.qty * s.mark.bp) : '—'}</td>
          <td>${[...s.details].map(esc).join('<br>')}</td></tr>`;
      }).join('')}</tbody></table></div>
      <p class="wr-note">Worker positions combined by stock · Open P/L since purchase, before fees · IEX bids in Helsinki time</p>`;
    if (table.innerHTML !== html) {
      const scroller = table.firstElementChild;
      const left = scroller?.scrollLeft || 0, top = scroller?.scrollTop || 0;
      table.innerHTML = html;
      table.firstElementChild.scrollTo(left, top);
    }
  }

  function breakdown(row, label) {
    const profit = row.realized == null ? null : row.realized - row.fees;
    return metrics([
      metric(label, signed(row.net)),
      metric('Realized after fees', signed(profit)),
      metric('Change in open P/L', signed(row.open_change)),
      metric('Estimated fees', cash(row.fees)),
    ]);
  }

  function quoteNote(row) {
    const dates = values => [values[0], values.at(-1)].filter((d,i,a) => d && a.indexOf(d) === i).map(dateLabel).join(' – ');
    if (row.net == null) return 'Total unavailable because a recorded bid or cost basis is missing.';
    const start = row.opening_dates.length ? 'Opening bids from ' + dates(row.opening_dates) : 'No opening positions';
    const end = row.closing_dates.length ? 'Last bids from ' + dates(row.closing_dates) : 'No closing positions';
    return start + ' · ' + end;
  }

  function daily(report, week) {
    const s = report.summary;
    const row = week?.days.find(r => r.start === report.day);
    const matches = row && row.buys === s.buys && row.sells === s.sells &&
      row.realized === s.realized && row.fees === s.fees;
    const open = new Set(report.holdings.map(h => h.symbol)).size;
    $('#worker-daily-summary').innerHTML = (matches ? breakdown(row, 'Day gain / loss') :
      metrics([metric('Realized after fees', signed(s.net)), metric('Estimated fees', cash(s.fees))])) +
      `<p class="wr-note">${matches ? quoteNote(row) : 'Saved fills only. Refresh reports to update the daily snapshot.'}</p>
       <p class="wr-counts">${count(s.signals,'signal')} · ${count(s.submitted,'order')} submitted · ${count(s.buys,'buy fill')} · ${count(s.sells,'sell fill')} · ${count(open,'stock')} held at cutoff</p>`;
    const groups = new Map();
    for (const fill of report.fills) {
      const key = fill.side + '/' + fill.symbol;
      const group = groups.get(key) || {side:fill.side, symbol:fill.symbol, qty:0, value:0, pnl:0, reasons:new Set()};
      group.qty += Number(fill.quantity);
      group.value += fill.value;
      group.pnl = group.pnl == null || fill.realized == null ? null : group.pnl + fill.realized;
      group.reasons.add(fill.reason);
      groups.set(key, group);
    }
    const trades = [...groups.values()].map(g => {
      const sold = g.side === 'sell';
      return `<div class="wr-trade"><strong><span class="${sold ? 'wr-sold' : 'wr-bought'}">${sold ? 'Sold' : 'Bought'}</span> ${esc(g.symbol)}</strong>
        <span>${shares(g.qty)} ${g.qty === 1 ? 'share' : 'shares'} at ${cash(g.value / g.qty)} avg.</span>
        <span>${sold ? signed(g.pnl) + ' before fees' : cash(g.value) + ' invested'}</span>
        <small>${[...g.reasons].map(esc).join(' · ')}</small></div>`;
    });
    const common = report.decisions[0];
    $('#wr-day-trades').innerHTML = trades.join('') || `<p>No confirmed fills. ${common ?
      'Most frequent decision · ' + esc(common[0]) + ' (' + count(common[1], 'check') + ')' : 'No stock decisions recorded.'}</p>`;
  }

  let chartObserver, selectedDay;
  function comparison(version) {
    chartObserver?.disconnect();
    const history = version?.history;
    const panel = $('#wr-comparison');
    panel.hidden = !history?.length;
    if (panel.hidden) return;

    const plot = $('#wr-plot'), svg = plot.querySelector('svg');
    const first = history[0], last = history.length - 1;
    const keys = ['spy', 'worker'];
    const values = history.flatMap(p => [p.worker, p.spy]).filter(Number.isFinite);
    const low = Math.min(0, ...values), high = Math.max(0, ...values);
    const target = Math.max(0.01, (high - low) / 4);
    const unit = 10 ** Math.floor(Math.log10(target));
    const step = [1, 2, 5, 10].find(n => n * unit >= target) * unit;
    const bottom = low === high ? -1 : Math.floor(low / step);
    const top = low === high ? 1 : Math.ceil(high / step);
    const tick = n => n.toLocaleString('en-US', {style:'currency', currency:'USD',
      minimumFractionDigits:0, maximumFractionDigits:2});
    const left = Math.max(tick(bottom * step).length, tick(top * step).length) * 8 + 14;
    const y = n => 18 + (top - n / step) * 190 / (top - bottom);
    let spacing;
    const x = i => left + spacing * i;
    plot.setAttribute('aria-valuemax', last);

    function inspect(index) {
      const point = history[index];
      const label = point.day ? dateLabel(point.day) : 'Start · ' + dateLabel(version.start);
      const gap = point.worker == null || point.spy == null ? null : point.worker - point.spy;
      const series = (name, key) => {
        const n = point[key];
        const percent = n == null ? '' : signed(100 * n / version.capital, true);
        return `<div><span class="wr-${key}">${name}</span> <strong>${signed(n)}</strong> ${percent}</div>`;
      };
      $('#wr-chart-date').textContent = label;
      const legend = $('#wr-legend');
      legend.innerHTML = series('Worker', 'worker') + series('SPY', 'spy') +
        `<div>Worker minus SPY <strong>${signed(gap)}</strong></div>`;
      $('#wr-basis').textContent = first.spy == null
        ? 'SPY comparison unavailable. No opening SPY bid was recorded before the update.'
        : `SPY starts with ${cash(version.capital)} at ${cash(first.spy_price)} per share (${dateLabel(first.spy_asof)}). ` +
          (index && point.spy_price != null ? `Selected bid ${cash(point.spy_price)} (${dateLabel(point.spy_asof)}). ` : '') +
          'Last saved bids carry forward. SPY excludes dividends and fees. Worker includes estimated fees.';
      plot.setAttribute('aria-valuenow', index);
      plot.setAttribute('aria-valuetext', label + '. ' + [...legend.children].map(c => c.textContent).join('. '));
      svg.querySelector('g').innerHTML = `<path stroke="#92949b" stroke-dasharray="3 4" d="M${x(index)} 12 V214"/>` +
        keys.map(k => point[k] == null ? '' :
          `<circle class="wr-${k}" cx="${x(index)}" cy="${y(point[k])}" r="5" stroke="var(--surface)" stroke-width="2"/>`).join('');
    }

    function draw() {
      const width = plot.clientWidth;
      if (width <= left + 12) return;
      spacing = (width - left - 12) / last;
      let html = '';
      for (let i = bottom; i <= top; i++) {
        const py = y(i * step);
        html += `<text x="${left - 10}" y="${py + 4}" text-anchor="end">${tick(i * step)}</text>
          <path stroke="${i === 0 ? '#757780' : 'var(--line)'}" d="M${left} ${py} H${width - 12}"/>`;
      }
      // Round dates to actual points without crowding two adjacent labels on phones.
      const stride = Math.ceil(88 / spacing);
      const ticks = Math.max(1, Math.floor(last / stride));
      for (let i = 0; i <= ticks; i++) {
        const index = Math.round(i * last / ticks);
        const anchor = i === ticks ? 'end' : i ? 'middle' : 'start';
        const label = index ? dateLabel(history[index].day).slice(0, -5) : 'Start';
        html += `<text x="${x(index)}" y="238" text-anchor="${anchor}">${label}</text>`;
      }
      for (const key of keys) {
        let path = '', dots = '';
        history.forEach((point, i) => {
          if (point[key] == null) return;
          const move = history[i - 1]?.[key] == null;
          path += `${move ? 'M' : 'L'}${x(i)} ${y(point[key])}`;
          if (last <= 35 || move || history[i + 1]?.[key] == null)
            dots += `<circle class="wr-${key}" cx="${x(i)}" cy="${y(point[key])}" r="3"/>`;
        });
        html += `<path class="wr-${key}" d="${path}"/>${dots}`;
      }
      svg.innerHTML = html + '<g></g>';
      const index = history.findIndex(p => p.day === selectedDay);
      inspect(index < 0 ? last : index);
    }

    function select(i) {
      const index = Math.max(0, Math.min(last, i));
      if (!spacing || plot.getAttribute('aria-valuenow') === String(index)) return;
      selectedDay = index === last ? undefined : history[index].day;
      inspect(index);
    }
    plot.onpointermove = plot.onpointerdown = event => {
      const px = event.clientX - plot.getBoundingClientRect().left;
      select(Math.round((px - left) / spacing));
    };
    plot.onpointerleave = event => { if (event.pointerType === 'mouse') select(last); };
    plot.onkeydown = event => {
      const i = Number(plot.getAttribute('aria-valuenow'));
      const next = {ArrowLeft:i-1, ArrowDown:i-1, ArrowRight:i+1, ArrowUp:i+1, Home:0, End:last}[event.key];
      if (next == null) return;
      event.preventDefault();
      select(next);
    };
    chartObserver = new ResizeObserver(draw);
    chartObserver.observe(plot);
  }

  function periods(data, day) {
    comparison(data?.version);
    const version = $('#wr-version'), week = $('#wr-week');
    if (!data) {
      $('#wr-week-range').textContent = '';
      version.textContent = week.textContent = 'Results unavailable. Refresh reports or restart QuantLab if you just updated.';
      return;
    }
    const v = data.version, w = data.week;
    if (v) {
      version.innerHTML = `<div class="wr-context">All Worker strategies · ${dateLabel(v.start)} – ${dateLabel(v.end)} · ${cash(v.capital)} capital limit</div>
        ${breakdown(v, 'Total gain / loss')}
        <p class="wr-note">${v.net != null ? signed(100 * v.net / v.capital, true) + ' of the capital limit · ' : ''}${quoteNote(v)}</p>
        <p class="wr-note">${v.open_change == null ? '' :
          `Open P/L moved from ${signed(v.opening_pnl)} to ${signed(v.closing_pnl)}. `}For positions already held, the total counts only the change from the last recorded bid before the update.</p>
        ${v.history ? '' : '<p class="wr-note">Restart QuantLab to load the SPY comparison.</p>'}`;
    } else version.textContent = 'The selected account has no current version period yet.';
    $('#wr-week-range').textContent = dateLabel(w.start) + ' – ' + dateLabel(w.end) + ' · Helsinki';
    const scale = Math.max(...w.days.map(d => Math.abs(d.net || 0)), 0.01);
    week.innerHTML = breakdown(w, 'Week gain / loss') +
      `<p class="wr-note">${quoteNote(w)}</p><p class="wr-counts">${count(w.buys,'buy fill')} · ${count(w.sells,'sell fill')} · Select a day to read its report.</p>
      <div class="wr-days">${w.days.map((d,i) => {
        const dow = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][i];
        const action = d.buys || d.sells ? `${count(d.buys,'buy')} · ${count(d.sells,'sell')}` :
          d.closing_dates.includes(d.start) ? 'No fills' : 'No fills or new bids';
        const bar = d.net == null ? '' : `<i class="${tone(d.net)}" data-width="${50 * Math.abs(d.net) / scale}"></i>`;
        return `<button type="button" data-day="${d.start}" aria-pressed="${day === d.start}">
          <b>${dow} ${dateLabel(d.start).slice(0,-5)}</b><span>${action}</span>
          <span class="wr-track" aria-hidden="true">${bar}</span><strong>${signed(d.net)}</strong></button>`;
      }).join('')}</div>`;
    for (const bar of week.querySelectorAll('.wr-track i')) bar.style.width = bar.dataset.width + '%';
  }

  return {holdings, daily, periods};
})();
