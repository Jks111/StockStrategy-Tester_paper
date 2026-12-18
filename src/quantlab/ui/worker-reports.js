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

  function periods(data, day) {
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
          `Open P/L moved from ${signed(v.opening_pnl)} to ${signed(v.closing_pnl)}. `}For positions already held, the total counts only the change from the last recorded bid before the update.</p>`;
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
