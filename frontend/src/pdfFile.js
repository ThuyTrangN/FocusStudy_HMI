import { ApiError, request } from "./api.js";

const PDF_MIME = /^application\/pdf(?:;|$)/i;
const OCTET_MIME = /^application\/octet-stream(?:;|$)/i;

export function toPdfBlob(payload, contentType = "") {
  if (payload instanceof Blob) {
    if (payload.size === 0) {
      throw new Error("Tệp PDF trống hoặc không tồn tại trên máy chủ.");
    }
    const type = payload.type || contentType;
    if (type && !PDF_MIME.test(type) && !OCTET_MIME.test(type)) {
      throw new Error("Máy chủ chưa trả về tệp PDF hợp lệ.");
    }
    return PDF_MIME.test(payload.type)
      ? payload
      : new Blob([payload], { type: "application/pdf" });
  }
  if (payload instanceof ArrayBuffer || ArrayBuffer.isView(payload)) {
    const bytes =
      payload instanceof ArrayBuffer
        ? new Uint8Array(payload)
        : new Uint8Array(payload.buffer, payload.byteOffset, payload.byteLength);
    if (bytes.byteLength === 0) {
      throw new Error("Tệp PDF trống hoặc không tồn tại trên máy chủ.");
    }
    return new Blob([bytes], { type: "application/pdf" });
  }
  throw new Error("Không nhận được dữ liệu PDF hợp lệ từ máy chủ.");
}

export function formatPdfLoadError(error) {
  if (error instanceof ApiError) {
    if (error.status === 404) {
      return "Không tìm thấy tài liệu PDF trên máy chủ hoặc tệp đã bị xóa.";
    }
    if (error.status === 503) {
      return error.message || "Tệp PDF không còn tồn tại trong kho lưu trữ trên máy chủ.";
    }
  }
  return error?.message || "Không thể tải tệp PDF. Hãy thử lại.";
}

export async function fetchPdfBlob(documentId, { signal, requestFn = request } = {}) {
  if (!documentId) {
    throw new Error("Thiếu mã tài liệu PDF.");
  }
  let response;
  try {
    response = await requestFn(`/documents/${documentId}/file`, {
      signal,
      responseType: "response",
    });
  } catch (error) {
    if (error?.name === "AbortError" || signal?.aborted) throw error;
    throw new Error(formatPdfLoadError(error));
  }
  if (!response) {
    throw new Error("Tệp PDF trống hoặc không tồn tại trên máy chủ.");
  }
  if (response instanceof Blob || response instanceof ArrayBuffer || ArrayBuffer.isView(response)) {
    return toPdfBlob(response);
  }
  const contentType = response.headers?.get?.("Content-Type") || "";
  if (contentType && !PDF_MIME.test(contentType) && !OCTET_MIME.test(contentType)) {
    const data = typeof response.json === "function" ? await response.json().catch(() => null) : null;
    throw new Error(
      data?.error?.message ||
        "Máy chủ chưa trả về tệp PDF hợp lệ. Tệp có thể không tồn tại trên máy chủ.",
    );
  }
  const payload =
    typeof response.blob === "function"
      ? await response.blob()
      : typeof response.arrayBuffer === "function"
        ? await response.arrayBuffer()
        : null;
  return toPdfBlob(payload, contentType);
}
