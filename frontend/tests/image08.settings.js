import {test,expect} from '@playwright/test';
import fs from 'node:fs';
import {login,nav,api,raw,uploadApi,createSession,command,openSession} from './document-helpers';
const folder='../data/ui-v8-image08/screenshots';fs.mkdirSync(folder,{recursive:true});
const shot=(page,name)=>page.screenshot({path:`${folder}/${name}.png`,fullPage:true});
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64');
async function settings(page){await nav(page,'Cài đặt');await expect(page.getByRole('button',{name:'Lưu tên hiển thị',exact:true})).toBeEnabled();}
test('profile name, actual avatar upload/delete, invalid files and account menu',async({page})=>{
 await login(page);await settings(page);await page.getByLabel('Tên hiển thị',{exact:true}).fill('Trang Focus');await page.getByRole('button',{name:'Lưu tên hiển thị',exact:true}).click();await expect(page.getByText('Đã lưu tên hiển thị.')).toBeVisible();await expect(page.locator('.account-name')).toHaveText('Trang Focus');
 await expect(page.getByLabel('Email đăng nhập')).toHaveAttribute('readonly','');
 const input=page.getByLabel('Chọn ảnh đại diện');await input.setInputFiles({name:'wrong.gif',mimeType:'image/gif',buffer:png});await expect(page.getByText('Chỉ hỗ trợ ảnh JPG, PNG hoặc WebP.')).toBeVisible();
 await input.setInputFiles({name:'large.png',mimeType:'image/png',buffer:Buffer.alloc(5*1024*1024+1)});await expect(page.getByText('Ảnh đại diện không được vượt quá 5 MB.')).toBeVisible();
 await input.setInputFiles({name:'avatar.png',mimeType:'image/png',buffer:png});await expect(page.getByText('Đã cập nhật ảnh đại diện.')).toBeVisible();await expect(page.locator('.fs-topbar .account-avatar img')).toBeVisible();
 await shot(page,'01-settings-desktop');await page.setViewportSize({width:390,height:844});await shot(page,'02-settings-mobile');expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await page.setViewportSize({width:1440,height:1000});
 await page.getByRole('button',{name:'Xóa ảnh',exact:true}).click();const modal=page.getByRole('dialog',{name:'Xóa ảnh đại diện?'});await expect(modal).toBeVisible();await page.keyboard.press('Escape');await expect(modal).not.toBeVisible();await page.getByRole('button',{name:'Xóa ảnh',exact:true}).click();await modal.getByRole('button',{name:'Xóa ảnh',exact:true}).click();await expect(page.getByText('Đã xóa ảnh đại diện.')).toBeVisible();expect((await api(page,'GET','/auth/me')).avatar_url).toBeNull();await expect(page.locator('.fs-topbar .account-avatar img')).toHaveCount(0);
});
test('password validation and real success retains current login, revokes other session',async({page,browser})=>{
 await login(page);const me=await api(page,'GET','/auth/me');const other=await browser.newContext();const otherPage=await other.newPage();await otherPage.goto('http://127.0.0.1:8093');await api(otherPage,'POST','/auth/login',{email:me.email,password:'1234'});
 await settings(page);await expect(page.getByRole('heading',{name:'Tùy chọn học tập',exact:true})).toHaveCount(0);const submit=page.getByRole('button',{name:'Đổi mật khẩu',exact:true});await submit.click();await expect(page.getByText('Nhập mật khẩu hiện tại.',{exact:true})).toBeVisible();
 await page.getByLabel('Mật khẩu hiện tại',{exact:true}).fill('wrong');await page.getByLabel('Mật khẩu mới',{exact:true}).fill('5678');await page.getByLabel('Nhập lại mật khẩu mới',{exact:true}).fill('different');await submit.click();await expect(page.getByText('Nhập lại mật khẩu mới cho khớp.')).toBeVisible();await page.getByLabel('Nhập lại mật khẩu mới',{exact:true}).fill('5678');await submit.click();await expect(page.getByText('Mật khẩu hiện tại không chính xác.').first()).toBeVisible();
 await page.getByLabel('Mật khẩu hiện tại',{exact:true}).fill('1234');await page.getByRole('button',{name:'Hiện mật khẩu mới',exact:true}).click();await expect(page.getByLabel('Mật khẩu mới',{exact:true})).toHaveAttribute('type','text');await submit.click();await expect(page.getByText('Đã đổi mật khẩu. Phiên hiện tại được giữ lại; các phiên đăng nhập khác đã được đăng xuất.')).toBeVisible();await expect(page.getByLabel('Mật khẩu mới',{exact:true})).toHaveValue('');expect((await raw(page,'GET','/auth/me')).status).toBe(200);expect((await raw(otherPage,'GET','/auth/me')).status).toBe(401);await other.close();
});
test('Help quick start, reminder guidance, A/B and SUS topics, and navigation', async ({page}) => {
 await login(page);
 await nav(page, 'Trợ giúp');
 await expect(page.getByRole('heading', {name: 'Hướng dẫn sử dụng web'})).toBeVisible();
 await expect(page.locator('.help-quick-start li')).toHaveCount(4);

 const ab = page.getByRole('button', {name: 'Đánh giá A/B', exact: true});
 await ab.focus();
 await page.keyboard.press('Enter');
 await expect(ab).toHaveAttribute('aria-expanded', 'true');
 await expect(page.locator('#help-guide-ab')).toContainText('3 phút');
 const sus = page.getByRole('button', {name: 'Khảo sát SUS', exact: true});
 await sus.click();
 await expect(ab).toHaveAttribute('aria-expanded', 'false');
 await expect(page.locator('#help-guide-sus')).toContainText('10 nhận định');

 await expect(page.locator('.help-page input[type="search"]')).toHaveCount(0);
 await page.getByRole('button', {name: 'Camera và nhắc nhở', exact: true}).click();
 const camera = page.locator('#help-guide-camera');
 await expect(camera).toContainText('10 giây');
 await expect(camera).toContainText('Bạn đang ghi chép hay muốn quay lại mục tiêu?');
 await expect(camera).toContainText('30 giây');
 await expect(sus).toHaveAttribute('aria-expanded', 'false');
 await page.getByText('Camera bị chặn thì làm gì?', {exact: true}).click();
 await expect(page.locator('.help-faq details[open]')).toContainText('Kiểm tra quyền camera');

 await shot(page, '03-help-desktop');
 await page.setViewportSize({width: 390, height: 844});
 await shot(page, '04-help-mobile');
 expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
 await page.getByRole('button', {name: 'Đọc và quản lý PDF', exact: true}).click();
 await page.getByRole('button', {name: 'Mở Thư viện PDF', exact: true}).click();
 await expect(page.getByRole('heading', {name: 'Thư viện PDF', exact: true})).toBeVisible();
});
test('model readiness is independent; read failures never become empty data',async({page})=>{
 await login(page);await page.route('**/models/status',r=>r.fulfill({json:{head:{ready:true},gaze:{ready:false,reason:'asset_missing:secret/path'}}}));await settings(page);const models=page.locator('.settings-model');await expect(models.nth(0)).toContainText('Sẵn sàng');await expect(models.nth(1)).toContainText('Chưa sẵn sàng');await expect(page.locator('.settings-models')).not.toContainText('secret/path');await page.route('**/models/status',r=>r.abort());await page.getByRole('button',{name:'Kiểm tra lại model'}).click();await expect(page.getByText('Chưa đọc được trạng thái model.')).toBeVisible();await expect(models.nth(0)).toContainText('Chưa kiểm tra được');
});
test('read profile error retries; unauthorized clears private UI; offline is not unsaved claim',async({page})=>{
 await login(page);await page.route('**/auth/me',r=>r.fulfill({status:503,json:{error:{message:'Chưa tải được tài khoản.'}}}));await nav(page,'Cài đặt');await expect(page.getByRole('button',{name:'Thử đọc lại tài khoản'})).toBeVisible();await page.unroute('**/auth/me');await page.getByRole('button',{name:'Thử đọc lại tài khoản'}).click();await expect(page.getByLabel('Tên hiển thị')).toBeVisible();await page.evaluate(()=>window.dispatchEvent(new Event('offline')));await expect(page.locator('.connection-notice')).toContainText('Chưa xác minh');await expect(page.locator('.connection-notice')).not.toContainText('chưa đồng bộ');await page.getByRole('button',{name:'Kiểm tra kết nối',exact:true}).click();await expect(page.locator('.connection-notice')).toContainText('Đã kết nối được máy chủ');await page.route('**/auth/me',r=>r.fulfill({status:401,json:{error:{message:'expired'}}}));await page.getByLabel('Tên hiển thị').fill('Private draft');await page.getByRole('button',{name:'Lưu tên hiển thị',exact:true}).click();await expect(page.getByRole('heading',{name:'Đăng nhập vào FocusStudy'})).toBeVisible();await expect(page.locator('#settings-name')).toHaveCount(0);
});


test('failed name save keeps the draft',async({page})=>{
 await login(page);await settings(page); await page.route('**/auth/me',r=>r.request().method()==='PATCH'?r.fulfill({status:503,json:{error:{message:'Lưu tên chưa thành công.'}}}):r.continue());await page.getByLabel('Tên hiển thị').fill('Tên đang sửa');await page.getByRole('button',{name:'Lưu tên hiển thị',exact:true}).click();await expect(page.getByText('Lưu tên chưa thành công.')).toBeVisible();await expect(page.getByLabel('Tên hiển thị')).toHaveValue('Tên đang sửa');
});

test('PDF load and position read retries are separate and keep running session',async({page})=>{
 await login(page);const doc=await uploadApi(page,'Trạng thái PDF.pdf',3);let s=await createSession(page,doc);s=await command(page,s,'start');
 await page.route(`**/documents/${doc.id}/file`,r=>r.fulfill({status:503,json:{error:{message:'PDF tạm chưa tải được.'}}}));await page.route(`**/sessions/${s.id}/documents/${doc.id}/position`,r=>r.fulfill({status:503,json:{error:{message:'Chưa đọc vị trí.'}}}));await openSession(page);await expect(page.getByRole('heading',{name:'Chưa tải được tài liệu'})).toBeVisible();await expect(page.getByRole('button',{name:'Thử đọc lại vị trí',exact:true})).toBeVisible();expect((await api(page,'GET','/sessions/'+s.id)).status).toBe('running');
 await shot(page,'05-pdf-errors');await page.unroute(`**/documents/${doc.id}/file`);await page.unroute(`**/sessions/${s.id}/documents/${doc.id}/position`);await page.getByRole('button',{name:'Thử đọc lại vị trí',exact:true}).click();await expect(page.getByText('Chưa đọc vị trí.',{exact:true})).toHaveCount(0);await page.getByRole('button',{name:'Thử tải lại PDF',exact:true}).click();await expect(page.locator('.pdf-page canvas').first()).toBeVisible();expect((await api(page,'GET','/sessions/'+s.id)).status).toBe('running');
});

