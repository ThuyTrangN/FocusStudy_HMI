import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
const screenshots = path.resolve("../data/ui-v4/screenshots");
fs.mkdirSync(screenshots, { recursive: true });
async function shot(page, name) { await page.screenshot({ path: path.join(screenshots, name + ".png"), fullPage: true }); }
async function call(page, method, route, data) {
  const result = await page.evaluate(async ({ method, route, data }) => {
    const csrf = document.cookie.split("; ").find(c => c.startsWith("csrf_token="))?.slice(11);
    const response = await fetch("/api/v1" + route, { method, headers: { "Content-Type": "application/json", ...(csrf ? { "X-CSRF-Token": decodeURIComponent(csrf) } : {}) }, body: data === undefined ? undefined : JSON.stringify(data) });
    return { ok: response.ok, status: response.status, body: response.status === 204 ? null : await response.json() };
  }, { method, route, data });
  expect(result.ok, JSON.stringify(result.body)).toBeTruthy(); return result.body;
}async function login(page, name = "Người học kiểm thử") {
  const email = `v4-${crypto.randomUUID()}@example.test`;
  await page.goto("/");
  await call(page, "POST", "/auth/register", { email, name, password: "1234" });
  await page.goto("/");
  await page.getByLabel(/^Email/).fill(email); await page.getByLabel(/^Mật khẩu/).fill("1234");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Làm mới tổng quan", exact: true })).toBeEnabled();
  return email;
}
async function nav(page, name) { await page.locator(".fs-sidebar").getByRole("button", { name, exact: true }).click(); }
async function command(page, s, action) { return call(page, "POST", `/sessions/${s.id}/${action}`, { event_id: crypto.randomUUID(), expected_state_version: s.state_version, client_at: new Date().toISOString() }); }
const create = (page, goal) => call(page, "POST", "/sessions", { goal, planned_duration_ms: 1500000, activity_mode: "reading", condition: "A" });

test("register: confirmation, policy modal, four-character password and default dashboard", async ({ page }) => {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  const bodies = []; page.on("request", r => { if (r.method() === "POST" && r.url().endsWith("/auth/register")) bodies.push(r.postDataJSON()); });
  await page.setViewportSize({ width: 1440, height: 1000 }); await page.goto("/");
  await expect(page.getByRole("heading", { name: "Đăng nhập vào FocusStudy" })).toBeVisible();
  await expect.poll(() => page.locator(".study-illustration").evaluate(img => img.naturalWidth)).toBeGreaterThan(0);
  await shot(page, "01-login-desktop");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  const email = `signup-${crypto.randomUUID()}@example.test`;
  await page.getByLabel(/^Họ và tên/).fill("Bạn học mới"); await page.getByLabel(/^Email/).fill(email);
  await page.getByLabel(/^Mật khẩu/).fill("1234"); await page.getByLabel(/^Xác nhận mật khẩu/).fill("1235");
  await page.getByRole("button", { name: "Hiện mật khẩu", exact: true }).click();
  await expect(page.getByLabel(/^Mật khẩu/)).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Ẩn mật khẩu", exact: true }).click();
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByText("Mật khẩu xác nhận chưa khớp.")).toBeVisible(); expect(bodies).toHaveLength(0);
  await page.getByLabel(/^Xác nhận mật khẩu/).fill("1234");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByText("Bạn cần đọc và đồng ý với chính sách trước khi tạo tài khoản.")).toBeVisible(); expect(bodies).toHaveLength(0);
  const policy = page.getByRole("button", { name: "Chính sách quyền riêng tư", exact: true }); await policy.click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("button", { name: "Đóng chính sách", exact: true })).toBeFocused();
  await page.keyboard.press("Shift+Tab"); await expect(page.getByRole("button", { name: "Đóng và quay lại đăng ký" })).toBeFocused();
  await page.keyboard.press("Tab"); await expect(page.getByRole("button", { name: "Đóng chính sách", exact: true })).toBeFocused();
  await page.keyboard.press("Escape"); await expect(policy).toBeFocused();
  await expect(page.getByLabel(/^Email/)).toHaveValue(email); await expect(page.getByLabel(/^Mật khẩu/)).toHaveValue("1234");
  await page.getByRole("checkbox").check(); await shot(page, "02-register-desktop");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible();
  expect(bodies).toHaveLength(1); expect(Object.keys(bodies[0]).sort()).toEqual(["email", "name", "password"]);
  await expect(page.getByText("Một khởi đầu mới", { exact: true })).toBeVisible();
  await page.reload(); await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible();
  await expect(page.locator(".fs-sidebar").getByRole("button", { name: "Quản trị buổi thử" })).toHaveCount(0);
  await shot(page, "03-dashboard-empty"); expect(errors).toEqual([]);
});

test("real sessions: dashboard totals, ready creation, resume, filtering, cursor and report", async ({ page }) => {
  const errors = []; page.on("pageerror", e => errors.push(e.message));
  await page.setViewportSize({ width: 1440, height: 1000 }); await login(page);
  let completed = await create(page, "Đọc chương thiết kế giao diện"); completed = await command(page, completed, "start");
  await new Promise(r => setTimeout(r, 1100)); completed = await command(page, completed, "finish");
  for (let n = 0; n < 10; n++) { const s = await create(page, `Ôn tập đã hủy ${n}`); await command(page, s, "cancel"); }
  await page.getByRole("button", { name: "Làm mới tổng quan", exact: true }).click();
  await expect(page.locator(".stat-card").first()).toContainText("1 giây");
  await page.getByLabel("Mục tiêu học tập", { exact: true }).fill("Chuẩn bị bài HMI");
  await page.getByLabel("50 phút", { exact: true }).check();
  await page.getByRole("button", { name: "Tạo phiên học", exact: true }).click();
  await expect(page.getByRole("button", { name: "Bắt đầu học", exact: true })).toBeVisible();
  const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session"));
  const ready = await call(page, "GET", "/sessions/" + sid); expect(ready.status).toBe("ready"); expect(ready.planned_duration_ms).toBe(3000000);
  await page.reload(); await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible();
  await expect(page.locator(".resume-card")).toContainText("Chuẩn bị bài HMI");
  await shot(page, "04-dashboard-desktop");
  await page.getByLabel("Mục tiêu học tập", { exact: true }).fill("Không tạo trùng");
  await page.getByRole("button", { name: "Tạo phiên học", exact: true }).click();
  await expect(page.getByText("Bạn đang có một phiên chưa kết thúc. Hãy mở lại phiên đó trước khi tạo phiên mới.")).toBeVisible();
  await page.getByRole("button", { name: "Mở phiên hiện có", exact: true }).click();
  await expect(page.getByRole("button", { name: "Bắt đầu học", exact: true })).toBeVisible();
  await nav(page, "Phiên học"); await expect(page.locator(".sessions-cards > li")).toHaveCount(10);
  await page.getByRole("button", { name: "Tải thêm phiên", exact: true }).click(); await expect(page.locator(".sessions-cards > li")).toHaveCount(12);
  await page.getByRole("button", { name: "Đang học", exact: true }).click(); await expect(page.locator(".sessions-cards > li")).toHaveCount(1); await expect(page.locator(".sessions-cards")).toContainText("Chờ bắt đầu");
  await page.getByRole("button", { name: "Đã kết thúc", exact: true }).click(); await expect(page.locator(".sessions-cards > li")).toHaveCount(10);
  await page.getByLabel("Tìm mục tiêu hoặc mã phiên").fill("Đọc chương"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click();
  await expect(page.locator(".sessions-cards > li")).toHaveCount(1); await expect(page.locator(".sessions-cards")).toContainText("Hoàn tất");
  await page.getByRole("button", { name: "Xem báo cáo", exact: true }).click(); await expect(page.getByRole("heading", { name: "Báo cáo phiên" })).toBeVisible();
  await nav(page, "Phiên học"); await expect(page.locator(".sessions-cards > li")).toHaveCount(10); await shot(page, "05-sessions-desktop");
  await page.getByLabel("Tìm mục tiêu hoặc mã phiên").fill("không có phiên tương ứng"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click(); await expect(page.getByRole("heading", { name: "Không có phiên phù hợp" })).toBeVisible();
  await page.getByRole("button", { name: "Xóa tìm kiếm", exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy(); await shot(page, "06-sessions-mobile");
  await page.getByRole("button", { name: "Mở điều hướng", exact: true }).click(); await expect(page.getByRole("dialog", { name: "Điều hướng" })).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Tổng quan", exact: true }).click(); await expect(page.getByRole("dialog")).not.toBeVisible();
  await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible(); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy(); await shot(page, "07-dashboard-mobile");
  await page.getByRole("button", { name: "Mở phiên học", exact: true }).click(); await expect(page.getByRole("button", { name: "Bắt đầu học", exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("errors, late requests, lost login and logout clear private UI", async ({ page }) => {
  await login(page);
  await page.route("**/api/v1/sessions/dashboard*", r => r.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: { message: "Máy chủ thử nghiệm tạm bận" } }) }));
  await page.getByRole("button", { name: "Làm mới tổng quan" }).click(); await expect(page.getByText("Máy chủ thử nghiệm tạm bận")).toBeVisible();
  await page.unroute("**/api/v1/sessions/dashboard*"); await page.getByRole("button", { name: "Thử lại", exact: true }).click(); await expect(page.getByText("Một khởi đầu mới", { exact: true })).toBeVisible();
  await nav(page, "Phiên học");
  const original = await call(page, "GET", "/sessions?limit=10");
  await page.route("**/api/v1/sessions?*", async r => { if (new URL(r.request().url()).searchParams.get("q") === "chậm") { await new Promise(resolve => setTimeout(resolve, 700)); await r.fulfill({ json: { ...original, items: [{ id: "late-private", goal: "Kết quả cũ không được hiện", status: "ready", active_ms: 0, planned_duration_ms: 60000 }] } }).catch(() => {}); } else await r.continue(); });
  await page.getByLabel("Tìm mục tiêu hoặc mã phiên").fill("chậm"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click();
  await page.getByLabel("Tìm mục tiêu hoặc mã phiên").fill("mới"); await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Không có phiên phù hợp" })).toBeVisible(); await page.waitForTimeout(900); await expect(page.getByText("Kết quả cũ không được hiện")).toHaveCount(0);
  await page.unroute("**/api/v1/sessions?*");
  await page.getByLabel("Tài khoản Người học kiểm thử").click(); await page.getByRole("button", { name: "Đăng xuất", exact: true }).click(); await expect(page.getByRole("heading", { name: "Đăng nhập vào FocusStudy" })).toBeVisible();
  await expect(page.locator(".fs-sidebar")).toHaveCount(0); await expect(page.locator(".sessions-cards")).toHaveCount(0);
  await login(page, "Tài khoản thứ hai");
  await page.route("**/api/v1/sessions/dashboard*", r => r.fulfill({ status: 401, json: { error: { message: "Hết phiên" } } }));
  await page.getByRole("button", { name: "Làm mới tổng quan" }).click(); await expect(page.getByRole("heading", { name: "Đăng nhập vào FocusStudy" })).toBeVisible(); await expect(page.locator(".fs-sidebar")).toHaveCount(0);
});

test("branding preview and auth remain responsive", async ({ page }) => {
  await page.goto("/__brand"); await expect(page.getByRole("heading", { name: "Nhận diện FocusStudy" })).toBeVisible();
  await shot(page, "08-brand-preview");
  for (const width of [390, 768]) {
    await page.setViewportSize({ width, height: 900 }); await page.goto("/");
    await expect(page.getByRole("heading", { name: "Đăng nhập vào FocusStudy" })).toBeVisible(); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
    await shot(page, `09-login-${width}`); await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy(); await shot(page, `10-register-${width}`);
  }
});

function browserFixture() {
  const root = path.resolve("../data/study-flow-tests");
  return path.join(root, fs.readdirSync(root).filter(n => fs.existsSync(path.join(root, n, "fixture-1.pdf"))).sort().at(-1));
}
test("existing PDF and study lifecycle remain usable through the new shell", async ({ page }) => {
  await login(page); await nav(page, "Phiên học");
  await page.getByRole("button", { name: "Tạo phiên học", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Tạo phiên học", exact: true })).toBeVisible();
  await page.getByLabel("Mục tiêu học tập", { exact: false }).fill("Đọc tài liệu qua khung mới");
  await page.getByLabel("Tải PDF thiết lập", { exact: true }).setInputFiles(path.join(browserFixture(), "fixture-1.pdf"));
  await expect(page.locator(".setup-selection")).toContainText("Đã chọn 1 PDF");
  await page.getByRole("button", { name: "Tạo và bắt đầu", exact: true }).click();
  await expect(page.getByRole("button", { name: "Cập nhật phiên", exact: true })).toBeEnabled();
  const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session"));
  await expect(page.getByRole("region", { name: "Nội dung PDF cuộn để chuyển trang" })).toBeVisible();
  expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("running");
  await page.locator(".workspace-timer").getByRole("button", { name: "Kết thúc", exact: true }).click();
  await page.getByRole("button", { name: "Kết thúc và xem báo cáo", exact: true }).click();
  await expect(page.locator(".reports").getByText("fixture-1.pdf", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download"); await page.getByRole("button", { name: "Tải CSV", exact: true }).click(); expect((await download).suggestedFilename()).toMatch(/csv$/);
  await nav(page, "Thư viện PDF"); await expect(page.getByText("fixture-1.pdf", { exact: true }).first()).toBeVisible();
});

test("A/B, surveys, admin detail/export and role revocation remain connected", async ({ page }) => {
  const email = await login(page); await nav(page, "Buổi đánh giá");
  await page.getByText("Tạo buổi đánh giá", { exact: true }).click();
  const code = "V4_" + Date.now();
  await page.getByLabel("Mã người tham gia").fill(code); await page.getByLabel("Mã tài liệu lượt 1").fill("D1"); await page.getByLabel("Mã tài liệu lượt 2").fill("D2");
  await page.getByRole("checkbox").check(); await page.getByRole("button", { name: "Tạo buổi", exact: true }).click();
  let eid;
  for (const condition of ["A", "B"]) {
    await page.getByRole("button", { name: new RegExp("Tạo phiên " + condition) }).click();
    await expect(page.getByRole("button", { name: "Cập nhật phiên", exact: true })).toBeEnabled();
    const sid = await page.evaluate(() => sessionStorage.getItem("focusstudy:session")); eid = (await call(page, "GET", "/sessions/" + sid)).evaluation_id;
    await page.getByRole("button", { name: "Bắt đầu học", exact: true }).click(); await expect(page.getByRole("button", { name: "Cập nhật phiên", exact: true })).toBeEnabled();
    await page.locator(".workspace-timer").getByRole("button", { name: "Kết thúc", exact: true }).click(); await page.getByRole("button", { name: "Kết thúc và xem báo cáo", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Báo cáo phiên học", exact: true })).toBeVisible(); await nav(page, "Buổi đánh giá"); await page.getByLabel("Chọn buổi", { exact: true }).selectOption(eid);
    await page.getByRole("button", { name: "Điền khảo sát sau phiên", exact: true }).click();
    const form = page.locator("form").filter({ has: page.getByRole("heading", { name: "Khảo sát sau phiên", exact: true }) });
    await expect(form.locator("select[required]")).toHaveCount(4);
    for (const select of await form.locator("select[required]").all()) if (await select.locator('option[value="3"],option:not([value])').filter({ hasText: /^3$/ }).count()) await select.selectOption("3");
    await form.getByRole("button", { name: "Lưu câu trả lời" }).click(); await expect(page.getByText("Đã lưu câu trả lời.", { exact: true })).toBeVisible();
  }
  await page.getByRole("button", { name: "Điền khảo sát cuối buổi", exact: true }).click();
  const final = page.locator("form").filter({ has: page.getByRole("heading", { name: "Khảo sát cuối buổi về toàn bộ web", exact: true }) });
  await expect(final.locator("select[required]")).toHaveCount(10);
  for (const select of await final.locator("select[required]").all()) await select.selectOption("3");
  await final.getByRole("button", { name: "Lưu câu trả lời" }).click(); await expect(page.getByText("Đã lưu câu trả lời.", { exact: true })).toBeVisible();
  expect((await call(page, "GET", "/evaluations/" + eid)).final_submitted).toBe(true);
  const role = value => execFileSync(path.resolve("../.venv/Scripts/python.exe"), ["tests/admin_fixture.py", path.join(browserFixture(), "browser.sqlite3"), "role", email, "--role", value]);
  role("admin"); await page.reload(); await nav(page, "Quản trị buổi thử");
  await page.getByLabel("Mã người tham gia (khớp chính xác)").fill(code); await page.getByRole("button", { name: "Áp dụng bộ lọc", exact: true }).click();
  await page.getByRole("button", { name: "Xem buổi " + code, exact: true }).click(); await expect(page.getByText("Điểm SUS về khả dụng (0–100): 50", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download"); await page.getByRole("button", { name: "Tải CSV theo bộ lọc đã áp dụng", exact: true }).click(); expect(fs.readFileSync(await (await download).path(), "utf8")).toContain(code);
  role("user"); await page.getByRole("button", { name: "Tải lại danh sách", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Vào nhịp học của bạn.", exact: true })).toBeVisible(); await expect(page.locator(".fs-sidebar").getByRole("button", { name: "Quản trị buổi thử", exact: true })).toHaveCount(0);
});
