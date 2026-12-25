((root) => {
  'use strict';
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
  const valid=x=>typeof x==='number'&&Number.isFinite(x);
  const identity=p=>p?JSON.stringify([p.reproductor||'',p.titulo||'',p.artista||'',p.album||'']):'';
  class PlaybackClock {
    constructor(){this.reset();}
    reset(){this.anchor=0;this.position=null;this.correction=0;this.playing=false;this.rate=1;this.signature='';this.seen=0;this.duration=null;this.lastObserved=-Infinity;}
    sample(p,now=performance.now(),wall=Date.now()) {
      if(p&&valid(p.observado_en)&&p.observado_en<this.lastObserved)return;
      if(!p||!valid(p.posicion_seg)||!valid(p.observado_en)||p.posicion_seg<0){this.reset();return;}
      const rawAge=wall/1000-p.observado_en;
      const age=clamp(rawAge,0,15);
      if(rawAge>15){this.reset();return;}
      const sig=[p.posicion_seg,p.observado_en,p.estado,p.velocidad].join('|');
      if(sig===this.signature){
        if(rawAge<=6)this.seen=now;
        return;
      }
      const playing=p.estado==='Playing';
      const rate=valid(p.velocidad)?clamp(p.velocidad,0.25,4):1;
      const target=p.posicion_seg+(playing?age*rate:0);
      const previous=this.at(now);
      const diff=previous===null?Infinity:target-previous;
      // Solo suavizar jitter mínimo (<0.25 s); cualquier adelanto/retroceso en YouTube engancha al instante
      const smooth=playing&&this.playing&&Math.abs(diff)<0.25;
      this.position=smooth?previous:target;
      this.correction=smooth?diff:0;
      this.lastObserved=p.observado_en;
      this.playing=playing;this.rate=rate;this.anchor=now;this.seen=now;this.signature=sig;
      this.duration=valid(p.duracion_seg)?p.duracion_seg:null;
    }
    at(now=performance.now()) {
      if(this.position===null||now-this.seen>6000)return null;
      const elapsed=Math.max(0,(now-this.anchor)/1000);
      const result=this.position+(this.playing?elapsed*this.rate:0)+this.correction*(1-Math.exp(-elapsed/0.3));
      return clamp(result,0,this.duration??Infinity);
    }
  }
  function activeLine(lines,position) {
    if(!valid(position))return -1;
    let lo=0,hi=lines.length-1,found=-1;
    while(lo<=hi){const mid=(lo+hi)>>1;if(valid(lines[mid].inicio)&&lines[mid].inicio<=position){found=mid;lo=mid+1;}else hi=mid-1;}
    return found>=0&&(!valid(lines[found].fin)||position<lines[found].fin)?found:-1;
  }
  // Mantiene el foco del scroll en la última línea cantada durante pausas instrumentales o huecos entre versos,
  // evitando que el track vuelva al principio (línea 0) en bucle entre verso y verso.
  function anchorLine(lines,position) {
    if(!Array.isArray(lines)||!lines.length||!valid(position))return 0;
    let lo=0,hi=lines.length-1,found=-1;
    while(lo<=hi){const mid=(lo+hi)>>1;if(valid(lines[mid].inicio)&&lines[mid].inicio<=position){found=mid;lo=mid+1;}else hi=mid-1;}
    if(found<0)return 0;
    const next=lines[found+1];
    if(next&&valid(next.inicio)&&valid(lines[found].fin)&&position>=lines[found].fin&&next.inicio-position<=0.45){
      return found+1;
    }
    return found;
  }
  const MOTION_PROFILES=Object.freeze({
    suave:Object.freeze({slidePx:14,enterSec:0.24,leadSec:0.04,lineSlidePx:16}),
    media:Object.freeze({slidePx:24,enterSec:0.30,leadSec:0.06,lineSlidePx:26}),
    expresiva:Object.freeze({slidePx:34,enterSec:0.36,leadSec:0.08,lineSlidePx:36}),
  });
  const VALID_STYLES=new Set(['simple','flujo','cinetico','sencillo']);
  function normalizePlayerKey(name){
    const raw=String(name||'').trim().toLowerCase();
    if(!raw)return '';
    if(raw.includes('spotify'))return 'spotify';
    if(raw.includes('firefox')||raw.includes('zen')||raw.includes('librewolf'))return 'firefox';
    if(raw.includes('chrome')||raw.includes('chromium')||raw.includes('brave')||raw.includes('edge')||raw.includes('vivaldi')||raw.includes('opera'))return 'chromium';
    if(raw.includes('vlc'))return 'vlc';
    if(raw.includes('mpv'))return 'mpv';
    return raw.split('.')[0].replace(/[^a-z0-9_-]+/g,'').slice(0,32);
  }
  function playerLabel(name){
    const key=normalizePlayerKey(name);
    if(key==='spotify')return 'Spotify';
    if(key==='firefox')return 'Firefox';
    if(key==='chromium')return 'Chrome';
    if(key==='vlc')return 'VLC';
    if(key==='mpv')return 'mpv';
    return key?key[0].toUpperCase()+key.slice(1):'General';
  }
  function resolveOffsetSec(opciones,playerName,trackOffsetSec){
    const pk=normalizePlayerKey(playerName);
    const map=opciones&&typeof opciones.desfases_reproductor==='object'&&opciones.desfases_reproductor?opciones.desfases_reproductor:null;
    let baseMs=0;
    if(pk&&map&&valid(map[pk]))baseMs=map[pk];
    else if(valid(opciones?.desfase_ms))baseMs=opciones.desfase_ms;
    return baseMs/1000+(valid(trackOffsetSec)?trackOffsetSec:0);
  }
  function computeWordKineticState(word,lineStart,position,opts={}){
    if(!word||!valid(word.inicio)||!valid(word.fin)||!valid(position)){
      return {reveal:0,progress:0,opacity:0,slideFactor:1,singing:false};
    }
    const dur=Math.max(0.06,word.fin-word.inicio);
    const progress=clamp((position-word.inicio)/dur,0,1);
    const singing=progress>0&&progress<1;
    if(opts.reducedMotion){
      return {reveal:1,progress,opacity:1,slideFactor:0,singing};
    }
    if(opts.instant){
      const reached=position>=word.inicio-0.02;
      return {reveal:reached?1:0,progress,opacity:reached?1:0,slideFactor:0,singing};
    }
    const prof=MOTION_PROFILES[opts.intensity]||MOTION_PROFILES.media;
    const enterDur=clamp(Math.min(prof.enterSec,dur*0.85),0.07,prof.enterSec);
    const lead=Math.min(prof.leadSec,dur*0.25);
    const enterStart=Math.max(valid(lineStart)?lineStart:word.inicio,word.inicio-lead);
    const raw=clamp((position-enterStart)/enterDur,0,1);
    const reveal=1-Math.pow(1-raw,3);
    const opacity=raw<=0.001?0:clamp(Math.pow(raw,0.72),0,1);
    return {reveal,progress,opacity,slideFactor:1-reveal,singing};
  }
  function computeLateralRowLayout(widths,states,containerWidth,opts={}){
    const count=widths.length;
    const offsets=new Array(count).fill(0);
    if(!count||!valid(containerWidth)||containerWidth<=0){
      return {offsets,span:0,anchorLeft:0};
    }
    const slidePx=opts.reducedMotion?0:(valid(opts.slidePx)?opts.slidePx:24);
    const naturalLefts=Array.isArray(opts.naturalLefts)&&opts.naturalLefts.length===count?opts.naturalLefts:null;
    let totalW=0,span=0,activeEdge=0;
    const nat=new Array(count);
    for(let i=0;i<count;i++){
      const w=Math.max(0,Number(widths[i])||0);
      nat[i]=naturalLefts?naturalLefts[i]:totalW;
      totalW+=w;
      const rev=clamp(Number(states[i]?.reveal)||0,0,1);
      span+=rev*w;
      if(rev>0.001)activeEdge=span;
    }
    const baseAnchorFor = (w) => (opts.alignStart ? 0 : (opts.alignEnd ? containerWidth - w : (containerWidth - w) / 2));
    if(opts.reducedMotion){
      const baseAnchor=totalW<=containerWidth
        ?baseAnchorFor(totalW)
        :clamp(containerWidth*0.68-activeEdge,containerWidth-totalW,0);
      // En movimiento reducido todas las palabras ocupan su posición final sin desplazamiento progresivo.
      let accR=0;
      for(let i=0;i<count;i++){
        offsets[i]=baseAnchor+accR-nat[i];
        accR+=Math.max(0,Number(widths[i])||0);
      }
      return {offsets,span:totalW,anchorLeft:baseAnchor};
    }
    if(span<=0.5){
      const startAnchor=opts.alignStart?0:(opts.alignEnd?containerWidth:containerWidth/2);
      for(let i=0;i<count;i++)offsets[i]=startAnchor+slidePx-nat[i];
      return {offsets,span:0,anchorLeft:startAnchor};
    }
    let anchorLeft;
    if(span<=containerWidth){
      anchorLeft=baseAnchorFor(span);
    }else{
      // Si la frase supera el ancho compacto, desplaza la ventana siguiendo la palabra cantada sin encoger la fuente.
      anchorLeft=clamp(containerWidth*0.72-activeEdge,containerWidth-span,0);
    }
    let acc=0;
    for(let i=0;i<count;i++){
      const w=Math.max(0,Number(widths[i])||0);
      const st=states[i]||{reveal:0,slideFactor:1};
      const rev=clamp(Number(st.reveal)||0,0,1);
      const sf=clamp(Number(st.slideFactor)||0,0,1);
      const targetX=anchorLeft+acc+sf*slidePx;
      offsets[i]=targetX-nat[i];
      acc+=rev*w;
    }
    return {offsets,span,anchorLeft};
  }
  function computeLineKineticState(line,position,opts={}){
    if(!line||!valid(line.inicio)||!valid(position)){
      return {reveal:0,progress:0,opacity:0,tx:0};
    }
    const end=valid(line.fin)&&line.fin>line.inicio?line.fin:line.inicio+3;
    const dur=Math.max(0.2,end-line.inicio);
    const progress=clamp((position-line.inicio)/dur,0,1);
    if(opts.reducedMotion||opts.instant){
      return {reveal:1,progress,opacity:1,tx:0};
    }
    const prof=MOTION_PROFILES[opts.intensity]||MOTION_PROFILES.media;
    const enterDur=clamp(Math.min(prof.enterSec*1.15,dur*0.42),0.12,prof.enterSec*1.15);
    const raw=clamp((position-line.inicio)/enterDur,0,1);
    const reveal=1-Math.pow(1-raw,3);
    const tx=(1-reveal)*prof.lineSlidePx*(opts.alignEnd?-1:1);
    const opacity=clamp(0.14+0.86*reveal,0,1);
    return {reveal,progress,opacity,tx};
  }
  function barLyricState(lines,position) {
    const empty={text:'',backing:'',alignEnd:false,chorus:false,lineIndex:-1,lineStart:null,lineEnd:null,words:null,bgWords:null,bgStart:null,bgEnd:null,timed:false};
    if(!Array.isArray(lines)||!lines.length||!valid(position)||!lines.some(l=>valid(l?.inicio)))return empty;
    const pack=(cur,idx,bg,bgWords,bgStart,bgEnd)=>({
      text:String(cur.texto||'').trim()||'♪ ···',
      backing:bg||'',
      alignEnd:cur.alineacion==='fin',
      chorus:!!cur.coro,
      lineIndex:idx,
      lineStart:valid(cur.inicio)?cur.inicio:null,
      lineEnd:valid(cur.fin)?cur.fin:null,
      words:Array.isArray(cur.palabras)&&cur.palabras.length?cur.palabras:null,
      bgWords:Array.isArray(bgWords)&&bgWords.length?bgWords:null,
      bgStart:valid(bgStart)?bgStart:null,
      bgEnd:valid(bgEnd)?bgEnd:null,
      timed:true,
    });
    const idx=activeLine(lines,position);
    if(idx>=0){
      const cur=lines[idx];
      if(cur.seccion)return empty;
      const f=cur.fondo;
      let bg='',bgW=null,bgS=null,bgE=null;
      if(f&&f.texto){
        const hasW=Array.isArray(f.palabras)&&f.palabras.length>0;
        const due=!hasW||(valid(f.inicio)&&valid(f.fin)&&position>=f.inicio-0.18&&position<=f.fin+0.35);
        if(due){bg=String(f.texto).trim();bgW=hasW?f.palabras:null;bgS=f.inicio;bgE=f.fin;}
      }
      return pack(cur,idx,bg,bgW,bgS,bgE);
    }
    const first=lines[0];
    if(valid(first.inicio)&&position<first.inicio){
      return first.inicio-position<=1.2?{...empty,text:'♪ ···'}:empty;
    }
    const anc=anchorLine(lines,position);
    const cur=lines[anc];
    const next=lines[anc+1];
    const sinceEnd=cur&&valid(cur.fin)?position-cur.fin:0;
    const untilNext=next&&valid(next.inicio)?next.inicio-position:Infinity;
    if(!next&&sinceEnd>5.0)return empty;
    if(untilNext<=0.45&&next&&!next.seccion){
      const nt=String(next.texto||'').trim();
      if(nt)return pack(next,anc+1,'',null,null,null);
    }
    if(sinceEnd<=5.0||untilNext<=1.5){
      return cur?pack(cur,anc,'',null,null,null):{...empty,text:'♪ ···'};
    }
    return {...empty,text:'♪ ···'};
  }
  // Texto estable para la barra contraída del Notch: nunca parpadea al título/clima en pausas cortas entre versos.
  function barLyricText(lines,position) {
    return barLyricState(lines,position).text;
  }
  /**
   * Divide un verso largo en bloques visualmente equilibrados que caben en `maxWidth`.
   * Evita bloques desbalanceados (ej. 9 palabras + 1) usando programación dinámica sobre el ancho objetivo.
   */
  function partitionBalancedChunks(widths,maxWidth){
    const n=Array.isArray(widths)?widths.length:0;
    if(!n)return [];
    const safeW=widths.map(v=>Math.max(0,Number(v)||0));
    const pref=new Array(n+1).fill(0);
    for(let i=0;i<n;i++)pref[i+1]=pref[i]+safeW[i];
    const total=pref[n];
    const limit=valid(maxWidth)&&maxWidth>24?maxWidth:Infinity;
    if(total<=limit+1||n===1){
      return [{start:0,end:n,width:total}];
    }
    // Conteo mínimo de bloques necesarios (greedy) para conocer el equilibrio ideal
    let minK=1,cur=0;
    for(let i=0;i<n;i++){
      if(cur>0&&cur+safeW[i]>limit){minK++;cur=safeW[i];}
      else cur+=safeW[i];
    }
    const ideal=total/minK;
    const dp=Array.from({length:minK+1},()=>new Float64Array(n+1).fill(Infinity));
    const prev=Array.from({length:minK+1},()=>new Int32Array(n+1).fill(-1));
    dp[0][0]=0;
    for(let k=1;k<=minK;k++){
      for(let i=k;i<=n;i++){
        for(let j=k-1;j<i;j++){
          if(!Number.isFinite(dp[k-1][j]))continue;
          const w=pref[i]-pref[j];
          // Permitir que una sola palabra supere el límite si no queda otra opción
          if(w>limit&&i-j>1)continue;
          const diff=w-ideal;
          const cost=dp[k-1][j]+diff*diff;
          if(cost<dp[k][i]){
            dp[k][i]=cost;
            prev[k][i]=j;
          }
        }
      }
    }
    // Reconstruir partición óptima; respaldo greedy si algún borde extremo no converge
    if(Number.isFinite(dp[minK][n])){
      const chunks=[];
      let idx=n;
      for(let k=minK;k>=1;k--){
        const start=prev[k][idx];
        chunks.push({start,end:idx,width:pref[idx]-pref[start]});
        idx=start;
      }
      chunks.reverse();
      return chunks;
    }
    const greedy=[];
    let start=0,acc=0;
    for(let i=0;i<n;i++){
      if(acc>0&&acc+safeW[i]>limit){
        greedy.push({start,end:i,width:acc});
        start=i;acc=safeW[i];
      }else{
        acc+=safeW[i];
      }
    }
    if(start<n)greedy.push({start,end:n,width:acc});
    return greedy;
  }
  /**
   * Selecciona el bloque activo a partir de la posición real del reproductor.
   * - Con tiempos por palabra: cambia justo cuando inicia la primera palabra del siguiente bloque.
   * - Con tiempos solo por línea: avanza proporcionalmente al peso visual de cada bloque.
   */
  function selectActiveChunk(chunks,words,lineStart,lineEnd,position){
    if(!Array.isArray(chunks)||chunks.length<=1||!valid(position))return 0;
    if(Array.isArray(words)&&words.length){
      let activeIdx=0;
      for(let c=1;c<chunks.length;c++){
        const firstWord=words[chunks[c].start];
        if(firstWord&&valid(firstWord.inicio)&&position>=firstWord.inicio-0.08){
          activeIdx=c;
        }
      }
      return activeIdx;
    }
    if(!valid(lineStart))return 0;
    const end=valid(lineEnd)&&lineEnd>lineStart?lineEnd:lineStart+3;
    const prog=clamp((position-lineStart)/Math.max(0.2,end-lineStart),0,1);
    const totalW=chunks.reduce((s,c)=>s+Math.max(1,c.width||1),0);
    let acc=0;
    for(let c=0;c<chunks.length-1;c++){
      acc+=Math.max(1,chunks[c].width||1)/totalW;
      if(prog<acc)return c;
    }
    return chunks.length-1;
  }
  const wordProgress=(word,position)=>clamp((position-word.inicio)/(word.fin-word.inicio),0,1);
  const model={
    PlaybackClock,activeLine,anchorLine,barLyricText,barLyricState,wordProgress,
    MOTION_PROFILES,normalizePlayerKey,playerLabel,resolveOffsetSec,
    computeWordKineticState,computeLateralRowLayout,computeLineKineticState,
    partitionBalancedChunks,selectActiveChunk,
  };
  if(typeof module!=='undefined'&&module.exports){module.exports=model;return;}
  const make=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el;};
  const SVG_PREV='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 19 8.5 12 18 5v14Z"/><rect x="5" y="5" width="2" height="14" rx="1"/></svg>';
  const SVG_PLAY='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 4.5 19.5 12 7.5 19.5V4.5Z"/></svg>';
  const SVG_PAUSE='<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="4.5" width="4.2" height="15" rx="1.4"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.4"/></svg>';
  const SVG_NEXT='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5 15.5 12 6 19V5Z"/><rect x="17" y="5" width="2" height="14" rx="1"/></svg>';
  const SVG_VINYL='<svg viewBox="0 0 64 64" class="cm-vinyl-svg lyrics-vinyl" aria-hidden="true"><defs><linearGradient id="lv-sheen" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ffffff" stop-opacity="0.24"/><stop offset="48%" stop-color="#ffffff" stop-opacity="0.02"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0.16"/></linearGradient></defs><circle cx="32" cy="32" r="29" class="cmv-disc"/><circle cx="32" cy="32" r="24" class="cmv-groove"/><circle cx="32" cy="32" r="19" class="cmv-groove"/><circle cx="32" cy="32" r="14" class="cmv-groove"/><circle cx="32" cy="32" r="29" fill="url(#lv-sheen)"/><circle cx="32" cy="32" r="10.5" class="cmv-label"/><circle cx="32" cy="32" r="3" class="cmv-hole"/></svg>';
  const cleanArtist=v=>String(v||'').replace(/\s*-\s*Topic$/i,'').trim();
  function buildKineticFragment(text,opts={}){
    const frag=document.createDocumentFragment();
    const raw=String(text||'');
    if(!raw)return frag;
    const parts=raw.split(/(\s+)/);
    let total=0;
    for(const part of parts){if(part&&!/^\s+$/.test(part))total++;}
    const maxStagger=Number.isFinite(opts.staggerMs)?opts.staggerMs:62;
    const maxWave=Number.isFinite(opts.maxWaveMs)?opts.maxWaveMs:440;
    const baseDelay=Number.isFinite(opts.baseDelayMs)?opts.baseDelayMs:0;
    const step=total>1?Math.min(maxStagger,Math.max(26,Math.round(maxWave/total))):0;
    let idx=0;
    for(const part of parts){
      if(!part)continue;
      if(/^\s+$/.test(part)){frag.append(document.createTextNode(part));continue;}
      const mask=make('span','kl-mask');
      const seg=make('span','kl-seg',part);
      seg.style.setProperty('--kl-d',`${baseDelay+idx*step}ms`);
      mask.append(seg);
      frag.append(mask);
      idx++;
    }
    return frag;
  }
  root.TakiLyrics=Object.freeze({...model,buildKineticFragment,create({host,request,notice,control,demo=false,resize=()=>{},onLiveLine=()=>{}}){
    const clock=new PlaybackClock();
    const reduced=matchMedia('(prefers-reduced-motion: reduce)');
    const trackOffsets=new Map();
    const lineMetrics=new Map();
    let visible=false,barActive=false,barForce=false,optionsLoaded=false,disposed=false,busy=false,frame=0,barFrame=0,poll=0,barTick=0,barPoll=0,music=null,currentKey='',renderKey='',active=-2,lastAnchor=-2,revision=0,lastBarKey='',lastTickPos=null,lastBarPos=null;
    let manualScroll=false,manualScrollY=0,manualScrollTimer=0,touchStartY=null;
    let data={
      estado:'desactivado',lineas:[],tipo:'ninguna',
      validacion:{estado:'sin_referencia',diferencia_seg:null},
      opciones:{activo:false,desfase_ms:0,modo_barra:'cancion',estilo_letras:'simple',intensidad_movimiento:'media',mostrar_contexto:true,versos_largos:'bloques',ocultar_micro_letra:true,desfases_reproductor:{}},
    };
    const wrap=make('div','lyrics-player');
    wrap.dataset.lyricStyle='simple';
    wrap.dataset.motionIntensity='media';
    wrap.dataset.showContext='true';
    const side=make('div','lyrics-record');
    const artWrap=make('div','lyrics-art-wrap');
    const art=make('div','lyrics-art');
    const fallback=make('span','lyrics-art-fallback');fallback.setAttribute('aria-hidden','true');fallback.innerHTML=SVG_VINYL;
    const image=make('img','lyrics-cover');image.alt='';image.hidden=true;image.addEventListener('error',()=>{image.hidden=true;fallback.hidden=false;});
    art.append(fallback,image);
    artWrap.append(art);
    const heading=make('strong','lyrics-title','Tu música, aquí');
    const artist=make('span','lyrics-artist','Spotify · YouTube');
    const controls=make('div','lyrics-controls');
    const previous=make('button','lyrics-ctrl'),play=make('button','lyrics-ctrl lyrics-play'),next=make('button','lyrics-ctrl');
    previous.innerHTML=SVG_PREV;play.innerHTML=SVG_PLAY;next.innerHTML=SVG_NEXT;
    for(const [button,action,label] of [[previous,'previous','Anterior'],[play,'play-pause','Reproducir o pausar'],[next,'next','Siguiente']]){
      button.type='button';button.setAttribute('aria-label',label);button.title=label;
      button.addEventListener('click',async()=>{button.disabled=true;try{await control(action,button);}finally{button.disabled=false;}});controls.append(button);
    }
    const timing=make('div','lyrics-timing');
    const elapsed=make('span','','0:00'),duration=make('span','','—');
    const progress=make('div','lyrics-progress'),progressFill=make('i');progress.append(progressFill);progress.setAttribute('aria-hidden','true');timing.append(elapsed,duration);
    const styleSelect=make('select','lyrics-style-select');
    styleSelect.setAttribute('aria-label','Estilo de presentación de letras');
    for(const [val,lbl] of [['flujo','Cinético · lateral'],['simple','Resaltado estable'],['cinetico','Cascada vertical'],['sencillo','Texto sencillo']]){
      const opt=document.createElement('option');opt.value=val;opt.textContent=lbl;styleSelect.append(opt);
    }
    side.append(artWrap,heading,artist,controls,progress,timing,styleSelect);
    const right=make('div','lyrics-pane');
    const syncBar=make('div','lyrics-sync-bar');syncBar.hidden=true;
    const syncMsg=make('span','lyrics-sync-msg');
    const syncReset=make('button','lyrics-sync-reset','Restablecer');syncReset.type='button';syncReset.hidden=true;
    syncBar.append(syncMsg,syncReset);
    const statusWrap=make('div','lyrics-status-wrap');
    const status=make('p','lyrics-status');status.setAttribute('role','status');
    const enableBtn=make('button','lyrics-enable-btn','Activar letras');enableBtn.type='button';enableBtn.hidden=true;
    statusWrap.append(status,enableBtn);
    const viewport=make('div','lyrics-viewport');viewport.tabIndex=0;viewport.setAttribute('aria-label','Letra de la canción');
    const track=make('div','lyrics-track');viewport.append(track);
    const interlude=make('div','lyrics-interlude');interlude.setAttribute('aria-hidden','true');interlude.hidden=true;
    const interDots=[make('i'),make('i'),make('i')];interlude.append(...interDots);
    const followBtn=make('button','lyrics-follow-btn','Volver a la línea actual');followBtn.type='button';followBtn.hidden=true;
    viewport.append(interlude,followBtn);
    right.append(syncBar,statusWrap,viewport);wrap.append(side,right);host.append(wrap);
    let lineNodes=[],wordNodes=[],leadNodes=[],backingNodes=[];
    const format=s=>valid(s)?`${Math.floor(s/60)}:${String(Math.floor(s%60)).padStart(2,'0')}`:'—';
    const currentStyle=()=>VALID_STYLES.has(data.opciones?.estilo_letras)?data.opciones.estilo_letras:'simple';
    const currentIntensity=()=>MOTION_PROFILES[data.opciones?.intensidad_movimiento]?data.opciones.intensidad_movimiento:'media';
    const showContextEnabled=()=>data.opciones?.mostrar_contexto!==false;
    const currentOffsetSec=()=>resolveOffsetSec(data.opciones,music?.reproductor,trackOffsets.get(currentKey));
    function clearManualScroll(snap=false){
      clearTimeout(manualScrollTimer);manualScrollTimer=0;
      manualScroll=false;followBtn.hidden=true;
      if(snap&&lastAnchor>=0&&lineNodes[lastAnchor]){
        const row=lineNodes[lastAnchor];
        const y=viewport.clientHeight*0.42-row.offsetTop-row.offsetHeight/2;
        manualScrollY=Math.round(y);
        track.style.setProperty('--scroll-y',`${manualScrollY}px`);
      }
    }
    function applyManualDelta(deltaY){
      if(!(data.tipo==='linea'||data.tipo==='palabra')||!lineNodes.length)return;
      if(!manualScroll){
        const cur=parseFloat(track.style.getPropertyValue('--scroll-y'))||0;
        manualScrollY=cur;
      }
      const maxY=Math.round(viewport.clientHeight*0.45);
      const minY=Math.min(0,Math.round(viewport.clientHeight*0.55-track.scrollHeight));
      manualScrollY=clamp(Math.round(manualScrollY-deltaY),minY,maxY);
      manualScroll=true;
      followBtn.hidden=false;
      track.style.setProperty('--scroll-y',`${manualScrollY}px`);
      clearTimeout(manualScrollTimer);
      manualScrollTimer=setTimeout(()=>clearManualScroll(true),5500);
    }
    const onWheel=e=>{
      if(!(data.tipo==='linea'||data.tipo==='palabra')||!lineNodes.length)return;
      e.preventDefault();
      applyManualDelta(e.deltaY);
    };
    const onTouchStart=e=>{if(e.touches?.length===1)touchStartY=e.touches[0].clientY;};
    const onTouchMove=e=>{
      if(touchStartY===null||!e.touches?.length)return;
      const dy=touchStartY-e.touches[0].clientY;
      touchStartY=e.touches[0].clientY;
      if(Math.abs(dy)>2)applyManualDelta(dy);
    };
    const onTouchEnd=()=>{touchStartY=null;};
    const onKeyDown=e=>{
      if(!(data.tipo==='linea'||data.tipo==='palabra')||!lineNodes.length)return;
      if(e.key==='ArrowDown'){e.preventDefault();applyManualDelta(42);}
      else if(e.key==='ArrowUp'){e.preventDefault();applyManualDelta(-42);}
      else if(e.key==='Home'||e.key==='Escape'){if(manualScroll){e.preventDefault();clearManualScroll(true);}}
    };
    viewport.addEventListener('wheel',onWheel,{passive:false});
    viewport.addEventListener('touchstart',onTouchStart,{passive:true});
    viewport.addEventListener('touchmove',onTouchMove,{passive:true});
    viewport.addEventListener('touchend',onTouchEnd,{passive:true});
    viewport.addEventListener('keydown',onKeyDown);
    followBtn.addEventListener('click',()=>clearManualScroll(true));
    let resizeObs=null;
    if(typeof ResizeObserver==='function'){
      resizeObs=new ResizeObserver(()=>{lineMetrics.clear();});
      resizeObs.observe(viewport);
    }
    const onReducedChange=()=>{lineMetrics.clear();lastBarKey='';if(visible)tick(performance.now(),false);emitLiveLine();};
    if(typeof reduced.addEventListener==='function')reduced.addEventListener('change',onReducedChange);
    const updateSyncBanner=()=>{
      const val=data.validacion||{};
      const hasTimed=(data.tipo==='linea'||data.tipo==='palabra')&&data.lineas.length>0;
      const isPlain=data.tipo==='texto'&&data.lineas.length>0;
      const custom=trackOffsets.get(currentKey);
      const isMismatched=val.estado==='desfasada';
      const show=(hasTimed&&(isMismatched||valid(custom)))||isPlain;
      syncBar.hidden=!show;
      viewport.classList.toggle('is-tap-sync',show);
      if(!show)return;
      if(isPlain){
        syncMsg.textContent='Letra sin tiempos sincronizados · lectura estática';
        syncReset.hidden=true;
      }else if(valid(custom)){
        const sign=custom>=0?'+':'−';
        syncMsg.textContent=`Sincronizado para este video (${sign}${Math.abs(custom).toFixed(1)} s)`;
        syncReset.hidden=false;
      }else{
        const diff=valid(val.diferencia_seg)?Math.round(Math.abs(val.diferencia_seg)):null;
        syncMsg.textContent=diff?`Video distinto al audio (${diff} s) · toca la línea actual`:'Toca la línea actual para sincronizar';
        syncReset.hidden=true;
      }
    };
    let savingOffset=false;
    const persistTrackOffset=ms=>{
      if(demo)return;
      savingOffset=true;
      request('/musica/letras',{desfase_pista_ms:ms}).catch(()=>{}).finally(()=>{savingOffset=false;});
    };
    syncReset.addEventListener('click',()=>{
      trackOffsets.delete(currentKey);
      active=-2;lastAnchor=-2;lastBarKey='';lastTickPos=null;
      clearManualScroll(false);
      updateSyncBanner();
      tick(performance.now(),false);
      emitLiveLine();
      persistTrackOffset(null);
    });
    function syncStyleButtons(){
      const style=currentStyle();
      const intensity=currentIntensity();
      const showCtx=showContextEnabled();
      wrap.dataset.lyricStyle=style;
      wrap.dataset.motionIntensity=intensity;
      wrap.dataset.showContext=String(showCtx);
      if(styleSelect.value!==style)styleSelect.value=style;
    }
    styleSelect.addEventListener('change',()=>{
      const next=styleSelect.value;
      if(VALID_STYLES.has(next))setOptions({estilo_letras:next});
    });
    function emitLiveLine(now=performance.now(),forceEmit=false){
      const mode=data.opciones?.modo_barra==='letra'?'letra':'cancion';
      const style=currentStyle();
      const intensity=currentIntensity();
      const longLines=data.opciones?.versos_largos==='desplazar'?'desplazar':'bloques';
      const hideMicOnLyric=data.opciones?.ocultar_micro_letra!==false;
      let state={text:'',backing:'',alignEnd:false,chorus:false,lineIndex:-1,lineStart:null,lineEnd:null,words:null,bgWords:null,bgStart:null,bgEnd:null,timed:false};
      let adjusted=null;
      let jumped=false;
      const valEst=data.validacion?.estado||'sin_referencia';
      const syncedAllowed=valEst!=='desfasada'||valid(trackOffsets.get(currentKey));
      if(barActive&&(barForce||mode==='letra')&&data.opciones?.activo&&syncedAllowed&&(data.tipo==='linea'||data.tipo==='palabra')&&data.lineas.length){
        const pos=clock.at(now);
        adjusted=pos===null?null:pos+currentOffsetSec();
        if(adjusted!==null&&lastBarPos!==null&&Math.abs(adjusted-lastBarPos)>0.65)jumped=true;
        lastBarPos=adjusted;
        state=barLyricState(data.lineas,adjusted);
      }else{
        lastBarPos=null;
      }
      const liveText=state.text;
      const text=mode==='letra'?liveText:'';
      const backing=mode==='letra'||barForce?state.backing:'';
      const key=`${mode}\0${style}\0${intensity}\0${longLines}\0${hideMicOnLyric?1:0}\0${text}\0${liveText}\0${backing}\0${state.lineIndex}\0${state.alignEnd?1:0}\0${state.chorus?1:0}`;
      const continuous=(style==='flujo'||(longLines==='bloques'&&!!liveText))&&!!liveText&&adjusted!==null;
      if(key!==lastBarKey||forceEmit||continuous){
        lastBarKey=key;
        onLiveLine({
          text,mode,style,intensity,longLines,hideMicOnLyric,liveText,backing,
          alignEnd:state.alignEnd,chorus:state.chorus,
          lineIndex:state.lineIndex,lineStart:state.lineStart,lineEnd:state.lineEnd,
          words:state.words,bgWords:state.bgWords,bgStart:state.bgStart,bgEnd:state.bgEnd,
          position:adjusted,playing:clock.playing,jumped,reducedMotion:reduced.matches,
          trackKey:currentKey,
        });
      }
    }
    function runBarFrame(now){
      if(disposed||visible||!barActive||document.hidden||currentStyle()!=='flujo'||!data.opciones?.activo){barFrame=0;return;}
      emitLiveLine(now,false);
      if(clock.playing)barFrame=requestAnimationFrame(runBarFrame);
      else barFrame=0;
    }
    function syncBarLoops(){
      clearInterval(barTick);barTick=0;clearInterval(barPoll);barPoll=0;cancelAnimationFrame(barFrame);barFrame=0;
      const needBar=barActive&&!visible&&!disposed&&!document.hidden&&data.opciones?.activo&&(barForce||data.opciones?.modo_barra==='letra');
      if(needBar){
        if(currentStyle()==='flujo'&&clock.playing){
          barFrame=requestAnimationFrame(runBarFrame);
        }else{
          barTick=setInterval(()=>emitLiveLine(),120);
        }
        if(!demo)barPoll=setInterval(()=>refresh(),500);
      }
      emitLiveLine(performance.now(),true);
    }
    async function setOptions(patch){
      enableBtn.disabled=true;
      styleSelect.disabled=true;
      const requested=++revision;
      try{
        const result=demo?{...data,opciones:{...data.opciones,...patch}}:await request('/musica/letras',patch);
        if(disposed)return;
        optionsLoaded=true;
        data=requested===revision?result:{...data,opciones:result.opciones||data.opciones};
        lineMetrics.clear();
        syncStyleButtons();
        renderKey='';render();syncBarLoops();
      }
      catch(e){notice(e.message||'No pude guardar las opciones de letras.');}
      finally{enableBtn.disabled=false;styleSelect.disabled=false;}
    }
    function syncOptions(opts){
      if(!opts||disposed)return;
      optionsLoaded=true;
      data={...data,opciones:{...data.opciones,...opts}};
      lineMetrics.clear();
      syncStyleButtons();
      if(visible){renderKey='';render();if(!demo)refresh();}
      else if(barActive&&data.opciones.activo&&(barForce||data.opciones.modo_barra==='letra')&&!demo)refresh();
      syncBarLoops();
    }
    enableBtn.addEventListener('click',()=>setOptions({activo:true}));
    function setMusic(p){
      const id=identity(p);
      if(id!==currentKey){
        revision++;currentKey=id;
        if(!demo)data={...data,estado:data.opciones?.activo?'cargando':'desactivado',lineas:[],tipo:'ninguna',validacion:null};
        clock.reset();lineMetrics.clear();clearManualScroll(false);
        renderKey='';active=-2;lastAnchor=-2;lastBarKey='';lastTickPos=null;lastBarPos=null;
      }
      const wasPlaying=clock.playing;
      music=p;clock.sample(p);
      heading.textContent=p?.titulo||'Tu música, aquí';
      artist.textContent=cleanArtist(p?.artista)||'Spotify · YouTube';
      const src=p?.portada_rev?`/musica/portada?v=${encodeURIComponent(p.portada_rev)}`:'';
      if(src&&image.getAttribute('src')!==src){image.src=src;image.hidden=false;fallback.hidden=true;}
      else if(!src){image.hidden=true;fallback.hidden=false;image.removeAttribute('src');}
      const isPlaying=p?.estado==='Playing';
      wrap.classList.toggle('is-playing',isPlaying);
      play.innerHTML=isPlaying?SVG_PAUSE:SVG_PLAY;play.setAttribute('aria-label',isPlaying?'Pausar':'Reproducir');
      for(const b of [previous,play,next])b.disabled=!p;
      duration.textContent=format(p?.duracion_seg);
      if(visible)render();
      else if(barActive&&data.opciones?.activo&&(barForce||data.opciones?.modo_barra==='letra')&&!demo)refresh();
      if(wasPlaying!==clock.playing)syncBarLoops();
      else emitLiveLine(performance.now(),true);
    }
    function measureLineRows(index){
      const cached=lineMetrics.get(index);
      if(cached)return cached;
      const nodes=wordNodes[index];
      const lead=leadNodes[index];
      if(!nodes||!nodes.length||!lead)return null;
      const containerWidth=lead.clientWidth||viewport.clientWidth-24;
      if(containerWidth<=20)return null;
      const saved=nodes.map(n=>n.style.transform);
      for(let i=0;i<nodes.length;i++)nodes[i].style.transform='';
      const rects=nodes.map(n=>({left:n.offsetLeft,top:n.offsetTop,width:n.offsetWidth}));
      for(let i=0;i<nodes.length;i++)nodes[i].style.transform=saved[i];
      const rows=[];
      for(let i=0;i<rects.length;i++){
        const r=rects[i];
        let row=rows.length?rows[rows.length-1]:null;
        if(!row||Math.abs(r.top-row.top)>6){
          row={top:r.top,indices:[],widths:[],lefts:[]};
          rows.push(row);
        }
        row.indices.push(i);
        row.widths.push(r.width);
        row.lefts.push(r.left);
      }
      const entry={containerWidth,rows};
      lineMetrics.set(index,entry);
      return entry;
    }
    function resetLineLateral(index){
      const wNodes=wordNodes[index];
      if(wNodes&&wNodes.length){
        for(let j=0;j<wNodes.length;j++){
          wNodes[j].style.transform='';
          wNodes[j].style.opacity='';
          wNodes[j].classList.toggle('is-singing',false);
        }
      }
      const lead=leadNodes[index];
      if(lead){
        lead.style.transform='';
        lead.style.opacity='';
      }
    }
    function render(){
      if(!visible)return;
      const timed=data.tipo==='linea'||data.tipo==='palabra';
      const pos=clock.at();
      const hasLines=data.lineas.length>0;
      const messages={desactivado:'Las letras están desactivadas.',sin_internet:'Activa Internet en Ajustes para buscar letras.',sin_pista:'Reproduce una canción para ver la letra aquí.',cargando:'Buscando la letra…',no_encontrada:'Sin letra disponible para esta canción.',error:'No se pudo consultar la letra.',esperando_proveedor:'Reintentando buscar la letra…'};
      status.textContent=data.tipo==='instrumental'?'Canción instrumental.':messages[data.estado]||(data.tipo==='texto'?'':timed&&pos===null?'Sin posición del reproductor.':'');
      const showStatus=!hasLines||(timed&&pos===null);
      statusWrap.hidden=!showStatus;
      enableBtn.hidden=data.estado!=='desactivado';
      viewport.hidden=!hasLines;
      updateSyncBanner();
      syncStyleButtons();
      const style=currentStyle();
      const cascade=style==='cinetico';
      const lateral=style==='flujo';
      // Evitar reconstruir el DOM ni resetear el scroll si las líneas y el estilo son exactamente los mismos
      const key=JSON.stringify([currentKey,data.tipo,style,data.lineas]);
      if(key!==renderKey){
        renderKey=key;active=-2;lastAnchor=-2;lastTickPos=null;
        lineMetrics.clear();clearManualScroll(false);
        track.replaceChildren();lineNodes=[];wordNodes=[];leadNodes=[];backingNodes=[];
        const frag=document.createDocumentFragment();
        for(const line of data.lineas){
          const row=make('p','lyric-line');
          row.classList.toggle('is-align-end',line.alineacion==='fin');
          row.classList.toggle('is-chorus',!!line.coro);
          row.classList.toggle('is-section',!!line.seccion);
          if(valid(line.inicio)&&!line.seccion){
            row.tabIndex=-1;
            row.addEventListener('click',()=>{
              clearManualScroll(false);
              const curPos=clock.at();
              if(!valid(curPos)||!(data.tipo==='linea'||data.tipo==='palabra'))return;
              const base=resolveOffsetSec(data.opciones,music?.reproductor,0);
              const delta=line.inicio-(curPos+base);
              if(Math.abs(delta)<=180){
                trackOffsets.set(currentKey,delta);
                active=-2;lastAnchor=-2;lastBarKey='';lastTickPos=null;
                updateSyncBanner();
                tick(performance.now(),false);
                emitLiveLine(performance.now(),true);
                persistTrackOffset(Math.round(delta*1000));
              }
            });
          }
          const hasBg=!!(line.fondo&&line.fondo.texto);
          const leadTarget=make('span','lyric-lead');
          const visualText=line.texto||'';
          if(visualText&&!line.seccion){
            // Lectores de pantalla leen el verso completo una sola vez; los spans animados son decorativos.
            const sr=make('span','sr-only',visualText);
            row.append(sr);
            leadTarget.setAttribute('aria-hidden','true');
          }
          if(line.palabras?.length){
            row.classList.toggle('has-words',true);
            const parts=[];
            const totalW=line.palabras.length;
            const stepW=totalW>1?Math.min(62,Math.max(26,Math.round(440/totalW))):0;
            for(let wi=0;wi<totalW;wi++){
              const word=line.palabras[wi];
              const span=make('span',cascade?'lyric-word kl-seg':lateral?'lyric-word lf-word':'lyric-word',word.texto);
              span.dataset.text=word.texto;
              if(cascade){
                span.style.setProperty('--kl-d',`${wi*stepW}ms`);
                const mask=make('span','kl-mask');
                mask.append(span);
                leadTarget.append(mask);
              }else{
                leadTarget.append(span);
              }
              parts.push(span);
            }
            wordNodes.push(parts);
          }else{
            if(cascade&&visualText&&!line.seccion){
              leadTarget.append(buildKineticFragment(visualText,{staggerMs:62,maxWaveMs:440}));
            }else{
              leadTarget.textContent=visualText||'···';
            }
            if(!visualText)row.classList.toggle('is-empty',true);
            wordNodes.push([]);
          }
          row.append(leadTarget);
          leadNodes.push(leadTarget);
          if(hasBg){
            row.classList.toggle('has-backing',true);
            const bgWrap=make('span','lyric-backing');
            bgWrap.setAttribute('aria-hidden','true');
            const bgParts=[];
            if(line.fondo.palabras?.length){
              bgWrap.classList.toggle('has-words',true);
              const totalBg=line.fondo.palabras.length;
              const stepBg=totalBg>1?Math.min(46,Math.max(24,Math.round(320/totalBg))):0;
              for(let bi=0;bi<totalBg;bi++){
                const bw=line.fondo.palabras[bi];
                const bspan=make('span',cascade?'lyric-word lyric-bg-word kl-seg':'lyric-word lyric-bg-word',bw.texto);
                bspan.dataset.text=bw.texto;
                if(cascade){
                  bspan.style.setProperty('--kl-d',`${60+bi*stepBg}ms`);
                  const bmask=make('span','kl-mask');
                  bmask.append(bspan);
                  bgWrap.append(bmask);
                }else{
                  bgWrap.append(bspan);
                }
                bgParts.push(bspan);
              }
            }else if(cascade){
              bgWrap.append(buildKineticFragment(line.fondo.texto,{staggerMs:46,maxWaveMs:320,baseDelayMs:60}));
            }else{
              bgWrap.textContent=line.fondo.texto;
            }
            row.append(bgWrap);
            backingNodes.push({wrap:bgWrap,words:bgParts});
          }else{
            backingNodes.push(null);
          }
          lineNodes.push(row);frag.append(row);
        }
        track.append(frag);viewport.classList.toggle('is-static',!timed);viewport.scrollTop=0;track.style.setProperty('--scroll-y','0px');resize();
      }
      tick(performance.now(),false);
    }
    function tick(now,schedule=true){
      if(!visible||disposed||document.hidden){frame=0;return;}
      const position=clock.at(now),adjusted=position===null?null:position+currentOffsetSec();
      const timeJump=adjusted!==null&&lastTickPos!==null&&Math.abs(adjusted-lastTickPos)>0.65;
      if(adjusted!==null)lastTickPos=adjusted;
      elapsed.textContent=format(position);progressFill.style.transform=`scaleX(${valid(position)&&music?.duracion_seg?clamp(position/music.duracion_seg,0,1):0})`;
      if((data.tipo==='linea'||data.tipo==='palabra')&&lineNodes.length){
        const style=currentStyle();
        const intensity=currentIntensity();
        const isReduced=reduced.matches;
        const index=activeLine(data.lineas,adjusted);
        const anchor=anchorLine(data.lineas,adjusted);
        const jumped=timeJump||(lastAnchor>=0&&Math.abs(anchor-lastAnchor)>2);
        if(index!==active||anchor!==lastAnchor){
          const prevActive=active;
          const cascade=style==='cinetico';
          active=index;
          const focus=index>=0?index:anchor;
          for(let i=0;i<lineNodes.length;i++){
            const dist=Math.abs(i-focus);
            const row=lineNodes[i];
            row.classList.toggle('is-current',i===index);
            row.classList.toggle('is-past',i<focus);
            row.classList.toggle('is-near',i!==index&&dist===1);
            row.classList.toggle('is-far',i!==index&&dist===2);
            row.classList.toggle('is-distant',i!==index&&dist>=3);
            row.style.setProperty('--stagger',jumped?'0ms':`${Math.min(dist,5)*38}ms`);
            if(i!==index){
              row.classList.remove('is-kinetic-play');
              resetLineLateral(i);
              const wNodes=wordNodes[i];
              if(wNodes&&wNodes.length){
                const fill=i<focus?'100%':'0%';
                for(let j=0;j<wNodes.length;j++){
                  wNodes[j].style.setProperty('--sung',fill);
                }
              }else{
                row.style.setProperty('--line-sung',i<focus?'100%':'0%');
              }
            }else if(cascade&&prevActive!==index&&!isReduced&&!jumped){
              row.classList.remove('is-kinetic-play');
              void row.offsetWidth;
              row.classList.add('is-kinetic-play');
            }
          }
        }
        if(anchor!==lastAnchor){
          lastAnchor=anchor;
          if(!manualScroll){
            const row=lineNodes[anchor];
            if(row){
              const y=viewport.clientHeight*0.42-row.offsetTop-row.offsetHeight/2;
              track.style.setProperty('--scroll-y',`${Math.round(y)}px`);
            }
          }
        }
        // Indicador de interludio en pausas instrumentales largas
        let showInter=false,interProg=0;
        if(adjusted!==null&&index<0){
          const nextIdx=data.lineas.findIndex(l=>valid(l.inicio)&&l.inicio>adjusted);
          if(nextIdx>=0){
            const prevEnd=nextIdx>0&&valid(data.lineas[nextIdx-1].fin)?data.lineas[nextIdx-1].fin:0;
            const gap=data.lineas[nextIdx].inicio-prevEnd;
            if(gap>=1.8){showInter=true;interProg=clamp((adjusted-prevEnd)/gap,0,1);}
          }
        }
        interlude.hidden=!showInter;
        if(showInter){
          for(let d=0;d<3;d++){
            const p=clamp((interProg-d*0.33)/0.34,0,1);
            interDots[d].style.opacity=(0.24+0.76*p).toFixed(2);
            interDots[d].style.transform=isReduced?'none':`scale(${(0.76+0.36*p).toFixed(2)})`;
          }
        }
        if(index>=0&&adjusted!==null){
          const lineObj=data.lineas[index];
          const words=lineObj.palabras||[],nodes=wordNodes[index];
          if(style==='flujo'){
            if(words.length&&nodes.length===words.length){
              const prof=MOTION_PROFILES[intensity]||MOTION_PROFILES.media;
              const states=new Array(words.length);
              for(let j=0;j<words.length;j++){
                states[j]=computeWordKineticState(words[j],lineObj.inicio,adjusted,{intensity,reducedMotion:isReduced,instant:jumped});
                nodes[j].style.setProperty('--sung',`${(states[j].progress*100).toFixed(2)}%`);
                nodes[j].classList.toggle('is-singing',states[j].singing);
                nodes[j].style.opacity=states[j].opacity.toFixed(3);
              }
              const metrics=measureLineRows(index);
              if(metrics){
                const alignEnd=lineObj.alineacion==='fin';
                for(const r of metrics.rows){
                  const rowStates=r.indices.map(idx=>states[idx]);
                  const layout=computeLateralRowLayout(r.widths,rowStates,metrics.containerWidth,{
                    alignEnd,slidePx:prof.slidePx,reducedMotion:isReduced,naturalLefts:r.lefts,
                  });
                  for(let k=0;k<r.indices.length;k++){
                    const idx=r.indices[k];
                    const tx=layout.offsets[k];
                    nodes[idx].style.transform=Math.abs(tx)<0.05?'':`translateX(${tx.toFixed(2)}px)`;
                  }
                }
              }
            }else{
              // Con tiempos solo por línea: anima y resalta por línea, sin inventar tiempos por palabra.
              const lst=computeLineKineticState(lineObj,adjusted,{intensity,reducedMotion:isReduced,instant:jumped,alignEnd:lineObj.alineacion==='fin'});
              lineNodes[index].style.setProperty('--line-sung',`${(lst.progress*100).toFixed(1)}%`);
              const lead=leadNodes[index];
              if(lead){
                lead.style.opacity=lst.opacity.toFixed(3);
                lead.style.transform=Math.abs(lst.tx)<0.05?'':`translateX(${lst.tx.toFixed(2)}px)`;
              }
            }
          }else if(words.length){
            for(let j=0;j<words.length;j++){
              const amount=wordProgress(words[j],adjusted);
              const singing=amount>0&&amount<1;
              nodes[j].style.setProperty('--sung',`${(amount*100).toFixed(2)}%`);
              nodes[j].classList.toggle('is-singing',singing);
              if(!isReduced&&style==='simple'){
                const lift=singing?(-1.4*Math.sin(amount*Math.PI)):0;
                nodes[j].style.transform=singing?`translateY(${lift.toFixed(2)}px)`:'';
              }else if(nodes[j].style.transform){
                nodes[j].style.transform='';
              }
            }
          }else{
            const lineProg=valid(lineObj.fin)&&lineObj.fin>lineObj.inicio?clamp((adjusted-lineObj.inicio)/(lineObj.fin-lineObj.inicio),0,1):1;
            lineNodes[index].style.setProperty('--line-sung',`${(lineProg*100).toFixed(1)}%`);
          }
        }
        // Coros y segundas voces desplegables con tiempos propios si están disponibles
        const focusIdx=index>=0?index:anchor;
        for(let i=0;i<backingNodes.length;i++){
          const bn=backingNodes[i];
          if(!bn)continue;
          const fondo=data.lineas[i]?.fondo;
          if(!fondo)continue;
          const hasBgWords=Array.isArray(fondo.palabras)&&fondo.palabras.length>0;
          const open=adjusted!==null&&(hasBgWords
            ?(valid(fondo.inicio)&&valid(fondo.fin)&&adjusted>=fondo.inicio-0.18&&adjusted<=fondo.fin+0.35)
            :(i===index||i===focusIdx));
          lineNodes[i].classList.toggle('is-backing-open',open);
          if(hasBgWords){
            for(let j=0;j<bn.words.length;j++){
              const bw=fondo.palabras[j];
              const amt=adjusted===null?0:wordProgress(bw,adjusted);
              bn.words[j].style.setProperty('--sung',`${(amt*100).toFixed(2)}%`);
            }
          }else if(open&&valid(fondo.inicio)&&valid(fondo.fin)&&fondo.fin>fondo.inicio){
            const prog=clamp((adjusted-fondo.inicio)/(fondo.fin-fondo.inicio),0,1);
            bn.wrap.style.setProperty('--bg-sung',`${(prog*100).toFixed(1)}%`);
          }else{
            bn.wrap.style.setProperty('--bg-sung',i<focusIdx?'100%':'0%');
          }
        }
        wrap.classList.toggle('is-unsynced',position===null);
      }else{
        interlude.hidden=true;
      }
      if(schedule&&clock.playing)frame=requestAnimationFrame(tick);
      else frame=0;
    }
    async function refresh(){
      if(disposed||(!visible&&!barActive)||document.hidden||busy||demo)return;
      busy=true;
      const requested=revision;
      try{const next=await request('/musica/letras');if((!visible&&!barActive)||disposed||requested!==revision)return;
        optionsLoaded=true;
        if(identity(next.pista)!==currentKey)setMusic(next.pista);
        else if(!music||!valid(music.observado_en)||next.pista?.observado_en>=music.observado_en){music=next.pista;clock.sample(next.pista);}
        data=next;
        if(!savingOffset&&currentKey){
          if(valid(next.desfase_pista_ms))trackOffsets.set(currentKey,next.desfase_pista_ms/1000);
          else if(next.desfase_pista_ms===null)trackOffsets.delete(currentKey);
        }
        if(visible){render();if(clock.playing&&!frame)frame=requestAnimationFrame(tick);}
        syncBarLoops();
      }
      catch{clock.reset();status.textContent='Se perdió la conexión con Taki.';}
      finally{busy=false;}
    }
    function setDemoData(trackInfo,payload){
      if(!demo)return;
      const nextOpts={...data.opciones,...(payload?.opciones||{})};
      data={...data,...(payload||{}),opciones:nextOpts};
      optionsLoaded=true;
      if(trackInfo)setMusic(trackInfo);
      renderKey='';lineMetrics.clear();
      if(visible){render();if(clock.playing&&!frame)frame=requestAnimationFrame(tick);}
      syncBarLoops();
    }
    function show(value){
      if(visible===!!value)return;
      visible=!!value;clearInterval(poll);cancelAnimationFrame(frame);frame=0;
      if(visible){lastAnchor=-2;lineMetrics.clear();render();if(!demo){refresh();poll=setInterval(refresh,350);}if(clock.playing)frame=requestAnimationFrame(tick);}
      syncBarLoops();
    }
    function setBarActive(value,forceLyrics=false){
      const next=!!value, nextForce=!!forceLyrics;
      if(barActive===next&&barForce===nextForce)return;
      barActive=next;barForce=nextForce;
      if(barActive&&!visible&&!demo&&(!optionsLoaded||(data.opciones?.activo&&(barForce||data.opciones?.modo_barra==='letra'))))refresh();
      syncBarLoops();
    }
    function visibility(){
      cancelAnimationFrame(frame);frame=0;
      cancelAnimationFrame(barFrame);barFrame=0;
      if(!document.hidden&&visible){if(!demo)refresh();tick(performance.now(),clock.playing);}
      syncBarLoops();
    }
    document.addEventListener('visibilitychange',visibility);
    function mountTo(target){
      if(target&&wrap.parentElement!==target){target.append(wrap);lastAnchor=-2;lineMetrics.clear();if(visible)render();}
    }
    return {
      setMusic,setOptions,syncOptions,setBarActive,mountTo,show,refresh,setDemoData,
      getOptions(){return {...data.opciones};},
      dispose(){
        disposed=true;visible=false;barActive=false;
        clearInterval(poll);clearInterval(barTick);clearInterval(barPoll);clearTimeout(manualScrollTimer);
        cancelAnimationFrame(frame);cancelAnimationFrame(barFrame);
        resizeObs?.disconnect();
        viewport.removeEventListener('wheel',onWheel);
        viewport.removeEventListener('touchstart',onTouchStart);
        viewport.removeEventListener('touchmove',onTouchMove);
        viewport.removeEventListener('touchend',onTouchEnd);
        viewport.removeEventListener('keydown',onKeyDown);
        document.removeEventListener('visibilitychange',visibility);
        if(typeof reduced.removeEventListener==='function')reduced.removeEventListener('change',onReducedChange);
      },
    };
  }});
})(globalThis);
