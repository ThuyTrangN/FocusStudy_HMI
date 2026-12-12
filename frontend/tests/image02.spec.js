import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
const artifacts = path.resolve("../data/ui-v4-image02"); fs.mkdirSync(artifacts, { recursive: true });
function testDirectory() { const root = path.resolve("../data/study-flow-tests"); return path.join(root, fs.readdirSync(root).filter(n => fs.existsSync(path.join(root, n, "fixture-text.pdf"))).sort().at(-1)); }
async function call(page, method, route, data) {
  const result = await page.evaluate(async ({ method, route, data }) => {
    const csrf = document.cookie.split("; ").find(c => c.startsWith("csrf_token="))?.slice(11);
    const r = await fetch("/api/v1" + route, { method, headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}) }, body: data === undefined ? undefined : JSON.stringify(data) });
    return { ok: r.ok, body: r.status === 204 ? null : await r.json() };
  }, { method, route, data }); expect(result.ok, JSON.stringify(result.body)).toBeTruthy(); return result.body;
}
async function login(page) {
  await page.goto("/"); const email = `image02-${crypto.randomUUID()}@example.test`;
  await call(page, "POST", "/auth/register", { name: "Bạn học ảnh 02", email, password: "1234" });
  await page.getByLabel(/^Email/).fill(email); await page.getByLabel(/^Mật khẩu/).fill("1234"); await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Làm mới tổng quan", exact: true })).toBeEnabled();
  return (await call(page, "GET", "/auth/me")).id;
}
async function setup(page) { await page.locator(".fs-sidebar").getByRole("button", { name: "Phiên học", exact: true }).click(); await page.getByRole("button", { name: "Tạo phiên học", exact: true }).click(); await expect(page.getByRole("heading", { name: "Tạo phiên học", exact: true })).toBeVisible(); }
async function upload(page, name) { await page.getByLabel("Tải PDF thiết lập", { exact: true }).setInputFiles(path.join(testDirectory(), name)); await expect(page.getByText("Đã tải PDF và chọn tài liệu. Tệp được giữ trong thư viện.", { exact: true })).toBeVisible(); }
async function ready(page) { await expect(page.getByRole("button", { name: "Cập nhật phiên", exact: true })).toBeEnabled(); }
const timer = page => page.locator(".workspace-timer");
async function shoot(page, name) { await page.screenshot({ path: path.join(artifacts, name + ".png"), fullPage: true }); }

test("setup multi-PDF, actual timer, pause/break/resume, blocked camera and finish report", async ({ page }) => {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  await page.addInitScript(() => { window.cameraCalls = 0; Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: async () => { window.cameraCalls++; throw new DOMException("Permission denied", "NotAllowedError"); } } }); });
  await page.setViewportSize({ width: 1440, height: 1000 }); await login(page); await setup(page);
  await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Nắm vững nguyên tắc thiết kế giao diện");
  await page.getByLabel("50 phút", { exact: true }).check(); await page.getByLabel("Làm bài tập", { exact: true }).check(); await expect(page.getByRole("switch", { name: "Sử dụng camera" })).toHaveCount(0);
  await upload(page, "fixture-text.pdf"); await upload(page, "fixture-2.pdf"); await expect(page.locator(".setup-selection")).toContainText("Đã chọn 2 PDF"); expect(await page.evaluate(() => window.cameraCalls)).toBe(0);
  await shoot(page, "01-setup-desktop"); await page.setViewportSize({ width: 390, height: 844 }); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await shoot(page, "02-setup-mobile"); await page.setViewportSize({ width: 1440, height: 1000 });
  const requests = []; page.on("request", r => { if (["POST", "PUT"].includes(r.method())) requests.push(new URL(r.url()).pathname); });
  await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await ready(page);
  const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session")), s = await call(page, "GET", "/sessions/" + sid);
  expect(s.status).toBe("running"); expect(s.activity_mode).toBe("exercise"); expect(s.planned_duration_ms).toBe(3000000); expect((await call(page, "GET", `/sessions/${sid}/documents`)).items).toHaveLength(2);
  expect(requests.filter(p => p === "/api/v1/sessions")).toHaveLength(1); expect(requests.findIndex(p => p.endsWith("/start"))).toBeGreaterThan(requests.findIndex(p => p.includes("/active-document/")));
  await expect(page.getByRole("region", { name: "Nội dung PDF cuộn để chuyển trang" })).toBeVisible();
  await page.getByLabel("Trang PDF", { exact: true }).fill("2"); await page.getByRole("button", { name: "Đi đến và lưu", exact: true }).click(); await expect(page.getByText("Đã tự động lưu trang đang học.", { exact: true })).toBeVisible();
  await page.locator(".workspace-doc-tabs").getByRole("button", { name: "fixture-2.pdf", exact: true }).click(); await ready(page); await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("1");
  await page.locator(".workspace-doc-tabs").getByRole("button", { name: "fixture-text.pdf", exact: true }).click(); await ready(page); await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("2");
  await page.getByRole("button", { name: "Bật webcam", exact: true }).click(); await expect(page.getByText(/Trình duyệt đang chặn camera/)).toBeVisible();
  expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("running"); await shoot(page, "03-running-desktop");
  await timer(page).getByRole("button", { name: "Tạm dừng", exact: true }).click(); await ready(page); await expect(page.getByText("Phiên đang tạm dừng", { exact: true })).toBeVisible();
  const paused = await call(page, "GET", "/sessions/" + sid); await page.waitForTimeout(1100); expect((await call(page, "GET", "/sessions/" + sid)).active_ms).toBe(paused.active_ms);
  await shoot(page, "04-paused-desktop"); await page.setViewportSize({ width: 390, height: 844 }); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await shoot(page, "05-paused-mobile"); await page.setViewportSize({ width: 1440, height: 1000 });
  await timer(page).getByRole("button", { name: "Nghỉ một chút", exact: true }).click(); await page.getByLabel("Thời lượng nghỉ (phút)", { exact: true }).fill("2"); await page.getByRole("button", { name: "Bắt đầu nghỉ", exact: true }).click(); await ready(page);
  let b = await call(page, "GET", "/sessions/" + sid); expect(b.break_duration_ms).toBe(120000); expect(b.status).toBe("break");
  await shoot(page, "06-break-desktop"); await page.setViewportSize({ width: 390, height: 844 }); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); await shoot(page, "07-break-mobile");
  await page.reload(); await page.getByRole("button", { name: "Mở điều hướng", exact: true }).click(); await page.getByRole("dialog").getByRole("button", { name: "Phiên học", exact: true }).click(); await page.getByRole("button", { name: "Tiếp tục học", exact: true }).click(); await ready(page);
  const after = await call(page, "GET", "/sessions/" + sid); expect(after.break_ends_at).toBe(b.break_ends_at); expect(after.break_remaining_ms).toBeLessThan(b.break_remaining_ms); expect(after.active_ms).toBe(b.active_ms); expect(await page.evaluate(() => window.cameraCalls)).toBe(0);
  // Set an expired deadline only in the isolated test DB, exercising real API expiry.
  execFileSync(path.resolve("../.venv/Scripts/python.exe"), ["tests/image02_fixture.py", path.join(testDirectory(), "browser.sqlite3"), sid]);
  await page.getByRole("button", { name: "Cập nhật phiên", exact: true }).click(); await ready(page); await expect(page.getByText("Đã hết thời gian nghỉ", { exact: true })).toBeVisible(); expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("break");
  await timer(page).getByRole("button", { name: "Tiếp tục học", exact: true }).click(); await ready(page); expect(await page.evaluate(() => window.cameraCalls)).toBe(0);
  await page.setViewportSize({ width: 390, height: 844 }); await shoot(page, "08-running-mobile");
  await timer(page).getByRole("button", { name: "Kết thúc", exact: true }).click(); const finish = page.getByRole("dialog", { name: "Kết thúc phiên học?" }); await expect(finish).toBeVisible(); await expect(finish).toContainText("Thời gian học thực tế hiện tại"); await finish.getByRole("button", { name: "Quay lại", exact: true }).click(); expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("running");
  await timer(page).getByRole("button", { name: "Kết thúc", exact: true }).click(); await finish.getByRole("button", { name: "Kết thúc và xem báo cáo", exact: true }).click(); await expect(page.getByRole("heading", { name: "Báo cáo phiên học", exact: true })).toBeVisible(); expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("completed"); expect(errors).toEqual([]);
});

test("failed second PDF recovers after reload without duplicate session or upload", async ({ page }) => {
  const userId = await login(page); await setup(page); await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Khôi phục hai PDF"); await upload(page, "fixture-1.pdf"); await upload(page, "fixture-2.pdf");
  const docs = (await call(page, "GET", "/documents?limit=100")).items, second = docs.find(d => d.filename === "fixture-2.pdf");
  const posts = []; page.on("request", r => { if (r.method() === "POST") posts.push(new URL(r.url()).pathname); });
  await page.route(`**/sessions/*/documents/${second.id}`, r => r.fulfill({ status: 503, json: { error: { message: "Tạm lỗi gắn PDF thứ hai" } } }));
  await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await expect(page.getByText(/Tạm lỗi gắn PDF thứ hai/)).toBeVisible();
  const saved = await page.evaluate(id => JSON.parse(sessionStorage.getItem("focusstudy:setup:" + id)), userId); expect(saved.sid).toBeTruthy(); expect((await call(page, "GET", "/sessions/" + saved.sid)).status).toBe("ready"); expect((await call(page, "GET", `/sessions/${saved.sid}/documents`)).items).toHaveLength(1);
  await page.unroute(`**/sessions/*/documents/${second.id}`); await page.reload(); await setup(page); await expect(page.getByText("Tiếp tục chuẩn bị phiên", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true }).click(); await ready(page); expect(await page.evaluate(() => sessionStorage.getItem("focusstudy:session"))).toBe(saved.sid); expect((await call(page, "GET", `/sessions/${saved.sid}/documents`)).items).toHaveLength(2); expect(posts.filter(p => p === "/api/v1/sessions")).toHaveLength(1); expect(posts.filter(p => p === "/api/v1/documents")).toHaveLength(0);
});

test("lost start response reconciles on existing session; preset/custom and three activities", async ({ page }) => {
  await login(page); await setup(page); await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Phiên không PDF"); await page.getByLabel("Tùy chỉnh", { exact: true }).check(); await page.getByLabel("Số phút dự kiến", { exact: true }).fill("3"); await page.getByLabel("Xem bài giảng", { exact: true }).check();
  let starts = 0, creates = 0;
  page.on("request", r => { if (r.method() === "POST" && new URL(r.url()).pathname === "/api/v1/sessions") creates++; });
  await page.route("**/sessions/*/start", async r => { starts++; await r.fetch(); await r.abort("failed"); });
  await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await expect(page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true })).toBeEnabled(); await page.unroute("**/sessions/*/start");
  await page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true }).click(); await ready(page); const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session")); const s = await call(page, "GET", "/sessions/" + sid); expect(s.status).toBe("running"); expect(s.activity_mode).toBe("watching"); expect(s.planned_duration_ms).toBe(180000); expect(creates).toBe(1); expect(starts).toBe(1);
});

test("existing open session, upload validation and recovery data cleared on logout", async ({ page }) => {
  const userId = await login(page); const existing = await call(page, "POST", "/sessions", { goal: "Phiên mở sẵn", planned_duration_ms: 1500000, activity_mode: "reading", condition: "A" });
  await setup(page); await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Phiên mới không được tạo trùng"); await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await page.getByRole("button", { name: "Mở phiên hiện có", exact: true }).click(); await ready(page); expect(await page.evaluate(() => sessionStorage.getItem("focusstudy:session"))).toBe(existing.id);
  await setup(page); await page.getByLabel("Tải PDF thiết lập", { exact: true }).setInputFiles({ name: "wrong.docx", mimeType: "application/octet-stream", buffer: Buffer.from("bad") }); await expect(page.getByText("Chỉ hỗ trợ tệp PDF.", { exact: true })).toBeVisible();
  await page.evaluate(id => sessionStorage.setItem("focusstudy:setup:" + id, JSON.stringify({ sid: "private", documents: [] })), userId);
  await page.locator(".account-menu summary").click(); await page.getByRole("button", { name: "Đăng xuất", exact: true }).click(); await expect(page.getByRole("heading", { name: "Đăng nhập vào FocusStudy", exact: true })).toBeVisible(); expect(await page.evaluate(() => Object.keys(sessionStorage).filter(k => k.startsWith("focusstudy:setup:")))).toEqual([]);
});

test("lost create response requires explicit adoption and never creates a second session", async ({ page }) => {
  await login(page); await setup(page); await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Phục hồi tạo không chắc chắn");
  let creates = 0;
  await page.route("**/api/v1/sessions", async r => { if (r.request().method() === "POST") { creates++; await r.fetch(); await r.abort("failed"); } else await r.continue(); });
  await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await expect(page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true })).toBeEnabled(); await page.unroute("**/api/v1/sessions");
  await page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true }).click(); await expect(page.getByRole("button", { name: "Dùng phiên này để tiếp tục chuẩn bị", exact: true })).toBeVisible();
  page.once("dialog", d => d.accept()); await page.getByRole("button", { name: "Dùng phiên này để tiếp tục chuẩn bị", exact: true }).click();
  await page.getByRole("button", { name: "Thử lại chuẩn bị và bắt đầu", exact: true }).click(); await ready(page); expect(creates).toBe(1); expect((await call(page, "GET", "/sessions?limit=100")).items).toHaveLength(1);
});

test("pause failure stops live camera immediately, retry is idempotent and resume stays camera-off", async ({ page }) => {
  await page.addInitScript(() => {
    window.stoppedTracks = 0; window.mediaCalls = 0;
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: async () => {
      window.mediaCalls++; const canvas = document.createElement("canvas"); canvas.width = 320; canvas.height = 240; canvas.getContext("2d").fillRect(0, 0, 320, 240); window.testCanvas = canvas;
      const stream = canvas.captureStream(5); for (const track of stream.getTracks()) { const stop = track.stop.bind(track); track.stop = () => { window.stoppedTracks++; stop(); }; } return stream;
    } } });
  });
  await login(page); await setup(page); await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Kiểm tra camera và pause"); await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click(); await ready(page);
  await page.getByRole("button", { name: "Bật webcam", exact: true }).click(); await expect(page.getByText("Đã kết nối", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Thu gọn", exact: true }).click(); await expect(page.getByRole("button", { name: "Mở rộng", exact: true })).toBeVisible(); expect(await page.evaluate(() => window.stoppedTracks)).toBe(0);
  let release; const bodies = [];
  await page.route("**/sessions/*/pause", async r => { bodies.push(r.request().postDataJSON()); await new Promise(resolve => { release = resolve; }); await r.fulfill({ status: 503, json: { error: { message: "Pause tạm thời lỗi" } } }); });
  await timer(page).getByRole("button", { name: "Tạm dừng", exact: true }).click(); await expect.poll(() => page.evaluate(() => window.stoppedTracks)).toBe(1); await expect.poll(() => Boolean(release)).toBe(true); release(); await expect(page.getByText("Pause tạm thời lỗi", { exact: true })).toBeVisible();
  const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session")); expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("running");
  await page.unroute("**/sessions/*/pause"); await page.route("**/sessions/*/pause", async r => { bodies.push(r.request().postDataJSON()); await r.continue(); });
  await page.getByRole("button", { name: "Thử lại: Tạm dừng", exact: true }).click(); await ready(page); expect(bodies).toHaveLength(2); expect(bodies[1]).toEqual(bodies[0]); expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("paused");
  await timer(page).getByRole("button", { name: "Tiếp tục học", exact: true }).click(); await ready(page); expect(await page.evaluate(() => window.mediaCalls)).toBe(1); await expect(page.getByRole("button", { name: "Bật webcam", exact: true })).toBeVisible();
});

test("A/B sessions can finish into report and return to their own survey", async ({ page }) => {
  await login(page); const evaluation = await call(page, "POST", "/evaluations", { participant_code: "IMG02_" + Date.now(), order: "A_FIRST", document_codes: ["D1", "D2"], consent: true, consent_version: "participation-demo-v1" });
  const s = await call(page, "POST", "/sessions", { evaluation_id: evaluation.id, condition: "A", goal: "Lượt A kiểm tra UI mới", planned_duration_ms: 1500000, activity_mode: "reading" });
  await page.locator(".fs-sidebar").getByRole("button", { name: "Phiên học", exact: true }).click(); await page.getByRole("button", { name: "Mở phiên", exact: true }).click(); await ready(page);
  await timer(page).getByRole("button", { name: "Bắt đầu học", exact: true }).click(); await ready(page); await timer(page).getByRole("button", { name: "Kết thúc", exact: true }).click(); await page.getByRole("button", { name: "Kết thúc và xem báo cáo", exact: true }).click(); await expect(page.getByRole("heading", { name: "Báo cáo phiên học", exact: true })).toBeVisible();
  await page.locator(".fs-sidebar").getByRole("button", { name: "Buổi đánh giá", exact: true }).click(); await page.getByLabel("Chọn buổi", { exact: true }).selectOption(evaluation.id); await page.getByRole("button", { name: "Điền khảo sát sau phiên", exact: true }).click();
  const form = page.locator("form").filter({ has: page.getByRole("heading", { name: "Khảo sát sau phiên", exact: true }) }); await expect(form.locator("select[required]")).toHaveCount(4); for (const select of await form.locator("select[required]").all()) await select.selectOption("3"); await form.getByRole("button", { name: "Lưu câu trả lời", exact: true }).click(); await expect(page.getByText("Đã lưu câu trả lời.", { exact: true })).toBeVisible(); await expect(page.getByRole("button", { name: /Tạo phiên B/ })).toBeEnabled();
  expect((await call(page, "GET", "/sessions/" + s.id)).status).toBe("completed");
});
