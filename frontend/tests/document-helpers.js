import { expect } from "@playwright/test";
export function pdfFixture(count = 3) {
  const unique = crypto.randomUUID(); const objects = ["<< /Type /Catalog /Pages 2 0 R >>", `<< /Type /Pages /Count ${count} /Kids [${Array.from({ length: count }, (_, i) => `${4 + i * 2} 0 R`).join(" ")}] >>`, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"];
  for (let i = 0; i < count; i++) { const id = 4 + i * 2, content = `BT /F1 24 Tf 40 740 Td (FOCUSSTUDY ${unique} DOCUMENT PAGE ${i + 1}) Tj ET`; objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents ${id + 1} 0 R >>`, `<< /Length ${Buffer.byteLength(content)} >>\nstream\n${content}\nendstream`); }
  let body = "%PDF-1.4\n"; const offsets = [0]; objects.forEach((obj, i) => { offsets.push(Buffer.byteLength(body)); body += `${i + 1} 0 obj\n${obj}\nendobj\n`; }); const start = Buffer.byteLength(body); body += `xref\n0 ${offsets.length}\n0000000000 65535 f \n` + offsets.slice(1).map(n => String(n).padStart(10, "0") + " 00000 n \n").join("") + `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`; return Buffer.from(body);
}
export async function raw(page, method, route, data) {
  return page.evaluate(async ({ method, route, data }) => {
    const csrf = document.cookie.split("; ").find(c => c.startsWith("csrf_token="))?.slice(11);
    const response = await fetch("/api/v1" + route, { method, headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}) }, body: data === undefined ? undefined : JSON.stringify(data) });
    return { status: response.status, body: response.status === 204 ? null : await response.json() };
  }, { method, route, data });
}
export async function api(page, method, route, data) { const r = await raw(page, method, route, data); expect(r.status, JSON.stringify(r.body)).toBeLessThan(300); return r.body; }
export async function login(page) {
  await page.goto("/"); const email = `docs-${crypto.randomUUID()}@example.test`; await api(page, "POST", "/auth/register", { email, name: "Bạn học PDF", password: "1234" });
  await page.getByLabel(/^Email/).fill(email); await page.getByLabel(/^Mật khẩu/).fill("1234"); await page.getByRole("button", { name: "Đăng nhập", exact: true }).click(); await expect(page.getByRole("button", { name: "Làm mới tổng quan", exact: true })).toBeEnabled();
}
export async function uploadApi(page, name, pages = 3) {
  const result = await page.evaluate(async ({ name, base64 }) => {
    const file = new File([Uint8Array.from(atob(base64), c => c.charCodeAt(0))], name, { type: "application/pdf" }), body = new FormData(); body.append("file", file);
    const csrf = document.cookie.split("; ").find(c => c.startsWith("csrf_token="))?.slice(11);
    const r = await fetch("/api/v1/documents", { method: "POST", headers: { "X-CSRF-Token": decodeURIComponent(csrf) }, body }); return { status: r.status, data: await r.json() };
  }, { name, base64: pdfFixture(pages).toString("base64") }); expect(result.status).toBe(201); return result.data;
}
export async function nav(page, label) { await page.locator(".fs-sidebar").getByRole("button", { name: label, exact: true }).click(); }
export async function createSession(page, doc) { return api(page, "POST", "/sessions", { goal: "Đọc tài liệu thiết kế giao diện", planned_duration_ms: 1500000, activity_mode: "reading", condition: "A", ...(doc ? { document_id: doc.id } : {}) }); }
export async function command(page, s, action) { return api(page, "POST", `/sessions/${s.id}/${action}`, { event_id: crypto.randomUUID(), expected_state_version: s.state_version, client_at: new Date().toISOString() }); }
export async function openSession(page) { await nav(page, "Phiên học"); await page.getByRole("button", { name: /^(Mở phiên|Tiếp tục học)$/ }).click(); await expect(page.getByRole("button", { name: "Cập nhật phiên", exact: true })).toBeEnabled(); }
