import assert from 'node:assert/strict';
import {PreviewCache} from './web/downloads.js';

const cache=new PreviewCache();
assert.equal(cache.limit,256*1024*1024);
const sizes=[96,87,87,2];
const calls=[];
globalThis.fetch=async (url,options)=>{
  assert.equal(options.cache,'no-store');
  calls.push(url);
  const n=Number(url.split('peer-')[1].split('?')[0]);
  return {ok:true,headers:new Headers(),arrayBuffer:async()=>new ArrayBuffer(sizes[n]*1024*1024)};
};
const get=(id,version='r1')=>cache.get({id:'peer-'+id,version});
await get(0);
await get(1);
await get(0);
await get(2);
assert.equal(cache.bytes,183*1024*1024);
assert.deepEqual([...cache.files.keys()],['/media/peer-0?v=r1','/media/peer-2?v=r1']);
await Promise.all([get(3),get(3)]);
await get(3,'r2');
assert.equal(calls.length,5);
cache.clear();
assert.equal(cache.bytes,0);
assert.equal(cache.files.size,0);
console.log('Passed 256 MiB eviction, reuse, concurrent requests, revision isolation and release.');

const owner={cancelled:false,run:async()=>{throw Error('Cancelled')}};
const first=cache.get({id:'peer-3',version:'shared'},owner);
const other=get(3,'shared');
owner.cancelled=true;
await assert.rejects(first,/Cancelled/);
assert.equal((await other).size,2*1024*1024);
cache.clear();
console.log('Passed independent cancellation with a shared texture.');

// Exercise large budgets without allocating a gigabyte in the test process.
globalThis.fetch=async()=>({ok:true,headers:new Headers(),arrayBuffer:async()=>({byteLength:90*1024**2})});
for(const mb of [1024,512,256]){
  cache.resize(mb);
  for(let i=0;i<12;i++)await get(i,'budget-'+mb);
  assert.equal(cache.files.size,Math.floor(mb/90));
  assert.ok(cache.bytes<=mb*1024**2);
  assert.ok([...cache.files.keys()].at(-1).includes('peer-11'));
}
assert.throws(()=>cache.resize(10000));
cache.clear();
console.log('Passed 256 MB, 512 MB and 1 GB budgets, downsizing and invalid sizes.');
