import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { fixture, cameraOn, openWizard, gaze } from "./camera-fixture";
const folder="../data/ui-v4-image04/screenshots";fs.mkdirSync(folder,{recursive:true});
const shot=(page,name)=>page.screenshot({path:folder+'/'+name+'.png',fullPage:true});

test("permission is explicit, accessible, optional; ready session cannot open camera",async({page})=>{
  const errors=await fixture(page);expect(await page.evaluate(()=>window.mediaCalls)).toBe(0);await shot(page,"01-camera-off-desktop");
  await page.getByRole("button",{name:"Bật camera",exact:true}).click();const dialog=page.getByRole("dialog");await expect(dialog).toHaveAccessibleName("Camera do bạn quyết định");await shot(page,"02-permission-desktop");
  await page.getByRole("button",{name:"Tiếp tục không camera",exact:true}).click();expect(await page.evaluate(()=>window.mediaCalls)).toBe(0);
  await page.getByRole("button",{name:"Bật camera",exact:true}).click();await page.keyboard.press("Escape");await expect(page.getByRole("button",{name:"Bật camera",exact:true})).toBeFocused();
  await page.setViewportSize({width:390,height:844});await page.getByRole("button",{name:"Bật camera",exact:true}).click();await shot(page,"03-permission-mobile");expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.keyboard.press("Escape");await shot(page,"10-camera-off-mobile");await page.evaluate(()=>window.setStatus('ready'));await expect(page.getByRole("button",{name:"Bật camera",exact:true})).toBeDisabled();expect(errors).toEqual([]);
});

test("independent head and gaze results; BE coordinates, counts and finish confirmation",async({page})=>{
  await page.setViewportSize({width:1440,height:1000});const errors=await fixture(page,{required:7,positions:{center:[.46,.51],left:[.07,.51],right:[.92,.51],up:[.46,.09],down:[.46,.91],verify:[.7,.28]},slowFinish:true});await cameraOn(page);await openWizard(page);await shot(page,"04-prepare-desktop");
  await expect(page.getByText("Giờ học đã dừng từ khi mở hiệu chỉnh, gồm chuẩn bị và xem kết quả. Về phiên học rồi bấm Tiếp tục học khi bạn sẵn sàng.",{exact:true})).toBeVisible();await page.getByRole("button",{name:"Tôi đã sẵn sàng",exact:true}).click();await page.getByRole("button",{name:"Hiệu chỉnh đầu",exact:true}).click();
  await expect(page.getByText("0/7 mẫu hợp lệ",{exact:false})).toBeVisible();const dot=page.locator(".calibration-dot");await expect(dot).toHaveCSS("left",/px$/);expect(await dot.evaluate(n=>n.style.left)).toBe("46%");await shot(page,"05-collect-desktop");
  await expect.poll(()=>page.evaluate(()=>Boolean(window.finishResult))).toBe(true);await expect(page.locator('.camera-wizard.is-collecting')).toBeVisible();await page.evaluate(()=>window.finishResult());await expect(page.locator('.camera-result-badge')).toHaveText("Đã đạt");
  await page.evaluate(()=>{window.options.slowFinish=false;window.options.failGaze=true;});await page.getByRole("button",{name:"Tiếp tục đến hướng nhìn",exact:true}).click();await page.getByRole("button",{name:"Hiệu chỉnh hướng nhìn",exact:true}).click();await expect(page.getByRole("heading",{name:"Kết quả hiệu chỉnh của bạn"})).toBeVisible();
  const head=page.getByRole("article",{name:"Trạng thái Đầu",exact:true}),eyes=page.getByRole("article",{name:"Trạng thái Hướng nhìn",exact:true});await expect(head).toContainText("Đã đạt");await expect(eyes).toContainText("Chưa đạt");await expect(eyes).toContainText("Điểm kiểm tra chưa khớp");await shot(page,"06-results-desktop"); await page.evaluate(()=>{window.options.failGaze=false;}); await page.getByRole("button",{name:"Kiểm tra lại hướng nhìn",exact:true}).click(); await page.getByRole("button",{name:"Thử lại hướng nhìn",exact:true}).click(); await expect(page.getByRole("heading",{name:"Kết quả hiệu chỉnh của bạn"})).toBeVisible(); await expect(head).toContainText("Đã đạt"); await expect(eyes).toContainText("Đã đạt"); expect(await page.evaluate(()=>window.calls.filter(x=>x.path.endsWith("/calibrations")&&x.body.branch==="head").length)).toBe(1);
  const calls=await page.evaluate(()=>window.calls);expect(calls.find(x=>x.path.endsWith('/calibrations')&&x.body.branch==='gaze').body.profile).toBe('screen');expect([...new Set(calls.filter(x=>x.path.endsWith('/target')).map(x=>x.body.target_id))]).toEqual(['center','left','right','up','down','verify']);
  await page.setViewportSize({width:390,height:844});await shot(page,"07-results-mobile");expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await page.getByRole('button',{name:'Tiếp tục không camera',exact:true}).click();await expect(page.getByRole('button',{name:'Bật camera',exact:true})).toBeVisible();expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);expect(errors).toEqual([]);
});

test("no progress cannot finish; resize cancels run and permits retry",async({page})=>{
  await page.setViewportSize({width:390,height:844});await fixture(page,{noSamples:true});await cameraOn(page);await openWizard(page);await shot(page,"11-prepare-mobile");await gaze(page);await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();await shot(page,"12-collect-mobile");await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();await page.waitForTimeout(1000);expect(await page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/finish')))).toBe(false);
  await page.setViewportSize({width:900,height:700});await expect(page.getByText('Vùng hiệu chỉnh đã đổi kích thước. Hãy bắt đầu lại nhánh này.',{exact:true})).toBeVisible();expect(await page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/cancel')))).toBe(true);
  await page.getByRole('button',{name:'Hiệu chỉnh hướng nhìn',exact:true}).click();await expect.poll(()=>page.evaluate(()=>window.calls.filter(x=>x.path.endsWith('/calibrations')).length)).toBe(2);await page.keyboard.press('Escape');await expect(page.getByRole('dialog')).toHaveCount(0);
});

test("late media and calibration begin never reopen after cancel or switch",async({page})=>{
  await fixture(page,{delayed:true});await cameraOn(page);await page.getByRole('button',{name:'Hủy mở camera',exact:true}).click();await page.evaluate(()=>window.resolveMedia());await expect.poll(()=>page.evaluate(()=>window.trace.filter(x=>x==='track-stopped').length)).toBe(1);expect(await page.evaluate(()=>Boolean(window.socket))).toBe(false);
  await cameraOn(page);await page.evaluate(()=>window.changeSession());await page.evaluate(()=>window.resolveMedia());await expect.poll(()=>page.evaluate(()=>window.trace.filter(x=>x==='track-stopped').length)).toBe(2);
  await fixture(page,{slowBegin:true});await cameraOn(page);await gaze(page);await expect.poll(()=>page.evaluate(()=>Boolean(window.finishBegin))).toBe(true);await page.evaluate(()=>window.stopForPause());await page.evaluate(()=>window.finishBegin());await expect.poll(()=>page.evaluate(()=>window.calls.some(x=>x.path.endsWith('/cancel')))).toBe(true);await expect(page.getByRole('region',{name:'Hiệu chỉnh theo điểm'})).toHaveCount(0);
});

test("model states independent and media errors do not alter session",async({page})=>{
  for(const mediaError of ['NotAllowedError','NotFoundError','NotReadableError']){await fixture(page,{mediaError});await cameraOn(page);await expect(page.getByRole('alert')).toBeVisible();expect(await page.evaluate(()=>window.snapshot.status)).toBe('running');}
  await fixture(page,{gazeReady:false});await cameraOn(page);await openWizard(page);await expect(page.getByRole('article',{name:'Trạng thái Đầu',exact:true})).toContainText('Sẵn sàng');await expect(page.getByRole('article',{name:'Trạng thái Hướng nhìn',exact:true})).toContainText('Chưa sẵn sàng');await expect(page.getByText('secret-path',{exact:false})).toHaveCount(0);
  await page.getByRole('button',{name:'Tôi đã sẵn sàng',exact:true}).click();await page.getByRole('button',{name:'Tiếp tục đến hướng nhìn',exact:true}).click();await expect(page.getByRole('button',{name:'Hiệu chỉnh hướng nhìn',exact:true})).toBeDisabled();
});

test("collapse retains media; lifecycle stops immediately and resume never auto-opens",async({page})=>{
  for(const status of ['paused','break','completed','cancelled']){await fixture(page);await cameraOn(page);await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');await page.getByRole('button',{name:'Thu gọn',exact:true}).click();expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(false);await page.evaluate(status=>window.setStatus(status),status);await expect.poll(()=>page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);await page.evaluate(()=>window.setStatus('running'));await expect(page.getByRole('button',{name:'Bật camera',exact:true})).toBeVisible();expect(await page.evaluate(()=>window.mediaCalls)).toBe(1);}
});

test("feedback retry retains event and prompt; rating is separate after camera stops",async({page})=>{
  await page.setViewportSize({width:1440,height:1000});await fixture(page,{feedbackError:true,ratingError:true});await cameraOn(page);await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');await page.evaluate(()=>window.sendPrompt());const prompt=page.getByRole('complementary',{name:'Lời nhắc học tập'});await expect(prompt.getByRole('button',{name:'Đang ghi chép',exact:true})).toBeEnabled();await shot(page,'08-reminder-desktop');
  await prompt.getByRole('button',{name:'Đang học ngoài web',exact:true}).click();await expect(prompt.getByText(/Chưa đồng bộ phản hồi/)).toBeVisible();const trace=await page.evaluate(()=>window.trace);expect(trace.indexOf('track-stopped')).toBeLessThan(trace.indexOf('feedback-request'));
  await page.evaluate(()=>{window.options.feedbackError=false;});await prompt.getByRole('button',{name:'Thử đồng bộ phản hồi',exact:true}).click();await expect(prompt.getByText(/Đã ghi nhận/)).toBeVisible();const requests=await page.evaluate(()=>window.calls.filter(x=>x.path.endsWith('/feedback')));expect(requests[0].body).toEqual(requests[1].body);
  await prompt.getByRole('button',{name:'Hữu ích',exact:true}).click();await expect(prompt.getByText(/Chưa lưu được đánh giá/)).toBeVisible();await page.evaluate(()=>{window.options.ratingError=false;});await prompt.getByRole('button',{name:'Thử lưu đánh giá',exact:true}).click();await expect(prompt.getByText('Đã lưu đánh giá hữu ích.',{exact:true})).toBeVisible();expect((await page.evaluate(()=>window.calls.filter(x=>x.path.endsWith('/rating')))).every(x=>x.path.includes('/p1/'))).toBe(true);
  await page.setViewportSize({width:390,height:844});await shot(page,'09-reminder-mobile');expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);expect(await page.evaluate(()=>window.mediaCalls)).toBe(1);
});

test("feedback and usefulness remain associated when new prompt arrives; no FE A/B timer",async({page})=>{
  await fixture(page);await cameraOn(page);await expect(page.locator('.camera-connection')).toContainText('Đã kết nối xử lý');await page.evaluate(()=>window.sendPrompt('first',['taking_notes']));let cards=page.getByRole('complementary',{name:'Lời nhắc học tập'});await cards.first().getByRole('button',{name:'Đang ghi chép',exact:true}).click();await page.evaluate(()=>window.sendPrompt('second',['return_to_study']));await expect(cards).toHaveCount(2);await cards.first().getByRole('button',{name:'Không hữu ích',exact:true}).click();await cards.last().getByRole('button',{name:'Quay lại mục tiêu',exact:true}).click();const calls=await page.evaluate(()=>window.calls);expect(calls.find(x=>x.path.endsWith('/rating')).path).toContain('/first/');expect(calls.filter(x=>x.path.endsWith('/feedback')).map(x=>x.body.choice)).toEqual(['taking_notes','return_to_study']);
});


test("cancel API failure stops camera instead of silently continuing collection",async({page})=>{
  await fixture(page,{noSamples:true,cancelError:true});await cameraOn(page);await gaze(page);await expect(page.getByText('0/5 mẫu hợp lệ',{exact:false})).toBeVisible();await page.getByRole('button',{name:'Hủy hiệu chỉnh',exact:true}).click();await expect(page.getByRole('alert')).toContainText('Camera đã tắt vì chưa xác nhận hủy hiệu chỉnh');await expect.poll(()=>page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);await expect(page.getByRole('dialog')).toHaveCount(0);
});


test("closing calibration pauses timer but preserves camera until explicit stop", async ({page}) => {
  await fixture(page); await cameraOn(page); await openWizard(page);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(await page.evaluate(()=>window.snapshot.status)).toBe('paused');
  await expect.poll(()=>page.evaluate(()=>window.trace.includes('heartbeat'))).toBe(true);
  expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(false);
  await expect(page.getByRole('button',{name:'Tắt camera',exact:true})).toBeVisible();
  await page.evaluate(()=>window.setStatus('running'));
  await expect(page.getByRole('button',{name:'Tắt camera',exact:true})).toBeVisible();
  expect(await page.evaluate(()=>window.mediaCalls)).toBe(1);
  await page.getByRole('button',{name:'Tắt camera',exact:true}).click();
  expect(await page.evaluate(()=>window.trace.includes('track-stopped'))).toBe(true);
});
