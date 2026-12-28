// Only the observation endpoint is writable. Never call a trading control from this panel.
const weeklyObservation = (() => {
  const panel = document.getElementById('weekly-observation');
  const get = id => panel.querySelector('#wo-' + id);
  const select = get('date'), toggle = get('toggle');
  const endpoint = 'paper-basket/weekly-observation';
  const buyDate = document.getElementById('wb-date');
  const buySummary = document.getElementById('wb-summary');
  const buyGroups = document.getElementById('wb-groups');
  const buyDetails = document.getElementById('wb-details');
  const buyRows = document.getElementById('wb-rows');
  const weeklyReasons = {
    band:'Ask outside ±1% of IEX open', quote:'No fresh quote', opening:'Missing 09:30 IEX bar',
    canceled:'Order canceled unfilled', rejected:'Order rejected', expired:'Order expired',
    partial:'Partial fill', pending:'Awaiting order confirmation', filled:'Filled',
    blocked:'Waiting for another order', budget:'Below minimum after limits', asset:'Ineligible asset',
    sale:'Paused after external sale', opposing:'Opposing order', mismatch:'Holdings mismatch',
    timeout:'Window or quote expired', unknown:'No specific reason recorded'
  };

  function clearBuys(note) {
    buySummary.className = '';
    buySummary.textContent = note;
    buyGroups.replaceChildren();
    buyRows.replaceChildren();
    buyDetails.hidden = true;
  }
  function showBuys(report) {
    const {day, closed, slots} = report;
    const counts = new Map();
    for (const r of slots) counts.set(r.reason,(counts.get(r.reason)||0)+1);
    const filled = counts.get('filled')||0, partial = counts.get('partial')||0;
    const pending = counts.get('pending')||0, missed = slots.length-filled-partial-pending;
    const summary = [day, filled+' / '+slots.length+' filled', partial && partial+' partial',
      pending && pending+' pending', missed && missed+(closed?' missed':' waiting'),
      !closed && 'Entry window open'].filter(Boolean).join(' · ');
    if (buySummary.textContent !== summary) buySummary.textContent = summary;
    buySummary.className = closed && missed ? 'missed' : '';
    buyGroups.replaceChildren();
    for (const [reason,n] of [...counts].sort((a,b)=>b[1]-a[1])) {
      if (reason==='filled') continue;
      const chip = document.createElement('span'), num = document.createElement('b');
      num.textContent = n;
      chip.append(num,weeklyReasons[reason]||weeklyReasons.unknown);
      buyGroups.append(chip);
    }
    buyRows.replaceChildren();
    for (const r of [...slots].sort((a,b)=>Number(a.reason==='filled')-Number(b.reason==='filled') ||
      a.reason.localeCompare(b.reason) || a.symbol.localeCompare(b.symbol))) {
      const tr = buyRows.insertRow();
      const name = basket?.weekly?.names?.[r.arm] || r.arm;
      for (const value of [r.symbol,name.replace(/^Weekly · /,''),weeklyReasons[r.reason]||weeklyReasons.unknown])
        tr.insertCell().textContent = value;
    }
    buyDetails.hidden = false;
  }
  const dollars = cents => Number.isFinite(cents) ? usd.format(cents / 100) : '—';
  const price = value => value != null ? usd.format(Number(value)) : '—';
  const reasons = {
    'pending elsewhere': 'Deferred by another order', budget: 'Insufficient room',
    'waiting 20s': 'Waiting for discount', 'waiting for close': 'No completed minute',
    quote: 'No fresh ask', band: 'Outside opening band', submitted: 'Reserved',
    held: 'Held or blocked', ineligible: 'Ineligible asset', missing: 'Missing opening bar', cutoff: 'Expired',
    unverified: 'Skipped · eligibility unverified',
    filled: 'Filled', partial: 'Partial fill', 'part expired': 'Partial at cutoff'
  };
  let busy = false, enabled = false, selected = '', basket, serial = 0;
  function row(target, values) {
    const tr = get(target).insertRow();
    values.forEach(v => { tr.insertCell().textContent = v; });
  }
  function metric(label, value, target = 'metrics') {
    const item = document.createElement('div');
    const caption = document.createElement('span'), number = document.createElement('strong');
    caption.textContent = label;
    number.textContent = value;
    item.append(caption, number);
    get(target).append(item);
  }
  let shadowRun = 0, shadowNext = 0, shadowKey;
  async function shadow(force) {
    if (!force && shadowKey === selected && Date.now() < shadowNext) return;
    shadowNext = Date.now() + 30000;
    shadowKey = selected;
    const run = ++shadowRun;
    try {
      const data = await api('paper-basket/ac-shadow' + (selected ? '?day=' + encodeURIComponent(selected) : ''));
      if (run !== shadowRun) return;
      get('ac-state').textContent = data.message;
      get('ac-calendar').textContent = data.calendar;
      const c = data.comparison;
      get('ac-content').hidden = !c;
      if (!c) return;
      get('ac-metrics').replaceChildren();
      const use = cost => dollars(cost) + ' · ' + (cost / 10000).toFixed(1) + '%';
      metric('Paper use', use(c.paper_cost), 'ac-metrics');
      metric('Unboosted use', use(c.control_cost), 'ac-metrics');
      metric('A + C use', use(c.gc_cost), 'ac-metrics');
      metric('Matched entry savings', dollars(c.saving), 'ac-metrics');
      const cal = c.calendar;
      get('ac-summary').textContent = c.day + ' · Snapshot ' + c.observed.slice(11, 16) + ' UTC · ' + c.status +
        ' · ' + (cal ? cal.source + ' (' + cal.rows.length + ')' : 'No valid schedule') +
        ' · ' + (c.through ? 'Confidence seeded through ' + c.through : 'Cold start') +
        ' · Weekly matches ' + c.matched + ' · Paper only ' + c.misses + ' · Shadow only ' + c.extra +
        ' · Closed ' + c.closed + ' · Unpriced exits ' + c.missing + ' · Closed net ' + price(c.net);
      get('ac-rows').replaceChildren();
      for (const r of c.rows) {
        row('ac-rows', [r.day || '—', r.symbol, basket?.weekly?.names?.[r.arm] || r.arm,
          r.votes ?? '—', r.score ? r.score.factor + '× (' + r.score.n + ')' : '—', dollars(r.target),
          dollars(r.spent), price(r.avg), price(r.paper.avg), r.status, price(r.net)]);
      }
    } catch {
      if (run !== shadowRun) return;
      get('ac-state').textContent = 'Shadow comparison unavailable. Retrying…';
      get('ac-calendar').textContent = '';
      get('ac-content').hidden = true;
    }
  }
  // An older dashboard process can stay running throughout the paper session.
  // Read its existing local export once per completed plan. Keep only reason codes.
  let legacyKey, legacyReasons, legacyCursor;
  async function journalReasons(day, before = null) {
    before ||= await api('paper-basket/activity');
    const scope = before.cursor.split('-')[1];
    if (!before.scoped || !scope) throw Error();
    const response = await fetch('/api/worker-journal?day='+encodeURIComponent(day),
      {cache:'no-store',redirect:'error'});
    if (!response.ok || !response.headers.get('content-type')?.startsWith('text/csv')) throw Error();
    const csv = await response.text();
    const codes = new Map(), hashes = new Map();
    const ny = new Intl.DateTimeFormat('en-GB',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit'});
    // CSV records can contain doubled quotes and embedded newlines.
    const fields = /(?:^|,|\r?\n)("(?:[^"]|"")*"|[^",\r\n]*)(?=,|\r?\n|$)/g;
    let cells = [];
    for (const match of csv.matchAll(fields)) {
      const v = match[1];
      cells.push(v.startsWith('"') ? v.slice(1,-1).replaceAll('""','"') : v);
      if (csv[match.index+match[0].length]===',') continue;
      const [,time,kind,arm,symbol,msg,context] = cells;
      cells = [];
      if (kind!=='decision' || !arm.startsWith('weekly_')) continue;
      const clock = ny.format(new Date(time));
      if (clock<'09:31' || clock>='09:35') continue;
      const account = JSON.parse(context).account;
      if (!account || typeof account!=='string') continue;
      if (!hashes.has(account)) {
        const digest = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(account));
        hashes.set(account,Array.from(new Uint8Array(digest).slice(0,6),n=>n.toString(16).padStart(2,'0')).join(''));
      }
      if (hashes.get(account)!==scope) continue;
      const reason = /^Ask .*outside .*IEX open/.test(msg) ? 'band' :
        msg==='Waiting for a fresh quote' ? 'quote' :
        msg==='Waiting for the completed 09:30 IEX opening bar' ? 'opening' :
        msg.endsWith('waiting for open order confirmation') ? 'blocked' :
        msg==='Below minimum buy size after cash, ticker, or stop-risk limits' ? 'budget' :
        ['Asset unavailable for fractional paper trading',
          'Weekly paper asset unavailable for fractional trading'].includes(msg) ? 'asset' :
        ['Order window or quote expired','Order window or quote expired before submission'].includes(msg) ?
          'timeout' : 'unknown';
      codes.set(arm+'/'+symbol,reason);
    }
    const after = await api('paper-basket/activity');
    if (!after.scoped || after.cursor.split('-')[1]!==scope) throw Error();
    return codes;
  }
  async function legacyBuys(c) {
    function paint(codes) {
      const slots = c.rows.map(({arm,symbol,actual})=>{
        const status = actual.status;
        const reason = Number(actual.qty)>0 ? (status==='filled'?'filled':'partial') :
          ['rejected','expired','canceled'].includes(status) ? status :
          status ? 'pending' : codes?.get(arm+'/'+symbol)||'unknown';
        return {arm,symbol,reason};
      });
      showBuys({day:c.day,closed:c.final,slots});
    }
    const run = serial;
    if (!c.final) return paint(null);
    try {
      const before = await api('paper-basket/activity'+(legacyCursor?'?cursor='+encodeURIComponent(legacyCursor):''));
      if (run!==serial) return;
      if (!before.scoped) throw Error();
      legacyCursor = before.cursor;
      const key = c.day+'/'+c.plan+'/'+legacyCursor.split('-')[1];
      if (legacyKey!==key) {
        legacyKey = key;
        legacyReasons = journalReasons(c.day,before);
      }
      const codes = await legacyReasons;
      if (run===serial) paint(codes);
    } catch {
      if (run===serial) clearBuys('Could not verify the account’s weekly journal. Reload to retry.');
    }
  }
  function fastView(data) {
    const el = key => document.getElementById('fast-'+key);
    const r=data.simulation, c=data.comparison;
    el('data').hidden=true;
    el('phase').textContent='Simulation only';
    el('books').replaceChildren();
    el('rows').replaceChildren();
    if (!r || r.day!==c?.day || r.plan!==c.plan) {
      el('note').textContent=!('simulation' in data) && c ?
        'This dashboard session predates the 5s display. The separate observer can run now. See the private monitor or local comparison report until your next normal QuantLab launch.' :
        'Waiting for a matching weekly plan and market data. Observation follows the weekly comparison setting.';
      return;
    }
    const stage={backfill:'Historical replay',live:'Live IEX samples',provisional:'Awaiting quote audit',audited:'Audited replay'};
    el('phase').textContent=r.day+' · '+stage[r.phase];
    const delta=r.fast.spent-c.paper_spent;
    el('note').textContent=(delta===0?'5s model and paper invested the same amount. ':
      '5s model invested '+dollars(Math.abs(delta))+(delta<0?' less':' more')+
      ' than paper. ')+(r.control?'Difference vs 20s model · '+dollars(r.fast.spent-r.control.spent)+'. ':'')+
      'Independent reservations · Simulation only';
    function add(key,values,highlight=false) {
      const tr=el(key).insertRow();
      if (highlight) tr.className='highlight';
      for (const v of values) tr.insertCell().textContent=v;
    }
    function book(name,b,highlight=false) {
      if (b) add('books',[name,b.fills+' / '+r.planned,dollars(b.spent),
        r.available ? (b.spent*100/r.available).toFixed(1)+'%' : '—',dollars(b.net)],highlight);
    }
    book('Paper worker',{fills:c.paper_fills,spent:c.paper_spent,net:c.paper_net});
    book('20s · same quotes',r.control);
    book(r.control?'5s · same quotes':'5s · provisional',r.fast,true);
    book('5s · observed timing',r.recorded);
    book('5s · execution delays',r.adjusted);
    el('context').textContent=r.polls+' checks · '+dollars(r.available)+' available for weekly entries · '+
      (r.control?'Both replays use completed IEX bars, IEX asks and delayed consolidated fills. '+
        (r.recorded?r.recordedPolls+' live polls captured. ':'No live 5s samples. '):'Preliminary IEX fills. ')+
      (r.unchecked?r.unchecked+' slots excluded for unverified fractional eligibility. ':'')+
      'Net uses common closing bids and estimated costs when all prices are available.';
    if (r.latency) {
      const t=r.latency;
      el('context').textContent+=' Execution delays use a first check '+t.start+'s after 09:31, '+
        t.delay+'s median to submit and '+t.confirmation+'s median to observe the broker response. '+
        'Retrospective estimate using '+t.matched+' matching paper outcomes including '+t.unfilled+
        ' unfilled. Other slots use simulated quotes.';
    }
    const time=t=>t==null?'—':new Date((34200+t)*1000).toISOString().slice(11,19);
    const order=new Map(c.rows.map(v=>[v.arm+'/'+v.symbol,v.actual]));
    for (const x of r.rows) {
      const actual=order.get(x.arm+'/'+x.symbol)||{};
      add('rows',[x.symbol,basket?.weekly?.names?.[x.arm]||x.arm,dollars(actual.spent||0),
        dollars(x.simulated),dollars(x.adjusted),x.source||'—',price(actual.avg),price(x.avg),
        time(x.decision),reasons[x.status]||x.status]);
    }
    el('data').hidden=false;
  }
  function render(data) {
    fastView(data);
    enabled = data.enabled;
    toggle.textContent = enabled ? 'Pause observation' : 'Resume observation';
    toggle.disabled = false;
    const c = data.comparison;
    const days = data.days;
    if (select.dataset.days !== days.join()) {
      select.replaceChildren(new Option('Latest week', ''), ...days.map(day => new Option(day, day)));
      select.dataset.days = days.join();
      if (!days.includes(selected)) selected = '';
      select.value = selected;
    }
    select.hidden = !days.length;
    if (buyDate.dataset.days !== days.join()) {
      buyDate.replaceChildren(new Option('Latest week',''),...days.map(day=>new Option(day,day)));
      buyDate.dataset.days = days.join();
    }
    buyDate.hidden = !days.length;
    buyDate.value = selected;
    if (data.weekly) showBuys(data.weekly);
    else if (c && !('weekly' in data)) legacyBuys(c);
    else clearBuys('No saved weekly observation for this account.');
    get('state').textContent = !enabled ? 'Paused · Saved comparisons are retained.' :
      !basket?.running ? 'Ready when the paper worker is running.' :
      !basket.weekly?.enabled ? 'Weekly strategies are inactive.' : data.message;
    get('content').hidden = !c;
    if (!c) return;
    const {original, selective} = c.models;
    get('metrics').replaceChildren();
    metric('Savings on ' + c.matched + ' matched slots', c.matched ? dollars(c.saving) : '—');
    metric('Reassigned and spent', dollars(selective.redistributed));
    metric('Missed bids', c.missed);
    metric('Selective cash reserved', dollars(selective.reserved));
    get('books').replaceChildren();
    row('books', ['Paper · recorded', c.paper_fills, dollars(c.paper_spent), '—', '—', dollars(c.paper_net)]);
    for (const [label, book] of [['Original · model', original], ['Selective · model', selective]]) {
      row('books', [label, book.fills + ' / ' + book.submitted, dollars(book.spent),
        dollars(book.reserved), dollars(book.available), dollars(book.net)]);
    }
    const source = c.audit ? 'Consolidated quote check · ' + c.audit.coverage + '/' + c.audit.symbols + ' stocks covered' :
      c.final ? 'Provisional IEX fills · awaiting delayed quote check' : 'Provisional IEX fills · collecting quotes';
    get('source').textContent = c.day + ' · ' + c.polls + ' observations · ' + source +
      (c.mark ? ' · Bid marks ' + c.mark : ' · Awaiting closing bids') +
      (c.net_change == null ? '' : ' · Selective minus original ' + dollars(c.net_change)) +
      ' · Missing opening bars in ' + c.missing_opens + ' slots' +
      (c.unchecked ? ' · Fractional eligibility unknown for ' + c.unchecked + ' proposed orders' : '');
    get('slots').replaceChildren();
    for (const r of c.rows) {
      const name = basket?.weekly?.names?.[r.arm] || r.arm;
      row('slots', [r.symbol, name.replace(/^Weekly · /, ''), price(r.actual.avg), price(r.original.avg),
        price(r.limit), price(r.avg), dollars(r.spent), reasons[r.status] || reasons[r.reason] || r.status]);
    }
  }
  async function refresh(b, force = false) {
    basket = b;
    void shadow(force);
    if (busy && !force) return;
    const run = ++serial;
    busy = true;
    try {
      const data = await api(endpoint + (selected ? '?day=' + encodeURIComponent(selected) : ''));
      if (run === serial) render(data);
    } catch (error) {
      if (run !== serial) return;
      selected = '';
      select.value = '';
      get('content').hidden = true;
      clearBuys('Weekly paper records unavailable. Retrying…');
      fastView({});
      get('state').textContent = error.status === 404 ?
        'Restart QuantLab when safe to load observation support.' : 'Unable to load the comparison. Retrying…';
    } finally {
      if (run === serial) busy = false;
    }
  }
  select.onchange = buyDate.onchange = event => {
    selected = select.value = buyDate.value = event.target.value;
    clearBuys('Loading weekly paper records…');
    void refresh(basket, true);
  };
  toggle.onclick = () => safely(async () => {
    toggle.disabled = true;
    ++serial;
    busy = true;
    try {
      await api(endpoint, {action: enabled ? 'pause' : 'resume'});
    } finally {
      await refresh(basket, true);
    }
  });
  return {refresh};
})();
