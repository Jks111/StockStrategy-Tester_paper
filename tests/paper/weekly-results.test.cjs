'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function node(){
  return {
    children:[], textContent:'', dataset:{},
    append(...args){ this.children.push(...args); },
    replaceChildren(...args){ this.children=args; },
    insertRow(){ const row=node(); this.append(row); return row; },
    insertCell(){ return this.insertRow(); },
    addEventListener(){},
    querySelector(){return node();},
    get valueText(){
      return [this.textContent,...this.children.map(c=>typeof c==='string'?c:c.valueText)].join(' ');
    }
  };
}
const slots=['filled','filled','band','quote','opening','canceled','partial','pending','unknown']
  .map((reason,i)=>({symbol:'X'+i, arm:'weekly_adaptive',reason}));
const weekly={day:'2026-12-28',closed:true,slots};
const source=name=>fs.readFileSync(path.join(__dirname,'../../src/quantlab',name),'utf8');

test('phone overview splits missed slots, partial and pending and labels open window',()=>{
  const ctx=vm.createContext({});
  vm.runInContext(source('monitor/web/app.js'),ctx);
  ctx.document={createElement:node};
  const text=ctx.weeklyCard(weekly).valueText;
  assert.match(text,/2 \/ 9 filled/);
  assert.match(text,/5 missed · 1 partial · 1 pending/);
  assert.match(text,/1 · No fresh quote/);
  assert.match(text,/1 · Order canceled unfilled/);
  assert.match(text,/X4 \(Adaptive\)/);
  assert.match(ctx.weeklyCard({...weekly,closed:false}).valueText,/5 waiting/);
});

test('laptop report uses paper outcomes and clears the previous view',()=>{
  const nodes={};
  const ctx=vm.createContext({document:{getElementById:id=>nodes[id]??=node(),createElement:node}});
  vm.runInContext(source('ui/weekly-observation.js').replace('return {refresh};','return {showBuys,clearBuys};'),ctx);
  const panel=vm.runInContext('weeklyObservation',ctx);
  panel.showBuys(weekly);
  assert.match(nodes['wb-summary'].textContent,/2 \/ 9 filled · 1 partial · 1 pending · 5 missed/);
  assert.equal(nodes['wb-rows'].children.length,9);
  assert.match(nodes['wb-groups'].valueText,/No specific reason recorded/);
  panel.clearBuys('Unavailable');
  assert.equal(nodes['wb-rows'].children.length,0);
  assert.equal(nodes['wb-details'].hidden,true);
});
