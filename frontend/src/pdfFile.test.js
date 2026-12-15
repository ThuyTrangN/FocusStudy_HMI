import test from "node:test";
import assert from "node:assert/strict";
import { ApiError } from "./api.js";
import { fetchPdfBlob, toPdfBlob } from "./pdfFile.js";

test("toPdfBlob accepts Blob, ArrayBuffer, and Uint8Array and rejects invalid or empty payloads", () => {
  const fromBlob = toPdfBlob(new Blob(["%PDF-1.7"], { type: "application/pdf" }));
  assert.ok(fromBlob instanceof Blob);
  assert.equal(fromBlob.type, "application/pdf");

  const bytes = new TextEncoder().encode("%PDF-1.7");
  const fromTypedArray = toPdfBlob(bytes);
  assert.ok(fromTypedArray instanceof Blob);
  assert.equal(fromTypedArray.type, "application/pdf");
  assert.equal(fromTypedArray.size, bytes.byteLength);

  const fromBuffer = toPdfBlob(bytes.buffer);
  assert.ok(fromBuffer instanceof Blob);
  assert.equal(fromBuffer.size, bytes.byteLength);

  assert.throws(() => toPdfBlob(null), /Không nhận được dữ liệu PDF hợp lệ/);
  assert.throws(() => toPdfBlob(undefined), /Không nhận được dữ liệu PDF hợp lệ/);
  assert.throws(() => toPdfBlob(new Blob([], { type: "application/pdf" })), /trống hoặc không tồn tại/);
  assert.throws(() => toPdfBlob(new Blob(["<html></html>"], { type: "text/html" })), /chưa trả về tệp PDF hợp lệ/);
});

test("fetchPdfBlob returns a valid PDF Blob and handles 204, HTML fallback, 404 and 503 clearly", async () => {
  const okBlob = await fetchPdfBlob("doc-1", {
    requestFn: async () =>
      new Response(new Uint8Array([37, 80, 68, 70]), {
        status: 200,
        headers: { "Content-Type": "application/pdf" },
      }),
  });
  assert.ok(okBlob instanceof Blob);
  assert.equal(okBlob.type, "application/pdf");
  assert.equal(okBlob.size, 4);

  await assert.rejects(
    fetchPdfBlob("doc-204", { requestFn: async () => null }),
    /trống hoặc không tồn tại/,
  );

  await assert.rejects(
    fetchPdfBlob("doc-html", {
      requestFn: async () =>
        new Response("<!doctype html><html></html>", {
          status: 200,
          headers: { "Content-Type": "text/html" },
        }),
    }),
    /chưa trả về tệp PDF hợp lệ/,
  );

  await assert.rejects(
    fetchPdfBlob("doc-missing", {
      requestFn: async () => {
        throw new ApiError("Not found", 404);
      },
    }),
    /Không tìm thấy tài liệu PDF/,
  );

  await assert.rejects(
    fetchPdfBlob("doc-503", {
      requestFn: async () => {
        throw new ApiError("File tài liệu không có trong kho lưu trữ.", 503);
      },
    }),
    /không có trong kho lưu trữ/,
  );
});
