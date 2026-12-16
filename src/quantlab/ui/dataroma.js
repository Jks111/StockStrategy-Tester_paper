'use strict';

const dataromaPage = (() => {
  const money = new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'});
  const get = id => document.getElementById(id);
  let starting = false, previous;
  let latest, paperStrategies = [], cohorts = [], selected, companyMarket, testing = false;
  let completedRefresh;
  let comparison, comparisonHasWinners, comparing = false;
  let strategyCohorts = [];
  let paperStrategyNames = {}, companyReport;
  const companyJobs = new Map();
  const queueKey = 'quantlab.dataroma.paper-entries';
  let savedEntries, stagingAvailable, stagedRenderSignature;
  const reportKey = 'quantlab.dataroma.last-backtest';
  const activation = 'In Worker, include the staged entry and start a Paper Worker session to activate the plan.';
  const paperRules = {
    buy_hold: ['Buy once when a fresh quote and the Worker budget permit.', 'Hold until you sell in Alpaca Paper.'],
    overnight: ['Look for a near-close entry with a fresh quote and available budget.', 'Sell in the next available regular session.'],
    overnight_weekend: ['Look for a near-close entry on Friday with a fresh quote and available budget.', 'Sell in the next available regular session.'],
    opening_ema: ['Look for an opening candle that closes above EMA 12.', 'Monitor the trailing stop and EMA momentum. Close by the session exit.'],
    mean_reversion: ['Look for a prior close at least two standard deviations below the 20-day mean.', 'Exit on mean recovery, a protective stop, or the holding limit.'],
    profit_target: ['Look for an opening entry using the prior daily bars.', 'Monitor the $5 gross profit target, protective stop, and holding limit.'],
    failed_breakdown: ['Look for a high-volume recovery above the prior half-hour low.', 'Monitor the setup’s stop and target. Close by the session exit.'],
    quiet_pullback: ['Look for a rebound after a low-volume pullback in a rising market.', 'Monitor the setup’s stop and target. Close by the session exit.'],
    compression_break: ['Look for a volume-backed breakout above a narrowing range.', 'Monitor the setup’s stop and target. Close by the session exit.'],
    opening_ema_trailing: ['Look for an opening candle that closes above EMA 12.', 'Monitor a 2% trailing distance and 5% profit target. Close by the session exit.'],
    opening_ema_atr_trailing: ['Look for an opening candle above EMA 12 and a spread within the Worker’s limit.', 'Monitor the volatility-scaled trailing stop and target. Close by the session exit.'],
    fast_dollar_exit: ['Look for an opening candle above EMA 12 and estimated costs within the Worker’s limit.', 'Monitor the trailing stop and net profit target, with a five-minute hold limit.'],
  };

  function localPaperEntries() {
    try {
      const entries = JSON.parse(localStorage.getItem(queueKey)) || [];
      return entries.filter(item => Object.hasOwn(boot.paper_strategy_names, item.strategy));
    }
    catch { return []; }
  }

  const paperEntries = () => savedEntries ?? localPaperEntries();

  async function loadPaperEntries() {
    try {
      const {entries} = await api('paper-basket/staged');
      stagingAvailable = true;
      savedEntries = entries;
      const local = localPaperEntries();
      if (local.length) {
        const merged = await api('paper-basket/staged', {action: 'add', entries: local});
        savedEntries = merged.entries;
        localStorage.removeItem(queueKey);
      }
    } catch (error) {
      if (error.status !== 404) throw error;
      stagingAvailable = false;
      savedEntries = undefined;
    } finally { reviewPaperEntries(); }
  }

  async function removeEntry(item) {
    if (stagingAvailable) {
      const {entries} = await api('paper-basket/staged', {action: 'remove', entries: [item]});
      savedEntries = entries;
    } else {
      const items = localPaperEntries().filter(entry => entry.symbol !== item.symbol || entry.strategy !== item.strategy);
      localStorage.setItem(queueKey, JSON.stringify(items));
    }
    reviewPaperEntries();
    refreshStageButtons();
  }

  function strategyName(id) {
    return paperStrategyNames[id] || boot?.strategies.find(item => item.id === id)?.name || id;
  }

  const usageLabel = id => strategyUsageLabel(id, strategyName(id));

  function usageText(id, element = document.createElement('span')) {
    element.dataset.dataromaStrategyUsage = id;
    element.textContent = usageLabel(id);
    return element;
  }

  function reviewPaperEntries() {
    const items = paperEntries();
    get('basket-research-status').textContent = items.length
      ? `${items.length} staged for a future Worker start${stagingAvailable === false ? ' · saved in this browser' : ''}`
      : 'No staged entries. Stage a stock from Insider buy ratings to see its plan here.';
    get('basket-research-options').hidden = !items.length;
    if (!items.length && get('basket-include-research').checked) {
      get('basket-include-research').checked = false;
      get('basket-include-research').onchange();
    }
    const signature = JSON.stringify(items);
    if (signature === stagedRenderSignature) return;
    stagedRenderSignature = signature;
    get('basket-research-list').replaceChildren(...items.map(item => {
      const li = document.createElement('li');
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = 'Remove';
      remove.onclick = () => safely(() => removeEntry(item));
      li.append(`${item.symbol} · `, usageText(item.strategy), ' ');
      if (item.backtest_id) {
        const source = document.createElement('a');
        source.textContent = 'Backtest report';
        source.href = `/api/stock-backtest-batches/${encodeURIComponent(item.backtest_id)}?format=json`;
        li.append(source, ' ');
      }
      li.append(remove);
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'Entry and exit plan';
      details.open = true;
      const sizing = document.createElement('div');
      sizing.className = 'worker-sizing';
      sizing.dataset.stagedSizing = item.strategy;
      sizing.dataset.stagedSymbol = item.symbol;
      details.append(summary, strategyPlan(item.strategy), sizing);
      li.append(details);
      return li;
    }));
    basketBudget();
  }

  function choice(id, values, preferred) {
    const field = get(id);
    if (JSON.stringify([...field.options].map(o => o.value)) === JSON.stringify(values)) {
      for (const option of field.options) option.textContent = usageLabel(option.value);
      return;
    }
    const value = field.value || preferred;
    field.replaceChildren(...values.map(item => new Option(usageLabel(item), item)));
    if (values.includes(value)) field.value = value;
  }

  function companyLink(company) {
    const link = document.createElement('a');
    link.href = company.source_url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = `${company.ticker} · ${company.company}`;
    return link;
  }

  function body(id, rows, rowCells, selectRow) {
    get(id).replaceChildren(...rows.map(row => {
      const tr = document.createElement('tr');
      for (const value of rowCells(row)) {
        const cell = document.createElement('td');
        if (value instanceof Node) cell.append(value);
        else cell.textContent = value;
        tr.append(cell);
      }
      if (selectRow) tr.onclick = event => {
        if (!event.target.closest('button, a')) selectRow(row);
      };
      return tr;
    }));
  }

  function render(snapshot) {
    if (!snapshot) return;
    get('dataroma-content').hidden = false;
    const observed = new Date(snapshot.last_checked_at_utc).toLocaleString('en-GB', {
      timeZone: 'Europe/Helsinki', dateStyle: 'medium', timeStyle: 'short',
    });
    get('dataroma-asof').textContent = `Checked ${observed} Helsinki`;
    const companies = new Map([...snapshot.latest, ...snapshot.three_months].map(row => [row.ticker, row]));
    const ratings = new Map(snapshot.ratings.map(row => [row.ticker, row]));
    const ordered = [...companies.values()].sort((a, b) => (ratings.get(b.ticker)?.score || 0) - (ratings.get(a.ticker)?.score || 0));
    body('dataroma-ratings', ordered, row => {
      const rating = ratings.get(row.ticker);
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = `${row.ticker} · ${row.company}`;
      button.onclick = () => openCompany(row, rating);
      return [button, rating ? `${rating.score}/10` : 'Unrated', rating?.rationale || '—'];
    }, row => openCompany(row, ratings.get(row.ticker)));
    body('dataroma-latest', snapshot.latest, row => [row.filed_date, companyLink(row), money.format(row.value_usd), money.format(row.price_usd)]);
    body('dataroma-quarter', snapshot.three_months, row => [companyLink(row), row.buy_count, money.format(row.value_usd)]);
  }

  const pctReturn = value => value == null ? 'Pending' : `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`;
  const pp = value => `${value >= 0 ? '+' : ''}${value.toFixed(2)} pp`;
  const selectedCohort = () => cohorts.find(row => row.id === get('dataroma-cohort').value);

  function renderForward() {
    const cohort = selectedCohort();
    body('dataroma-forward', cohort?.summary || [], row => {
      const display = group => `${pctReturn(group.mean_return)} · ${group.completed}/${group.enrolled} complete` +
        (group.completed ? ` · ${pp(group.mean_excess)} vs SPY` : '');
      const spread = row.high.mean_return != null && row.lower.mean_return != null
        ? pp(row.high.mean_return - row.lower.mean_return) : 'Pending';
      return [row.horizon, cohort.exits[String(row.horizon)], display(row.high), display(row.lower), spread];
    });
    if (cohort && !get('dataroma-measure').disabled) get('dataroma-forward-status').textContent =
      `${cohort.ratings.length} stocks · Entry ${cohort.entry_session} at the regular open · Split-adjusted price returns`;
  }

  async function loadForward() {
    const report = await api('dataroma/forward');
    cohorts = report.cohorts;
    const field = get('dataroma-cohort');
    const current = field.value;
    field.replaceChildren(...cohorts.map(row => new Option(`${row.entry_session} · ${row.ratings.length} stocks`, row.id)));
    if (cohorts.some(row => row.id === current)) field.value = current;
    renderForward();
  }

  function renderStrategyForward() {
    const status = get('dataroma-strategy-forward-status');
    const cohort = strategyCohorts.find(item => item.id === get('dataroma-strategy-cohort').value);
    const horizon = get('dataroma-strategy-horizon').value;
    get('dataroma-strategy-forward').hidden = !cohort;
    if (!cohort) { status.textContent = 'No strategy cohort registered.'; return; }
    const completed = cohort.pairs.filter(pair => pair.returns[horizon]).length;
    status.textContent = `Entry ${cohort.entry_session} · ${horizon}-session checkpoint ${cohort.exits[horizon]} · ${completed}/${cohort.pairs.length} measured · ${cohort.feed.toUpperCase()}`;
    body('dataroma-strategy-returns', cohort.pairs, pair => {
      const {symbol, winner, returns} = pair;
      const result = returns[horizon];
      return [symbol, usageText(winner.strategy, resultButton(winner.run_id, winner.name)),
        pctReturn(result?.strategy_return), pctReturn(result?.hold_return),
        result ? pp(result.strategy_return - result.hold_return) : '—',
        stageWinnerButton(symbol, winner.strategy, cohort.id, 'dataroma-strategy-forward-status')];
    });
  }

  async function loadStrategyForward(preferred) {
    const data = await api('dataroma/forward-strategies');
    strategyCohorts = data.cohorts;
    const field = get('dataroma-strategy-cohort');
    const current = preferred || field.value;
    field.replaceChildren(...strategyCohorts.map(row => new Option(`${row.entry_session} · ${row.id}`, row.id)));
    if (strategyCohorts.some(row => row.id === current)) field.value = current;
    if (comparison) {
      get('dataroma-track-winners').disabled = !comparisonHasWinners ||
        strategyCohorts.some(row => row.id === comparison.batch_id);
    }
    renderStrategyForward();
  }

  async function waitTask(id, update) {
    for (;;) {
      const task = await api(`tasks/${id}`);
      if (task.status === 'complete') return task.result;
      if (task.status === 'failed') throw Error(task.error);
      if (task.progress) update?.(task.progress);
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  }

  async function runBacktest(symbols) {
    if (testing || !symbols.length) return;
    const status = get('dataroma-backtest-status'), button = get('dataroma-backtest-all');
    const strategy = get('dataroma-backtest-strategy').value;
    if (!strategy) { status.textContent = 'Select a strategy first.'; return; }
    testing = button.disabled = true;
    status.textContent = 'Submitting to Stock backtest…';
    const reportLink = get('dataroma-backtest-report');
    reportLink.hidden = get('dataroma-backtest-wrap').hidden = true;
    try {
      const {task_id} = await api('recent-batch', {symbols, strategies: [strategy], mode: 'standard',
        period: get('dataroma-period').value, feed: get('dataroma-feed').value});
      const report = await waitTask(task_id, p => { status.textContent = `${p.processed} of ${p.total} tests processed…`; });
      renderBacktest(report);
      if (report.batch_id) localStorage.setItem(reportKey, report.batch_id);
    } catch (error) { status.textContent = error.message; }
    finally { testing = button.disabled = false; }
  }

  function renderBacktest(report) {
    get('dataroma-backtest-wrap').hidden = false;
    body('dataroma-backtest-results', report.outcomes, row => {
      let detail = row.message || row.status;
      if (row.run_id && row.status === 'complete') {
        detail = document.createElement('button');
        detail.type = 'button';
        detail.textContent = 'Open full result';
        detail.onclick = () => safely(() => showResult(row.run_id));
      }
      return [row.symbol, row.name, row.net_pnl == null ? '—' : money.format(row.net_pnl), row.trades ?? '—', detail];
    });
    if (report.batch_id) {
      const reportLink = get('dataroma-backtest-report');
      reportLink.href = `/api/stock-backtest-batches/${encodeURIComponent(report.batch_id)}?format=json`;
      reportLink.hidden = false;
    }
    get('dataroma-backtest-status').textContent = `${report.outcomes.filter(r => r.status === 'complete').length} completed · ${report.outcomes.length} tests · ${report.feed.toUpperCase()}`;
  }

  async function restoreBacktest() {
    const saved = localStorage.getItem(reportKey);
    if (!saved || testing || !get('dataroma-backtest-wrap').hidden) return;
    const report = await api(`stock-backtest-batches/${encodeURIComponent(saved)}`);
    if (!testing) renderBacktest(report);
  }

  function resultButton(runId, label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.onclick = () => safely(() => showResult(runId));
    return button;
  }

  async function stageEntry(item) {
    await loadPaperEntries();
    const items = paperEntries();
    const existing = items.find(row => row.symbol === item.symbol && row.strategy === item.strategy);
    if (existing) return {entry: existing, added: false};
    if (items.length >= 12) throw Error('Remove a staged entry before adding another.');
    let entry = {...item, staged_at_utc: new Date().toISOString()};
    if (stagingAvailable) {
      const {entries} = await api('paper-basket/staged', {action: 'add', entries: [entry]});
      savedEntries = entries;
      entry = entries.find(row => row.symbol === item.symbol && row.strategy === item.strategy) || entry;
    } else {
      localStorage.setItem(queueKey, JSON.stringify([...items, entry]));
    }
    reviewPaperEntries();
    refreshStageButtons();
    return {entry, added: true};
  }

  function strategyPlan(strategy) {
    const [buy, exit] = paperRules[strategy] || ['Wait for the strategy’s entry conditions.', 'Follow the strategy’s exit rules.'];
    const list = document.createElement('dl');
    list.className = 'dataroma-stage-plan';
    for (const [label, value] of [
      ['Entry window (New York)', paperEntryTiming(strategy)], ['Buy condition', buy], ['Exit plan', exit],
    ]) {
      const term = document.createElement('dt'), detail = document.createElement('dd');
      term.textContent = label;
      detail.textContent = value;
      list.append(term, detail);
    }
    return list;
  }

  function stageTitle({entry, added}) {
    return `${entry.symbol} · ${strategyName(entry.strategy)} ${added ? 'staged' : 'already staged'}`;
  }

  function renderStageNotice(result, market) {
    const notice = get('dataroma-stage-notice');
    const heading = document.createElement('strong');
    heading.textContent = stageTitle(result);
    const status = document.createElement('p');
    const stamp = result.entry.staged_at_utc;
    status.textContent = stamp ? `Saved ${workerTime(stamp)} Helsinki · Awaiting Worker activation` : 'Awaiting Worker activation';
    const next = document.createElement('p');
    next.textContent = activation;
    notice.classList.remove('dataroma-stage-error');
    notice.replaceChildren(heading, status, strategyPlan(result.entry.strategy), next);
    if (market?.market_open === false && market.next_open) {
      const opens = document.createElement('p');
      opens.textContent = `Next regular market open · ${workerTime(market.next_open)} Helsinki`;
      notice.append(opens);
    }
    notice.scrollIntoView({block: 'nearest'});
  }

  function renderStageButton(button, entries) {
    const {stageSymbol, stageStrategy} = button.dataset;
    const staged = entries.some(row => row.symbol === stageSymbol && row.strategy === stageStrategy);
    const unsupported = paperStrategies.length && !paperStrategies.includes(stageStrategy);
    button.disabled = Boolean(staged || unsupported);
    button.textContent = staged ? 'Staged' : unsupported ? 'Worker unavailable' : 'Stage in Worker';
  }

  function refreshStageButtons() {
    const entries = paperEntries();
    for (const button of document.querySelectorAll('[data-stage-symbol]')) renderStageButton(button, entries);
  }

  function stageWinnerButton(symbol, strategy, batchId, statusId) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.stageSymbol = symbol;
    button.dataset.stageStrategy = strategy;
    button.setAttribute('aria-label', `Stage ${symbol} with ${strategyName(strategy)} in Paper Worker`);
    renderStageButton(button, paperEntries());
    button.onclick = async () => {
      const status = get(statusId);
      button.disabled = true;
      status.textContent = `Checking ${symbol} on Alpaca Paper…`;
      try {
        const asset = await api(`dataroma/asset?symbol=${encodeURIComponent(symbol)}`);
        if (!asset.tradable) throw Error(`${symbol} is unavailable on Alpaca Paper.`);
        const result = await stageEntry({symbol, strategy, backtest_id: batchId});
        status.textContent = `${stageTitle(result)}. Entry window (New York) · ${paperEntryTiming(strategy)}. ${activation}`;
        toast(stageTitle(result));
      } catch (error) { status.textContent = error.message; }
      finally { renderStageButton(button, paperEntries()); }
    };
    return button;
  }

  // Archived reports created before the capital change defaulted to $1,000.
  const testCapital = report => report?.risk?.capital ?? 1000;
  const percentOfCapital = (net, report) => net * 100 / testCapital(report);

  function renderComparisonStock() {
    const symbol = get('dataroma-comparison-stock').value;
    const rows = comparison.outcomes.filter(row => row.symbol === symbol);
    body('dataroma-comparison-results', rows, row => {
      const hold = row.comparisons?.find(item => item.symbol === symbol)?.net_pnl;
      const matched = row.net_pnl != null && hold != null;
      return [row.name, row.net_pnl == null ? '—' : pctReturn(percentOfCapital(row.net_pnl, comparison)),
        hold == null ? '—' : pctReturn(percentOfCapital(hold, comparison)),
        matched ? pp(Number((percentOfCapital((row.net_pnl - hold), comparison)).toFixed(2))) : '—', row.trades ?? '—',
        row.message || (hold == null ? 'Benchmark unavailable' :
          resultButton(row.run_id, row.trades ? 'Open full result' : 'No trades · open result'))];
    });
  }

  async function loadComparison() {
    const {report, ranking} = await api('dataroma/backtest');
    const status = get('dataroma-compare-status');
    if (!report) { status.textContent = 'No saved strategy comparison yet.'; return; }
    if (comparison?.batch_id !== report.batch_id) {
      comparison = report;
      comparisonHasWinners = ranking.some(row => row.winner);
      get('dataroma-comparison').hidden = false;
      get('dataroma-track-winners').disabled = !comparisonHasWinners ||
        strategyCohorts.some(row => row.id === report.batch_id);
      body('dataroma-winners', ranking, ({symbol, winner, beat_hold, ranked}) => [
        symbol, winner ? usageText(winner.strategy, resultButton(winner.run_id, winner.name)) : 'No ranked strategy',
        winner ? pctReturn(percentOfCapital(winner.net_pnl, comparison)) : '—',
        winner ? pctReturn(percentOfCapital(winner.hold_pnl, comparison)) : '—',
        winner ? pp(Number((percentOfCapital(winner.excess, comparison)).toFixed(2))) : '—',
        `${beat_hold}/${ranked}`, winner?.trades ?? '—',
        winner ? stageWinnerButton(symbol, winner.strategy, report.batch_id, 'dataroma-winner-stage-status') : '—',
      ]);
      const field = get('dataroma-comparison-stock');
      field.replaceChildren(...report.symbols.map(symbol => new Option(symbol, symbol)));
      get('dataroma-comparison-download').href =
        `/api/stock-backtest-batches/${encodeURIComponent(report.batch_id)}?format=json`;
      renderComparisonStock();
    }
    const completed = report.outcomes.filter(row => row.status === 'complete');
    const dateRange = completed[0] ? ` · ${completed[0].start} to ${completed[0].end}` : '';
    const idle = ranking.reduce((total, row) => total + row.idle, 0);
    status.textContent = `${report.symbols.length} stocks · ${completed.length}/${report.outcomes.length} completed · ${idle} with no trades · ${report.feed.toUpperCase()}${dateRange}`;
  }

  async function compareStrategies() {
    if (comparing) return;
    const button = get('dataroma-compare'), status = get('dataroma-compare-status');
    comparing = button.disabled = true;
    status.textContent = 'Submitting strategy comparison…';
    try {
      const {task_id} = await api('dataroma/backtest', {
        period: get('dataroma-period').value, feed: get('dataroma-feed').value,
      });
      await waitTask(task_id, p => { status.textContent = `${p.processed} of ${p.total} tests processed…`; });
      await loadComparison();
    } catch (error) { status.textContent = error.message; }
    finally { comparing = button.disabled = false; }
  }

  function renderSelectedCompanyStrategy() {
    const strategy = get('dataroma-paper-strategy').value;
    const row = companyReport?.outcomes.find(item => item.strategy === strategy);
    get('dataroma-stage').disabled = !paperStrategies.includes(strategy) || Boolean(companyMarket?.staging);
    const status = get('dataroma-company-strategy-result');
    status.textContent = strategy === 'buy_hold' && !paperStrategies.includes(strategy)
      ? 'This server needs an update to stage Buy and hold. Open the current QuantLab dashboard and reload.'
      : strategy === 'buy_hold'
      ? 'The paper strategy buys once at the first eligible regular-session check using its Worker budget. It holds until you sell in Alpaca Paper. The backtest benchmark invests the full account for the test window.'
      : row?.status === 'complete' ? `${pctReturn(percentOfCapital(row.net_pnl, companyReport))} over the test window · ${row.trades} trades`
        : row?.message || '';
    for (const tr of get('dataroma-company-backtest-rows').rows) {
      tr.classList.toggle('dataroma-selected-strategy', tr.dataset.strategy === strategy);
    }
  }

  function companyStrategyOptions() {
    const field = get('dataroma-paper-strategy');
    const selectedStrategy = field.value || 'opening_ema';
    const rows = new Map(companyReport?.outcomes.map(row => [row.strategy, row]) || []);
    const ids = [...new Set(['buy_hold', ...paperStrategies])];
    const label = id => {
      const row = rows.get(id);
      const suffix = row?.status === 'complete' ? ` · ${pctReturn(percentOfCapital(row.net_pnl, companyReport))}` : row ? ' · unavailable' : '';
      return usageLabel(id) + suffix;
    };
    if (ids.length === field.options.length && ids.every((id, index) => id === field.options[index].value)) {
      for (const option of field.options) option.textContent = label(option.value);
    } else {
      field.replaceChildren(...ids.map(id => new Option(label(id), id)));
      if (ids.includes(selectedStrategy)) field.value = selectedStrategy;
    }
    return rows;
  }

  function refreshStrategyUsage() {
    for (const element of document.querySelectorAll('[data-dataroma-strategy-usage]')) {
      element.textContent = usageLabel(element.dataset.dataromaStrategyUsage);
    }
    choice('dataroma-backtest-strategy', (boot?.strategies || []).filter(s => s.family !== 'overnight_sip').map(s => s.id), 'opening_ema');
    if (get('dataroma-company').open) companyStrategyOptions();
  }

  function renderCompanyBacktest(report) {
    companyReport = report;
    const section = get('dataroma-company-backtest');
    const rows = companyStrategyOptions();
    section.hidden = !report;
    if (report) {
      const hold = rows.get('buy_hold');
      const link = get('dataroma-company-backtest-report');
      link.href = `/api/stock-backtest-batches/${encodeURIComponent(report.batch_id)}?format=json`;
      body('dataroma-company-backtest-rows', report.outcomes, row => {
        const complete = row.status === 'complete';
        const delta = complete && hold?.net_pnl != null && row.strategy !== 'buy_hold'
          ? pp(Number((percentOfCapital((row.net_pnl - hold.net_pnl), companyReport)).toFixed(2))) : '—';
        let detail = row.message || (row.quote_sessions ? 'Bid/ask replay' : row.trades ? 'Completed' : 'No trades');
        if (row.run_id && complete) {
          detail = resultButton(row.run_id, 'Open result');
          detail.addEventListener('click', () => get('dataroma-company').close());
        }
        return [usageText(row.strategy), complete ? pctReturn(percentOfCapital(row.net_pnl, companyReport)) : '—', delta, row.trades ?? '—', detail];
      });
      [...get('dataroma-company-backtest-rows').rows].forEach((row, i) => {
        row.dataset.strategy = report.outcomes[i].strategy;
      });
      const dates = hold?.start ? ` · ${hold.start} to ${hold.end}` : '';
      const count = report.outcomes.filter(row => row.status === 'complete').length;
      get('dataroma-company-backtest-status').textContent =
        `${count}/${report.outcomes.length} completed · ${report.feed.toUpperCase()}${dates} · ${money.format(testCapital(report))} starting capital`;
    }
    renderSelectedCompanyStrategy();
  }

  async function watchCompanyBacktest(symbol, taskId) {
    const status = get('dataroma-company-backtest-status'), button = get('dataroma-backtest-one');
    const visible = () => selected?.ticker === symbol && get('dataroma-company').open;
    if (visible()) {
      status.textContent = 'Running one-month strategy comparison…';
      button.disabled = true;
    }
    if (companyJobs.has(symbol)) return;
    companyJobs.set(symbol, taskId);
    try {
      const report = await waitTask(taskId, progress => {
        if (visible()) status.textContent = `${progress.processed}/${progress.total} strategies processed…`;
      });
      if (visible()) renderCompanyBacktest(report);
    } catch (error) {
      if (visible()) status.textContent = error.message;
    } finally {
      companyJobs.delete(symbol);
      if (visible()) button.disabled = false;
    }
  }

  async function loadCompanyBacktest(symbol) {
    const {report, task_id} = await api(`dataroma/stock-backtest?symbol=${encodeURIComponent(symbol)}`);
    if (selected?.ticker !== symbol || !get('dataroma-company').open) return;
    const status = get('dataroma-company-backtest-status');
    if (report) renderCompanyBacktest(report);
    else status.textContent = 'Compare every paper strategy and buy and hold over the last month.';
    if (task_id) await watchCompanyBacktest(symbol, task_id);
    else if (!companyJobs.has(symbol)) get('dataroma-backtest-one').disabled = false;
  }

  function openCompany(company, rating) {
    selected = company;
    companyMarket = {symbol: company.ticker, pending: null, staging: false, asset: null};
    get('dataroma-company-title').textContent = `${company.ticker} · ${company.company}`;
    get('dataroma-company-rating').textContent = rating ? `${rating.score}/10 · ${rating.rationale}` : 'Unrated';
    get('dataroma-company-source').href = company.source_url;
    const observation = selectedCohort()?.ratings.find(row => row.ticker === company.ticker);
    get('dataroma-company-forward').textContent = observation
      ? [1, 5, 20].map(n => `${n} sessions ${pctReturn(observation.returns[String(n)]?.[0])}`).join(' · ') : '';
    get('dataroma-stage').disabled = true;
    get('dataroma-market-check').disabled = false;
    get('dataroma-market-status').textContent = '';
    get('dataroma-stage-notice').replaceChildren();
    get('dataroma-company-backtest-status').textContent = 'Checking for saved backtest results…';
    get('dataroma-backtest-one').disabled = true;
    renderCompanyBacktest(null);
    get('dataroma-company').showModal();
    loadCompanyBacktest(company.ticker).catch(error => {
      if (selected?.ticker !== company.ticker) return;
      get('dataroma-company-backtest-status').textContent = error.message;
      get('dataroma-backtest-one').disabled = false;
    });
  }

  function checkMarket(context) {
    if (context.pending) return context.pending;
    const status = get('dataroma-market-status'), control = get('dataroma-market-check');
    status.textContent = 'Checking Alpaca Paper…';
    control.disabled = true;
    context.asset = null;
    context.pending = (async () => {
      try {
        const data = await api(`dataroma/asset?symbol=${encodeURIComponent(context.symbol)}`);
        if (companyMarket !== context) return false;
        context.asset = data;
        status.textContent = !data.listed ? 'No active Alpaca listing found.'
          : !data.tradable ? 'Listed, but unavailable on Alpaca Paper.'
            : `Tradable on Alpaca Paper · ${data.exchange || 'US equities'} · ${data.market_open ? 'Regular session open' : 'Regular session closed'}`;
        return data.tradable === true;
      } catch (error) {
        if (companyMarket === context) status.textContent = error.message;
        return false;
      } finally {
        context.pending = null;
        if (companyMarket === context) control.disabled = false;
      }
    })();
    return context.pending;
  }

  async function load() {
    try {
      const data = await api('dataroma');
      if (starting) return;
      const {snapshot, task} = data;
      latest = snapshot;
      const workerStrategiesChanged = paperStrategies.join() !== data.paper_strategies.join();
      paperStrategies = data.paper_strategies;
      paperStrategyNames = data.paper_strategy_names || {};
      if (workerStrategiesChanged) {
        refreshStageButtons();
        if (get('dataroma-company').open) {
          companyStrategyOptions();
          renderSelectedCompanyStrategy();
        }
      }
      choice('dataroma-backtest-strategy', (boot?.strategies || []).filter(s => s.family !== 'overnight_sip').map(s => s.id), 'opening_ema');
      const active = ['queued', 'running'].includes(task?.status);
      get('dataroma-run').disabled = active;
      get('dataroma-status').textContent = active
        ? task.progress.processed ? 'Scoring the filtered company summaries with Codex…' : 'Checking the Dataroma lists…'
        : task?.status === 'failed' ? task.error
          : snapshot?.ratings.length ? `${snapshot.ratings.length} companies rated` : 'Run the scraper to collect and rate the current sample.';
      const revision = `${snapshot?.last_checked_at_utc}:${snapshot?.scored_at_utc}`;
      if (revision !== previous) {
        render(snapshot);
        previous = revision;
      }
      if (task?.status === 'complete' && task.id !== completedRefresh) {
        completedRefresh = task.id;
        safely(loadForward);
      }
    } catch (error) {
      get('dataroma-status').textContent = error.message;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const button = get('dataroma-run');
    get('basket-include-research').onchange = () => {
      const only = get('basket-research-only');
      only.disabled = !get('basket-include-research').checked;
      if (only.disabled) only.checked = false;
    };
    button.onclick = async () => {
      starting = button.disabled = true;
      get('dataroma-status').textContent = 'Starting Dataroma refresh…';
      try {
        await api('dataroma', {});
      } catch (error) {
        get('dataroma-status').textContent = error.message;
        button.disabled = false;
        return;
      } finally {
        starting = false;
      }
      await load();
      safely(loadForward);
    };
    get('dataroma-cohort').onchange = renderForward;
    get('dataroma-strategy-cohort').onchange = renderStrategyForward;
    get('dataroma-strategy-horizon').onchange = renderStrategyForward;
    get('dataroma-strategy-measure').onclick = async () => {
      const control = get('dataroma-strategy-measure'), status = get('dataroma-strategy-forward-status');
      control.disabled = true;
      status.textContent = 'Checking completed strategy checkpoints…';
      try {
        const {task_id} = await api('dataroma/forward-strategies', {});
        const result = await waitTask(task_id);
        await loadStrategyForward();
        if (result.pending.length) status.append(` · ${result.pending.length} due results unavailable: ${result.pending[0].message}`);
      } catch (error) { status.textContent = error.message; }
      finally { control.disabled = false; }
    };
    get('dataroma-track-winners').onclick = async () => {
      if (!comparison) return;
      const button = get('dataroma-track-winners'), status = get('dataroma-winner-stage-status');
      button.disabled = true;
      try {
        const cohort = await api('dataroma/forward-strategies', {batch_id: comparison.batch_id});
        await loadStrategyForward(cohort.id);
        get('dataroma-strategy-forward').scrollIntoView({block: 'center'});
      } catch (error) { status.textContent = error.message; button.disabled = false; }
    };
    get('dataroma-measure').onclick = async () => {
      const control = get('dataroma-measure');
      control.disabled = true;
      try {
        const {task_id} = await api('dataroma/forward', {});
        const result = await waitTask(task_id);
        control.disabled = false;
        await loadForward();
        if (result.missing_prices) get('dataroma-forward-status').append(` · ${result.missing_prices} due outcomes are missing prices`);
      } catch (error) { get('dataroma-forward-status').textContent = error.message; }
      finally { control.disabled = false; }
    };
    get('dataroma-backtest-all').onclick = () => runBacktest(latest?.ratings.map(row => row.ticker) || []);
    get('dataroma-compare').onclick = compareStrategies;
    get('dataroma-comparison-stock').onchange = renderComparisonStock;
    get('dataroma-backtest-one').onclick = async () => {
      if (!selected) return;
      const symbol = selected.ticker, button = get('dataroma-backtest-one');
      const status = get('dataroma-company-backtest-status');
      button.disabled = true;
      status.textContent = 'Submitting one-month strategy comparison…';
      try {
        const {task_id} = await api('dataroma/stock-backtest', {symbol});
        await watchCompanyBacktest(symbol, task_id);
      } catch (error) {
        if (selected?.ticker === symbol) { status.textContent = error.message; button.disabled = false; }
      }
    };
    get('dataroma-paper-strategy').onchange = renderSelectedCompanyStrategy;
    get('dataroma-market-check').onclick = () => checkMarket(companyMarket);
    get('dataroma-open-worker').onclick = event => {
      event.preventDefault();
      get('dataroma-company').close();
      tab('worker');
      get('basket-research').focus();
    };
    get('dataroma-stage').onclick = async () => {
      const field = get('dataroma-paper-strategy'), context = companyMarket;
      const strategy = field.value;
      if (!context || context.staging || !paperStrategies.includes(strategy)) return;
      const item = {symbol: context.symbol, strategy};
      if (companyReport) item.backtest_id = companyReport.batch_id;
      const status = get('dataroma-market-status');
      const notice = get('dataroma-stage-notice');
      notice.classList.remove('dataroma-stage-error');
      notice.textContent = `Checking ${item.symbol} before staging ${strategyName(strategy)}…`;
      context.staging = true;
      renderSelectedCompanyStrategy();
      try {
        const tradable = await checkMarket(context);
        if (companyMarket !== context || !get('dataroma-company').open) return;
        if (field.value !== strategy) { notice.replaceChildren(); return; }
        if (!tradable) throw Error(status.textContent);
        const result = await stageEntry(item);
        if (companyMarket === context && get('dataroma-company').open) renderStageNotice(result, context.asset);
      } catch (error) {
        if (companyMarket === context) {
          notice.classList.add('dataroma-stage-error');
          notice.textContent = `Staging failed. ${error.message}`;
        }
      } finally {
        context.staging = false;
        if (companyMarket === context) renderSelectedCompanyStrategy();
      }
    };
  });
  return {load, open() { load(); safely(loadForward); safely(loadStrategyForward); safely(restoreBacktest); if (!comparing) safely(loadComparison); },
    paperEntries, loadPaperEntries, refreshStrategyUsage};
})();
