import { test, expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
const uid = () => crypto.randomUUID().replaceAll("-", "").slice(0, 14);
async function call(page, method, url, body) {
  const csrf = (await page.context().cookies()).find(
    (c) => c.name === "csrf_token",
  )?.value;
  const r = await page.request.fetch("/api/v1" + url, {
    method,
    data: body,
    headers: csrf ? { "X-CSRF-Token": csrf } : {},
  });
  if (!r.ok())
    throw new Error(`${method} ${url} ${r.status()} ${await r.text()}`);
  return r.status() === 204 ? null : r.json();
}
async function login(page) {
  const email = `${uid()}@example.test`;
  await page.request.post("/api/v1/auth/register", {
    data: { email, password: "test-password", name: "Bạn học thử" },
  });
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("test-password");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Không gian học", exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Bạn học thử · Thành viên")).toBeVisible();
}
async function ready(page) {
  await expect(
    page.getByRole("button", { name: "Cập nhật phiên", exact: true }),
  ).toBeEnabled();
}
async function ordinary(page, goal = "Đọc riêng") {
  await page.getByLabel("Mục tiêu", { exact: true }).fill(goal);
  await page
    .getByRole("button", { name: "Tạo phiên học", exact: true })
    .click();
  await ready(page);
  return page.evaluate(() => sessionStorage.getItem("focusstudy:session"));
}
function fixture() {
  const root = path.resolve("../data/study-flow-tests");
  const dir = fs
    .readdirSync(root)
    .filter((n) => fs.existsSync(path.join(root, n, "fixture-1.pdf")))
    .sort()
    .at(-1);
  return path.join(root, dir, "fixture-1.pdf");
}
async function survey(page, final = false) {
  const form = page.locator("form").filter({
    has: page.getByRole("heading", {
      name: final ? "Khảo sát cuối buổi về toàn bộ web" : "Khảo sát sau phiên",
      exact: true,
    }),
  });
  await expect(form).toBeVisible();
  for (const s of await form.locator("select").all()) await s.selectOption("3");
  await form.getByRole("button", { name: "Lưu câu trả lời" }).click();
  await expect(
    page.getByText("Đã lưu câu trả lời.", { exact: true }),
  ).toBeVisible();
}
test("A/B shares session, refresh/navigation do not create, PDF and surveys complete", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await login(page);
  await page
    .getByRole("button", { name: "Buổi đánh giá", exact: true })
    .click();
  await page.getByText("Tạo buổi đánh giá", { exact: true }).click();
  await page.getByLabel("Mã người tham gia").fill("P" + uid());
  await page.getByLabel("Mã tài liệu lượt 1").fill("READ1");
  await page.getByLabel("Mã tài liệu lượt 2").fill("READ2");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Tạo buổi", exact: true }).click();
  await page.getByRole("button", { name: /Tạo phiên A/ }).click();
  await ready(page);
  const sid = await page.evaluate(() =>
    sessionStorage.getItem("focusstudy:session"),
  );
  const first = await call(page, "GET", "/sessions/" + sid);
  expect(first.condition).toBe("A");
  expect(first.evaluation_id).toBeTruthy();
  await page.getByRole("button", { name: "Bắt đầu học", exact: true }).click();
  await ready(page);
  await page.reload();
  await ready(page);
  expect(
    await page.evaluate(() => sessionStorage.getItem("focusstudy:session")),
  ).toBe(sid);
  await page
    .getByRole("button", { name: "Buổi đánh giá", exact: true })
    .click();
  await page
    .getByLabel("Chọn buổi", { exact: true })
    .selectOption(first.evaluation_id);
  await page.getByRole("button", { name: "Mở phiên học", exact: true }).click();
  await ready(page);
  expect((await call(page, "GET", "/sessions")).items).toHaveLength(1);
  await page.getByLabel("Chọn PDF mới").setInputFiles(fixture());
  await page
    .getByRole("button", { name: "Tải lên và gắn", exact: true })
    .click();
  await expect(
    page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Đọc", exact: true }).click();
  await expect(page.locator("iframe")).toBeVisible();
  const selected = await call(page, "GET", "/sessions/" + sid);
  expect(selected.document_id).toBeTruthy();
  expect(selected.state_version).toBeGreaterThan(first.state_version);
  await page
    .getByRole("button", { name: "Gỡ khỏi phiên", exact: true })
    .click();
  await expect(page.locator("iframe")).toHaveCount(0);
  expect((await call(page, "GET", "/documents")).items).toHaveLength(1);
  expect((await call(page, "GET", "/sessions/" + sid)).document_id).toBeNull();
  await page
    .getByRole("button", { name: "Kết thúc phiên", exact: true })
    .click();
  await ready(page);
  await expect(
    page.getByRole("button", { name: "Tải lên và gắn" }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Điền / xem khảo sát sau phiên" })
    .click();
  await survey(page);
  await page.getByRole("button", { name: /Tạo phiên B/ }).click();
  await ready(page);
  const sidB = await page.evaluate(() =>
    sessionStorage.getItem("focusstudy:session"),
  );
  const second = await call(page, "GET", "/sessions/" + sidB);
  expect(second.evaluation_id).toBe(first.evaluation_id);
  expect(second.condition).toBe("B");
  await page.getByRole("button", { name: "Bắt đầu học", exact: true }).click();
  await ready(page);
  await page
    .getByRole("button", { name: "Kết thúc phiên", exact: true })
    .click();
  await ready(page);
  await page
    .getByRole("button", { name: "Điền / xem khảo sát sau phiên" })
    .click();
  await survey(page);
  await page
    .getByRole("button", { name: "Điền khảo sát cuối buổi", exact: true })
    .click();
  await survey(page, true);
  expect(
    (await call(page, "GET", "/evaluations/" + first.evaluation_id))
      .final_submitted,
  ).toBe(true);
  expect((await call(page, "GET", "/sessions")).items).toHaveLength(2);
  expect(errors).toEqual([]);
  await page
    .getByRole("button", { name: "Mở phiên học", exact: true })
    .first()
    .click();
  await ready(page);
  await page.getByRole("button", { name: "Xem báo cáo phiên" }).click();
  await expect(
    page.getByRole("heading", { name: "Đọc tài liệu READ1", exact: true }),
  ).toBeVisible();
});
test("ordinary lifecycle, upload-link failure, explicit retry, responsive and keyboard", async ({
  page,
}) => {
  await login(page);
  const sid = await ordinary(page);
  expect(
    (await call(page, "GET", "/sessions/" + sid)).evaluation_id,
  ).toBeNull();
  await page.route("**/api/v1/sessions/*/documents/*", (r) =>
    r.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: { message: "Test link unavailable" } }),
    }),
  );
  await page.getByLabel("Chọn PDF mới").setInputFiles(fixture());
  await page
    .getByRole("button", { name: "Tải lên và gắn", exact: true })
    .click();
  await expect(page.getByText(/PDF vẫn được giữ trong thư viện/)).toBeVisible();
  expect((await call(page, "GET", "/documents")).items).toHaveLength(1);
  await page.unroute("**/api/v1/sessions/*/documents/*");
  await page.getByRole("button", { name: /Thử gắn lại/ }).click();
  await expect(
    page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Đọc", exact: true }).click();
  await expect(page.locator("iframe")).toBeVisible();
  for (const [w, h] of [
    [1440, 1000],
    [375, 812],
  ]) {
    await page.setViewportSize({ width: w, height: h });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: `../data/study-flow-tests/study-${w}.png`,
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Bắt đầu học", exact: true }).focus();
  await page.keyboard.press("Enter");
  await ready(page);
  await expect(page.getByText("Đang học", { exact: true })).toBeVisible();
  for (const [button, status] of [
    ["Tạm dừng", "paused"],
    ["Nghỉ giải lao", "break"],
    ["Tiếp tục học", "running"],
  ]) {
    await page.getByRole("button", { name: button, exact: true }).click();
    await ready(page);
    expect((await call(page, "GET", "/sessions/" + sid)).status).toBe(status);
  }
  await page
    .getByRole("button", { name: "Kết thúc phiên", exact: true })
    .click();
  await ready(page);
  await expect(
    page.getByRole("button", { name: "Điền / xem khảo sát sau phiên" }),
  ).toHaveCount(0);
});
test("command retry retains event_id; conflict refreshes; expiry clears selected session", async ({
  page,
}) => {
  await login(page);
  const sid = await ordinary(page);
  let payloads = [];
  await page.route("**/api/v1/sessions/*/start", async (route) => {
    payloads.push(route.request().postDataJSON());
    if (payloads.length === 1) {
      await route.fetch();
      await route.abort("failed");
    } else await route.continue();
  });
  await page.getByRole("button", { name: "Bắt đầu học", exact: true }).click();
  await page
    .getByRole("button", { name: "Thử lại: Bắt đầu học", exact: true })
    .click();
  await ready(page);
  expect(payloads).toHaveLength(2);
  expect(payloads[0]).toEqual(payloads[1]);
  expect((await call(page, "GET", "/sessions/" + sid)).state_version).toBe(1);
  await page.route("**/api/v1/sessions/*/pause", (r) =>
    r.fulfill({
      status: 409,
      contentType: "application/json",
      body: JSON.stringify({
        error: { code: "VERSION_MISMATCH", message: "Conflict" },
      }),
    }),
  );
  await page.getByRole("button", { name: "Tạm dừng", exact: true }).click();
  await expect(
    page.getByText(
      "Trạng thái phiên đã thay đổi. Đã tải lại; hãy kiểm tra trước khi thao tác tiếp.",
    ),
  ).toBeVisible();
  await page.context().clearCookies();
  await page
    .getByRole("button", { name: "Cập nhật phiên", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Đăng nhập", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => sessionStorage.getItem("focusstudy:session")),
  ).toBeNull();
  await expect(page.getByText("Đọc riêng", { exact: true })).toHaveCount(0);
});
test("invalid owner hint is rejected and rapid panel changes discard old response", async ({
  page,
}) => {
  await login(page);
  const sid = await ordinary(page, "Phiên của tôi");
  await page.route("**/api/v1/sessions/" + sid, async (r) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await r.continue().catch(() => {});
  });
  await page
    .getByRole("button", { name: "Cập nhật phiên", exact: true })
    .click();
  await page.getByRole("button", { name: "Thư viện PDF", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Thư viện PDF", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Phiên của tôi", exact: true }),
  ).toHaveCount(0);
  await page.unroute("**/api/v1/sessions/" + sid);
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await login(page);
  await page.evaluate(
    (id) => sessionStorage.setItem("focusstudy:session", id),
    sid,
  );
  await page.reload();
  await expect(
    page.getByText("Phiên đã lưu không còn khả dụng. Hãy chọn lại phiên học."),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Phiên của tôi", exact: true }),
  ).toHaveCount(0);
});

test("B-first cancellation/retry preserves backend order and 403 keeps identity", async ({
  page,
}) => {
  await login(page);
  const evaluation = await call(page, "POST", "/evaluations", {
    participant_code: "B" + uid(),
    order: "B_FIRST",
    document_codes: ["BREAD", "AREAD"],
    consent: true,
  });
  await page
    .getByRole("button", { name: "Buổi đánh giá", exact: true })
    .click();
  await page
    .getByLabel("Chọn buổi", { exact: true })
    .selectOption(evaluation.id);
  await expect(page.getByRole("button", { name: /Tạo phiên A/ })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: /Tạo phiên B/ }).click();
  await ready(page);
  await page.getByRole("button", { name: "Hủy phiên", exact: true }).click();
  await ready(page);
  await page.getByRole("button", { name: "Về buổi đánh giá" }).click();
  await page.getByRole("button", { name: /Tạo phiên B/ }).click();
  await ready(page);
  const sid = await page.evaluate(() =>
    sessionStorage.getItem("focusstudy:session"),
  );
  const progress = await call(page, "GET", "/evaluations/" + evaluation.id);
  expect(progress.sessions).toHaveLength(2);
  expect(progress.sessions.every((s) => s.condition === "B")).toBe(true);
  expect(progress.pair_complete).toBe(false);
  await page.route("**/api/v1/sessions/" + sid + "/start", (r) =>
    r.fulfill({ status: 403, contentType: "text/html", body: "Forbidden" }),
  );
  await page.getByRole("button", { name: "Bắt đầu học", exact: true }).click();
  await expect(
    page.getByText(
      "Bạn không có quyền hoặc mã xác thực thao tác không hợp lệ.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Đăng xuất", exact: true }),
  ).toBeVisible();
  expect((await call(page, "GET", "/sessions/" + sid)).status).toBe("ready");
});

test("rapid document and session switching suppresses late file and snapshot responses", async ({
  page,
}) => {
  await login(page);
  const sid = await ordinary(page, "Phiên đầu");
  for (const filename of [
    fixture(),
    fixture().replace("fixture-1.pdf", "fixture-2.pdf"),
  ]) {
    await page.getByLabel("Chọn PDF mới").setInputFiles(filename);
    await page
      .getByRole("button", { name: "Tải lên và gắn", exact: true })
      .click();
    await expect(
      page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở."),
    ).toBeVisible();
  }
  const links = await call(page, "GET", "/sessions/" + sid + "/documents");
  const first = links.items[0].document_id,
    second = links.items[1].document_id;
  let release;
  const gate = new Promise((r) => (release = r));
  await page.route("**/api/v1/documents/" + first + "/file", async (r) => {
    await gate;
    await r.continue().catch(() => {});
  });
  const list = page
    .locator("section.card")
    .filter({
      has: page.getByRole("heading", {
        name: "Tài liệu trong phiên",
        exact: true,
      }),
    });
  await list.getByRole("button", { name: "Đọc", exact: true }).nth(0).click();
  await expect(page.getByText("Đang tải PDF…")).toBeVisible();
  await list.getByRole("button", { name: "Đọc", exact: true }).nth(1).click();
  await expect(page.locator("iframe")).toHaveAttribute(
    "title",
    "Đọc PDF: fixture-2.pdf",
  );
  release();
  expect((await call(page, "GET", "/sessions/" + sid)).document_id).toBe(
    second,
  );
  await page.getByRole("button", { name: "Hủy phiên", exact: true }).click();
  await ready(page);
  await page
    .getByRole("button", { name: "Danh sách phiên", exact: true })
    .click();
  const sid2 = await ordinary(page, "Phiên thứ hai");
  await page
    .getByRole("button", { name: "Danh sách phiên", exact: true })
    .click();
  let releaseSnapshot;
  const wait = new Promise((r) => (releaseSnapshot = r));
  await page.route("**/api/v1/sessions/" + sid, async (r) => {
    await wait;
    await r.continue().catch(() => {});
  });
  await page
    .locator("li")
    .filter({ has: page.getByText("Phiên đầu", { exact: true }) })
    .getByRole("button", { name: "Mở phiên học" })
    .click();
  await page
    .getByRole("button", { name: "Buổi đánh giá", exact: true })
    .click();
  await page.evaluate(
    (id) => sessionStorage.setItem("focusstudy:session", id),
    sid2,
  );
  await page.reload();
  await ready(page);
  releaseSnapshot();
  await expect(
    page.getByRole("heading", { name: "Phiên thứ hai", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Phiên đầu", exact: true }),
  ).toHaveCount(0);
  expect((await call(page, "GET", "/sessions")).items).toHaveLength(2);
});


test("library deletion confirms sampled usage, cancels safely and closes reading viewer on focus", async ({page,context}) => {
  await login(page);
  const sid=await ordinary(page);
  await page.getByLabel("Chọn PDF mới").setInputFiles(fixture());
  await page.getByRole("button",{name:"Tải lên và gắn",exact:true}).click();
  await expect(page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở.")).toBeVisible();
  await page.getByRole("button",{name:"Đọc",exact:true}).click();
  await expect(page.locator("iframe")).toBeVisible();
  const doc=(await call(page,"GET","/documents")).items[0];
  const fileUrl="/api/v1/documents/"+doc.id+"/file";
  const full=await page.request.get(fileUrl);
  const bytes=await full.body();
  expect(full.status()).toBe(200);
  const range=await page.request.get(fileUrl,{headers:{Range:"bytes=0-15"}});
  expect(range.status()).toBe(206);
  expect(await range.body()).toEqual(bytes.subarray(0,16));
  expect(range.headers()["content-range"]).toBe(`bytes 0-15/${bytes.length}`);
  const beyond=await page.request.get(fileUrl,{headers:{Range:"bytes=999999-"}});
  expect(beyond.status()).toBe(416);
  expect(beyond.headers()["content-range"]).toBe(`bytes */${bytes.length}`);
  const stale=await page.request.get(fileUrl,{headers:{Range:"bytes=0-15","If-Range":'"stale"'}});
  expect(stale.status()).toBe(200); expect(await stale.body()).toEqual(bytes);
  const library=await context.newPage(); await library.goto("/");
  await library.getByRole("button",{name:"Thư viện PDF",exact:true}).click();
  const remove=library.getByRole("button",{name:"Xóa khỏi thư viện",exact:true});
  await expect(remove).toBeEnabled();
  await library.route("**/documents/*/usage",r=>r.fulfill({status:503,json:{error:{message:"Usage unavailable"}}}));
  await remove.click(); await expect(library.getByText("Usage unavailable")).toBeVisible();
  expect((await call(page,"GET","/documents")).items).toHaveLength(1);
  await library.unroute("**/documents/*/usage");
  library.once("dialog",async d=>{expect(d.message()).toContain("1 phiên");await d.dismiss();});
  await remove.click(); await expect(remove).toBeEnabled();
  expect((await call(page,"GET","/documents")).items).toHaveLength(1);
  for (const status of [403,409]) {
    await library.route("**/api/v1/documents/*", async route => {
      if (route.request().method() !== "DELETE") return route.continue();
      await route.fulfill({status,json:{error:{message:`Delete blocked ${status}`}}});
    });
    library.once("dialog",d=>d.accept()); await remove.click();
    await expect(library.getByText(`Delete blocked ${status}`,{exact:true})).toBeVisible();
    expect((await call(page,"GET","/documents")).items).toHaveLength(1);
    await library.unroute("**/api/v1/documents/*");
  }
  library.once("dialog",d=>d.accept());
  await remove.focus(); await library.keyboard.press("Enter");
  await expect(library.getByText("Đã xóa khỏi thư viện.",{exact:true})).toBeVisible();
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(page.locator("iframe")).toHaveCount(0);
  expect((await call(page,"GET","/sessions/"+sid)).document_id).toBeNull();
  await library.close();
});

test("committed cleanup failure is reported as deleted and pending viewer request is discarded", async ({page}) => {
  await login(page); const sid=await ordinary(page);
  await page.getByLabel("Chọn PDF mới").setInputFiles(fixture());
  await page.getByRole("button",{name:"Tải lên và gắn",exact:true}).click();
  await expect(page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở.")).toBeVisible();
  const doc=(await call(page,"GET","/documents")).items[0];
  let release; const gate=new Promise(r=>release=r); let requested;
  const started=new Promise(r=>requested=r);
  await page.route("**/documents/*/file",async route=>{
    const response=await route.fetch(); requested(); await gate;
    await route.fulfill({response}).catch(()=>{});
  });
  await page.getByRole("button",{name:"Đọc",exact:true}).click(); await started;
  await call(page,"DELETE","/documents/"+doc.id);
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(page.getByText("Đang tải PDF…",{exact:true})).toHaveCount(0);
  release(); await expect(page.locator("iframe")).toHaveCount(0);
  expect((await call(page,"GET","/sessions/"+sid)).document_id).toBeNull();
  await page.unroute("**/documents/*/file");
  await page.getByRole("button",{name:"Thư viện PDF",exact:true}).click();
  await page.getByLabel("Chọn PDF mới").setInputFiles(fixture());
  await page.getByRole("button",{name:"Tải lên",exact:true}).click();
  await expect(page.getByRole("button",{name:"Xóa khỏi thư viện"})).toBeEnabled();
  await page.route("**/api/v1/documents/*",async route=>{
    if(route.request().method()!=="DELETE") return route.continue();
    const actual=await route.fetch(); expect(actual.status()).toBe(204);
    await route.fulfill({status:503,json:{error:{code:"DOCUMENT_CLEANUP_PENDING",message:"Đã xóa; file chờ dọn kho.",details:{deletion_committed:true,cleanup_pending:true}}}});
  });
  page.once("dialog",d=>d.accept());
  await page.getByRole("button",{name:"Xóa khỏi thư viện"}).click();
  await expect(page.getByText("Đã xóa; file chờ dọn kho.",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Xóa khỏi thư viện"})).toHaveCount(0);
});
