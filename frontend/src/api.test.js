import test from "node:test";
import assert from "node:assert/strict";
import { request, ApiError } from "./api.js";
import { elapsed, actions, commandBody } from "./sessionView.js";
test("JSON, CSRF, credentials, 204 and multipart contracts", async () => {
  globalThis.document = { cookie: "csrf_token=abc%2B123" };
  let seen;
  globalThis.fetch = async (url, options) => {
    seen = { url, ...options };
    return new Response(null, { status: 204 });
  };
  assert.equal(await request("/auth/logout", { method: "POST" }), null);
  assert.equal(seen.headers.get("X-CSRF-Token"), "abc+123");
  assert.equal(seen.credentials, "same-origin");
  const form = new FormData();
  form.append("file", new Blob(["pdf"]), "test.pdf");
  await request("/documents", { method: "POST", body: form });
  assert.equal(seen.body, form);
  assert.equal(seen.headers.has("Content-Type"), false);
  await request("/sessions", { method: "POST", body: { goal: "Study" } });
  assert.equal(seen.body, '{"goal":"Study"}');
  assert.equal(seen.headers.get("Content-Type"), "application/json");
});
test("status-specific errors, HTML errors and no implicit retry", async () => {
  for (const [status, kind] of [
    [401, "unauthenticated"],
    [403, "forbidden"],
    [404, "not_found"],
    [409, "conflict"],
  ]) {
    let calls = 0;
    globalThis.fetch = async () => {
      calls++;
      return new Response("<html>Error</html>", { status });
    };
    await assert.rejects(
      request("/sessions", { method: "POST", body: {} }),
      (e) => e instanceof ApiError && e.status === status && e.kind === kind,
    );
    assert.equal(calls, 1);
  }
});
test("abort propagates and is not wrapped/retried", async () => {
  const c = new AbortController();
  c.abort();
  globalThis.fetch = async (_url, o) => {
    assert.equal(o.signal, c.signal);
    throw new DOMException("Aborted", "AbortError");
  };
  await assert.rejects(request("/sessions", { signal: c.signal }), {
    name: "AbortError",
  });
});
test("timer only extends active backend time; terminal transitions empty", () => {
  assert.equal(
    elapsed({ active_ms: 2000, status: "running" }, 100, 1100),
    3000,
  );
  assert.equal(elapsed({ active_ms: 2000, status: "paused" }, 100, 1100), 2000);
  assert.deepEqual(actions.completed, []);
  const b = commandBody({ state_version: 4 });
  assert.equal(b.expected_state_version, 4);
  assert.ok(b.event_id);
});
