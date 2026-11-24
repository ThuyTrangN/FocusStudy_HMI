// Names match backend Settings defaults; deployment overrides must set these Vite values too.
const env = import.meta.env || {};
const csrfCookie = env.VITE_CSRF_COOKIE_NAME || "csrf_token";
const csrfHeader = env.VITE_CSRF_HEADER_NAME || "X-CSRF-Token";
export class ApiError extends Error {
  constructor(message, status = 0, data = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = data.code || (status ? `HTTP_${status}` : "NETWORK");
    this.details = data.details || {};
    this.requestId = data.request_id;
    this.kind =
      {
        401: "unauthenticated",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
      }[status] || (status ? "server" : "network");
  }
}
export async function request(
  path,
  {
    method = "GET",
    body,
    headers = {},
    signal,
    responseType = "json",
    notifyAuth = true,
  } = {},
) {
  method = method.toUpperCase();
  const h = new Headers(headers);
  if (body !== undefined && !(body instanceof FormData)) {
    h.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }
  if (!["GET", "HEAD"].includes(method)) {
    const cookie = (globalThis.document?.cookie || "")
      .split("; ")
      .find((c) => c.startsWith(csrfCookie + "="));
    if (cookie)
      h.set(
        csrfHeader,
        decodeURIComponent(cookie.slice(csrfCookie.length + 1)),
      );
  }
  let response;
  try {
    response = await fetch(
      path.startsWith("/api/v1/") ? path : "/api/v1" + path,
      { method, body, headers: h, credentials: "same-origin", signal },
    );
  } catch (e) {
    if (e.name === "AbortError" || signal?.aborted) throw e;
    throw new ApiError(
      "Không kết nối được máy chủ. Kiểm tra kết nối rồi thử lại.",
    );
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    if (response.status === 401 && notifyAuth && globalThis.window)
      window.dispatchEvent(new Event("focusstudy:unauthorized"));
    const fallback = {
      401: "Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.",
      403: "Bạn không có quyền hoặc mã xác thực thao tác không hợp lệ.",
      404: "Tài nguyên không tồn tại hoặc không thuộc tài khoản này.",
      409: "Trạng thái đã thay đổi. Hãy tải lại trước khi thao tác.",
    }[response.status];
    throw new ApiError(
      data?.error?.message ||
        fallback ||
        `Yêu cầu chưa thành công (HTTP ${response.status}).`,
      response.status,
      data?.error,
    );
  }
  if (response.status === 204) return null;
  if (responseType === "response") return response;
  if (responseType === "blob") return response.blob();
  return response.json();
}
