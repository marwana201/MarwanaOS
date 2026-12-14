import { AnimationRuntime, AnimationPlayback, assertAnimationSpec } from './animationRuntime.js'
import { CanvasAnimationRenderer } from './animationRenderer.js'
export class PreviewDocumentStore {
  constructor (canvas = null, onState = () => {}, onSpec = () => {}) { this.canvas=canvas; this.ctx=canvas?.getContext?.('2d'); this.runtime=null; this.playback=null; this.renderer=new CanvasAnimationRenderer(); this.disposed=false; this.raf=0; this.done=new Set(); this.onState=onState; this.onSpec=onSpec; this.bounds=null }
  render () { if (!this.ctx || !this.playback) return; const c=this.canvas; this.ctx.clearRect(0,0,c.width,c.height); this.renderer.render(this.ctx,this.playback.state(),{cam:this._camera(),dpr:1,cfg:null}) }
  // Pas de camera zodat scene.coordinate_system op het canvas past;
  // zonder bounds valt de renderer terug op een neutrale cam.
  _camera () { const w=this.canvas.width,h=this.canvas.height,b=this.bounds||{}; const nums=[b.xmin,b.xmax,b.ymin,b.ymax]; if(!nums.every(Number.isFinite)||b.xmax<=b.xmin||b.ymax<=b.ymin)return{x:w/2,y:h/2,z:1}; const z=0.9*Math.min(w/(b.xmax-b.xmin),h/(b.ymax-b.ymin)); return{x:w/(2*z)-(b.xmin+b.xmax)/2,y:h/(2*z)-(b.ymin+b.ymax)/2,z} }
  // Fit de camera op de werkelijke entity-geometry (meerdere
  // tijdstippen zodat geanimeerde objecten niet buiten beeld vallen).
  fitBounds () {
    const rt=this.runtime; if(!rt||typeof rt.stateAt!=='function')return null
    let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity,found=false
    const dur=Math.max(1,rt.duration||0)
    for(let i=0;i<=4;i++){
      let st; try{st=rt.stateAt(dur*i/4)}catch{continue}
      for(const e of (st?.entities?.values?.()||[])){
        if(e?.visible===false)continue
        const pts=Array.isArray(e.points)?e.points:(e.position?[e.position]:[])
        for(const p of pts){if(p&&Number.isFinite(p.x)&&Number.isFinite(p.y)){found=true;x0=Math.min(x0,p.x);x1=Math.max(x1,p.x);y0=Math.min(y0,p.y);y1=Math.max(y1,p.y)}}
      }
    }
    if(!found)return null
    const pad=Math.max(x1-x0,y1-y0)*0.18+1
    return{xmin:x0-pad,xmax:x1+pad,ymin:y0-pad,ymax:y1+pad}
  }
  refit () { this.bounds=this.fitBounds()||this.bounds; this.render() }
  command ({id, command, payload={}}) { if(this.disposed) throw Error('preview_disposed'); if(id&&this.done.has(id)) return; if(id)this.done.add(id); if(['initialize_preview','update_animation'].includes(command)){assertAnimationSpec(payload.spec);this.playback?.dispose();this.runtime=new AnimationRuntime(payload.spec);this.playback=new AnimationPlayback(this.runtime,1);this.bounds=this.fitBounds()||payload.spec.scene?.coordinate_system||null;this.onSpec(payload.spec)} else if(command==='set_parameter'){this.runtime.setParameter(payload.name,payload.value);this.bounds=this.fitBounds()||this.bounds} else if(command==='play')this.playback.play(); else if(command==='pause')this.playback.pause(); else if(command==='stop')this.playback.stop(); else if(command==='seek')this.playback.seek(payload.value); else if(command==='set_speed')this.playback.setSpeed(payload.value); else if(command==='dispose_preview'){this.dispose();return}else throw Error('unknown_command'); this.render(); this.onState(this.state()) }
  state () { return { time_ms:this.playback?.position || 0, duration_ms:this.runtime?.duration || 0, playing:!!this.playback?.playing, speed:this.playback?.speed || 1 } }
  start () { if (typeof requestAnimationFrame !== 'function') return; const frame=()=>{if(this.disposed)return;if(this.playback?.playing){this.playback.tick(16);this.render();this.onState(this.state())}this.raf=requestAnimationFrame(frame)};this.raf=requestAnimationFrame(frame) }
  dispose () { this.disposed=true; if(typeof cancelAnimationFrame==='function')cancelAnimationFrame(this.raf); this.playback?.dispose(); this.done.clear() }
}
export class PreviewBridge {
  constructor (store, { token, fetcher = null, interval = 500, onStatus = () => {} } = {}) { this.store=store; this.token=token; this.fetcher=fetcher||((path,options)=>fetch(path,options)); this.interval=interval; this.onStatus=onStatus; this.timer=0; this.running=false; this.busy=Promise.resolve() }
  async request (path, options = {}) { const headers={...(options.headers||{}),'X-Preview-Token':this.token}; return this.fetcher(path,{...options,headers}) }
  async acknowledge (id, ok, error = '') { const response=await this.fetcher('/__preview_command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({command:'ack',token:this.token,id,ok,error})}); const data=await response.json(); if(!data.ok)throw Error(data.error||'ack_failed') }
  async pollOnce () { if(!this.running) return; try { const response=await this.request('/__preview_poll'); const data=await response.json(); if(!data.ok) throw Error(data.error||'poll_failed'); for(const command of data.commands||[]) { this.busy=this.busy.then(async()=>{ try { this.store.command(command); await this.acknowledge(command.id,true); this.onStatus('ready') } catch(error) { await this.acknowledge(command.id,false,String(error.message||error)); this.onStatus('error',String(error.message||error)) } }); await this.busy } } catch(error) { this.onStatus('reconnecting',String(error.message||error)) } }
  start () { if(this.running||!this.token) return; this.running=true; this.pollOnce(); this.timer=setInterval(()=>this.pollOnce(),this.interval) }
  stop () { this.running=false; if(this.timer)clearInterval(this.timer); this.timer=0 }
  async send (command,payload={}) { const response=await this.fetcher('/__preview_command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:this.token,command,payload})}); const data=await response.json(); if(!data.ok)throw Error(data.error||'command_failed'); return data.id }
}
if (typeof document !== 'undefined') {
  const status=document.getElementById('status'); const time=document.getElementById('time'); const range=document.getElementById('timeline'); const token=new URLSearchParams(location.search).get('token')
  const paramsPanel=document.getElementById('params'); const scenesPanel=document.getElementById('scenes')
  // WP-10 scene-navigatie: didactics.scenes met at_ms → klikbare
  // chips die de playback naar het scene-startpunt seeken. AI-specs
  // zonder scene-markeringen krijgen gewoon geen balk.
  let sceneChips=[]
  function buildScenes (spec) {
    if(!scenesPanel)return
    scenesPanel.innerHTML=''; sceneChips=[]
    const scenes=((spec?.didactics?.scenes)||[]).filter(s=>s&&Number.isFinite(s.at_ms))
    if(!scenes.length)return
    for(const sc of scenes){
      const b=document.createElement('button'); b.type='button'; b.className='scene'
      const ph=sc.phase?`<span class="ph">${sc.phase}</span>`:''
      b.innerHTML=ph+String(sc.title||'Scene')
      b.dataset.at=String(sc.at_ms)
      b.title=sc.role?String(sc.role):''
      b.addEventListener('click',()=>{try{bridge.send('seek',{value:Number(sc.at_ms)})}catch{/* bridge nog niet klaar */}})
      scenesPanel.append(b); sceneChips.push({el:b,at_ms:Number(sc.at_ms)})
    }
    markScene(0)
  }
  function markScene (t) {
    if(!sceneChips.length)return
    let active=sceneChips[0]
    for(const c of sceneChips){ if(t>=c.at_ms-1) active=c }
    for(const c of sceneChips)c.el.classList.toggle('active',c===active)
  }
  const SUP={'0':'⁰','1':'¹','2':'²','3':'³','4':'⁴','5':'⁵','6':'⁶','7':'⁷','8':'⁸','9':'⁹'}
  const pretty=(n)=>String(n).replace(/\d/g,ch=>SUP[ch]||ch)
  const fmt=(v)=>{const n=Number(v);return Number.isInteger(n)?String(n):String(Math.round(n*100)/100)}
  const paramRows=new Map()
  function buildParams (spec) {
    if(!paramsPanel)return; paramsPanel.innerHTML=''; paramRows.clear()
    const defs=(spec?.scene?.parameters)||{}
    const names=Object.keys(defs); if(!names.length)return
    paramsPanel.style.cssText='display:flex;flex-wrap:wrap;gap:14px;margin-top:12px;padding:10px 12px;background:#111b2e;border-radius:12px'
    for(const name of names){
      const d=defs[name]; const row=document.createElement('div'); row.style.cssText='display:flex;flex-direction:column;gap:4px;min-width:140px;flex:1'
      const head=document.createElement('div'); head.style.cssText='display:flex;justify-content:space-between;font-size:12px;color:#9fb3d1'
      const label=document.createElement('span'); label.textContent=pretty(name); label.title=name; label.style.cssText='font-weight:600;letter-spacing:.02em'
      const value=document.createElement('span'); value.textContent=fmt(d.value); value.dataset.paramValue=name; value.style.cssText='font-variant-numeric:tabular-nums;font-weight:600'
      head.append(label,value); row.append(head)
      if(typeof d.expr==='string'&&d.expr.trim()){const note=document.createElement('div');note.style.cssText='font-size:11px;color:#64748b';note.textContent='afgeleid · automatisch';row.append(note)}
      else{
        const input=document.createElement('input'); input.type='range'; input.min=d.min; input.max=d.max; input.step=d.step&&d.step>0?d.step:(d.max-d.min)/200||1; input.value=d.value; input.dataset.param=name; input.style.cssText='accent-color:#7aa2ff;width:100%;cursor:pointer'
        input.addEventListener('input',()=>{try{const v=store.runtime.setParameter(name,Number(input.value));value.textContent=fmt(v);store.refit();syncDerived()}catch{/* ongeldige waarde negeren */}})
        row.append(input); paramRows.set(name,input)
      }
      paramsPanel.append(row)
    }
  }
  function syncDerived(){if(!paramsPanel)return;for(const span of paramsPanel.querySelectorAll('[data-param-value]')){const n=span.dataset.paramValue;const v=store.runtime?.parameters?.get?.(n);if(typeof v==='number')span.textContent=fmt(v)}}
  const store=new PreviewDocumentStore(document.getElementById('preview'),(s)=>{if(time)time.textContent=`${s.time_ms} / ${s.duration_ms} ms`;if(range){range.max=s.duration_ms||1;range.value=s.time_ms}markScene(s.time_ms||0)},(spec)=>{buildParams(spec);buildScenes(spec)}); const bridge=new PreviewBridge(store,{token,onStatus:(state,detail)=>{if(status)status.textContent=detail?`${state}: ${detail}`:state}}); store.start(); bridge.start(); document.getElementById('play')?.addEventListener('click',()=>bridge.send(store.playback?.playing?'pause':'play')); document.getElementById('stop')?.addEventListener('click',()=>bridge.send('stop')); range?.addEventListener('input',()=>bridge.send('seek',{value:Number(range.value)})); document.getElementById('speed')?.addEventListener('change',(e)=>bridge.send('set_speed',{value:Number(e.target.value)})); window.addEventListener('beforeunload',()=>{bridge.stop();store.dispose()}); window.__mathAnimationPreview={store,bridge} }
