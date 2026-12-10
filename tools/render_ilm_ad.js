import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn } from 'node:child_process';

const root = 'C:\\Users\\wasay\\persona-llm';
const outDir = path.join(root, 'tmp_ad_premium');
fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });

const server = http.createServer((req, res) => {
  const file = req.url === '/' ? path.join(root, 'tools', 'ilm_ad_cinematic.html') : path.join(root, decodeURIComponent(req.url));
  try {
    res.setHeader('Content-Type', file.endsWith('.html') ? 'text/html' : 'image/png');
    res.end(fs.readFileSync(file));
  } catch { res.statusCode = 404; res.end(); }
});
await new Promise(r => server.listen(4173, '127.0.0.1', r));

const edge = spawn('C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', [
  '--headless=new','--remote-debugging-port=9223','--user-data-dir=C:\\Users\\wasay\\AppData\\Local\\Temp\\ilm-ad-edge',
  '--window-size=1920,1080','--hide-scrollbars','--disable-gpu','--no-sandbox','http://127.0.0.1:4173/'
], { stdio: 'ignore' });

for (let i=0;i<120;i++) { await new Promise(r=>setTimeout(r,100)); try { const x=await fetch('http://127.0.0.1:9223/json'); if((await x.json()).length) break } catch {} }
let tabs = [];
for (let i=0;i<120;i++) {
  tabs = await (await fetch('http://127.0.0.1:9223/json')).json();
  if (tabs.some(t => t.url === 'http://127.0.0.1:4173/')) break;
  await new Promise(r=>setTimeout(r,100));
}
const tab = tabs.find(t => t.url === 'http://127.0.0.1:4173/');
if (!tab) throw new Error('Could not find the ILM ad page in Edge.');
const wsUrl = tab.webSocketDebuggerUrl;
const ws = new WebSocket(wsUrl);
await new Promise(r=>ws.addEventListener('open',r,{once:true}));
let id=0; const pending=new Map();
ws.addEventListener('message',e=>{const m=JSON.parse(e.data); if(m.id&&pending.has(m.id)){const {resolve,reject}=pending.get(m.id);pending.delete(m.id);m.error?reject(m.error):resolve(m.result)}});
function send(method,params={}){return new Promise((resolve,reject)=>{const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}))})}
await send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
await send('Runtime.evaluate',{expression:'document.fonts.ready',awaitPromise:true});
const loaded = await send('Runtime.evaluate',{expression:'document.readyState === "complete" && typeof setFrame === "function"'});
if (!loaded.result?.value) throw new Error('The cinematic ad page did not load correctly.');

const frames=720;
for(let i=0;i<frames;i++){
  const t=i/24;
  await send('Runtime.evaluate',{expression:`setFrame(${t})`});
  await new Promise(r=>setTimeout(r,12));
  const shot=await send('Page.captureScreenshot',{format:'jpeg',quality:92,fromSurface:true,captureBeyondViewport:false});
  fs.writeFileSync(path.join(outDir,`frame_${String(i).padStart(5,'0')}.jpg`),Buffer.from(shot.data,'base64'));
  if(i%120===0) console.log(`Rendered ${i}/${frames}`);
}
ws.close(); edge.kill(); server.close();
