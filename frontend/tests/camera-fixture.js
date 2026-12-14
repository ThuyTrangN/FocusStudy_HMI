import { expect } from "@playwright/test";
export async function fixture(page, options = {}) {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  await page.route("**/webcam-regression", route => route.fulfill({ contentType:"text/html", body:`<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/src/style.css"><link rel="stylesheet" href="/src/v4.css"><link rel="stylesheet" href="/src/study-v4.css"><link rel="stylesheet" href="/src/documents-v4.css"><link rel="stylesheet" href="/src/camera-v4.css"><div id="root" style="max-width:400px;margin:20px auto"></div><script type="module">
import React from '/node_modules/.vite/deps/react.js';
import client from '/node_modules/.vite/deps/react-dom_client.js';
import WebcamSupport from '/src/WebcamSupport.jsx';
const options=${JSON.stringify(options)};
window.options=options; window.trace=[];window.calls=[];window.mediaCalls=0;window.results={head:options.savedHead||null,gaze:null};
window.snapshot={id:'session-test',status:options.status||'running',state_version:1,condition:options.condition||'B',support:{enabled:true}};
let resolveMedia;
function media(){ const c=document.createElement('canvas');c.width=640;c.height=480;const x=c.getContext('2d');x.fillStyle='#d7e9df';x.fillRect(0,0,640,480);x.fillStyle='#95bca9';x.beginPath();x.arc(320,210,90,0,Math.PI*2);x.fill();window.fixtureCanvas=c;const stream=c.captureStream(5);for(const track of stream.getTracks()){const stop=track.stop.bind(track);track.stop=()=>{window.trace.push('track-stopped');stop();};}return stream;}
Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:()=>{window.mediaCalls++;if(options.denied)return Promise.reject(new DOMException('Permission denied','NotAllowedError'));if(options.mediaError)return Promise.reject(new DOMException('device',options.mediaError));return options.delayed?new Promise(resolve=>resolveMedia=resolve):Promise.resolve(media());}},configurable:true});
window.resolveMedia=()=>resolveMedia(media());
class Socket {static OPEN=1;constructor(){this.readyState=0;window.socket=this;setTimeout(()=>{this.readyState=1;this.onopen?.();},10);}send(value){const data=JSON.parse(value);window.trace.push(data.type);if(data.type==='frame'&&!options.stallStream)queueMicrotask(()=>this.onmessage?.({data:JSON.stringify({type:'frame_dropped'})}));}close(){this.readyState=3;window.trace.push('socket-closed');this.onclose?.();}}
window.WebSocket=Socket;
const targets=['center','left','right','up','down','verify'];
const positions=options.positions||{center:[.5,.5],left:[.05,.5],right:[.95,.5],up:[.5,.05],down:[.5,.95],verify:[.725,.275]};
let polls={},runs={},run=0;
async function api(path,method='GET',body){window.calls.push({path,method,body});
 if(path.endsWith('/calibration-workspace')){window.snapshot={...window.snapshot,calibration_active:true};return window.snapshot;}
 if(path.endsWith('/pause')){window.snapshot={...window.snapshot,status:'paused',calibration_active:false,state_version:window.snapshot.state_version+1};return window.snapshot;}
 if(path==='/models/status'){if(options.modelError)throw new Error('offline');return {head:{ready:options.headReady!==false,reason:'asset_missing: secret-path'},gaze:{ready:options.gazeReady!==false,reason:'dependency internal'}};}
 if(path.endsWith('/support')){window.trace.push('support-request');if(options.offError)throw new Error('offline');return {...window.snapshot,state_version:window.snapshot.state_version+1,support:{enabled:body.enabled}};}
 if(path.endsWith('/shown')){if(options.shownError)throw new Error('offline');return {};}
 if(path.endsWith('/feedback')){window.trace.push('feedback-request');if(options.feedbackError)throw new Error('offline');return {snapshot:body.choice==='take_break'?{...window.snapshot,status:'break',state_version:window.snapshot.state_version+1}:window.snapshot,effects:{close_camera:['take_break','studying_elsewhere'].includes(body.choice)}};}
 if(path.endsWith('/rating')){if(options.ratingError)throw new Error('offline');return {helpful:body.helpful};}
 if(path==='/sessions/'+window.snapshot.id)return window.snapshot;
 if(path.endsWith('/calibrations/current'))return window.results;
 if(path.endsWith('/calibrations')){if(options.slowBegin)await new Promise(resolve=>window.finishBegin=resolve);const id='run-'+(++run);runs[id]=body.branch;return {id,steps:body.branch==='gaze'?targets:['center'],positions};}
 if(path.endsWith('/target')){const n=polls[path+body.target_id]=(polls[path+body.target_id]||0)+1;return {samples:options.noSamples?0:n===1?0:(options.required||5),required:options.required||5};}
 if(path.endsWith('/finish')){if(options.slowFinish)await new Promise(resolve=>window.finishResult=resolve);const id=path.split('/').at(-2),branch=runs[id];const result={id,branch,status:options.failGaze&&branch==='gaze'?'failed':'valid',version:2,quality:{valid_samples:30},reasons:options.failGaze&&branch==='gaze'?['verification_target_missed']:[]};window.results[branch]=result;return result;}
 if(path.endsWith('/cancel')){if(options.cancelError)throw new Error('offline');return {status:'cancelled'};}
}
const root=client.createRoot(document.getElementById('root'));
function render(){root.render(React.createElement(WebcamSupport,{key:window.snapshot.id,api,snapshot:window.snapshot,onSnapshot:value=>{window.snapshot=value;render();}}));}
window.changeSession=()=>{window.snapshot={...window.snapshot,id:'other-session'};render();};window.setStatus=status=>{window.snapshot={...window.snapshot,status,state_version:window.snapshot.state_version+1};render();};window.unmount=()=>root.unmount();
window.stopForPause=()=>window.dispatchEvent(new CustomEvent('focusstudy:stop-camera',{detail:{sessionId:window.snapshot.id}}));
window.sendPrompt=(id='p1',choices=['return_to_study','taking_notes','studying_elsewhere','snooze','take_break'])=>window.socket.onmessage({data:JSON.stringify({type:'prompt',payload:{id,message_key:'looking_down',choices,expires_at:new Date(Date.now()+30000).toISOString()}})});
window.sendSignal=(payload={})=>window.socket.onmessage({data:JSON.stringify({type:'signal',payload:{session_id:window.snapshot.id,state_version:window.snapshot.state_version,face_count:1,head:{valid:true,calibrated:false,reasons:[]},gaze:{valid:false,calibrated:false,reasons:['eyes_unavailable']},...payload}})});
render();
</script>` }));
  await page.goto("/webcam-regression"); await expect(page.getByRole("button",{name:"Bật camera",exact:true})).toBeVisible();
  return errors;
}
export async function cameraOn(page) { await page.getByRole("button",{name:"Bật camera",exact:true}).click(); await page.getByRole("button",{name:"Cho phép và kiểm tra",exact:true}).click(); }
export async function openWizard(page) { await expect(page.locator(".camera-connection")).toContainText("Đã kết nối xử lý"); await page.getByRole("button",{name:"Hiệu chỉnh camera",exact:true}).click(); await expect(page.getByRole("button",{name:"Tôi đã sẵn sàng",exact:true})).toBeEnabled(); }
export async function gaze(page) { if (!await page.getByRole("dialog").count()) await openWizard(page); if (await page.getByRole("button",{name:"Tôi đã sẵn sàng",exact:true}).count()) { await page.getByRole("button",{name:"Tôi đã sẵn sàng",exact:true}).click(); await page.getByRole("button",{name:"Tiếp tục đến hướng nhìn",exact:true}).click(); } await page.getByRole("button",{name:"Hiệu chỉnh hướng nhìn",exact:true}).click(); }
