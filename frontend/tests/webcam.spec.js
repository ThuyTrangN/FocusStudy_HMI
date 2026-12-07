import { test, expect } from '@playwright/test';

// Component fixture through the real Vite/React runtime. No real camera or DB.
async function fixture(page, options = {}) {
  await page.route('**/webcam-regression', route => route.fulfill({contentType:'text/html',body:`<link rel="stylesheet" href="/src/style.css"><div id="root"></div><script type="module">
import React from '/node_modules/.vite/deps/react.js';
import client from '/node_modules/.vite/deps/react-dom_client.js'; const {createRoot}=client;
import WebcamSupport from '/src/WebcamSupport.jsx';
const options=${JSON.stringify(options)};
window.trace=[]; window.calls=[]; window.snapshot={id:'session-test',status:'running',state_version:1,support:{enabled:true}};
let resolveMedia;
function media() {
 const canvas=document.createElement('canvas');canvas.width=320;canvas.height=240;canvas.getContext('2d').fillRect(0,0,320,240);
 const stream=canvas.captureStream(5);window.fixtureCanvas=canvas;
 for (const track of stream.getTracks()) { const stop=track.stop.bind(track);track.stop=()=>{window.trace.push('track-stopped');stop();}; }
 return stream;
}
Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:()=> options.denied ? Promise.reject(new Error('Permission denied')) : options.delayed ? new Promise(resolve=>{resolveMedia=resolve;}) : Promise.resolve(media())},configurable:true});
window.resolveMedia=()=>resolveMedia(media());
class Socket {
 static OPEN=1;
 constructor(){this.readyState=0;window.socket=this;setTimeout(()=>{this.readyState=1;this.onopen?.();},10);}
 send(value){window.trace.push(JSON.parse(value).type);}
 close(){this.readyState=3;window.trace.push('socket-closed');this.onclose?.();}
}
window.WebSocket=Socket;
const targets=['center','left','right','up','down','verify'];
const positions={center:[.5,.5],left:[.05,.5],right:[.95,.5],up:[.5,.05],down:[.5,.95],verify:[.725,.275]};
let polls={},run=0;
async function api(path,method='GET',body){
 window.calls.push({path,method,body});
 if(path==='/models/status')return {head:{ready:true},gaze:{ready:true}};
 if(path.endsWith('/support')){window.trace.push('support-request');if(options.offError)throw new Error('offline');return {...window.snapshot,support:{enabled:body.enabled}};}
 if(path.endsWith('/feedback')){window.trace.push('feedback-request');if(options.feedbackError)throw new Error('offline');return {snapshot:window.snapshot};}
 if(path.endsWith('/calibrations')){
  if(options.slowBegin) await new Promise(resolve=>window.finishBegin=resolve);
  return {id:'run-'+(++run),steps:body.branch==='gaze'?targets:['center'],positions};
 }
 if(path.endsWith('/target')){const n=polls[body.target_id]=(polls[body.target_id]||0)+1;return {samples:options.noSamples?0:n===1?0:5,required:5};}
 if(path.endsWith('/finish'))return {status:'valid',version:2,quality:{valid_samples:30},reasons:[]};
 if(path.endsWith('/cancel'))return {status:'cancelled'};
}
const root=createRoot(document.getElementById('root'));
function render(){root.render(React.createElement(WebcamSupport,{key:window.snapshot.id,api,snapshot:window.snapshot,onSnapshot:value=>{window.snapshot=value;render();}}));}
window.changeSession=()=>{window.snapshot={...window.snapshot,id:'other-session'};render();};
window.stopForPause=()=>window.dispatchEvent(new CustomEvent('focusstudy:stop-camera',{detail:{sessionId:window.snapshot.id}}));
render();
</script>`}));
  await page.goto('/webcam-regression');
  await expect(page.getByRole('button',{name:'Bật webcam',exact:true})).toBeVisible();
}

test('screen calibration follows backend targets and measured progress',async({page})=>{
  await fixture(page);
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Hiệu chỉnh hướng mắt',exact:true}).click();
  await expect(page.getByText('0/5 mẫu hợp lệ',{exact:true})).toBeVisible();
  await page.screenshot({path:test.info().outputPath('calibration-target.png')});
  await expect(page.getByText(/Đã hiệu chỉnh mắt, phiên bản 2/)).toBeVisible();
  const calls=await page.evaluate(()=>window.calls);
  expect(calls.find(x=>x.path.endsWith('/calibrations')).body.profile).toBe('screen');
  expect([...new Set(calls.filter(x=>x.path.endsWith('/target')).map(x=>x.body.target_id))]).toEqual(['center','left','right','up','down','verify']);
});

test('insufficient samples never finish, cancel allows retry',async({page})=>{
  await fixture(page,{noSamples:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Hiệu chỉnh hướng mắt',exact:true}).click();
  await expect(page.getByText('0/5 mẫu hợp lệ',{exact:true})).toBeVisible();
  await page.waitForTimeout(1200);
  expect(await page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/finish')))).toBe(false);
  await page.getByRole('button',{name:'Hủy hiệu chỉnh',exact:true}).click();
  await expect(page.getByRole('button',{name:'Hiệu chỉnh hướng mắt',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Hiệu chỉnh hướng mắt',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>window.calls.filter(x=>x.path.endsWith('/calibrations')).length)).toBe(2);
});

test('late getUserMedia is stopped after cancel or session switch',async({page})=>{
  await fixture(page,{delayed:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await page.getByRole('button',{name:'Hủy mở webcam',exact:true}).click();
  await page.evaluate(()=>window.resolveMedia());
  await expect.poll(()=>page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);
  expect(await page.evaluate(()=>!!window.socket)).toBe(false);
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await page.evaluate(()=>window.changeSession());
  await page.evaluate(()=>window.resolveMedia());
  await expect.poll(()=>page.evaluate(()=>window.trace.filter(x=>x==='track-stopped').length)).toBe(2);
});

test('permission denied leaves timer/session intact and offers retry',async({page})=>{
  await fixture(page,{denied:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Permission denied');
  await expect(page.getByRole('button',{name:'Bật webcam',exact:true})).toBeEnabled();
  expect(await page.evaluate(()=>window.snapshot.status)).toBe('running');
});

test('off stops tracks before failed API; retry never reopens camera',async({page})=>{
  await fixture(page,{offError:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Tắt thông báo',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Chưa đồng bộ');
  const trace=await page.evaluate(()=>window.trace);
  expect(trace.indexOf('track-stopped')).toBeLessThan(trace.indexOf('support-request'));
  await page.getByRole('button',{name:'Thử đồng bộ lại'}).click();
  await expect(page.getByRole('button',{name:'Bật webcam',exact:true})).toBeVisible();
});

test('pause notification stops immediately; late calibration begin is cancelled',async({page})=>{
  await fixture(page,{slowBegin:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Hiệu chỉnh hướng mắt',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>!!window.finishBegin)).toBe(true);
  await page.evaluate(()=>window.stopForPause());
  await page.evaluate(()=>window.finishBegin());
  await expect.poll(()=>page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/cancel')))).toBe(true);
  await expect(page.getByRole('region',{name:'Hiệu chỉnh theo điểm'})).toHaveCount(0);
  expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);
});


test('feedback closes camera before network error and ignores old socket messages',async({page})=>{
  await fixture(page,{feedbackError:true});
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  await page.evaluate(()=>window.socket.onmessage({data:JSON.stringify({type:'prompt',payload:{id:'p1',message_key:'head_turned',choices:['take_break'],expires_at:new Date(Date.now()+30000).toISOString()}})}));
  await page.getByRole('button',{name:'Nghỉ giải lao',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Chưa đồng bộ phản hồi');
  const trace=await page.evaluate(()=>window.trace);
  expect(trace.indexOf('track-stopped')).toBeLessThan(trace.indexOf('feedback-request'));
  await page.evaluate(()=>window.socket.onmessage({data:JSON.stringify({type:'prompt',payload:{id:'old',message_key:'gaze_away'}})}));
  await expect(page.getByText('Ánh nhìn đang ở ngoài vùng đã hiệu chỉnh. Bạn muốn tiếp tục học không?',{exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:'Thử đồng bộ lại'}).click();
  await expect(page.getByRole('button',{name:'Bật webcam',exact:true})).toBeVisible();
});
