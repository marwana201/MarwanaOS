import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { PreviewDocumentStore, PreviewBridge } from '../src/math/animationPreviewApp.js'

const spec = { format:'MarwanaMathAnimation', schema_version:1, id:'a', title_key:'x', duration_ms:1000, loop:false, scene:{coordinate_system:{xmin:-2,xmax:2,ymin:-2,ymax:2},parameters:{p:{min:0,max:2,value:1,step:1}},entities:[{id:'P',type:'point',position:{x:0,y:0}}]}, timeline:[], math:{}, provenance:{source:'manual'} }
const ctx = { clearRect(){}, save(){}, restore(){}, beginPath(){}, arc(){}, fill(){}, stroke(){}, moveTo(){}, lineTo(){}, fillText(){}, set lineCap(_){},set lineJoin(_){},set strokeStyle(_){},set fillStyle(_){},set lineWidth(_){} }
const canvas = { width:400,height:300,getContext:()=>ctx }
let calls=[]
const fetcher=async (path, options={})=>({json:async()=>{calls.push([path,options]); if(path==='/__preview_poll')return {ok:true,commands:[{id:'1',command:'initialize_preview',payload:{spec}},{id:'2',command:'set_parameter',payload:{name:'p',value:2}},{id:'3',command:'play',payload:{}}]}; return {ok:true,id:'x'} }})
const store=new PreviewDocumentStore(canvas); let renders=0; const real=store.renderer.render.bind(store.renderer); store.renderer.render=(...args)=>{renders++;return real(...args)}
const bridge=new PreviewBridge(store,{token:'t',fetcher}); bridge.running=true; await bridge.pollOnce(); await bridge.pollOnce()
assert.equal(store.runtime.parameterValues().p,2); assert.equal(store.playback.playing,true); assert.ok(renders>=3); assert.equal(calls.filter(([p])=>p==='/__preview_command').length,6)
store.command({id:'4',command:'seek',payload:{value:500}}); store.command({id:'4',command:'seek',payload:{value:0}}); assert.equal(store.playback.position,500)
const source=readFileSync(new URL('../src/math/animationPreviewApp.js',import.meta.url),'utf8'); assert.ok(!source.includes("from '../main.js'")); assert.ok(!source.includes('WebStorageBackend')); assert.ok(!source.includes('insertExternal'))
store.dispose(); console.log('animation-preview-bridge: passed')
