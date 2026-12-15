import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { api, raw, login, uploadApi, nav, createSession, command, openSession, pdfFixture } from "./document-helpers";
const folder = "../data/ui-v4-image03/screenshots"; fs.mkdirSync(folder, { recursive: true });
const shot = (page, name) => page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });

test("library upload queue, drag/drop, validation, menus and library-only viewer", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 }); await login(page); await nav(page, "Thư viện PDF");
  await expect(page.getByRole("heading", { name: "Thư viện đang trống" })).toBeVisible();
  await page.getByRole("button", { name: "Tải PDF lên", exact: true }).click(); const modal = page.getByRole("dialog", { name: "Tải PDF lên thư viện" });
  await modal.getByLabel("Chọn PDF tải lên", { exact: true }).setInputFiles([{ name: "Thiết kế giao diện.pdf", mimeType: "application/pdf", buffer: pdfFixture() }, { name: "Bài tập chương 4.pdf", mimeType: "application/pdf", buffer: pdfFixture(2) }, { name: "Bai_tap.docx", mimeType: "application/octet-stream", buffer: Buffer.from("wrong") }]);
  await expect(modal.getByText("Chỉ hỗ trợ tệp PDF.", { exact: true })).toBeVisible(); await expect(modal.getByRole("button", { name: "Tải 2 tệp PDF", exact: true })).toBeEnabled();
  let uploads = 0; page.on("request", r => { if (r.method() === "POST" && r.url().endsWith("/documents")) uploads++; });
  await modal.getByRole("button", { name: "Tải 2 tệp PDF", exact: true }).click(); await expect(modal.getByText(/Đã lưu trong thư viện/)).toHaveCount(2); expect(uploads).toBe(2);
  await modal.getByRole("button", { name: "Đóng hộp thoại", exact: true }).click(); await expect(page.locator(".library-file-list > li")).toHaveCount(2); await shot(page, "01-library-desktop");
  // Drop another file through a DataTransfer, not through the file chooser.
  const transfer = await page.evaluateHandle(base64 => { const dt = new DataTransfer(); dt.items.add(new File([Uint8Array.from(atob(base64), c => c.charCodeAt(0))], "Ghi chú HMI.pdf", { type: "application/pdf" })); return dt; }, pdfFixture().toString("base64"));
  await page.getByRole("button", { name: "Tải PDF lên", exact: true }).click(); await modal.locator(".pdf-drop-zone").dispatchEvent("drop", { dataTransfer: transfer }); await modal.getByRole("button", { name: "Tải 1 tệp PDF", exact: true }).click(); await expect(modal.getByText(/Đã lưu trong thư viện/)).toHaveCount(1); await modal.getByRole("button", { name: "Đóng hộp thoại", exact: true }).click(); await expect(page.locator(".library-file-list > li")).toHaveCount(3);
  const row = page.locator(".library-file-list > li").filter({ hasText: "Thiết kế giao diện.pdf" }); await row.getByLabel("Thao tác Thiết kế giao diện.pdf", { exact: true }).click(); await expect(row.getByRole("button", { name: "Xóa khỏi thư viện", exact: true })).toBeVisible(); await page.keyboard.press("Escape"); await expect(row.getByLabel("Thao tác Thiết kế giao diện.pdf", { exact: true })).toBeFocused();
  let writes = 0; page.on("request", r => { if (r.method() === "PUT" && r.url().endsWith("/position")) writes++; });
  await row.getByRole("button", { name: "Mở tài liệu", exact: true }).first().click(); await expect(page.locator(".pdf-page canvas").first()).toBeVisible(); await page.getByRole("button", { name: "Trang sau", exact: true }).click(); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("2"); await page.locator(".pdf-viewer-v3:visible").getByLabel("Mức thu phóng PDF", { exact: true }).selectOption("150"); expect(writes).toBe(0);
  await page.getByRole("button", { name: "Toàn màn hình PDF", exact: true }).click(); await expect.poll(() => page.evaluate(() => Boolean(document.fullscreenElement))).toBe(true); await page.getByRole("button", { name: "Thoát toàn màn hình PDF", exact: true }).click();
  await page.getByRole("button", { name: "Quay lại thư viện", exact: true }).click(); await page.setViewportSize({ width: 390, height: 844 }); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await shot(page, "02-library-mobile");
});

test("picker counts only new files, partial retry, selection across search, unlink keeps file", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 }); await login(page);
  const first = await uploadApi(page, "Đã có trong phiên.pdf"), second = await uploadApi(page, "Thêm mới A.pdf"), third = await uploadApi(page, "Thêm mới B.pdf"); const s = await createSession(page, first); await openSession(page);
  await page.getByRole("button", { name: "Thêm PDF", exact: true }).click(); const modal = page.getByRole("dialog", { name: "Thêm tài liệu vào phiên", exact: true });
  const existing = modal.locator(".document-picker-row").filter({ hasText: first.filename }); await expect(existing.getByRole("checkbox")).toBeChecked(); await expect(existing.getByRole("checkbox")).toBeDisabled(); await expect(modal.getByRole("button", { name: "Thêm 0 tài liệu", exact: true })).toBeDisabled();
  await modal.locator(".document-picker-row").filter({ hasText: second.filename }).getByRole("checkbox").check(); await modal.getByLabel("Tìm trong thư viện", { exact: true }).fill("Thêm mới B"); await modal.getByRole("button", { name: "Tìm", exact: true }).click(); await expect(modal.locator(".document-picker-row")).toHaveCount(1); await modal.locator(".document-picker-row").getByRole("checkbox").check(); await expect(modal.getByRole("button", { name: "Thêm 2 tài liệu", exact: true })).toBeEnabled(); await shot(page, "03-add-modal-desktop");
  const calls = []; page.on("request", r => { if (r.method() === "PUT" && /\/documents\//.test(new URL(r.url()).pathname)) calls.push(new URL(r.url()).pathname); });
  await page.route(`**/sessions/${s.id}/documents/${third.id}`, r => r.fulfill({ status: 503, json: { error: { message: "Tạm lỗi tài liệu B" } } }));
  await modal.getByRole("button", { name: "Thêm 2 tài liệu", exact: true }).click(); await expect(modal.getByText("Một số tài liệu chưa thêm được. Thử lại chỉ xử lý các file còn thiếu.")).toBeVisible(); expect((await api(page, "GET", `/sessions/${s.id}/documents`)).items).toHaveLength(2); expect((await api(page, "GET", "/sessions/" + s.id)).document_id).toBe(first.id);
  await page.unroute(`**/sessions/${s.id}/documents/${third.id}`); await modal.getByRole("button", { name: "Thêm 1 tài liệu", exact: true }).click(); await expect(modal).not.toBeVisible(); expect((await api(page, "GET", `/sessions/${s.id}/documents`)).items).toHaveLength(3); expect(calls.filter(p => p.endsWith(second.id))).toHaveLength(1);
  await page.locator(".workspace-doc-tabs").getByLabel("Thao tác " + first.filename, { exact: true }).click(); await page.locator(".workspace-doc-tabs").getByRole("button", { name: "Gỡ khỏi phiên", exact: true }).click(); const remove = page.getByRole("dialog", { name: "Gỡ tài liệu khỏi phiên này?" }); await expect(remove).toContainText("Tệp vẫn được giữ trong thư viện"); await shot(page, "04-unlink-desktop"); await page.setViewportSize({ width: 390, height: 844 }); await shot(page, "09-unlink-mobile"); await page.setViewportSize({ width: 1440, height: 1000 }); await remove.getByRole("button", { name: "Gỡ khỏi phiên", exact: true }).click(); await expect(remove).not.toBeVisible(); expect((await api(page, "GET", "/documents/" + first.id)).id).toBe(first.id); expect((await api(page, "GET", "/sessions/" + s.id)).document_id).toBeNull();
  await page.setViewportSize({ width: 390, height: 844 }); await page.getByRole("button", { name: "Thêm PDF", exact: true }).click(); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await shot(page, "05-add-modal-mobile");
});

test("delete usage, failed usage, safe retry and committed deletion remove all session links", async ({ page }) => {
  await login(page); const doc = await uploadApi(page, "Tài liệu dùng hai phiên.pdf"); let a = await createSession(page, doc); a = await command(page, a, "start"); a = await command(page, a, "finish"); const b = await createSession(page, doc); await nav(page, "Thư viện PDF");
  await page.route(`**/documents/${doc.id}/usage`, r => r.fulfill({ status: 503, json: { error: { message: "Chưa kiểm tra được liên kết" } } }));
  const row = page.locator(".library-file-list > li").filter({ hasText: doc.filename }); await row.getByLabel("Thao tác " + doc.filename).click(); await row.getByRole("button", { name: "Xóa khỏi thư viện", exact: true }).click(); const modal = page.getByRole("dialog", { name: "Xóa tài liệu khỏi thư viện?" }); await expect(modal.getByText("Chưa kiểm tra được liên kết")).toBeVisible(); await expect(modal.getByRole("button", { name: "Xóa tài liệu", exact: true })).toBeDisabled();
  await page.unroute(`**/documents/${doc.id}/usage`); await modal.getByRole("button", { name: "Thử lại kiểm tra liên kết" }).click(); await expect(modal).toContainText("2 phiên học"); await shot(page, "06-delete-desktop"); await page.setViewportSize({ width: 390, height: 844 }); await shot(page, "10-delete-mobile"); await page.setViewportSize({ width: 1440, height: 1000 });
  await page.route(`**/documents/${doc.id}`, r => r.request().method() === "DELETE" ? r.fulfill({ status: 503, json: { error: { message: "Tạm lỗi xóa" } } }) : r.continue()); await modal.getByRole("button", { name: "Xóa tài liệu", exact: true }).click(); await expect(modal.getByText(/Tài liệu vẫn còn khi kiểm tra lại/)).toBeVisible();
  await page.unroute(`**/documents/${doc.id}`); await page.route(`**/documents/${doc.id}`, async r => { if (r.request().method() === "DELETE") { await r.fetch(); await r.abort("failed"); } else await r.continue(); }); await modal.getByRole("button", { name: "Xóa tài liệu", exact: true }).click(); await expect(modal).not.toBeVisible(); await expect(page.locator(".library-file-list > li")).toHaveCount(0); expect((await raw(page, "GET", "/documents/" + doc.id)).status).toBe(404);
  for (const s of [a, b]) expect((await api(page, "GET", `/sessions/${s.id}/documents`)).items).toHaveLength(0); expect((await api(page, "GET", "/sessions?limit=100")).items).toHaveLength(2);
});

test("40-page toolbar zoom persists without changing current page; terminal remains read-only", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 }); await login(page); const doc = await uploadApi(page, "PDF 40 trang.pdf", 40); let s = await createSession(page, doc); s = await command(page, s, "start"); await openSession(page); const endpoint = `/sessions/${s.id}/documents/${doc.id}/position`;
  await expect(page.locator('.pdf-page[data-page="40"]')).toBeAttached(); await page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true }).fill("34"); await page.getByRole("button", { name: "Đi đến và lưu", exact: true }).click(); await expect(page.getByTestId("current-page")).toContainText("34");
  await page.getByRole("button", { name: "Trang sau", exact: true }).click(); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("35"); await page.locator(".pdf-viewer-v3:visible").getByLabel("Mức thu phóng PDF", { exact: true }).selectOption("150"); await expect.poll(async () => (await api(page, "GET", endpoint)).zoom).toBe(150); expect((await api(page, "GET", endpoint)).page_number).toBe(35); expect(await page.locator(".pdf-page canvas").count()).toBeLessThan(12); await expect(page.locator('.pdf-page[data-page="35"] canvas')).toBeVisible(); await shot(page, "07-toolbar-desktop");
  await page.reload(); await openSession(page); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("35"); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Mức thu phóng PDF", { exact: true })).toHaveValue("150");
  await page.setViewportSize({ width: 390, height: 844 }); await page.locator(".pdf-viewer-v3:visible").getByLabel("Mức thu phóng PDF", { exact: true }).selectOption("fit"); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("35"); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await expect(page.locator('.pdf-page[data-page="40"]')).toBeAttached(); await expect(page.locator('.pdf-page[data-page="35"] canvas')).toBeVisible(); await shot(page, "08-toolbar-mobile");
  await page.setViewportSize({ width: 1440, height: 1000 }); const other = await uploadApi(page, "PDF vị trí riêng.pdf"); await api(page, "PUT", `/sessions/${s.id}/documents/${other.id}`); await page.getByRole("button", { name: "Cập nhật phiên", exact: true }).click();
  await page.locator(".workspace-doc-tabs").getByRole("button", { name: other.filename, exact: true }).click(); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("1"); await page.getByRole("button", { name: "Trang sau", exact: true }).click(); await expect.poll(async () => (await api(page, "GET", `/sessions/${s.id}/documents/${other.id}/position`)).page_number).toBe(2);
  await page.locator(".workspace-doc-tabs").getByRole("button", { name: doc.filename, exact: true }).click(); await expect(page.locator(".pdf-viewer-v3:visible").getByLabel("Trang PDF", { exact: true })).toHaveValue("35");
  s = await api(page, "GET", "/sessions/" + s.id); await command(page, s, "finish"); await page.getByRole("button", { name: "Cập nhật phiên", exact: true }).click(); await expect(page.locator(".pdf-viewer-v3:visible").getByText("Phiên đã kết thúc. Xem và zoom tại đây không ghi thêm vị trí.")).toBeVisible();
  let writes = 0; page.on("request", r => { if (r.method() === "PUT" && r.url().endsWith("/position")) writes++; }); await page.getByRole("button", { name: "Trang trước", exact: true }).click(); await page.locator(".pdf-viewer-v3:visible").getByLabel("Mức thu phóng PDF", { exact: true }).selectOption("100"); await page.waitForTimeout(700); expect(writes).toBe(0);
});

test("search cursor and stale response; upload unknown result is not retried automatically", async ({ page }) => {
  await login(page); for (let i = 0; i < 12; i++) await uploadApi(page, `Tài liệu ${String(i).padStart(2,"0")}.pdf`, 1); await nav(page, "Thư viện PDF"); await expect(page.locator(".library-file-list > li")).toHaveCount(10); await page.getByRole("button", { name: "Trang thư viện PDF sau", exact: true }).click(); await expect(page.locator(".library-file-list > li")).toHaveCount(2);
  await page.route("**/documents?*", async r => { if (new URL(r.request().url()).searchParams.get("query") === "chậm") { await new Promise(resolve => setTimeout(resolve, 600)); await r.fulfill({ json: { items: [{ id:"late",filename:"Kết quả cũ.pdf",file_size:123,page_count:1,created_at:new Date().toISOString() }], next_cursor:null } }).catch(() => {}); } else await r.continue(); });
  await page.getByLabel("Tìm kiếm tài liệu theo tên tệp").fill("chậm"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click(); await page.getByLabel("Tìm kiếm tài liệu theo tên tệp").fill("Tài liệu 11"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click(); await expect(page.locator(".library-file-list > li")).toHaveCount(1); await page.waitForTimeout(700); await expect(page.getByText("Kết quả cũ.pdf", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Tải PDF lên", exact: true }).click(); const modal = page.getByRole("dialog"); await modal.getByLabel("Chọn PDF tải lên", { exact: true }).setInputFiles({ name:"Chưa xác nhận.pdf",mimeType:"application/pdf",buffer:pdfFixture() }); let posts=0; await page.route("**/api/v1/documents", async r => { if(r.request().method()==="POST"){posts++; await r.fetch();await r.abort("failed");}else await r.continue(); }); await modal.getByRole("button",{name:"Tải 1 tệp PDF",exact:true}).click(); await expect(modal.getByText(/Chưa xác nhận kết quả/)).toBeVisible(); await expect(modal.getByRole("button",{name:"Thử lại tệp",exact:true})).toHaveCount(0); expect(posts).toBe(1);
  await modal.getByRole("button",{name:"Đóng hộp thoại",exact:true}).click(); await page.locator(".account-menu summary").click(); await page.getByRole("button",{name:"Đăng xuất",exact:true}).click(); await expect(page.getByRole("heading",{name:"Đăng nhập vào FocusStudy",exact:true})).toBeVisible(); await expect(page.locator(".library-file-list")).toHaveCount(0);
});

test("upload validates size and retries only failed file; picker verifies links and preserves paging selection", async ({ page }) => {
  await login(page); await nav(page, "Thư viện PDF");
  await page.getByRole("button", { name: "Tải PDF lên", exact: true }).click();
  const upload = page.getByRole("dialog");
  const transfer = await page.evaluateHandle(() => { const dt = new DataTransfer(); dt.items.add(new File([new Uint8Array(100 * 1024 * 1024 + 1)], "Quá lớn.pdf", { type: "application/pdf" })); return dt; });
  await upload.locator(".pdf-drop-zone").dispatchEvent("drop", { dataTransfer: transfer });
  await expect(upload.getByText("Tệp vượt quá giới hạn 100 MB.", { exact: true })).toBeVisible();
  await upload.getByLabel("Chọn PDF tải lên", { exact: true }).setInputFiles([{ name: "Thành công.pdf", mimeType: "application/pdf", buffer: pdfFixture() }, { name: "Thử lại.pdf", mimeType: "application/pdf", buffer: pdfFixture() }]);
  let requests = 0;
  await page.route("**/api/v1/documents", async r => { if (r.request().method() !== "POST") return r.continue(); requests++; if (requests === 2) await r.fulfill({ status: 422, json: { error: { message: "Tệp chưa được chấp nhận" } } }); else await r.continue(); });
  await upload.getByRole("button", { name: "Tải 2 tệp PDF", exact: true }).click();
  await expect(upload.getByText("Tệp chưa được chấp nhận", { exact: true })).toBeVisible();
  await upload.getByRole("button", { name: "Thử lại tệp", exact: true }).click();
  await expect(upload.getByText(/Đã lưu trong thư viện/)).toHaveCount(2); expect(requests).toBe(3);
  await upload.getByRole("button", { name: "Đóng hộp thoại", exact: true }).click();
  await page.unroute("**/api/v1/documents");
  for (let i = 0; i < 10; i++) await uploadApi(page, `Bổ sung ${i}.pdf`);
  const session = await createSession(page); await openSession(page);
  await page.route(`**/sessions/${session.id}/documents`, r => r.fulfill({ status: 503, json: { error: { message: "Chưa đối chiếu được phiên" } } }));
  await page.getByRole("button", { name: "Thêm PDF", exact: true }).click(); const picker = page.getByRole("dialog");
  await expect(picker.getByText("Chưa đối chiếu được phiên", { exact: true })).toBeVisible();
  await expect(picker.getByRole("checkbox").first()).toBeDisabled();
  await page.unroute(`**/sessions/${session.id}/documents`);
  await picker.getByRole("button", { name: "Thử lại đối chiếu tài liệu", exact: true }).click();
  await expect(picker.getByRole("checkbox").first()).toBeEnabled(); await picker.getByRole("checkbox").first().check();
  await picker.getByRole("button", { name: "Tải thêm tài liệu", exact: true }).click(); await expect(picker.getByRole("checkbox")).toHaveCount(12);
  await picker.getByRole("checkbox").last().check();
  await picker.getByRole("button", { name: "Tải mới", exact: true }).click(); await picker.getByRole("button", { name: "Từ thư viện", exact: true }).click();
  await expect(picker.getByRole("button", { name: "Thêm 2 tài liệu", exact: true })).toBeEnabled();
  await picker.getByRole("button", { name: "Thêm 2 tài liệu", exact: true }).click(); await expect(picker).not.toBeVisible();
  const links = await api(page, "GET", `/sessions/${session.id}/documents`); expect(links.items).toHaveLength(2); expect(links.active_document_id).toBeTruthy();
});


test("library shows ten PDFs per page without inline upload", async ({ page }) => {
 await login(page);
 for(let i=1;i<=11;i++) await uploadApi(page, `Phân trang ${i}.pdf`);
 await nav(page,"Thư viện PDF");
 await expect(page.locator(".library-file-list > li")).toHaveCount(10);
 await expect(page.locator(".library-quick-upload")).toHaveCount(0);
 const first=await page.locator(".library-file-list > li strong").first().textContent();
 const pager=page.getByRole("navigation",{name:"Phân trang thư viện PDF"});
 await pager.getByRole("button",{name:"Trang sau",exact:true}).click();
 await expect(page.locator(".library-file-list > li")).toHaveCount(1);
 await expect(pager).toContainText("Trang 2");
 await expect(pager.getByRole("button",{name:"Trang sau",exact:true})).toBeDisabled();
 await pager.getByRole("button",{name:"Trang trước",exact:true}).click();
 await expect(page.locator(".library-file-list > li")).toHaveCount(10);
 await expect(page.locator(".library-file-list > li strong").first()).toHaveText(first);
});
