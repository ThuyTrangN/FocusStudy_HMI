import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";


const artifacts = process.env.FOCUSSTUDY_POSITION_ARTIFACTS || path.resolve("../data/reading-position-tests");
fs.mkdirSync(artifacts, { recursive: true });
function fixturePdf(documentNumber) {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 5 /Kids [4 0 R 6 0 R 8 0 R 10 0 R 12 0 R] >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  for (let p = 1; p <= 5; p++) {
    const id = 4 + (p - 1) * 2;
    const content = "BT /F1 24 Tf 40 740 Td (DOCUMENT " + documentNumber + " - PAGE " + p + ") Tj ET";
    objects.push("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents " + (id + 1) + " 0 R >>");
    objects.push("<< /Length " + Buffer.byteLength(content) + " >>\nstream\n" + content + "\nendstream");
  }
  let body = "%PDF-1.4\n";
  const offsets = [0];
  for (let i = 0; i < objects.length; i++) {
    offsets.push(Buffer.byteLength(body));
    body += (i + 1) + " 0 obj\n" + objects[i] + "\nendobj\n";
  }
  const start = Buffer.byteLength(body);
  body += "xref\n0 " + offsets.length + "\n0000000000 65535 f \n";
  body += offsets.slice(1).map(n => String(n).padStart(10, "0") + " 00000 n \n").join("");
  body += "trailer\n<< /Size " + offsets.length + " /Root 1 0 R >>\nstartxref\n" + start + "\n%%EOF\n";
  return Buffer.from(body);
}

async function call(page, method, route, data) {
  const token = (await page.context().cookies()).find(c => c.name === "csrf_token")?.value;
  const response = await page.request.fetch("/api/v1" + route, {
    method, data, headers: token ? { "X-CSRF-Token": token } : {},
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  return response.status() === 204 ? null : response.json();
}
async function setup(page) {
  const email = "position-" + crypto.randomUUID() + "@example.test";
  await page.request.post("/api/v1/auth/register", {
    data: { email, name: "Kiểm thử UI PDF", password: "test-password" },
  });
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Không gian học", exact: true })).toBeVisible();
  const ids = [];
  for (const number of [1, 2]) {
    const result = await page.request.post("/api/v1/documents", {
      headers: { "X-CSRF-Token": (await page.context().cookies()).find(c => c.name === "csrf_token").value },
      multipart: { file: { name: "position-" + number + ".pdf", mimeType: "application/pdf",
        buffer: fixturePdf(number) } },
    });
    expect(result.ok()).toBeTruthy();
    ids.push((await result.json()).id);
  }
  const session = await call(page, "POST", "/sessions", {
    goal: "Kiểm tra giao diện vị trí PDF", planned_duration_ms: 1500000,
    activity_mode: "reading", condition: "A", document_id: ids[0],
  });
  await call(page, "PUT", "/sessions/" + session.id + "/documents/" + ids[1]);
  await page.evaluate(id => sessionStorage.setItem("focusstudy:session", id), session.id);
  await page.reload();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toBeEnabled();
  return { sid: session.id, ids, position: did => "/sessions/" + session.id + "/documents/" + did + "/position" };
}
async function setPosition(page, number) {
  await page.getByLabel("Trang PDF", { exact: true }).fill(String(number));
  await page.getByRole("button", { name: "Đi đến và lưu", exact: true }).click();
  await expect(page.getByText("Đã tự động lưu trang đang học.", { exact: true })).toBeVisible();
}

test("save, reload, independent documents, unchanged retry and terminal state", async ({ page }) => {
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const { sid, ids, position } = await setup(page);
  await expect(page.getByTestId("saved-position")).toContainText("Vị trí mặc định");
  expect((await call(page, "GET", position(ids[0]))).updated_at).toBeNull();
  await setPosition(page, 3);
  const original = await call(page, "GET", position(ids[0]));
  expect(original.page_number).toBe(3);
  await page.getByRole("button", { name: "Đọc lại vị trí đã lưu", exact: true }).click();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("3");
  await page.reload();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("3");
  await expect(page.getByLabel("Zoom (%)", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("current-page")).toContainText("3");
  await setPosition(page, 3);
  expect((await call(page, "GET", position(ids[0]))).updated_at).toBe(original.updated_at);

  await page.getByLabel("Trang PDF", { exact: true }).fill("99");
  await page.getByRole("button", { name: "Đi đến và lưu", exact: true }).click();
  expect(await page.getByLabel("Trang PDF", { exact: true }).evaluate(el => el.validity.rangeOverflow)).toBeTruthy();
  expect((await call(page, "GET", position(ids[0]))).page_number).toBe(3);

  await call(page, "PUT", "/sessions/" + sid + "/active-document/" + ids[1]);
  await page.reload();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("1");
  await setPosition(page, 2);
  await call(page, "PUT", "/sessions/" + sid + "/active-document/" + ids[0]);
  await page.reload();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("3");
  await expect(page.getByLabel("Zoom (%)", { exact: true })).toHaveCount(0);
  await page.screenshot({ path: path.join(artifacts, "position-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: path.join(artifacts, "position-mobile.png"), fullPage: true });

  const current = await call(page, "GET", "/sessions/" + sid);
  await call(page, "POST", "/sessions/" + sid + "/cancel", {
    event_id: crypto.randomUUID(), expected_state_version: current.state_version, client_at: new Date().toISOString(),
  });
  await page.reload();
  await expect(page.getByRole("button", { name: "Đi đến và lưu", exact: true })).toBeDisabled();
  await expect(page.getByTestId("saved-position")).toContainText("trang 3");
  expect(errors).toEqual([]);
});

test("GET retry and failed save do not pretend to persist", async ({ page }) => {
  const { ids, position } = await setup(page);
  await setPosition(page, 2);
  const original = await call(page, "GET", position(ids[0]));
  let rejectSave = true;
  await page.route("**/documents/*/position", async route => {
    if (route.request().method() === "PUT" && rejectSave) {
      await route.fulfill({ status: 500, contentType: "application/json",
        body: JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "Lỗi thử lưu vị trí", details: {}, request_id: "fixture" } }) });
    } else await route.continue();
  });
  await page.getByLabel("Trang PDF", { exact: true }).fill("4");
  await page.getByRole("button", { name: "Đi đến và lưu", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Lỗi thử lưu vị trí" })).toBeVisible();
  expect((await call(page, "GET", position(ids[0]))).page_number).toBe(original.page_number);
  await expect(page.getByTestId("saved-position")).toContainText("trang 2");
  rejectSave = false;
  await setPosition(page, 4);
  await page.unroute("**/documents/*/position");
  await page.route("**/documents/*/position", route => route.request().method() === "GET"
    ? route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ error: { message: "Chưa đọc được vị trí", details: {} } }) })
    : route.continue());
  await page.reload();
  await expect(page.getByRole("alert").filter({ hasText: "Chưa đọc được vị trí" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Đi đến và lưu", exact: true })).toBeDisabled();
  await page.unroute("**/documents/*/position");
  await page.getByRole("button", { name: "Đọc lại vị trí đã lưu", exact: true }).click();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("4");
});


test("scrolling the real reader saves the visible page and restores it after reload", async ({ page }) => {
  const { ids, position } = await setup(page);
  await expect(page.locator('.pdf-page[data-page="4"]')).toBeAttached();
  await expect(page.locator('.pdf-page[data-page="1"] canvas')).toHaveAttribute("width", /[1-9]/);
  await page.locator('.pdf-scroll').evaluate(box => {
    const target = box.querySelector('[data-page="4"]');
    box.scrollTop = target.offsetTop - 16;
  });
  await expect(page.getByTestId("current-page")).toContainText("4");
  await expect.poll(async () => (await call(page, "GET", position(ids[0]))).page_number).toBe(4);
  await expect(page.getByTestId("saved-position")).toContainText("trang 4");
  await page.reload();
  await expect(page.getByLabel("Trang PDF", { exact: true })).toHaveValue("4");
  await expect(page.getByTestId("current-page")).toContainText("4");
  await expect(page.locator('.pdf-page[data-page="4"] canvas')).toHaveAttribute("width", /[1-9]/);
  await page.locator('.pdf-scroll').scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(artifacts, "auto-saved-page.png"), fullPage: true });
});
