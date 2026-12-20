// Only the observation endpoint is writable. Never call a trading control from this panel.
const weeklyObservation = (() => {
  const panel = document.getElementById('weekly-observation');
  const get = id => panel.querySelector('#wo-' + id);
  const select = get('date'), toggle = get('toggle');
  const endpoint = 'paper-basket/weekly-observation';
  const dollars = cents => Number.isFinite(cents) ? usd.format(cents / 100) : '—';
  const price = value => value ? usd.format(Number(value)) : '—';
  const reasons = {
    'pending elsewhere': 'Deferred by another order', budget: 'Insufficient room',
    'waiting 20s': 'Waiting for discount', 'waiting for close': 'No completed minute',
    quote: 'No fresh ask', band: 'Outside opening band', submitted: 'Reserved',
    held: 'Held or blocked', ineligible: 'Ineligible asset', missing: 'Missing opening bar', cutoff: 'Expired',
    filled: 'Filled', partial: 'Partial fill', 'part expired': 'Partial at cutoff'
  };
  let busy = false, enabled = false, selected = '', basket, serial = 0;
  function row(target, values) {
    const tr = get(target).insertRow();
    values.forEach(v => { tr.insertCell().textContent = v; });
  }
  function metric(label, value) {
    const item = document.createElement('div');
    const caption = document.createElement('span'), number = document.createElement('strong');
    caption.textContent = label;
    number.textContent = value;
    item.append(caption, number);
    get('metrics').append(item);
  }
  function render(data) {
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
      get('state').textContent = error.status === 404 ?
        'Restart QuantLab when safe to load observation support.' : 'Unable to load the comparison. Retrying…';
    } finally {
      if (run === serial) busy = false;
    }
  }
  select.onchange = () => { selected = select.value; void refresh(basket, true); };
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
