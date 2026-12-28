'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function source(name) {
  return fs.readFileSync(path.join(__dirname, '../../src/quantlab/monitor/web', name), 'utf8');
}
const app = vm.createContext({AbortController, setTimeout, clearTimeout});
vm.runInContext(source('app.js'), app);
const check = (d, link='online') => app.health(d,link)[0];
const time = (age=0) => new Date(Date.now()-age*1000).toISOString();
const current = () => ({time:time(),heartbeat:time(10),state:'active'});

test('connection state takes precedence over old worker health',()=>{
  const data = current();
  assert.equal(check(data),'Worker running');
  assert.equal(check(data,'offline'),'Offline');
  assert.equal(check(null,'missing'),'Snapshot unavailable');
  assert.equal(check({...data,heartbeat:time(91)}),'Heartbeat overdue');
  assert.equal(check({...data,time:time(91)}),'Stale snapshot');
  assert.equal(check({...data,time:time(-100)}),'Stale snapshot');
  assert.equal(check({...data,state:'retrying'}),'Reconnecting to Alpaca');
  assert.equal(check({...data,state:'stopped'}),'Worker stopped');
  assert.equal(check({...data,state:'closed'}),'Waiting for market');
  assert.equal(check({...data,heartbeat:null,state:'starting'}),'Starting');
});

test('partial lots combine exactly, preserving small fractional holdings',()=>{
  const lots = [{symbol:'XYZ',strategy:'A',qty:'0.000000001',entry:50,pnl:null,bid:null},
    {symbol:'XYZ',strategy:'B',qty:'2.3',entry:100,pnl:11,bid:105,quoteTime:time(65)}];
  assert.equal(app.group(lots,'symbol').length,1);
  assert.equal(app.group(lots,'strategy').length,2);
  assert.equal(app.quantity(lots),'2.300000001');
  const sums=app.summary(lots);
  assert.equal(sums.value,null);
  assert.equal(sums.pnl,null);
  assert.equal(sums.saved,true);
  assert.equal(app.summary([]).pnl,0);
  assert.equal(app.summary([{...lots[1],quoteTime:time(5)}]).saved,false);
});

test('refresh reads one fixed route, labels network loss and clears rejected data',async()=>{
  const refresh = app.refresh;
  const snapshot = {...current(),version:1};
  const calls = [];
  app.document = {hidden:false,getElementById:()=>({})};
  app.render = ()=>{};
  app.fetch = async (url,options)=>{
    calls.push(url);
    assert.equal(options.cache,'no-store');
    assert.equal(options.redirect,'error');
    assert.equal(options.credentials,'omit');
    assert.equal(options.method,undefined);
    return {ok:true, json:async()=>snapshot};
  };
  await refresh();
  assert.deepEqual(calls,['/snapshot.json']);
  assert.equal(vm.runInContext('connection',app),'online');
  app.fetch=async()=>{throw Error()};
  await refresh();
  assert.equal(vm.runInContext('connection',app),'offline');
  app.fetch=async()=>({ok:false});
  await refresh();
  assert.equal(vm.runInContext('connection',app),'missing');
  assert.equal(vm.runInContext('data',app),null);
});

test('paper shell refuses demo, expired and future snapshots and clears offline data',async()=>{
  const isolated=vm.createContext({AbortController,setTimeout,clearTimeout,document:{
    documentElement:{hasAttribute:key=>key==='data-paper-only'},hidden:false,getElementById:()=>({})
  }});
  vm.runInContext(source('app.js').replace("if (typeof document !== 'undefined') init();",''),isolated);
  isolated.render=()=>{};
  const valid={...current(),version:1,demo:false};
  for (const fields of [{demo:true},{time:time(301)},{time:time(-12)}]) {
    isolated.fetch=async()=>({ok:true,json:async()=>({...valid,...fields})});
    await isolated.refresh();
    assert.equal(vm.runInContext('data',isolated),null);
  }
  isolated.fetch=async()=>({ok:true,json:async()=>valid});
  await isolated.refresh();
  assert.equal(vm.runInContext('data.demo',isolated),false);
  valid.time=time(301);
  assert.equal(vm.runInContext("connection='offline';expireSnapshot()",isolated),true);
  assert.equal(vm.runInContext('data',isolated),null);
});

test('the offline cache only stores static interface files',async()=>{
  const events={};
  let saved;
  const scope={URL,self:{location:{origin:'https://demo.invalid'},
    addEventListener:(name,fn)=>{events[name]=fn}},
    caches:{open:async()=>({addAll:items=>{saved=items}})}};
  vm.runInNewContext(source('sw.js'),scope);
  let ready;
  events.install({waitUntil:p=>{ready=p}});
  await ready;
  assert.deepEqual([...saved].sort(),['/','/app.js','/icon.png','/manifest.webmanifest','/style.css']);
  for (const route of ['/snapshot.json','/snapshot.json?q=1','/api/worker','/other']) {
    events.fetch({request:{url:'https://demo.invalid'+route,method:'GET'},
                  respondWith:()=>assert.fail('Private route intercepted')});
  }
});

test('theme changes stay on the device and never trigger a request',()=>{
  let caption;
  const toggle={setAttribute:(key,value)=>{if(key==='aria-label')caption=value}};
  const dataset={};
  const writes=[];
  const scope={document:{
    documentElement:{dataset},getElementById:()=>toggle,querySelector:()=>({})
  },localStorage:{
    getItem:()=>null,setItem:(key,value)=>writes.push([key,value])
  },fetch:()=>assert.fail('Appearance must not send requests')};
  const isolated=vm.createContext({});
  vm.runInContext(source('app.js'),isolated);
  Object.assign(isolated,scope);
  isolated.themeControls();
  assert.equal(dataset.theme,'dark');
  assert.equal(caption,'Switch to light mode');
  toggle.onclick();
  assert.equal(dataset.theme,'light');
  toggle.onclick();
  assert.deepEqual(writes,[['ql-appearance','light'],['ql-appearance','dark']]);
  isolated.localStorage.getItem=()=> 'light';
  isolated.themeControls();
  assert.equal(dataset.theme,'light');
  isolated.localStorage=undefined;
  isolated.themeControls();
  toggle.onclick();
  assert.equal(dataset.theme,'light');
});

test('backgrounding clears holdings and ignores pending responses',async()=>{
  const isolated=vm.createContext({AbortController,setTimeout,clearTimeout,setInterval:()=>{}});
  vm.runInContext(source('app.js'),isolated);
  const el={replaceChildren(){},classList:{add(){}}};
  const callbacks={};
  isolated.document={hidden:false,getElementById:()=>el,querySelectorAll:()=>[],
    body:el,addEventListener:(name,fn)=>{callbacks[name]=fn}};
  isolated.window={addEventListener(){}};
  isolated.navigator={};
  isolated.themeControls=isolated.updateStatus=()=>{};
  let respond;
  isolated.fetch=()=>new Promise(resolve=>{respond=resolve});
  vm.runInContext('data={lots:[1]};init()',isolated);
  isolated.document.hidden=true;
  callbacks.visibilitychange();
  respond({ok:true,json:async()=>({...current(),version:1})});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(vm.runInContext('data',isolated),null);
  assert.equal(vm.runInContext('pending',isolated),null);
});
