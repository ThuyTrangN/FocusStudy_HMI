import {test,expect} from '@playwright/test';
import {login,api,uploadApi,createSession,command,openSession} from './document-helpers';
const active=page=>page.locator('.pdf-viewer-v3[data-active="true"]');
async function scroll(page,n,fraction=0){await active(page).locator('.pdf-scroll').evaluate((box,{n,fraction})=>{const node=box.querySelector(`[data-page="${n}"]`);box.scrollTop+=node.getBoundingClientRect().top-box.getBoundingClientRect().top-box.clientTop-parseFloat(getComputedStyle(box).paddingTop)+node.getBoundingClientRect().height*fraction;box.dispatchEvent(new Event('scroll'));},{n,fraction});}
async function select(page,doc){await page.locator('.workspace-doc-tabs').getByRole('button',{name:doc.filename,exact:true}).click();await expect(active(page)).toHaveAttribute('data-document-id',doc.id);}
async function prepare(page){await login(page);const a=await uploadApi(page,'Giữ tab A.pdf',40),b=await uploadApi(page,'Giữ tab B.pdf',12);let s=await createSession(page,a);await api(page,'PUT',`/sessions/${s.id}/documents/${b.id}`);s=await api(page,'GET','/sessions/'+s.id);s=await command(page,s,'start');await openSession(page);await expect(active(page).locator('[data-page="40"]')).toBeAttached();return {a,b,s};}

test('rapid tab switches retain page, zoom and scroll while old writes are delayed; PDFs load once',async({page})=>{
 await page.setViewportSize({width:1440,height:1000});const {a,b,s}=await prepare(page);const aPath=`/sessions/${s.id}/documents/${a.id}/position`,bPath=`/sessions/${s.id}/documents/${b.id}/position`;
 let aGets=0,aFiles=0;page.on('request',r=>{if(r.method()==='GET'&&r.url().endsWith(aPath))aGets++;if(r.method()==='GET'&&r.url().endsWith(`/documents/${a.id}/file`))aFiles++;});
 await active(page).getByLabel('Mức thu phóng PDF',{exact:true}).selectOption('150');await expect.poll(async()=>(await api(page,'GET',aPath)).zoom).toBe(150);
 let release,held=false;await page.route('**'+aPath,async route=>{if(route.request().method()==='PUT'&&!held&&route.request().postDataJSON().page_number===34){held=true;await new Promise(resolve=>release=resolve);}await route.continue();});
 await scroll(page,34,.2);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('34');await expect.poll(()=>Boolean(release)).toBe(true);await scroll(page,35,.15);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('35');
 const top=await active(page).locator('.pdf-scroll').evaluate(n=>n.scrollTop);await active(page).locator('[data-page="35"] canvas').evaluate(n=>n.dataset.cacheProbe='original');
 await select(page,b);await expect(active(page).locator('[data-page="12"]')).toBeAttached();await active(page).getByLabel('Mức thu phóng PDF',{exact:true}).selectOption('125');await scroll(page,7,.25);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('7');
 await select(page,a);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('35');await expect(active(page).getByLabel('Mức thu phóng PDF',{exact:true})).toHaveValue('150');expect(Math.abs(await active(page).locator('.pdf-scroll').evaluate(n=>n.scrollTop)-top)).toBeLessThan(3);await expect(active(page).locator('[data-page="35"] canvas')).toHaveAttribute('data-cache-probe','original');
 release();await expect.poll(async()=>(await api(page,'GET',aPath)).page_number).toBe(35);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('35');
 await select(page,b);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('7');await expect(active(page).getByLabel('Mức thu phóng PDF',{exact:true})).toHaveValue('125');await expect.poll(async()=>(await api(page,'GET',bPath)).page_number).toBe(7);
 // Count browser file loads only. API verification GETs above are excluded for
 // position reads by checking the reader's resource performance entries.
 const loads=await page.evaluate(({aPath,a})=>performance.getEntriesByType('resource').filter(e=>e.name.endsWith(aPath)||e.name.endsWith(`/documents/${a}/file`)).map(e=>e.name),{aPath,a:a.id});
 expect(loads.filter(x=>x.endsWith(`/documents/${a.id}/file`))).toHaveLength(1);expect(aFiles).toBe(0);
 await page.reload();await openSession(page);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('7');await select(page,a);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('35');await expect(active(page).getByLabel('Mức thu phóng PDF',{exact:true})).toHaveValue('150');
});

test('switch before debounce flushes hidden PDF, fit resize preserves it, removed readers are disposed',async({page})=>{
 const {a,b,s}=await prepare(page);const endpoint=`/sessions/${s.id}/documents/${a.id}/position`;
 await scroll(page,19,.3);await select(page,b);await expect.poll(async()=>(await api(page,'GET',endpoint)).page_number).toBe(19);
 await page.setViewportSize({width:1000,height:850});await select(page,a);await expect(active(page).getByLabel('Trang PDF',{exact:true})).toHaveValue('19');await expect(active(page).getByLabel('Mức thu phóng PDF',{exact:true})).toHaveValue('fit');
 await select(page,b);await api(page,'DELETE',`/sessions/${s.id}/documents/${a.id}`);await page.getByRole('button',{name:'Cập nhật phiên',exact:true}).click();await expect(page.locator(`.pdf-viewer-v3[data-document-id="${a.id}"]`)).toHaveCount(0);await expect(page.locator('.workspace-doc-tabs')).not.toContainText(a.filename);
 const latest=await api(page,'GET','/sessions/'+s.id);await command(page,latest,'finish');await page.getByRole('button',{name:'Cập nhật phiên',exact:true}).click();let writes=0;page.on('request',r=>{if(r.method()==='PUT'&&r.url().endsWith('/position'))writes++;});await active(page).getByRole('button',{name:'Trang sau',exact:true}).click();await active(page).getByLabel('Mức thu phóng PDF',{exact:true}).selectOption('125');await page.waitForTimeout(650);expect(writes).toBe(0);
});
