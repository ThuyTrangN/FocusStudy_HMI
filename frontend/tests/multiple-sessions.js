import {test,expect} from '@playwright/test';
import {login,nav,api,raw,command} from './document-helpers';

test('multiple drafts coexist; changing study pauses previous timer and preserves other sessions',async({page})=>{
 await login(page);
 for(const goal of ['Đọc chương một','Làm bài chương hai']){
  await nav(page,'Tổng quan');await page.locator('.quick-create').getByLabel('Mục tiêu học tập',{exact:true}).fill(goal);
  await page.locator('.quick-create').getByRole('button',{name:'Tạo phiên học',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Không gian học của bạn',exact:true})).toBeVisible();
 }
 await nav(page,'Phiên học');await expect(page.locator('.sessions-cards > li')).toHaveCount(2);
 const list=await api(page,'GET','/sessions?page=1&limit=10');const first=list.items.find(s=>s.goal==='Đọc chương một'),second=list.items.find(s=>s.goal==='Làm bài chương hai');
 const row=goal=>page.locator('.sessions-cards > li').filter({hasText:goal});
 await row(first.goal).getByRole('button',{name:'Mở phiên',exact:true}).click();
 await page.locator('.workspace-sidebar').getByRole('button',{name:'Bắt đầu học',exact:true}).click();
 await expect.poll(async()=>(await api(page,'GET','/sessions/'+first.id)).status).toBe('running');
 const conflict=await raw(page,'POST','/sessions/'+second.id+'/start',{event_id:crypto.randomUUID(),expected_state_version:second.state_version,client_at:new Date().toISOString()});expect(conflict.status).toBe(409);
 await nav(page,'Phiên học');await expect(page.getByRole('heading',{name:'Phiên học',exact:true})).toBeVisible();const paused=await api(page,'GET','/sessions/'+first.id);expect(paused.status).toBe('paused');
 await row(second.goal).getByRole('button',{name:'Mở phiên',exact:true}).click();
 await page.locator('.workspace-sidebar').getByRole('button',{name:'Bắt đầu học',exact:true}).click();
 await nav(page,'Phiên học');await expect(page.getByRole('heading',{name:'Phiên học',exact:true})).toBeVisible();expect((await api(page,'GET','/sessions/'+second.id)).status).toBe('paused');
 expect((await api(page,'GET','/sessions/'+first.id)).active_ms).toBe(paused.active_ms);
 await row(first.goal).getByRole('button',{name:'Tiếp tục học',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Phiên đang tạm dừng',exact:true})).toBeVisible();
 await page.locator('.workspace-sidebar').getByRole('button',{name:'Tiếp tục học',exact:true}).click();
 await nav(page,'Lịch sử');await expect(page.locator('.history-table tbody tr')).toHaveCount(0);
 await nav(page,'Phiên học');await expect(page.locator('.sessions-cards > li')).toHaveCount(2);
});


test('multiple waiting sessions paginate and filter without mixing with history',async({page})=>{
 await login(page);
 for(let n=0;n<12;n++)await api(page,'POST','/sessions',{goal:'Mục tiêu '+n,planned_duration_ms:1500000,activity_mode:'reading',condition:'A'});
 await nav(page,'Phiên học');await expect(page.locator('.sessions-cards > li')).toHaveCount(10);
 await page.getByRole('button',{name:'Trang phiên học 2',exact:true}).click();await expect(page.locator('.sessions-cards > li')).toHaveCount(2);
 await page.getByRole('button',{name:'Đang học',exact:true}).click();await expect(page.locator('.sessions-cards > li')).toHaveCount(0);
 await page.getByRole('button',{name:'Chờ bắt đầu',exact:true}).click();await expect(page.locator('.sessions-cards > li')).toHaveCount(10);
 await expect(page.getByRole('button',{name:'Trang phiên học 1',exact:true})).toHaveAttribute('aria-current','page');
 await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.screenshot({path:test.info().outputPath('multiple-ready-mobile.png'),fullPage:true});
});
