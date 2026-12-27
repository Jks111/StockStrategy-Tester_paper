'use strict';
const $ = id => document.getElementById(id);
const usd = new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'});
const shares = new Intl.NumberFormat('en-US', {maximumFractionDigits:18});
const cash = n => Number.isFinite(n) ? usd.format(n) : '—';
const signed = n => n > 0.00499 ? '+' + cash(n) : cash(n);
const tone = n => n > 0.00499 ? 'gain' : n < -0.00499 ? 'loss' : '';
const age = t => t ? (Date.now() - Date.parse(t)) / 1000 : Infinity;
const old = (t, seconds) => !(age(t) >= -10 && age(t) <= seconds);
const clock = t => t ? new Date(t).toLocaleTimeString('en-GB', {hour12:false}) : '—';
const dateTime = t => t ? new Date(t).toLocaleString('en-GB',
  {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'}) : '—';

function ago(t) {
  const seconds = age(t);
  if (!t) return 'No check yet';
  if (!Number.isFinite(seconds) || seconds < -10) return 'Check clock';
  if (seconds < 60) return Math.max(0, Math.floor(seconds)) + 's ago';
  if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago';
  return dateTime(t);
}

function el(tag, cls, ...children) {
  const item = document.createElement(tag);
  if (cls) item.className = cls;
  item.append(...children);
  return item;
}
const div = (cls,...parts) => el('div',cls,...parts);
const text = (cls,value) => el('span',cls,value);
const label = value => el('small','',value);
function button(title, fn, cls='link') {
  const b = el('button',cls,title);
  b.addEventListener('click',fn);
  return b;
}

const states = {
  starting:'Connecting to Alpaca', active:'Monitoring positions', checking:'Checking paper account',
  orders:'Waiting for order confirmation', closed:'Waiting for the market to open',
  exits:'Managing exits first', stopping:'Stopping', stopped:'Worker stopped',
  retrying:'Reconnecting to Alpaca', error:'Worker stopped with an error',
  rejected:'Order rejected', unavailable:'Status unavailable'
};
const steps = {account:'Checking account', ledger:'Checking fills', session:'Checking session',
  positions:'Reconciling holdings', data:'Loading quotes', rules:'Evaluating strategies'};
const actions = {held:'Holding', waiting:'Waiting', skipped:'Skipped', recorded:'Recorded',
  signal:'Signal', submitted:'Submitted', filled:'Filled', partial:'Partial fill',
  rejected:'Rejected', unconfirmed:'Unconfirmed', expired:'Expired', canceled:'Canceled',
  external:'External sale', mismatch:'On hold'};
const alerts = new Set(['rejected','unconfirmed','expired','canceled','mismatch']);
let data = null, page = 'overview', grouping = 'symbol', filter = 'all';
let connection = 'checking', received = null, pending = null, lastPricing = '';
const expanded = new Set();

function health(d, link) {
  if (link === 'offline') return ['Offline', 'bad'];
  if (link === 'missing') return ['Snapshot unavailable', 'bad'];
  if (link === 'checking' || !d) return ['Checking connection…', 'wait'];
  if (old(d.time, 90)) return ['Stale snapshot', 'warn'];
  if (['error','stopped','unavailable'].includes(d.state)) return [states[d.state], 'bad'];
  if (['retrying','rejected','stopping'].includes(d.state)) return [states[d.state], 'warn'];
  if (d.state === 'starting' && !d.heartbeat) return ['Starting', 'wait'];
  if (old(d.heartbeat, 90)) return ['Heartbeat overdue', 'warn'];
  return [d.state === 'closed' ? 'Waiting for market' : 'Worker running', 'good'];
}

function updateStatus() {
  const [title, cls] = health(data, connection);
  const stale = data && (connection !== 'online' || old(data.time, 90));
  const market = !data || stale ? '' : data.open ? 'NYSE open' : 'NYSE closed';
  const status = $('status');
  if (status.dataset.key !== title + market) {
    status.dataset.key = title + market;
    status.className = cls;
    status.replaceChildren(el('strong','',text('dot',''),title),text('market',market));
  }
  $('mode').textContent = data?.demo ? 'Demo' : 'Paper';
  const time = $('timing');
  if (!data) {
    time.textContent = connection === 'checking' ? '' :
      'No snapshot available. Check the laptop and private connection.';
    return;
  }
  const lines = [
    text('', data.heartbeat ? 'Last check · ' + ago(data.heartbeat) : 'No successful check yet'),
    text('', 'Received · ' + clock(received))
  ];
  if (stale) {
    const wake = Date.parse(data.nextOpen) - 30 * 60000;
    const maySleep = (!data.open || Date.parse(data.nextClose) < Date.now()) && wake > Date.now();
    lines.push(div('notice','Last snapshot · ' + dateTime(data.time) +
      (maySleep ? '. Laptop may be asleep. Scheduled wake ' + dateTime(wake) + '.' : '. Current status unknown.')));
  } else if (old(data.heartbeat,90) && data.heartbeat) {
    lines.push(div('notice','Last successful check · ' + dateTime(data.heartbeat)));
  }
  time.replaceChildren(...lines);
}

// Preserve fractional precision across multiple strategy lots of the same symbol.
function quantity(rows) {
  const units = rows.reduce((a,r) => {
    const [whole, fraction=''] = r.qty.split('.');
    return a + BigInt(whole + fraction.padEnd(18,'0'));
  }, 0n).toString().padStart(19,'0');
  return shares.format(units.slice(0,-18) + '.' + units.slice(-18));
}

function summary(rows) {
  const cost = rows.reduce((v,r) => v + Number(r.qty) * r.entry,0);
  const pnl = rows.every(r => Number.isFinite(r.pnl)) ? rows.reduce((v,r) => v + r.pnl,0) : null;
  const saved = rows.some(r => r.bid !== null && old(r.quoteTime,60));
  return {cost, pnl, saved, value:pnl === null ? null : cost + pnl};
}

function group(rows,key) {
  const buckets = new Map();
  for (const row of rows) {
    if (!buckets.has(row[key])) buckets.set(row[key],[]);
    buckets.get(row[key]).push(row);
  }
  return [...buckets].sort((a,b) => summary(b[1]).cost - summary(a[1]).cost);
}

function hero() {
  const rows = data.lots;
  const {cost,pnl,value,saved} = summary(rows || []);
  const n = group(rows || [],'symbol').length;
  const pct = pnl !== null && cost ? ' (' + (pnl > 0 ? '+' : '') + (100*pnl/cost).toFixed(2) + '%)' : '';
  const box = div('hero', label('Worker holdings'),
    div('total',cash(rows ? value : null)),
    div('profit',text(tone(pnl),signed(rows ? pnl : null) + pct),text('',' open P&L')),
    div('herofoot',div('',label('At cost'),el('strong','',cash(rows ? cost : null))),
      div('',label('Tickers'),el('strong','',rows ? String(n) : '—')),
      div('',label('Pricing'),el('strong','',!rows || !n ? '—' :
        pnl === null ? 'Incomplete' : saved ? 'Saved bid' : 'IEX bid'))));
  if (rows && pnl === null) box.append(div('hint','A valid bid is missing. Total value and P&L are unavailable.'));
  return box;
}

function heading(title, other) {
  return div('heading',el('h2','',title),other || '');
}

function positionRow([name, rows], key, index) {
  const {cost,pnl,saved} = summary(rows);
  const ticker = key === 'symbol';
  const other = ticker ? 'strategy' : 'symbol';
  const parts = group(rows, other);
  const line = ticker ? quantity(rows) + ' shares' :
    parts.length + (parts.length === 1 ? ' ticker' : ' tickers');
  const details = el('details','holding');
  const id = key + '/' + name;
  details.open = expanded.has(id);
  details.addEventListener('toggle', () => {
    if (!details.isConnected) return;
    if (details.open) expanded.add(id);
    else expanded.delete(id);
  });
  const symbol = ticker ? name.slice(0,1) : String(index+1).padStart(2,'0');
  details.append(el('summary','',div('badge swatch'+ (index%5),symbol),
    div('identity',el('strong','',name),label(line)),
    div('right',el('strong',tone(pnl),signed(pnl)),label(saved ? 'Saved bid' :
      pnl === null ? 'No valid bid' : (pnl/cost*100).toFixed(2)+'%')),text('chev','›')));
  const info = div('breakdown');
  for (const [part,lots] of parts) {
    const sub = summary(lots), first = lots[0];
    const avg = sub.cost / lots.reduce((v,r) => v + Number(r.qty),0);
    info.append(div('pair',el('strong','',part),text(tone(sub.pnl),signed(sub.pnl))),
      div('meta',quantity(lots) + ' shares · Avg. ' + cash(avg)),
      div('meta',sub.pnl === null ? 'No valid bid after fill' :
        'IEX bid ' + cash(first.bid) + ' · ' + dateTime(first.quoteTime)));
  }
  info.append(div('pair totals',text('','Cost '+cash(cost)),text('','Value '+cash(summary(rows).value))));
  details.append(info);
  return details;
}

function holdings(short) {
  const key = short ? 'symbol' : grouping;
  const groups = group(data.lots || [],key);
  const box = el('section','panel',heading('Holdings',short ?
    button('View all ›',()=>navigate('holdings')) : label('Open P&L')));
  if (!short) box.append(choices([['symbol','Ticker'],['strategy','Strategy']],grouping,
    v=>{grouping=v; render()}));
  if (!data.lots) box.append(div('empty','Holdings unavailable until the worker identifies its account.'));
  else if (!groups.length) box.append(div('empty','No open worker positions.'));
  else groups.slice(0,short?4:undefined).forEach((g,i)=>box.append(positionRow(g,key,i)));
  if (!short) box.append(div('caption','Worker ledger only. Open P&L uses the last recorded IEX bid, before fees. Times are local.'));
  return box;
}

function choices(options, value, fn) {
  const bar = div('choices');
  for (const [key,name] of options) {
    const item = button(name,()=>fn(key),'');
    item.setAttribute('aria-pressed',String(value===key));
    bar.append(item);
  }
  return bar;
}

function activity(short) {
  const box = el('section','panel',heading(short?'Recent activity':'Activity',short ?
    button('View all ›',()=>navigate('activity')) : label('Local time')));
  if (!short) box.append(choices([['all','All'],['orders','Orders'],['alerts','Alerts']],filter,
    v=>{filter=v; render()}));
  const events = data.activity.filter(e => short || filter==='all' || (filter==='alerts' ?
    alerts.has(e.action) : ['submitted','filled','partial','external','canceled','expired',
      'rejected','unconfirmed'].includes(e.action)));
  if (!events.length) box.append(div('empty','No matching events in this snapshot.'));
  for (const e of events.slice(0,short?4:undefined)) {
    const alert = alerts.has(e.action);
    const action = (e.side ? e.side+' · ' : '') + actions[e.action];
    box.append(div('event',div('pair',el('strong','',e.symbol),
      text(alert?'tag amber':'tag',action),label(short ? ago(e.time) : dateTime(e.time))),
      div('reason',e.reason),label(e.strategy)));
  }
  return box;
}

function overview() {
  const notice = data.activity.find(e=>alerts.has(e.action));
  const worker = el('section','panel worker',heading('Worker',label('Paper')),
    div('step',steps[data.step] || states[data.state]),
    div('pair',label('Last successful check'),text('',dateTime(data.heartbeat))),
    div('pair',label('Snapshot created'),text('',dateTime(data.time))),
    div('pair',label(data.open?'Scheduled close':'Next NYSE open'),
      text('',dateTime(data.open?data.nextClose:data.nextOpen))));
  if (notice) worker.append(button('Recent alert · '+notice.symbol+' '+actions[notice.action].toLowerCase()+
    ' · '+dateTime(notice.time)+' ›',()=>{ filter='alerts'; navigate('activity') },'alert'));
  return div('dashboard',div('stack',hero(),worker),div('stack',holdings(true),activity(true)));
}

function render() {
  const current = document.activeElement;
  const index = [...$('body').querySelectorAll('summary,button')].indexOf(current);
  $('body').replaceChildren(data ? (page==='overview' ? overview() :
    page==='holdings' ? holdings(false) : activity(false)) : '');
  if (index>=0) $('body').querySelectorAll('summary,button')[index]?.focus({preventScroll:true});
  updateStatus();
  lastPricing = pricingKey();
}

function pricingKey() {
  return (data?.lots || []).map(r=>old(r.quoteTime,60) ? 's' : 'f').join('');
}

function navigate(next) {
  page = next;
  for (const b of document.querySelectorAll('nav button')) {
    if (b.dataset.page === page) b.setAttribute('aria-current','page');
    else b.removeAttribute('aria-current');
  }
  render();
  window.scrollTo(0,0);
}

async function refresh() {
  if (pending || document.hidden) return;
  const controller = new AbortController();
  pending = controller;
  const timeout = setTimeout(()=>controller.abort(),6000);
  $('refresh').disabled = true;
  try {
    const response = await fetch('/snapshot.json', {cache:'no-store', credentials:'omit',
      redirect:'error', signal:controller.signal});
    if (pending !== controller) return;
    if (!response.ok) {
      connection='missing';
      data=null;
    } else {
      const next = await response.json();
      if (pending !== controller) return;
      if (next.version !== 1 || !Number.isFinite(Date.parse(next.time))) throw Error();
      data=next;
      received=new Date().toISOString();
      connection='online';
    }
  } catch {
    if (pending === controller) connection='offline';
  } finally {
    clearTimeout(timeout);
    if (pending === controller) {
      pending=null;
      $('refresh').disabled=false;
      render();
    }
  }
}

function init() {
  for (const b of document.querySelectorAll('nav button')) b.onclick=()=>{
    filter='all';
    navigate(b.dataset.page);
  };
  $('refresh').onclick=refresh;
  document.addEventListener('visibilitychange',()=>{
    if (document.hidden) {
      pending?.abort();
      pending=null;
      connection='checking';
      document.body.classList.add('hidden');
      updateStatus();
    } else {
      document.body.classList.remove('hidden');
      refresh();
    }
  });
  window.addEventListener('online',refresh);
  window.addEventListener('offline',()=>{connection='offline'; updateStatus()});
  if ('serviceWorker' in navigator && location.protocol==='https:') {
    navigator.serviceWorker.register('/sw.js').catch(()=>{});
  }
  setInterval(refresh,20000);
  setInterval(()=>{
    if (document.hidden) return;
    if (pricingKey() !== lastPricing) render();
    else updateStatus();
  },1000);
  refresh();
}
if (typeof document !== 'undefined') init();
