import express from 'express';
import {WebSocketServer,WebSocket} from 'ws';
import {createServer} from 'node:http';
import {randomBytes} from 'node:crypto';
const app=express();app.use(express.static('public'));app.get('/health',(q,r)=>r.json({ok:true}));
const server=createServer(app),wss=new WebSocketServer({server,maxPayload:65536}),rooms=new Map();
const send=(w,m)=>{if(w?.readyState===WebSocket.OPEN)w.send(JSON.stringify(m))};
wss.on('connection',w=>{let room,role;w.on('message',b=>{let m;try{m=JSON.parse(b)}catch{return}if(!m||typeof m!=='object')return;
if(!room&&m.type==='create'){let code=randomBytes(16).toString('hex');room={code,coach:w};rooms.set(code,room);role='coach';send(w,{type:'created',code});return}
if(!room&&m.type==='overlay'){let r=rooms.get(m.code);if(!r||r.overlay){send(w,{type:'error',message:'Overlay unavailable'});return}room=r;role='overlay';r.overlay=w;send(w,{type:'joined'});return}
if(!room&&m.type==='join'){let r=rooms.get(m.code);if(!r||r.player){send(w,{type:'error',message:'Комната недоступна'});return}room=r;role='player';r.player=w;send(w,{type:'joined'});send(r.coach,{type:'ready'});return}
if(!room)return;let other=role==='coach'?room.player:room.coach;if(m.type==='signal'&&role!=='overlay')send(other,m);if(role==='coach'&&m.type==='draw'){send(room.player,m);send(room.overlay,m);}
});w.on('close',()=>{if(!room)return;if(role==='coach'){rooms.delete(room.code);send(room.player,{type:'closed'});send(room.overlay,{type:'closed'})}else if(role==='overlay'){room.overlay=null;}else{room.player=null;send(room.coach,{type:'left'})}});w.on('error',()=>{});});
server.listen(process.env.PORT||3000,'0.0.0.0');