import { test, expect } from "@playwright/test";
import { fixture } from "./camera-fixture";

async function setup(page, permission = "granted") {
  await page.addInitScript(permission => {
    window.awayHidden = false;
    Object.defineProperty(document, "hidden", { configurable: true, get: () => window.awayHidden });
    window.setAwayHidden = hidden => { window.awayHidden = hidden; document.dispatchEvent(new Event("visibilitychange")); };
    window.desktopNotices = []; window.closedNotices = 0; window.permissionRequests = 0;
    class MockNotification {
      static permission = permission;
      static async requestPermission() { window.permissionRequests++; this.permission = "granted"; return "granted"; }
      constructor(title, options) { window.desktopNotices.push({ title, ...options }); }
      close() { window.closedNotices++; }
    }
    window.Notification = MockNotification;
  }, permission);
  await page.clock.install();
  const errors = await fixture(page);
  return errors;
}
const hide = page => page.evaluate(() => window.setAwayHidden(true));
const show = page => page.evaluate(() => window.setAwayHidden(false));
const notice = page => page.getByRole("complementary", { name: "Nhắc quay lại phiên học" });

test("one desktop reminder per departure with a shared three-minute cooldown", async ({ page }) => {
  const errors = await setup(page);
  await hide(page); await page.clock.fastForward(29_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
  await page.clock.fastForward(1_000); await expect(notice(page)).toBeVisible();
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(1);
  await expect.poll(()=>page.evaluate(()=>window.calls.filter(c=>c.path.endsWith('/away-reminders')).length)).toBe(1);
  await page.clock.fastForward(90_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(1);
  await show(page); expect(await page.evaluate(() => window.closedNotices)).toBe(1);
  await page.getByRole("button", { name: "Tiếp tục học", exact: true }).click();
  await expect(notice(page)).toHaveCount(0);
  await hide(page); await page.clock.fastForward(30_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(1);
  await show(page); await page.clock.fastForward(60_000);
  await hide(page); await page.clock.fastForward(30_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(2);
  expect(errors).toEqual([]);
});

test("return before 30 seconds cancels the timer without a reminder", async ({ page }) => {
  await setup(page); await hide(page); await page.clock.fastForward(29_000); await show(page);
  await page.clock.fastForward(60_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
  await expect(notice(page)).toHaveCount(0);
});

test("notification permission is requested only on click; denied permission uses inline fallback", async ({ page }) => {
  await setup(page, "default");
  expect(await page.evaluate(() => window.permissionRequests)).toBe(0);
  await page.getByRole("button", { name: "Cho phép nhắc khi rời tab" }).click();
  expect(await page.evaluate(() => window.permissionRequests)).toBe(1);
  await expect(page.getByText(/Đã cho phép thông báo khi rời tab/)).toBeVisible();
  await page.evaluate(() => { Notification.permission = "denied"; });
  await hide(page); await page.clock.fastForward(30_000); await show(page);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
  await expect(notice(page)).toBeVisible();
  await expect(page.getByText(/Thông báo trình duyệt đang bị chặn/)).toBeVisible();
});

test("pause, break, completion, cancellation and disabled support cancel pending reminders", async ({ page }) => {
  for (const status of ["paused", "break", "completed", "cancelled"]) {
    await setup(page); await hide(page); await page.clock.fastForward(20_000);
    await page.evaluate(status => window.setStatus(status), status);
    await page.clock.fastForward(20_000);
    expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
    await expect(notice(page)).toHaveCount(0);
  }
  await setup(page);
  await page.getByRole("button", { name: "Tắt thông báo", exact: true }).click();
  await expect(page.getByRole("button", { name: "Bật thông báo", exact: true })).toBeVisible();
  await hide(page); await page.clock.fastForward(30_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
});

test("return catches up after a throttled timer; unsupported notifications do not crash", async ({ page }) => {
  await setup(page);
  await page.evaluate(() => { window.Notification = undefined; });
  await hide(page);
  await page.clock.setSystemTime(new Date(Date.now() + 31_000));
  await show(page);
  await expect(notice(page)).toBeVisible();
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
  await expect(page.getByText(/Trình duyệt này không hỗ trợ thông báo ngoài trang/)).toBeVisible();
});

test("unmount cancels pending reminders", async ({ page }) => {
  await setup(page); await hide(page); await page.clock.fastForward(10_000);
  await page.evaluate(() => window.unmount());
  await page.clock.fastForward(30_000);
  expect(await page.evaluate(() => window.desktopNotices.length)).toBe(0);
});


test("cooldown survives reloads and is shared across tabs for the same session", async ({page}) => {
  await setup(page);
  await hide(page); await page.clock.fastForward(30_000);
  expect(await page.evaluate(()=>window.desktopNotices.length)).toBe(1);
  await page.evaluate(()=>window.unmount());
  await fixture(page);
  await hide(page); await page.clock.fastForward(30_000);
  expect(await page.evaluate(()=>window.desktopNotices.length)).toBe(0);
  const other = await page.context().newPage();
  await setup(other);
  await hide(other); await other.clock.fastForward(30_000);
  expect(await other.evaluate(()=>window.desktopNotices.length)).toBe(0);
  await other.close();
});
