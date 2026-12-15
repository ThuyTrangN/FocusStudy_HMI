import { test, expect } from "@playwright/test";
import { login, createSession, command, openSession, api } from "./document-helpers";
test("calibration excludes study time; pause and auth expiry stop media",async({page})=>{
  await page.addInitScript(()=>{
    window.mediaCalls=0;window.stops=0;
    Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>{window.mediaCalls++;const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;canvas.getContext('2d').fillRect(0,0,640,480);window.fixtureCanvas=canvas;const stream=canvas.captureStream(5);for(const t of stream.getTracks()){const stop=t.stop.bind(t);t.stop=()=>{window.stops++;stop();};}return stream;}}});
    class Socket{static OPEN=1;constructor(){this.readyState=0;setTimeout(()=>{this.readyState=1;this.onopen?.();},10);}send(value){if(JSON.parse(value).type==='frame')queueMicrotask(()=>this.onmessage?.({data:JSON.stringify({type:'frame_dropped'})}));}close(){this.readyState=3;this.onclose?.();}}window.WebSocket=Socket;
  });
  await page.route('**/models/status',r=>r.fulfill({json:{head:{ready:true,reason:'ready'},gaze:{ready:true,reason:'ready'}}}));
  await login(page);let s=await createSession(page);s=await command(page,s,'start');await openSession(page);expect(await page.evaluate(()=>window.mediaCalls)).toBe(0);
  await page.getByRole('button',{name:'Bật camera',exact:true}).click();await page.getByRole('button',{name:'Cho phép và kiểm tra',exact:true}).click();await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');await page.getByRole('button',{name:'Hiệu chỉnh camera',exact:true}).click();
  const prepared=await api(page,'GET','/sessions/'+s.id);expect(prepared.calibration_active).toBe(true);
  const initialClock=await page.locator('.workspace-clock strong').textContent();await page.waitForTimeout(1100);
  expect(await page.locator('.workspace-clock strong').textContent()).toBe(initialClock);
  expect((await api(page,'GET','/sessions/'+s.id)).active_ms).toBe(prepared.active_ms);
  await page.getByRole('button',{name:'Tôi đã sẵn sàng',exact:true}).click();await page.getByRole('button',{name:'Hiệu chỉnh đầu',exact:true}).click();await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();
  const before=await api(page,'GET','/sessions/'+s.id);await expect(page.getByText('Đang hiệu chỉnh camera — giờ học được giữ. Đóng hiệu chỉnh rồi bấm Tiếp tục học khi sẵn sàng.',{exact:true})).toBeAttached();const timer=await page.locator('.workspace-clock strong').textContent();await page.waitForTimeout(1100);expect(await page.locator('.workspace-clock strong').textContent()).toBe(timer);const after=await api(page,'GET','/sessions/'+s.id);expect(after.status).toBe('running');expect(before.calibration_active).toBe(true);expect(after.active_ms).toBe(before.active_ms);
  await page.getByRole('dialog',{name:'Hiệu chỉnh camera',exact:true}).getByRole('button',{name:'Đóng hộp thoại',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>window.stops)).toBe(1);
  await expect(page.getByRole('dialog',{name:'Hiệu chỉnh camera',exact:true})).toHaveCount(0);
  const paused=await api(page,'GET','/sessions/'+s.id);expect(paused.status).toBe('paused');
  expect(paused.active_ms).toBe(before.active_ms);
  await page.waitForTimeout(700);expect((await api(page,'GET','/sessions/'+s.id)).active_ms).toBe(before.active_ms);
  await page.locator('.workspace-sidebar').getByRole('button',{name:'Tiếp tục học',exact:true}).click();
  await expect.poll(async()=>(await api(page,'GET','/sessions/'+s.id)).status).toBe('running');await expect(page.getByRole('button',{name:'Bật camera',exact:true})).toBeEnabled();expect(await page.evaluate(()=>window.mediaCalls)).toBe(1);
  await page.getByRole('button',{name:'Bật camera',exact:true}).click();await page.getByRole('button',{name:'Cho phép và kiểm tra',exact:true}).click();await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await page.unroute('**/models/status');await page.route('**/models/status',r=>r.fulfill({status:401,json:{error:{message:'Phiên đã hết hạn'}}}));await page.getByRole('button',{name:'Hiệu chỉnh camera',exact:true}).click();await page.getByRole('button',{name:'Kiểm tra lại model',exact:true}).click();await expect(page.getByRole('heading',{name:'Đăng nhập vào FocusStudy',exact:true})).toBeVisible();await expect.poll(()=>page.evaluate(()=>window.stops)).toBe(2);await expect(page.getByRole('dialog',{name:'Hiệu chỉnh camera',exact:true})).toHaveCount(0);
});
