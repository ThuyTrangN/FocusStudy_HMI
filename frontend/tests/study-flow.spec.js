import { test, expect } from "@playwright/test";
import fs from "node:fs";
import { execFileSync } from "node:child_process";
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
  for (const s of await form.locator("select").all()) {
    if (await s.locator('option[value="3"], option:not([value])').filter({hasText: /^3$/}).count()) await s.selectOption("3");
  }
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
  await expect(page.getByRole("checkbox")).not.toBeChecked();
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
  const consent = await call(page, "GET", "/evaluations/" + first.evaluation_id);
  expect(consent.consent_version).toBe("participation-demo-v1");
  expect(consent.consented_at).toBeTruthy();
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
  // Finish the same participant-created A/B workflow in the protected admin UI.
  const evaluation=await call(page,"GET","/evaluations/"+first.evaluation_id);
  const identity=await call(page,"GET","/auth/me");
  adminFixture("role",identity.email);await page.reload();
  await page.getByRole("button",{name:"Quản trị buổi thử",exact:true}).click();
  await page.getByLabel("Mã người tham gia (khớp chính xác)").fill(evaluation.participant_code);
  await page.getByRole("button",{name:"Áp dụng bộ lọc",exact:true}).click();
  await page.getByRole("button",{name:"Xem buổi "+evaluation.participant_code,exact:true}).click();
  await expect(page.getByText("Điểm SUS về khả dụng (0–100): 50",{exact:true})).toBeVisible();
  const download=page.waitForEvent("download");
  await page.getByRole("button",{name:"Tải CSV theo bộ lọc đã áp dụng",exact:true}).click();
  expect(fs.readFileSync(await (await download).path(),"utf8")).toContain(evaluation.participant_code);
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


async function seedSurvey(page, code, body) {
  const evaluation=await call(page,"POST","/evaluations",{participant_code:code,order:"A_FIRST",document_codes:["D1","D2"],consent:true});
  let s=await call(page,"POST","/sessions",{evaluation_id:evaluation.id,condition:"A",goal:"Khảo sát thử",planned_duration_ms:1000,activity_mode:"reading"});
  for(const action of ["start","finish"]) s=await call(page,"POST",`/sessions/${s.id}/${action}`,{event_id:crypto.randomUUID(),expected_state_version:s.state_version,client_at:new Date().toISOString()});
  await call(page,"PUT",`/sessions/${s.id}/survey`,body);
  return {eid:evaluation.id,sid:s.id,path:`/sessions/${s.id}/survey`};
}
const answersV1={questionnaire_version:"session-pilot-v1",answers:{annoyance:1,helpfulness:null,control:4,self_reported_focus:3}};

test("versioned surveys preserve v1, legacy consent, conditional scores and conflict recovery",async({page})=>{
  await login(page); const record=await seedSurvey(page,"LEGACY",answersV1);
  await page.getByRole("button",{name:"Buổi đánh giá",exact:true}).click();
  await page.getByLabel("Chọn buổi",{exact:true}).selectOption(record.eid);
  await expect(page.getByText("Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận.",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Xem / sửa khảo sát",exact:true}).click();
  await expect(page.getByText("Phiên bản: session-pilot-v1",{exact:true})).toBeVisible();
  await expect(page.locator('select[name="helpfulness"]')).toHaveValue("na");
  await page.locator('select[name="annoyance"]').selectOption("5");
  await page.getByRole("button",{name:"Mở lại bản đã lưu (bỏ thay đổi chưa lưu)",exact:true}).click();
  await expect(page.locator('select[name="annoyance"]')).toHaveValue("1");
  await page.getByRole("button",{name:"Chuyển sang v2 (bản đề xuất)",exact:true}).click();
  await expect(page.locator('textarea[name="actual_experience"]')).toHaveValue("");
  await page.locator('textarea[name="actual_experience"]').fill("Khó chuyển tài liệu");
  const exposure=page.locator('select[name="prompt_exposure"]');
  await exposure.selectOption("seen");
  for(const key of ["prompt_timeliness","prompt_clarity"]) await page.locator(`select[name="${key}"]`).selectOption("4");
  await exposure.selectOption("not_seen");
  await expect(page.locator('select[name="prompt_timeliness"]')).toHaveCount(0);
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText("Đã lưu câu trả lời.",{exact:true})).toBeVisible();
  let saved=await call(page,"GET",record.path);
  expect(saved.questionnaire_version).toBe("session-pilot-v2");
  expect(saved.prompt_exposure).toBe("not_seen");expect(saved.prompt_clarity).toBeNull();
  expect(saved.answers).toEqual(answersV1.answers);
  await exposure.selectOption("unsure");
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText("Đã lưu câu trả lời.",{exact:true})).toBeVisible();
  saved=await call(page,"GET",record.path); expect(saved.prompt_exposure).toBe("unsure");expect(saved.prompt_timeliness).toBeNull();
  await call(page,"PUT",record.path,{...saved,actual_experience:"Bản từ tab khác"});
  await page.locator('textarea[name="actual_experience"]').fill("Bản cũ đang sửa");
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText(/Trạng thái đã thay đổi/)).toBeVisible();
  expect((await call(page,"GET",record.path)).actual_experience).toBe("Bản từ tab khác");
  await page.getByRole("button",{name:"Mở lại bản đã lưu (bỏ thay đổi chưa lưu)",exact:true}).click();
  await expect(page.locator('textarea[name="actual_experience"]')).toHaveValue("Bản từ tab khác");
  // Simulate a committed write with a lost response. Explicit retry keeps form ETag/body.
  await page.locator('textarea[name="expected_experience"]').fill("Chuyển PDF dễ hơn");
  await page.route("**/api/v1"+record.path,async route=>{
    if(route.request().method()!=="PUT") return route.continue();
    await route.fetch(); await route.abort("failed");
  });
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText(/Không kết nối được máy chủ/)).toBeVisible();
  await page.unroute("**/api/v1"+record.path);
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText("Đã lưu câu trả lời.",{exact:true})).toBeVisible();
  for(const width of [375,768,1440]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`../data/study-flow-tests/evaluation-v2-${width}.png`,fullPage:true});
  }
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).focus();
  await expect(page.getByRole("button",{name:"Lưu câu trả lời",exact:true})).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Đã lưu câu trả lời.",{exact:true})).toBeVisible();
});

test("survey response from abandoned evaluation cannot replace another evaluation",async({page})=>{
  await login(page);
  const first=await seedSurvey(page,"FIRST",answersV1);
  const second=await seedSurvey(page,"SECOND",{...answersV1,questionnaire_version:"session-pilot-v2",actual_experience:"Đúng buổi thứ hai",prompt_exposure:null});
  await page.getByRole("button",{name:"Buổi đánh giá",exact:true}).click();
  await page.getByLabel("Chọn buổi",{exact:true}).selectOption(first.eid);
  let release,started;const gate=new Promise(r=>release=r);const pending=new Promise(r=>started=r);
  await page.route("**/api/v1"+first.path,async route=>{const response=await route.fetch();started();await gate;await route.fulfill({response}).catch(()=>{});});
  await page.getByRole("button",{name:"Xem / sửa khảo sát",exact:true}).click();await pending;
  await page.getByRole("button",{name:"Không gian học",exact:true}).click();
  await page.getByRole("button",{name:"Buổi đánh giá",exact:true}).click();
  await page.getByLabel("Chọn buổi",{exact:true}).selectOption(second.eid);
  await page.getByRole("button",{name:"Xem / sửa khảo sát",exact:true}).click();
  await expect(page.locator('textarea[name="actual_experience"]')).toHaveValue("Đúng buổi thứ hai");
  release();
  await expect(page.getByText("Phiên bản: session-pilot-v2",{exact:true})).toBeVisible();
  await expect(page.locator('textarea[name="actual_experience"]')).toHaveValue("Đúng buổi thứ hai");
});


test("questionnaire load failure can retry and 422 keeps unsaved form",async({page})=>{
  await login(page);const record=await seedSurvey(page,"VALIDATION",answersV1);
  await page.route("**/evaluation-questionnaires",r=>r.fulfill({status:503,json:{error:{message:"Catalogue unavailable"}}}));
  await page.getByRole("button",{name:"Buổi đánh giá",exact:true}).click();
  await expect(page.getByText("Catalogue unavailable",{exact:true})).toBeVisible();
  await page.unroute("**/evaluation-questionnaires");
  await page.getByRole("button",{name:"Tải lại nội dung khảo sát",exact:true}).click();
  await page.getByLabel("Chọn buổi",{exact:true}).selectOption(record.eid);
  await page.getByRole("button",{name:"Xem / sửa khảo sát",exact:true}).click();
  await page.getByRole("button",{name:"Chuyển sang v2 (bản đề xuất)",exact:true}).click();
  await page.locator('input[name="difficulty_steps"]').nth(0).check();
  await page.locator('input[name="difficulty_steps"]').nth(1).check();
  await page.locator('input[name="difficulty_steps"]').nth(2).check();
  await page.locator('input[name="difficulty_steps"]').nth(3).check();
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("Kiểm tra các trường sau");
  expect((await call(page,"GET",record.path)).questionnaire_version).toBe("session-pilot-v1");
  await expect(page.locator('input[name="difficulty_steps"]').nth(0)).toBeChecked();
  await page.locator('input[name="difficulty_steps"]').nth(3).uncheck();
  await page.getByRole("button",{name:"Lưu câu trả lời",exact:true}).click();
  await expect(page.getByText("Đã lưu câu trả lời.",{exact:true})).toBeVisible();
});


function adminFixture(operation,target,role="admin") {
  const db=path.join(path.dirname(fixture()),"browser.sqlite3");
  execFileSync(path.resolve("../.venv/Scripts/python.exe"),["tests/admin_fixture.py",db,operation,target,"--role",role]);
}
async function prepareAdmin(page, participant = "ADMIN_REVIEW") {
  await login(page);
  const record=await seedSurvey(page,participant,answersV1);
  adminFixture("legacy-survey",record.sid);
  await call(page,"PUT",record.path,{...answersV1,questionnaire_version:"session-pilot-v2",actual_experience:'<img src=x onerror="alert(1)"> Góp ý',prompt_exposure:"not_seen"});
  let b=await call(page,"POST","/sessions",{evaluation_id:record.eid,condition:"B",goal:"B thử",planned_duration_ms:1000,activity_mode:"reading"});
  for(const action of ["start","finish"]) b=await call(page,"POST",`/sessions/${b.id}/${action}`,{event_id:crypto.randomUUID(),expected_state_version:b.state_version,client_at:new Date().toISOString()});
  await call(page,"PUT",`/sessions/${b.id}/survey`,answersV1);
  await call(page,"PUT",`/evaluations/${record.eid}/survey`,{questionnaire_version:"sus-vi-pilot-v2",sus_answers:[1,5,1,5,1,5,1,5,1,5],comments:"Tiếng Việt, có dấu",improvement_priority:["pdf"]});
  await expect(page.getByRole("button",{name:"Quản trị buổi thử",exact:true})).toHaveCount(0);
  expect((await page.request.get("/api/v1/admin/evaluations")).status()).toBe(403);
  await page.getByRole("button",{name:"Đăng xuất",exact:true}).click();
  await login(page);
  const email=(await call(page,"GET","/auth/me")).email;
  adminFixture("role",email);await page.reload();
  await expect(page.getByText("Bạn học thử · Quản trị viên",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Quản trị buổi thử",exact:true}).click();
  return {...record,email};
}

test("admin reviews filtered current surveys, SUS zero, legacy history and CSV; revocation clears data",async({page})=>{
  const r=await prepareAdmin(page);
  await page.getByLabel("Mã người tham gia (khớp chính xác)").fill("ADMIN_REVIEW");
  await page.getByRole("button",{name:"Áp dụng bộ lọc",exact:true}).click();
  await expect(page.getByRole("heading",{name:"Trong phạm vi đã lọc: 1 buổi",exact:true})).toBeVisible();
  const downloadPromise=page.waitForEvent("download");
  await page.getByRole("button",{name:"Tải CSV theo bộ lọc đã áp dụng",exact:true}).click();
  const downloaded=await downloadPromise;const csv=fs.readFileSync(await downloaded.path(),"utf8");
  expect(csv).toContain("ADMIN_REVIEW");expect(csv).toContain("sus_score_0_100");expect(csv).toContain("Tiếng Việt");
  await page.getByRole("button",{name:"Xem buổi ADMIN_REVIEW",exact:true}).click();
  await expect(page.getByText("Điểm SUS về khả dụng (0–100): 0",{exact:true})).toBeVisible();
  await expect(page.getByText("Đã ghi đồng ý theo dữ liệu cũ; chưa ghi nhận phiên bản thông báo/thời điểm xác nhận.",{exact:true})).toBeVisible();
  await expect(page.getByText('<img src=x onerror="alert(1)"> Góp ý',{exact:true})).toBeVisible();
  await expect(page.locator(".admin-evaluation img")).toHaveCount(0);
  await expect(page.getByText("Chưa thấy",{exact:true})).toBeVisible();
  await expect(page.getByText("Chưa đủ trải nghiệm để đánh giá",{exact:true})).toHaveCount(2);
  await page.getByRole("button",{name:"Lịch sử khảo sát lần 1",exact:true}).click();
  await expect(page.getByRole("region",{name:"Lịch sử sửa"})).toContainText("Snapshot dữ liệu cũ.");
  for(const width of [375,768,1440]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`../data/study-flow-tests/admin-${width}.png`,fullPage:true});
  }
  await page.getByRole("button",{name:"Lịch sử khảo sát cuối buổi",exact:true}).focus();await page.keyboard.press("Enter");
  await expect(page.getByRole("region",{name:"Lịch sử sửa"})).toContainText("sus-vi-pilot-v2");
  adminFixture("role",r.email,"user");
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await expect(page.getByText(/Quyền quản trị không còn khả dụng/)).toBeVisible();
  await expect(page.locator(".admin-evaluation")).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Quản trị buổi thử",exact:true})).toHaveCount(0);
  expect((await page.request.get("/api/v1/admin/evaluations/export.csv")).status()).toBe(403);
});

test("admin abandons slow detail, filters safely, retries errors and clears on 401",async({page})=>{
  const r=await prepareAdmin(page,"ADMIN_ASYNC");
  await expect(page.getByRole("button",{name:"Xem buổi ADMIN_ASYNC",exact:true})).toBeEnabled();
  let release,started;const gate=new Promise(resolve=>release=resolve), pending=new Promise(resolve=>started=resolve);
  await page.route("**/api/v1/admin/evaluations/"+r.eid,async route=>{const response=await route.fetch();started();await gate;await route.fulfill({response}).catch(()=>{});});
  await page.getByRole("button",{name:"Xem buổi ADMIN_ASYNC",exact:true}).click();await pending;
  await page.getByRole("button",{name:"Không gian học",exact:true}).click();
  await page.getByRole("button",{name:"Quản trị buổi thử",exact:true}).click();
  await page.getByLabel("Mã người tham gia (khớp chính xác)").fill("NO_MATCH");
  await page.getByRole("button",{name:"Áp dụng bộ lọc",exact:true}).click();release();
  await expect(page.getByText("Không có buổi phù hợp.",{exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Buổi ADMIN_ASYNC",exact:true})).toHaveCount(0);
  await page.route("**/api/v1/admin/evaluations?**",route=>route.fulfill({status:503,json:{error:{message:"Test unavailable"}}}));
  await page.getByRole("button",{name:"Tải lại danh sách",exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("Test unavailable");
  await page.unroute("**/api/v1/admin/evaluations?**");
  await page.getByRole("button",{name:"Tải lại danh sách",exact:true}).click();
  await expect(page.getByText("Không có buổi phù hợp.",{exact:true})).toBeVisible();
  await page.route("**/api/v1/admin/evaluations?**",route=>route.fulfill({status:401,json:{error:{message:"Expired"}}}));
  await page.getByRole("button",{name:"Tải lại danh sách",exact:true}).click();
  await expect(page.locator(".admin-evaluation")).toHaveCount(0);
  await expect(page.getByRole("button",{name:"Đăng nhập",exact:true})).toBeVisible();
});


test("reports pin cutoff, show current PDFs and stay usable after deletion; tracking stays off",async({page})=>{
  const interactions=[];
  page.on("request",r=>{if(r.url().endsWith("/interactions")) interactions.push(r);});
  await login(page);
  const sid=await ordinary(page,"Reports fixture");
  await page.getByLabel("Chọn PDF mới",{exact:true}).setInputFiles(fixture());
  await page.getByRole("button",{name:"Tải lên và gắn",exact:true}).click();
  await expect(page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở.")).toBeVisible();
  await page.getByRole("button",{name:"Đọc",exact:true}).click();
  await page.getByRole("button",{name:"Bắt đầu học",exact:true}).click();await ready(page);
  await expect(page.getByLabel("Trạng thái thu tương tác")).toContainText("Không thu tương tác tự động");
  await page.mouse.wheel(0,200);await page.keyboard.press("Tab");
  const reportResponse=page.waitForResponse(r=>r.url().endsWith(`/sessions/${sid}/report`));
  const eventsRequest=page.waitForRequest(r=>r.url().includes(`/sessions/${sid}/events?`));
  await page.getByRole("button",{name:"Xem báo cáo phiên",exact:true}).click();
  const report=await (await reportResponse).json();const requestUrl=new URL((await eventsRequest).url());
  expect(requestUrl.searchParams.get("as_of")).toBe(report.as_of);
  expect(Number(requestUrl.searchParams.get("expected_state_version"))).toBe(report.state_version);
  await expect(page.getByRole("heading",{name:"Tài liệu hiện còn liên kết",exact:true})).toBeVisible();
  await expect(page.locator(".reports").getByText("fixture-1.pdf",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Tải CSV",exact:true})).toBeDisabled();
  await page.getByRole("button",{name:"Không gian học",exact:true}).click();await ready(page);
  for(const action of ["Tạm dừng","Tiếp tục học","Nghỉ giải lao","Tiếp tục học","Kết thúc phiên"]) {
    await page.getByRole("button",{name:action,exact:true}).click();await ready(page);
  }
  await page.getByRole("button",{name:"Xem báo cáo phiên",exact:true}).click();
  await expect(page.getByRole("button",{name:"Tải CSV",exact:true})).toBeEnabled();
  const download=page.waitForEvent("download");await page.getByRole("button",{name:"Tải CSV",exact:true}).click();
  const csv=fs.readFileSync(await (await download).path(),"utf8");
  expect(csv).toContain("currently_linked");expect(csv).toContain("fixture-1.pdf");expect(csv).toContain("not_integrated");
  const endReport=await call(page,"GET",`/sessions/${sid}/report`);
  await call(page,"DELETE","/documents/"+endReport.linked_documents[0].document_id);
  await page.getByRole("button",{name:"Cập nhật báo cáo",exact:true}).click();
  await expect(page.getByText("Không có tài liệu hiện còn liên kết.",{exact:true})).toBeVisible();
  const after=await call(page,"GET",`/sessions/${sid}/report`);
  expect(after.as_of).toBe(endReport.as_of);expect(after.summary).toEqual(endReport.summary);
  for(const width of [375,768,1440]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`../data/study-flow-tests/reports-${width}.png`,fullPage:true});
  }
  await page.getByRole("button",{name:"Cập nhật báo cáo",exact:true}).focus();await page.keyboard.press("Enter");
  await expect(page.getByText("Không có tài liệu hiện còn liên kết.",{exact:true})).toBeVisible();
  expect(interactions).toHaveLength(0);
});

test("evaluation tracker remains off across consent, visibility, navigation and logout",async({page})=>{
  const interactions=[];page.on("request",r=>{if(r.url().endsWith("/interactions"))interactions.push(r);});
  await login(page);
  for(const versioned of [false,true]) {
    const evaluation=await call(page,"POST","/evaluations",{participant_code:"TRACK_OFF",order:"A_FIRST",document_codes:["D1","D2"],consent:true,...(versioned?{consent_version:"participation-demo-v1"}:{})});
    const s=await call(page,"POST","/sessions",{evaluation_id:evaluation.id,condition:"A",goal:"Tracking disabled",planned_duration_ms:60000,activity_mode:"reading"});
    await page.evaluate(id=>sessionStorage.setItem("focusstudy:session",id),s.id);await page.reload();await ready(page);
    await expect(page.getByLabel("Trạng thái thu tương tác")).toContainText("Chưa bật thu tương tác");
    await page.getByRole("button",{name:"Bắt đầu học",exact:true}).click();await ready(page);
    await page.getByRole("button",{name:"Cập nhật phiên",exact:true}).focus();await page.keyboard.press("Enter");await ready(page);
    await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));await ready(page);
    await page.mouse.wheel(0,250);
    await page.getByRole("button",{name:"Buổi đánh giá",exact:true}).click();
    await page.getByRole("button",{name:"Không gian học",exact:true}).click();await ready(page);
    await page.getByRole("button",{name:"Hủy phiên",exact:true}).click();await ready(page);
    await expect(page.getByLabel("Trạng thái thu tương tác")).toContainText("Chưa bật thu tương tác");
  }
  await page.getByRole("button",{name:"Đăng xuất",exact:true}).click();
  await page.getByLabel("Email",{exact:true}).fill("not-tracked@example.test");
  await page.getByLabel("Mật khẩu",{exact:true}).fill("never-collect-this");
  expect(interactions).toHaveLength(0);
});


test("reports discard abandoned responses and require refresh after timeline conflict",async({page})=>{
  await login(page);
  const ids=[];
  for(const goal of ["Report first","Report second"]) {
    let s=await call(page,"POST","/sessions",{goal,condition:"A",planned_duration_ms:1000,activity_mode:"reading"});
    for(const action of ["start","finish"]) s=await call(page,"POST",`/sessions/${s.id}/${action}`,{event_id:crypto.randomUUID(),expected_state_version:s.state_version,client_at:new Date().toISOString()});
    ids.push(s.id);
  }
  await page.getByRole("button",{name:"Báo cáo",exact:true}).click();
  await expect(page.getByRole("option",{name:/Report second/})).toHaveCount(1);
  let release,started;const gate=new Promise(r=>release=r),pending=new Promise(r=>started=r);
  await page.route(`**/sessions/${ids[0]}/report`,async route=>{const response=await route.fetch();started();await gate;await route.fulfill({response}).catch(()=>{});});
  await page.getByLabel("Chọn phiên học",{exact:true}).selectOption(ids[0]);await pending;
  await page.getByLabel("Chọn phiên học",{exact:true}).selectOption(ids[1]);
  await expect(page.getByRole("heading",{name:"Report second",exact:true})).toBeVisible();release();
  await expect(page.getByRole("heading",{name:"Report first",exact:true})).toHaveCount(0);
  await page.route(`**/sessions/${ids[1]}/events?**`,route=>route.fulfill({status:409,json:{error:{message:"Phiên đã thay đổi. Hãy cập nhật báo cáo từ đầu."}}}));
  await page.getByRole("button",{name:"Cập nhật báo cáo",exact:true}).click();
  await expect(page.getByRole("alert")).toContainText("Phiên đã thay đổi");
  await expect(page.locator(".report-timeline")).toHaveCount(0);
  await page.unroute(`**/sessions/${ids[1]}/events?**`);
  await page.getByRole("button",{name:"Cập nhật báo cáo",exact:true}).click();
  await expect(page.getByRole("heading",{name:"Report second",exact:true})).toBeVisible();
});


test("multi-page PDF selection retries only selection and records native viewer limits",async({page,context})=>{
  await login(page);const sid=await ordinary(page,"Text PDF acceptance");
  const sent=[];page.on("request",r=>{if(["POST","PUT"].includes(r.method()))sent.push({method:r.method(),url:new URL(r.url()).pathname});});
  const textPdf=path.join(path.dirname(fixture()),"fixture-text.pdf");
  for(const file of [textPdf,path.join(path.dirname(fixture()),"fixture-2.pdf")]) {
    await page.getByLabel("Chọn PDF mới",{exact:true}).setInputFiles(file);
    await page.getByRole("button",{name:"Tải lên và gắn",exact:true}).click();
    await expect(page.getByText("Đã gắn tài liệu vào phiên. Chọn Đọc để mở.")).toBeVisible();await ready(page);
  }
  const docs=(await call(page,"GET","/documents")).items;
  const textDoc=docs.find(d=>d.filename==="fixture-text.pdf");expect(textDoc.page_count).toBe(3);
  const row=page.locator(".document-list li").filter({hasText:"fixture-text.pdf"});
  const activePath=`/api/v1/sessions/${sid}/active-document/${textDoc.id}`;
  await page.route("**"+activePath,r=>r.fulfill({status:503,json:{error:{message:"Selection fixture unavailable"}}}));
  await row.getByRole("button",{name:"Đọc",exact:true}).click();
  await expect(page.getByText("Selection fixture unavailable",{exact:true})).toBeVisible();
  expect((await call(page,"GET",`/sessions/${sid}/documents`)).items).toHaveLength(2);
  await page.unroute("**"+activePath);
  await row.getByRole("button",{name:"Đọc",exact:true}).click();
  await expect(page.locator("iframe")).toBeVisible();await ready(page);
  expect(sent.filter(r=>r.method==="POST"&&r.url==="/api/v1/documents")).toHaveLength(2);
  expect(sent.filter(r=>r.url.includes(`/sessions/${sid}/documents/`))).toHaveLength(2);
  expect(sent.filter(r=>r.url===activePath)).toHaveLength(2);
  const before=await call(page,"GET",`/sessions/${sid}`);
  const nativeObservation=process.env.FOCUSSTUDY_NATIVE_OBSERVE === "1";
  if(nativeObservation) await page.waitForTimeout(2500); // Native plug-in exposes no reliable app readiness event.
  for(const width of [375,768,1440]) {
    await page.setViewportSize({width,height:1000});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`../data/study-flow-tests/native-text-${nativeObservation?"headed-":""}${width}.png`,fullPage:true});
  }
  const popupPromise=context.waitForEvent("page");
  await page.getByRole("link",{name:"Mở PDF ở tab riêng",exact:true}).click();
  const popup=await popupPromise;
  await expect.poll(()=>popup.url()).toContain(`/documents/${textDoc.id}/file`);
  if(nativeObservation) await popup.waitForTimeout(2500);
  await popup.screenshot({path:`../data/study-flow-tests/native-text-${nativeObservation?"headed-":""}tab.png`});
  if(nativeObservation) {
    const controls=await popup.locator("input,button").evaluateAll(nodes=>nodes.map(n=>({tag:n.tagName,label:n.getAttribute("aria-label"),type:n.getAttribute("type")})));
    fs.writeFileSync("../data/study-flow-tests/native-controls.json",JSON.stringify(controls));
    // Toolbar probes were visually inconclusive (opaque native UI); no
    // coordinate-dependent assertions or implied page/zoom acceptance here.
  }
  await popup.close();
  const after=await call(page,"GET",`/sessions/${sid}`);
  expect(after.status).toBe(before.status);expect(after.state_version).toBe(before.state_version);
  // PDF-byte parsing, iframe presence and screenshots are transport evidence;
  // they do NOT assert native toolbar/page/zoom/text-selection acceptance.
  await page.getByRole("button",{name:"Bắt đầu học",exact:true}).click();await ready(page);
  await page.getByRole("button",{name:"Kết thúc phiên",exact:true}).click();await ready(page);
  await expect(page.getByRole("button",{name:"Gỡ khỏi phiên",exact:true}).first()).toBeDisabled();
});


test("pause API failure still stops webcam immediately and keeps retry available",async({page})=>{
  await page.addInitScript(()=>{
    window.stoppedTracks=0;
    Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>{
      const canvas=document.createElement('canvas');canvas.width=320;canvas.height=240;
      canvas.getContext('2d').fillRect(0,0,320,240);window.testCanvas=canvas;
      const stream=canvas.captureStream(5);
      for(const track of stream.getTracks()){const stop=track.stop.bind(track);track.stop=()=>{window.stoppedTracks++;stop();};}
      return stream;
    }}});
  });
  await login(page); await ordinary(page,'Camera lifecycle regression');
  await page.getByRole('button',{name:'Bắt đầu học',exact:true}).click();
  await expect(page.getByRole('button',{name:'Tạm dừng',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Bật webcam',exact:true}).click();
  await expect(page.getByText('Đã kết nối',{exact:true})).toBeVisible();
  let release;
  await page.route('**/api/v1/sessions/*/pause',async route=>{
    await new Promise(resolve=>{release=resolve;});
    await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'TEST_OFFLINE',message:'Tạm lỗi kết nối'}})});
  });
  await page.getByRole('button',{name:'Tạm dừng',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>window.stoppedTracks)).toBe(1);
  await expect(page.getByRole('button',{name:'Bật webcam',exact:true})).toBeVisible();
  await expect.poll(()=>Boolean(release)).toBe(true); release();
  await expect(page.getByText('Tạm lỗi kết nối',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:/Thử lại/})).toBeVisible();
});
