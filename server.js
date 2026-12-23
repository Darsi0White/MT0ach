import express from 'express';
import { WebSocketServer, WebSocket } from 'ws';
import { createServer } from 'node:http';
import { randomBytes } from 'node:crypto';

const app = express();
app.disable('x-powered-by');
app.use(express.static('public', { maxAge: 0 }));
app.get('/health', (_q, r) => r.json({ok:true, version:2,stream:4}));
const server = createServer(app);
const wss = new WebSocketServer({server, maxPayload: 1300 * 1024, perMessageDeflate:false});
const rooms = new Map();
const send = (w,m) => {if(w?.readyState===WebSocket.OPEN) w.send(JSON.stringify(m));};
const validPoint = p => p && Number.isFinite(p.x) && Number.isFinite(p.y) && p.x>=0 && p.x<=1 && p.y>=0 && p.y<=1;
const colors = /^#[0-9a-f]{6}$/i;
function drawData(d) {
  if(!d || typeof d !== 'object') return null;
  if(['clear','end','undo'].includes(d.action)) return {action:d.action};
  if(d.action==='move' && validPoint(d.point)) return {action:'move',point:{x:d.point.x,y:d.point.y}};
  if(d.action==='start' && validPoint(d.stroke?.points?.[0])) {
    const s=d.stroke;
    return {action:'start',stroke:{tool:['pen','arrow','circle','rect'].includes(s.tool)?s.tool:'pen',
      color:typeof s.color==='string'&&colors.test(s.color)?s.color:'#ffdc4c',
      width:Math.max(2,Math.min(16,Number(s.width)||5)),points:[{x:s.points[0].x,y:s.points[0].y}]}};
  }
  return null;
}
wss.on('connection',w=>{
  let role=null, room=null, rateAt=Date.now(), rate=0, attempts=0;
  w.alive=true;w.on('pong',()=>w.alive=true);
  w.on('message',(buf,binary)=>{
    const now=Date.now();
    if(now-rateAt>=1000){rateAt=now;rate=0;}
    if(++rate>240){w.close(1008,'Rate limit');return;}
    if(binary){
      if(role!=='player'||!room||!room.coach||room.paused||buf.length<4||buf.length>1200*1024)return;
      const h264=buf[0]===72&&buf.length>6&&(buf[1]===0||buf[1]===1);
      const jpeg=buf[0]===255&&buf[1]===216;
      if(!jpeg&&(!h264||!room.h264))return;
      const coach=room.coach;
      if(coach.readyState===WebSocket.OPEN && coach.bufferedAmount<512*1024)coach.send(buf,{binary:true});
      else if(h264&&now-(room.lastKeyRequest||0)>500){room.lastKeyRequest=now;send(room.player,{type:'request-keyframe'});}
      return;
    }
    if(buf.length>8192)return;
    let m;try{m=JSON.parse(buf)}catch{return}
    if(!m||typeof m!=='object')return;
    if(!role && m.type==='player-create'){
      if(rooms.size>=100){send(w,{type:'error',message:'Сервер занят, повторите позже'});return;}
      let code;do{code=randomBytes(6).toString('hex').toUpperCase()}while(rooms.has(code));
      room={code,player:w,coach:null,paused:true,h264:false,lastKeyRequest:0};rooms.set(code,room);role='player';
      send(w,{type:'created',code});return;
    }
    if(!role && m.type==='coach-join'){
      if(++attempts>8){w.close(1008,'Too many attempts');return;}
      const code=String(m.code||'').replace(/[\s-]/g,'').toUpperCase();const r=rooms.get(code);
      if(!r||r.player.readyState!==WebSocket.OPEN){send(w,{type:'error',message:'Комната не найдена. Проверьте код игрока.'});return;}
      if(r.coach){send(w,{type:'error',message:'Тренер уже подключён к этой комнате.'});return;}
      role='coach';room=r;r.coach=w;r.h264=m.h264===true;send(w,{type:'joined',paused:r.paused});send(r.player,{type:'coach-connected',h264:r.h264});return;
    }
    if(!role){send(w,{type:'error',message:'Нужен новый клиент MT0ach Player v2.'});return;}
    if(role==='coach' && m.type==='draw'){
      const d=drawData(m.data);if(d)send(room.player,{type:'draw',data:d});return;
    }
    if(role==='coach' && m.type==='video-fallback'){room.h264=false;send(room.player,{type:'video-fallback'});return;}
    if(role==='coach' && m.type==='request-keyframe'){
      if(now-(room.lastKeyRequest||0)>300){room.lastKeyRequest=now;send(room.player,{type:'request-keyframe'});}return;
    }
    if(role==='player' && m.type==='capture-stats'){
      send(room.coach,{type:'capture-stats',fps:Math.max(0,Math.min(120,Number(m.fps)||0)),target:Math.max(0,Math.min(60,Number(m.target)||0)),codec:m.codec==='H.264'?'H.264':'JPEG',mbps:Math.max(0,Math.min(100,Number(m.mbps)||0)),limit:Math.max(0,Math.min(20,Number(m.limit)||0))});return;
    }
    if(role==='player' && m.type==='capture-state'){
      room.paused=Boolean(m.paused);send(room.coach,{type:'capture-state',paused:room.paused});return;
    }
  });
  w.on('close',()=>{
    if(!room)return;
    if(role==='player'){rooms.delete(room.code);send(room.coach,{type:'closed'});room.coach?.close(1000,'Player disconnected');}
    else if(role==='coach'&&room.coach===w){room.coach=null;send(room.player,{type:'draw',data:{action:'clear'}});send(room.player,{type:'coach-disconnected'});}
  });
  w.on('error',()=>{});
});
const heartbeat=setInterval(()=>{for(const w of wss.clients){if(!w.alive){w.terminate();continue;}w.alive=false;w.ping();}},30000);
heartbeat.unref();
server.listen(process.env.PORT||3000,'0.0.0.0');
