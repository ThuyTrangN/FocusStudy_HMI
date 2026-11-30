import test from "node:test";
import assert from "node:assert/strict";
import { duration, reportMessages } from "./reportView.js";
const base = {
  status: "completed",
  is_final: true,
  summary: { active_ms: 900000 },
  availability: { coverage: "not_integrated", support: "not_integrated" },
  warnings: [],
};
test("Vietnamese messages distinguish unavailable sources", () => {
  const text = reportMessages(base)
    .map((x) => x.text)
    .join(" ");
  assert.match(text, /15 phút/);
  assert.match(text, /chưa khả dụng/);
  assert.doesNotMatch(text, /undefined|null|0 lời nhắc/);
});
test("available but unrated is not unavailable", () => {
  const text = reportMessages({
    ...base,
    availability: { ...base.availability, support: "available" },
    prompt_stats: { shown: 3, answered: 2 },
    rating_stats: { rated: 0 },
  })
    .map((x) => x.text)
    .join(" ");
  assert.match(text, /3 lời nhắc/);
  assert.match(text, /chưa đánh giá/);
});
test("ready and provisional", () => {
  const text = reportMessages({ ...base, status: "ready", is_final: false })
    .map((x) => x.text)
    .join(" ");
  assert.match(text, /chưa bắt đầu/);
  assert.match(text, /tạm tính/);
  assert.equal(duration(120000), "2 phút");
  assert.equal(duration(null), "Chưa có dữ liệu");
});

test("subsecond duration is not reported as a measured zero or missing source", () => {
  assert.equal(duration(0), "0 giây");
  assert.equal(duration(1), "dưới 1 giây");
  assert.equal(duration(999), "dưới 1 giây");
  assert.equal(duration(null), "Chưa có dữ liệu");
});
