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
const paperOnly = typeof document !== 'undefined' && document.documentElement.hasAttribute('data-paper-only');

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
  const status = $('status');
  if (status.dataset.key !== title) {
    status.dataset.key = title;
    status.className = cls;
    status.replaceChildren(text('dot',''),title);
  }
  $('beat').textContent = data && !stale && data.heartbeat ? ago(data.heartbeat) : '';
  $('market').textContent = !data || stale || old(data.heartbeat,90) ? '' : data.open ? 'NYSE open' : 'NYSE closed';
  $('mode').textContent = data?.demo ? 'Demo' : 'Paper';
  const timing = $('timing');
  if (!data) {
    $('checks').textContent = 'No worker details received.';
    timing.textContent = connection === 'checking' ? '' :
      'No snapshot available. Check the laptop and private connection.';
    return;
  }
  const wake = Date.parse(data.nextOpen) - 30 * 60000;
  const maySleep = (!data.open || Date.parse(data.nextClose) < Date.now()) && wake > Date.now();
  timing.textContent = stale ? 'Last snapshot · ' + dateTime(data.time) +
    (maySleep ? '. Laptop may be asleep. Scheduled wake ' + dateTime(wake) + '.' : '. Current status unknown.') : '';
}

function workerChecks() {
  if (!data) return;
  const row = (k,v) => div('pair',label(k),text('',v));
  $('checks').replaceChildren(
    row('Reported state',steps[data.step] || states[data.state]),
    row('Last successful check',dateTime(data.heartbeat)),
    row('Snapshot created',clock(data.time)),
    row('Received on device',clock(received)),
    row(data.open?'Scheduled close':'Next NYSE open',dateTime(data.open?data.nextClose:data.nextOpen)));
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

function percent(n, decimals=2) {
  return Number.isFinite(n) ? (n > 0 ? '+' : '') + n.toFixed(decimals) + '%' : '—';
}

// One horizontal strip represents actual cost weights, using the same order as the rows.
function allocation(groups, cost) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 1000 8');
  svg.setAttribute('preserveAspectRatio','none');
  svg.setAttribute('aria-hidden','true');
  svg.classList.add('allocation');
  let offset=0;
  groups.forEach(([,lots],i)=>{
    const amount = 1000 * summary(lots).cost/cost;
    const rect = document.createElementNS(svg.namespaceURI,'rect');
    rect.setAttribute('x',offset);
    rect.setAttribute('width',Math.max(0,amount));
    rect.setAttribute('height',8);
    rect.setAttribute('class','swatch'+i%6);
    svg.append(rect);
    offset+=amount;
  });
  return svg;
}

function hero() {
  const rows = data.lots;
  const {cost,pnl,value,saved} = summary(rows || []);
  const groups = group(rows || [],'symbol');
  const pct = pnl !== null && cost ? percent(pnl/cost*100) : '';
  const total = cash(rows ? value : null);
  const [whole,cents] = total.split('.');
  const box = el('section','hero',div('pair',label('Holdings value'),label('USD')),
    div('total',whole,cents ? text('cents','.' + cents) : ''),
    div('profit',text(tone(pnl),signed(rows ? pnl : null)),
      text(tone(pnl),pct),text('','Open P&L')));
  if (cost) {
    box.append(div('pair exposure',label('Cost allocation'),text('',cash(cost)+' invested')),
      allocation(groups,cost));
  }
  if (rows && pnl === null) box.append(div('hint','A bid is missing. Total value and P&L are unavailable.'));
  else if (saved) box.append(div('hint','Includes saved bids over a minute old.'));
  return box;
}

function heading(title, other) {
  return div('heading',el('h2','',title),other || '');
}

function positionRow([name, rows], key, index, totalCost) {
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
  const weight = (100*cost/totalCost).toFixed(1)+'%';
  details.append(el('summary','',text('barMark swatch'+ (index%6),''),
    div('identity',el('strong','',name),label(line)),
    div('right value',text('',cash(pnl === null ? null : cost+pnl)),label(weight+' cost')),
    div('right',el('strong',tone(pnl),signed(pnl)),label(saved ? 'Saved bid' :
      pnl === null ? 'No valid bid' : percent(pnl/cost*100))),text('chev','›')));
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
  const box = el('section','panel book',heading('Holdings',short ?
    button('All holdings →',()=>navigate('holdings')) : label('USD')));
  if (!short) box.append(choices([['symbol','Ticker'],['strategy','Strategy']],grouping,
    v=>{grouping=v; render()}));
  if (!data.lots) box.append(div('empty','Holdings unavailable until the worker identifies its account.'));
  else if (!groups.length) box.append(div('empty','No open worker positions.'));
  else {
    box.append(div('columns',label(key==='symbol'?'Ticker':'Strategy'),label('Value'),label('Open P&L')));
    const total = summary(data.lots).cost;
    groups.slice(0,short?5:undefined).forEach((g,i)=>box.append(positionRow(g,key,i,total)));
  }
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
    button('All activity →',()=>{ filter='all'; navigate('activity') }) : label('Local time')));
  if (!short) box.append(choices([['all','All'],['orders','Orders'],['alerts','Alerts']],filter,
    v=>{filter=v; render()}));
  const events = data.activity.filter(e => short || filter==='all' || (filter==='alerts' ?
    alerts.has(e.action) : ['submitted','filled','partial','external','canceled','expired',
      'rejected','unconfirmed'].includes(e.action)));
  if (!events.length) box.append(div('empty','No matching events in this snapshot.'));
  for (const e of events.slice(0,short?4:undefined)) {
    const alert = alerts.has(e.action);
    const action = (e.side ? e.side+' ' : '') + actions[e.action].toLowerCase();
    box.append(div('event', el('time','',short ? clock(e.time).slice(0,5) : dateTime(e.time).replace(',','')),
      div('eventBody',div('eventHead',el('strong','',e.symbol),
        text(alert?'tag amber':'tag',action)),div('reason',e.reason),label(e.strategy))));
  }
  return box;
}

const weeklyReasons = {
    band:'Ask outside ±1% of IEX open', quote:'No fresh quote', opening:'Missing 09:30 IEX bar',
    canceled:'Order canceled unfilled', rejected:'Order rejected', expired:'Order expired',
    partial:'Partial fill', pending:'Awaiting order confirmation', filled:'Filled',
    blocked:'Waiting for another order', budget:'Below minimum after limits', asset:'Ineligible asset',
    sale:'Paused after external sale', opposing:'Opposing order', mismatch:'Holdings mismatch',
    timeout:'Window or quote expired', unknown:'No specific reason recorded'
  };

function weeklyCard(report) {
  const {slots, day, closed} = report;
  const full = slots.filter(r=>r.reason==='filled').length;
  const partial = slots.filter(r=>r.reason==='partial').length;
  const pending = slots.filter(r=>r.reason==='pending').length;
  const left = slots.length-full-partial-pending;
  const details = el('details','weekly');
  const key = 'weekly/'+day;
  details.open = expanded.has(key);
  details.addEventListener('toggle',()=>{
    if (!details.isConnected) return;
    if (details.open) expanded.add(key);
    else expanded.delete(key);
  });
  const status = [left ? left+(closed?' missed':' waiting') : '', partial ? partial+' partial' : '',
    pending ? pending+' pending' : ''].filter(Boolean).join(' · ');
  const groups = new Map();
  for (const r of slots) {
    if (!groups.has(r.reason)) groups.set(r.reason,[]);
    groups.get(r.reason).push(r);
  }
  const sorted = [...groups].sort((a,b)=>b[1].length-a[1].length);
  const names = {weekly_adaptive:'Adaptive', weekly_followers:'Followers',
    weekly_coordinated:'Coordinated', weekly_independent:'Independent'};
  details.append(el('summary','',div('pair',label('Weekly buys · '+day),label(closed?'Closed':'In progress')),
    div('weekTotal',el('strong','',full+' / '+slots.length+' filled'),text('amber',status)),
    ...sorted.filter(([code])=>code!=='filled').map(([code,rows])=>
      div('reason',rows.length+' · '+weeklyReasons[code])),
    text('link','View reasons and stocks')));
  for (const [code,rows] of sorted) {
    details.append(div('weekGroup',div('reason',rows.length+' · '+weeklyReasons[code]),
      label(rows.map(r=>r.symbol+' ('+names[r.arm]+')').join(' · '))));
  }
  details.append(label('One slot per strategy and stock. Last recorded check during 09:31–09:35 New York, or actual paper order status.'));
  return details;
}

function fastComparison(report) {
  const sim=report.simulation;
  const stage = {live:'Live IEX samples',provisional:'Awaiting quote audit',
    audited:'Audited replay',backfill:'Historical replay'}[sim.phase];
  const box=el('section','fastComparison',heading('5s simulation',label(stage)));
  box.append(div('pair',label(report.day+' · Weekly entries'),label('Fills · Invested')));
  const line=(name,r)=>div('pair',text('',name),
    el('strong','',r.fills+'/'+report.slots.length+' · '+cash(r.spent/100)));
  box.append(line('Paper worker',sim.paper));
  if(sim.control) box.append(line('20s model',sim.control));
  box.append(line(sim.control?'5s model':'5s provisional',sim.fast));
  if(sim.recorded) box.append(line('5s observed',sim.recorded));
  if(sim.adjusted) box.append(line('5s with delays',sim.adjusted),
    label('Retrospective · '+sim.matched+' paper outcomes, including '+sim.unfilled+
      ' unfilled. Other slots use modeled fills.'));
  const diff=sim.fast.spent-sim.paper.spent;
  box.append(div('reason','5s quote model vs paper · '+signed(diff/100)),
    label(sim.polls+' checks · Independent reservations · Simulation only'));
  if(sim.control) box.append(label('Same IEX and consolidated quotes for both models. '+
    (sim.recorded ? sim.recordedPolls+' actual polls.' : 'No live 5s samples.')));
  else box.append(label('Preliminary IEX fills. Consolidated review follows the entry window.'));
  if(sim.unchecked) box.append(label('Fractional eligibility unverified for '+sim.unchecked+' simulated orders.'));
  if(sim.fast.net!=null && sim.paper.net!=null) box.append(div('reason',
    'Bid-marked net · Paper '+signed(sim.paper.net/100)+' · 5s '+signed(sim.fast.net/100)));
  return box;
}

function overview() {
  const notice = data.activity.find(e=>alerts.has(e.action));
  const worker = el('section','worker',heading('Worker',label('Received '+clock(received))),
    div('step',steps[data.step] || states[data.state]),
    div('pair',label('Successful check'),text('',clock(data.heartbeat))),
    div('pair',label(data.open?'Scheduled close':'Next NYSE open'),
      text('',dateTime(data.open?data.nextClose:data.nextOpen))));
  if (notice) {
    const link = button('',()=>{ filter='alerts'; navigate('activity') },'alert');
    link.append(text('flag','!'),text('',notice.symbol+' · '+actions[notice.action]),
      label(dateTime(notice.time)),text('chev','›'));
    worker.append(link);
  }
  const weekly=data.weekly;
  return div('dashboard',hero(),weekly ? div('weeklyArea',weeklyCard(weekly),
    weekly.simulation ? fastComparison(weekly) : '') : '',holdings(true),worker,activity(true));
}

function render() {
  workerChecks();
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

function expireSnapshot() {
  if (!data || !old(data.time,300)) return false;
  data=null;
  received=null;
  expanded.clear();
  if (connection !== 'offline') connection='missing';
  return true;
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
      if (next.version !== 1 || old(next.time,300) || (paperOnly && next.demo !== false)) {
        data=null;
        connection='missing';
        return;
      }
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

function themeControls() {
  const toggle = $('theme');
  const apply = dark => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    toggle.setAttribute('aria-label',dark ? 'Switch to light mode' : 'Switch to dark mode');
    document.querySelector('meta[name=theme-color]').content = dark ? '#101113' : '#fdfdfb';
  };
  // Only the appearance choice is persisted on this device.
  let saved;
  try { saved = localStorage.getItem('ql-appearance') } catch {}
  apply(saved !== 'light');
  toggle.onclick=()=>{
    apply(document.documentElement.dataset.theme !== 'dark');
    try { localStorage.setItem('ql-appearance',document.documentElement.dataset.theme) } catch {}
  };
}

function init() {
  themeControls();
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
      data=null;
      received=null;
      expanded.clear();
      $('body').replaceChildren();
      $('checks').replaceChildren();
      document.body.classList.add('hidden');
      updateStatus();
    } else {
      document.body.classList.remove('hidden');
      refresh();
    }
  });
  window.addEventListener('online',refresh);
  window.addEventListener('offline',()=>{connection='offline'; updateStatus()});
  if (!paperOnly && 'serviceWorker' in navigator && location.protocol==='https:') {
    navigator.serviceWorker.register('/sw.js').catch(()=>{});
  }
  setInterval(refresh,20000);
  setInterval(()=>{
    if (document.hidden) return;
    if (expireSnapshot() || pricingKey() !== lastPricing) render();
    else updateStatus();
  },1000);
  refresh();
}
if (typeof document !== 'undefined') init();
