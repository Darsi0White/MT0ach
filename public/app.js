const $=id=>document.getElementById(id);
const canvas=$('canvas'),ctx=canvas.getContext('2d'),img=$('frame'),stage=$('stage');
let ws=null,connected=false,paused=true,lastFrame=0,frames=0,strokes=[],current=null,pointer=null,dirty=true;
let pending=null,decoding=false,objectURL=null;
function status(s){$('status').textContent=s;}
function transmit(data){if(connected&&ws?.readyState===1)ws.send(JSON.stringify({type:'draw',data}));}
function clearAll(notify=true){strokes=[];current=null;pointer=null;dirty=true;if(notify)transmit({action:'clear'});}
function reset(message){connected=false;paused=true;clearAll(false);pending=null;lastFrame=0;img.hidden=true;$('placeholder').hidden=false;$('studio').hidden=true;$('home').hidden=false;$('join').disabled=false;$('loginStatus').textContent=message;}
function showPause(flag){
  paused=flag;$('placeholder').hidden=!flag&&lastFrame>0;img.hidden=flag||!lastFrame;
  if(flag){pending=null;lastFrame=0;clearAll(false);status('Трансляция на паузе — игрок не в выбранном окне.');}
  else status('Игрок подключён · ожидание кадров');
}
function decode(){
  if(decoding||!pending||!connected||paused)return;
  decoding=true;const data=pending;pending=null;const url=URL.createObjectURL(data);const tmp=new Image();
  tmp.onload=()=>{
    if(connected&&!paused){
      if(objectURL)URL.revokeObjectURL(objectURL);objectURL=url;
      const ratio=tmp.naturalWidth/tmp.naturalHeight;stage.style.aspectRatio=String(ratio);stage.style.setProperty('--ratio',ratio);
      img.src=url;img.hidden=false;$('placeholder').hidden=true;lastFrame=Date.now();frames++;dirty=true;status('Игра в прямом эфире');
    }else URL.revokeObjectURL(url);
    decoding=false;decode();
  };
  tmp.onerror=()=>{URL.revokeObjectURL(url);decoding=false;decode();};
  tmp.src=url;
}
$('joinForm').onsubmit=e=>{
  e.preventDefault();const code=$('code').value.replace(/[\s-]/g,'').toUpperCase();
  if(!/^[A-F0-9]{12}$/.test(code)){$('loginStatus').textContent='Введите 12 символов кода из программы игрока.';return;}
  if(ws)ws.close();$('join').disabled=true;$('loginStatus').textContent='Подключение к серверу…';
  const socket=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host);ws=socket;socket.binaryType='blob';
  socket.onopen=()=>socket.send(JSON.stringify({type:'coach-join',code}));
  socket.onmessage=e=>{
    if(ws!==socket)return;
    if(e.data instanceof Blob){if(connected&&!paused){pending=e.data;decode();}return;}
    let m;try{m=JSON.parse(e.data)}catch{return;}
    if(m.type==='joined'){connected=true;$('home').hidden=true;$('studio').hidden=false;showPause(m.paused);return;}
    if(m.type==='capture-state'){showPause(m.paused);return;}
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
setInterval(()=>{if(connected){$('stats').textContent=frames+' кадров/с · ЛКМ рисовать, ПКМ очистить';if(!paused&&(!lastFrame||Date.now()-lastFrame>4000))status('Ожидание кадров — проверьте окно игры и соединение игрока.');frames=0;}},1000);
