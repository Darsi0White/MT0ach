const $=id=>document.getElementById(id);
const canvas=$('canvas'),ctx=canvas.getContext('2d'),img=$('frame'),videoCtx=img.getContext('2d',{alpha:false}),stage=$('stage');
let ws=null,connected=false,paused=true,lastFrame=0,frames=0,strokes=[],current=null,pointer=null,dirty=true;
let pending=null,decoding=false,decoder=null,lastSeq=null,firstH264=0,lastH264=0,h264Failed=false,generation=0;
let codec='—',inputFps=0,targetFps=0,received=0,receivedBytes=0,sourceMbps=0,bitrateLimit=0;
const config={codec:'avc1.42C020',optimizeForLatency:true};
function status(s){if($('status').textContent!==s)$('status').textContent=s;}
function transmit(data){if(connected&&ws?.readyState===1)ws.send(JSON.stringify({type:'draw',data}));}
function control(type){if(connected&&ws?.readyState===1)ws.send(JSON.stringify({type}));}
function clearAll(notify=true){strokes=[];current=null;pointer=null;dirty=true;if(notify)transmit({action:'clear'});}
function resetDecoder(){if(decoder){try{decoder.close()}catch{}decoder=null;}lastSeq=null;}
function reset(message){generation++;resetDecoder();connected=false;paused=true;clearAll(false);pending=null;lastFrame=0;firstH264=lastH264=0;h264Failed=false;img.hidden=true;$('placeholder').hidden=false;$('studio').hidden=true;$('home').hidden=false;$('join').disabled=false;$('loginStatus').textContent=message;}
function showPause(flag){
  paused=flag;$('placeholder').hidden=!flag&&lastFrame>0;img.hidden=flag||!lastFrame;
  if(flag){generation++;resetDecoder();pending=null;lastFrame=0;firstH264=lastH264=0;clearAll(false);status('Трансляция на паузе — игрок не в выбранном окне.');}
  else {lastFrame=0;status('Игрок подключён · ожидание кадров');}
}
function present(source,w,h){
  if(!connected||paused)return;
  if(img.width!==w||img.height!==h){
    img.width=w;img.height=h;const ratio=w/h;
    stage.style.aspectRatio=String(ratio);stage.style.setProperty('--ratio',ratio);dirty=true;
  }
  videoCtx.drawImage(source,0,0,w,h);
  if(img.hidden){img.hidden=false;$('placeholder').hidden=true;}
  lastFrame=Date.now();frames++;status('Игра в прямом эфире');
}
async function decodeJPEG(){
  if(decoding||!pending||!connected||paused)return;
  decoding=true;const data=pending;pending=null;const gen=generation;
  try{
    const blob=new Blob([data],{type:'image/jpeg'});
    if(typeof createImageBitmap==='function'){
      const bitmap=await createImageBitmap(blob);
      try{if(gen===generation)present(bitmap,bitmap.width,bitmap.height);}finally{bitmap.close();}
    }else{
      const url=URL.createObjectURL(blob);
      try{const im=new Image();im.src=url;await im.decode();if(gen===generation)present(im,im.naturalWidth,im.naturalHeight);}finally{URL.revokeObjectURL(url);}
    }
  }catch{}finally{decoding=false;decodeJPEG();}
}
function fallback(){
  if(h264Failed)return;h264Failed=true;resetDecoder();control('video-fallback');status('Переход на совместимый видеорежим…');
}
let lastRequest=0;
function requestKey(){if(Date.now()-lastRequest>600){lastRequest=Date.now();control('request-keyframe');}}
function decodeH264(bytes){
  if(h264Failed)return;
  const now=Date.now();if(!firstH264)firstH264=now;lastH264=now;
  const key=bytes[1]===1,seq=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength).getUint32(2);
  if(decoder&&lastSeq!==null&&seq!==((lastSeq+1)>>>0)){resetDecoder();requestKey();}
  if(decoder&&decoder.decodeQueueSize>5){resetDecoder();requestKey();}
  if(!decoder){
    if(!key){requestKey();return;}
    try{
      const gen=generation;
      const d=new VideoDecoder({output:frame=>{try{if(gen===generation&&decoder===d)present(frame,frame.displayWidth,frame.displayHeight);}finally{frame.close();}},error:()=>{if(decoder===d)fallback();}});
      decoder=d;d.configure(config);
    }catch{fallback();return;}
  }
  try{
    decoder.decode(new EncodedVideoChunk({type:key?'key':'delta',timestamp:Math.round(performance.now()*1000),data:bytes.subarray(6)}));
    lastSeq=seq;
  }catch{resetDecoder();requestKey();}
}
async function canH264(){
  if(typeof VideoDecoder==='undefined'||typeof EncodedVideoChunk==='undefined')return false;
  try{return (await VideoDecoder.isConfigSupported(config)).supported;}catch{return false;}
}
$('joinForm').onsubmit=async e=>{
  e.preventDefault();const code=$('code').value.replace(/[\s-]/g,'').toUpperCase();
  if(!/^[A-F0-9]{12}$/.test(code)){$('loginStatus').textContent='Введите 12 символов кода из программы игрока.';return;}
  if(ws)ws.close();$('join').disabled=true;$('loginStatus').textContent='Подключение к серверу…';
  const h264=await canH264();
  const socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host);ws=socket;socket.binaryType='arraybuffer';
  socket.onopen=()=>socket.send(JSON.stringify({type:'coach-join',code,h264}));
  socket.onmessage=e=>{
    if(ws!==socket)return;
    if(e.data instanceof ArrayBuffer){
      if(connected&&!paused){
        received++;receivedBytes+=e.data.byteLength;const bytes=new Uint8Array(e.data);
        if(bytes[0]===72&&bytes.length>6){decodeH264(bytes);}
        else if(bytes[0]===255&&bytes[1]===216){if(decoder)resetDecoder();firstH264=lastH264=0;pending=e.data;decodeJPEG();}
      }return;
    }
    let m;try{m=JSON.parse(e.data)}catch{return;}
    if(m.type==='joined'){connected=true;h264Failed=false;inputFps=targetFps=received=receivedBytes=sourceMbps=bitrateLimit=frames=0;codec='—';$('home').hidden=true;$('studio').hidden=false;showPause(m.paused);return;}
    if(m.type==='capture-state'){showPause(m.paused);return;}
    if(m.type==='capture-stats'){inputFps=m.fps;targetFps=m.target;codec=m.codec;sourceMbps=m.mbps||0;bitrateLimit=m.limit||0;return;}
    if(m.type==='error'){reset(m.message);socket.close();return;}
    if(m.type==='closed'){reset('Игрок завершил трансляцию.');socket.close();}
  };
  socket.onerror=()=>{if(ws===socket)reset('Ошибка соединения. Попробуйте ещё раз.');};
  socket.onclose=()=>{if(ws===socket){if(connected||$('join').disabled)reset('Соединение закрыто. Подключитесь снова.');ws=null;}};
};
$('leave').onclick=()=>{const old=ws;ws=null;old?.close();reset('Вы отключились.');};
function point(e){const r=canvas.getBoundingClientRect();return{x:Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),y:Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))};}
function add(p){if(!current)return;if(current.tool==='pen'){if(current.points.length>=2500)return;current.points.push(p);}else current.points=[current.points[0],p];transmit({action:'move',point:p});dirty=true;}
function finish(){if(!current)return;strokes.push(current);current=null;pointer=null;transmit({action:'end'});dirty=true;}
canvas.addEventListener('contextmenu',e=>{e.preventDefault();if(connected)clearAll();});
canvas.onpointerdown=e=>{
  if(!connected)return;
  if(e.button===2){e.preventDefault();clearAll();return;}
  if(e.button!==0||paused||!lastFrame||Date.now()-lastFrame>4000)return;
  e.preventDefault();if(current)finish();pointer=e.pointerId;canvas.setPointerCapture(pointer);
  if(strokes.length>=150)clearAll();
  current={tool:$('tool').value,color:$('color').value,width:+$('width').value,points:[point(e)]};
  transmit({action:'start',stroke:current});dirty=true;
};
let lastMove=0;
canvas.onpointermove=e=>{if(pointer===e.pointerId&&current&&(e.buttons&1)&&performance.now()-lastMove>=12){lastMove=performance.now();add(point(e));}};
canvas.onpointerup=e=>{if(pointer===e.pointerId&&current){add(point(e));finish();}};
canvas.onpointercancel=canvas.onlostpointercapture=()=>finish();
$('clear').onclick=()=>clearAll();
$('undo').onclick=()=>{if(current)finish();strokes.pop();dirty=true;transmit({action:'undo'});};
$('full').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else stage.requestFullscreen?.().catch(()=>{});};
function paint(){
  if(!dirty)return;
  const r=canvas.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,2),w=Math.max(1,Math.round(r.width*d)),h=Math.max(1,Math.round(r.height*d));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;dirty=true;}
  if(!dirty)return;dirty=false;ctx.clearRect(0,0,w,h);
  for(const s of [...strokes,...(current?[current]:[])]){
    const a=s.points[0],b=s.points.at(-1),x=a.x*w,y=a.y*h,X=b.x*w,Y=b.y*h;
    ctx.strokeStyle=ctx.fillStyle=s.color;ctx.lineWidth=Math.max(1,s.width*w/900);ctx.lineCap=ctx.lineJoin='round';ctx.beginPath();
    if(s.tool==='circle')ctx.ellipse((x+X)/2,(y+Y)/2,Math.max(1,Math.abs(X-x)/2),Math.max(1,Math.abs(Y-y)/2),0,0,Math.PI*2);
    else if(s.tool==='rect')ctx.rect(x,y,X-x,Y-y);
    else {ctx.moveTo(x,y);for(const p of s.points.slice(1))ctx.lineTo(p.x*w,p.y*h);if(s.points.length===1){ctx.arc(x,y,ctx.lineWidth/2,0,2*Math.PI);ctx.fill();}if(s.tool==='arrow'&&s.points.length>1){let a=Math.atan2(Y-y,X-x),len=ctx.lineWidth*5;for(const delta of [-.5,.5]){ctx.moveTo(X,Y);ctx.lineTo(X-len*Math.cos(a+delta),Y-len*Math.sin(a+delta));}}}
    ctx.stroke();
  }
}
function loop(){paint();requestAnimationFrame(loop);}loop();
new ResizeObserver(()=>dirty=true).observe(canvas);
setInterval(()=>{
  if(!connected)return;
  $('stats').textContent=paused?'На паузе':frames+' FPS в браузере · '+received+' кадр/с по сети, '+(receivedBytes*8/1000000).toFixed(1)+' Мбит/с · '+(targetFps?inputFps+'/'+targetFps+' FPS захват · ':'')+codec+(bitrateLimit?' · отправка '+sourceMbps.toFixed(1)+' / '+bitrateLimit+' Мбит/с':'');
  if(!paused&&firstH264&&Date.now()-firstH264>3500&&Date.now()-lastH264<1500&&(!lastFrame||Date.now()-lastFrame>3500))fallback();
  if(!paused&&(!lastFrame||Date.now()-lastFrame>4000))status('Ожидание кадров — проверьте окно игры и соединение игрока.');
  frames=received=receivedBytes=0;
},1000);
