import { test, expect } from "@playwright/test";
import { fixture, cameraOn, gaze } from "./camera-fixture";
test('screen calibration follows backend targets and measured progress',async({page})=>{
  await fixture(page);
  await cameraOn(page);
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await gaze(page);
  await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();
  await page.screenshot({path:test.info().outputPath('calibration-target.png')});
  await expect(page.getByRole('heading',{name:'Kết quả hiệu chỉnh của bạn'})).toBeVisible(); await expect(page.getByRole('article',{name:'Trạng thái Hướng nhìn',exact:true})).toContainText('Đã đạt');
  const calls=await page.evaluate(()=>window.calls);
  expect(calls.find(x=>x.path.endsWith('/calibrations')).body.profile).toBe('screen');
  expect([...new Set(calls.filter(x=>x.path.endsWith('/target')).map(x=>x.body.target_id))]).toEqual(['center','left','right','up','down','verify']);
});

test('insufficient samples never finish, cancel allows retry',async({page})=>{
  await fixture(page,{noSamples:true});
  await cameraOn(page);
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await gaze(page);
  await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();
  await page.waitForTimeout(1200);
  expect(await page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/finish')))).toBe(false);
  await page.getByRole('button',{name:'Hủy hiệu chỉnh',exact:true}).click();
  await expect(page.getByRole('button',{name:'Hiệu chỉnh hướng nhìn',exact:true})).toBeEnabled();
  await gaze(page);
  await expect.poll(()=>page.evaluate(()=>window.calls.filter(x=>x.path.endsWith('/calibrations')).length)).toBe(2);
});

test('late getUserMedia is stopped after cancel or session switch',async({page})=>{
  await fixture(page,{delayed:true});
  await cameraOn(page);
  await page.getByRole('button',{name:'Hủy mở camera',exact:true}).click();
  await page.evaluate(()=>window.resolveMedia());
  await expect.poll(()=>page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);
  expect(await page.evaluate(()=>!!window.socket)).toBe(false);
  await cameraOn(page);
  await page.evaluate(()=>window.changeSession());
  await page.evaluate(()=>window.resolveMedia());
  await expect.poll(()=>page.evaluate(()=>window.trace.filter(x=>x==='track-stopped').length)).toBe(2);
});

test('permission denied leaves timer/session intact and offers retry',async({page})=>{
  await fixture(page,{denied:true});
  await cameraOn(page);
  await expect(page.getByRole('alert')).toContainText('Trình duyệt đang chặn camera');
  await expect(page.getByRole('button',{name:'Bật camera',exact:true})).toBeEnabled();
  expect(await page.evaluate(()=>window.snapshot.status)).toBe('running');
});

test('notification toggle and failed retry preserve the existing camera',async({page})=>{
  await fixture(page,{offError:true}); await cameraOn(page);
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await page.getByRole('button',{name:'Tắt thông báo',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Chưa đồng bộ');
  expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(false);
  await page.evaluate(()=>{window.options.offError=false;});
  await page.getByRole('button',{name:'Thử đồng bộ lại'}).click();
  await expect(page.getByRole('button',{name:'Bật thông báo',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Bật thông báo',exact:true}).click();
  await expect(page.getByRole('button',{name:'Tắt thông báo',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Tắt tiếng ting',exact:true}).click();
  await page.getByRole('button',{name:'Bật tiếng ting',exact:true}).click();
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  expect(await page.evaluate(()=>window.trace.includes('track-stopped')||window.trace.includes('socket-closed'))).toBe(false);
  expect(await page.evaluate(()=>window.mediaCalls)).toBe(1);
});
test('pause notification stops immediately; late calibration begin is cancelled',async({page})=>{
  await fixture(page,{slowBegin:true});
  await cameraOn(page);
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await gaze(page);
  await expect.poll(()=>page.evaluate(()=>!!window.finishBegin)).toBe(true);
  await page.evaluate(()=>window.stopForPause());
  await page.evaluate(()=>window.finishBegin());
  await expect.poll(()=>page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/cancel')))).toBe(true);
  await expect(page.getByRole('region',{name:'Hiệu chỉnh theo điểm'})).toHaveCount(0);
  expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);
});


test('feedback closes camera before network error and ignores old socket messages',async({page})=>{
  await fixture(page,{feedbackError:true});
  await cameraOn(page);
  await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');
  await page.evaluate(()=>window.socket.onmessage({data:JSON.stringify({type:'prompt',payload:{id:'p1',message_key:'head_turned',choices:['take_break'],expires_at:new Date(Date.now()+30000).toISOString()}})}));
  await page.getByRole('button',{name:'Nghỉ một chút',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Chưa đồng bộ phản hồi');
  const trace=await page.evaluate(()=>window.trace);
  expect(trace.indexOf('track-stopped')).toBeLessThan(trace.indexOf('feedback-request'));
  await page.evaluate(()=>window.socket.onmessage({data:JSON.stringify({type:'prompt',payload:{id:'old',message_key:'gaze_away'}})}));
  await expect(page.getByText('Ánh nhìn đang ở ngoài vùng đã hiệu chỉnh. Bạn muốn tiếp tục học không?',{exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:'Thử đồng bộ phản hồi'}).click();
  await expect(page.getByRole('button',{name:'Bật camera',exact:true})).toBeVisible();
});
