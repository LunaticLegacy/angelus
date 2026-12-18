/** Model discovery UI regression checks with deferred backend responses. */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const en=JSON.parse(await readFile(new URL('../frontend/static/locales/en.json',import.meta.url)));
const zh=JSON.parse(await readFile(new URL('../frontend/static/locales/zh-CN.json',import.meta.url)));
assert.deepEqual(Object.keys(en).sort(),Object.keys(zh).sort());
function element() {
  return {value:'',dataset:{},children:[],events:{},attributes:{},setAttribute(name,value){this.attributes[name]=value;},
    addEventListener(type, fn){this.events[type]=fn;},dispatchEvent(event){this.events[event.type]?.(event);},
    replaceChildren(){this.children=[];},appendChild(node){this.children.push(node);}};
}
globalThis.document={documentElement:{dataset:{}},querySelector:()=>null,querySelectorAll:()=>[],createElement:element};
globalThis.localStorage={getItem:()=> 'en',setItem(){}};
Object.defineProperty(globalThis,'navigator',{value:{language:'en'}});
globalThis.fetch=async url=>({ok:true,json:async()=>url.includes('zh-CN')?zh:en});
const {initI18n,setLocale}=await import('../frontend/static/i18n.js');
await initI18n();
const {createModelPicker}=await import('../frontend/static/components/model-picker.js');
const input=element(),list=element(),button=element(),feedback=element(),source=element();
list.id='models';input.value='custom-model';let draft={provider:'openai',api_url:'https://one.test/v1'};
let pending=[];
const picker=createModelPicker({input,list,button,feedback,sources:[source],readDraft:()=>({...draft}),
 fetchModels:()=>new Promise((resolve,reject)=>pending.push({resolve,reject}))});
const first=button.events.click();assert.equal(button.disabled,true);assert.equal(input.value,'custom-model');
draft.api_url='https://two.test/v1';source.events.input();
const second=button.events.click();
pending[1].resolve({models:[{id:'new-model',name:'New Model'},{id:'second-model',name:'Second Model'}],has_more:false});await second;
pending[0].resolve({models:[{id:'old-model',name:'Old Model'}]});await first;
assert.equal(list.children.length,2);assert.equal(list.children[0].children[1].textContent,'new-model');
assert.equal(input.value,'custom-model');assert.equal(button.disabled,false);
assert.equal(list.hidden,false);
list.children[0].events.click();assert.equal(input.value,'new-model');
assert.equal(list.children.length,2);assert.equal(list.children[0].attributes['aria-pressed'],'true');
list.children[1].events.click();assert.equal(input.value,'second-model');
assert.equal(list.children.length,2);assert.equal(list.children[1].attributes['aria-pressed'],'true');
input.value='second';input.dispatchEvent(new Event('input'));
assert.equal(list.children.length,1);assert.equal(list.children[0].children[1].textContent,'second-model');
list.children[0].events.click();assert.equal(input.value,'second-model');assert.equal(list.children.length,2);
input.value='custom-model';input.dispatchEvent(new Event('input'));
assert.match(list.children[0].textContent,/custom-model/);
input.value='';input.dispatchEvent(new Event('input'));assert.equal(list.children.length,2);
input.value='custom-model';
assert.match(feedback.textContent,/Fetched 2 models/);
await setLocale('zh-CN');picker.refresh();assert.match(feedback.textContent,/已获取 2 个模型/);
const failed=button.events.click();pending[2].reject(new Error('Denied'));await failed;
assert.equal(feedback.dataset.state,'failed');assert.equal(input.value,'custom-model');assert.equal(button.disabled,false);
assert.equal(list.hidden,true);
const empty=button.events.click();pending[3].resolve({models:[]});await empty;assert.equal(feedback.dataset.state,'empty');
console.log('PASS: locale parity, draft invalidation, stale result rejection, selection preserves candidates, explicit filtering, manual ID preserved, errors and empty lists.');
