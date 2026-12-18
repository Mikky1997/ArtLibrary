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
