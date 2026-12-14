import { test } from "node:test";
import assert from "node:assert/strict";
import { studyRemaining, breakRemaining, timerText } from "./studyTimers.js";
test("study countdown uses active duration only and freezes outside running", () => {
  const s = { planned_duration_ms: 120000, active_ms: 30000, paused_ms: 999999, break_ms: 500000, status: "running" };
  assert.equal(studyRemaining(s, 1000, 6000), 85000);
  for (const status of ["ready", "paused", "break", "completed"]) assert.equal(studyRemaining({ ...s, status }, 1000, 6000), 90000);
  assert.equal(studyRemaining(s, 1000, 999999), 0);
});
test("break countdown anchors to remaining at snapshot, expires at zero and preserves unknown legacy plan", () => {
  const s = { status: "break", break_remaining_ms: 20000 };
  assert.equal(breakRemaining(s, 1000, 11000), 10000);
  assert.equal(breakRemaining(s, 1000, 999999), 0);
  assert.equal(breakRemaining({ status: "break", break_remaining_ms: null }, 0, 9000), null);
  assert.equal(breakRemaining({ ...s, status: "running" }, 0, 9000), null);
  assert.equal(timerText(1), "00:01"); assert.equal(timerText(-1), "00:00");
});
