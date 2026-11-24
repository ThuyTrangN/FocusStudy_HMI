import React, { useRef, useState } from "react";
import { useApiScope } from "./useApiScope";
export default function AuthMenu({ onLogin }) {
  const { api, alive } = useApiScope();
  const lock = useRef(false);
  const [register, setRegister] = useState(false),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  async function submit(e) {
    e.preventDefault();
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage("");
    const f = new FormData(e.currentTarget),
      email = f.get("email"),
      password = f.get("password");
    try {
      if (register) {
        await api("/auth/register", "POST", {
          email,
          name: f.get("name"),
          password,
        });
        setRegister(false);
      }
      await api("/auth/login", "POST", { email, password });
      await onLogin();
    } catch (e) {
      if (alive() && e.name !== "AbortError") setMessage(e.message);
    } finally {
      lock.current = false;
      if (alive()) setBusy(false);
    }
  }
  return (
    <section className="auth-card">
      <p className="eyebrow">KHÔNG GIAN HỌC CỦA BẠN</p>
      <h2>{register ? "Tạo tài khoản" : "Chào mừng trở lại"}</h2>
      <p>Đọc tài liệu, giữ nhịp học và xem lại hành trình của bạn.</p>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <legend>{register ? "Thông tin đăng ký" : "Đăng nhập"}</legend>
          <label>
            Email
            <input name="email" type="email" autoComplete="username" required />
          </label>
          {register && (
            <label>
              Tên
              <input name="name" autoComplete="name" required />
            </label>
          )}
          <label>
            Mật khẩu
            <input
              name="password"
              type="password"
              autoComplete={register ? "new-password" : "current-password"}
              required
            />
          </label>
          <button className="primary">
            {busy ? "Đang xử lý…" : register ? "Đăng ký" : "Đăng nhập"}
          </button>
          <button
            type="button"
            onClick={() => {
              setRegister(!register);
              setMessage("");
            }}
          >
            {register ? "Đã có tài khoản?" : "Tạo tài khoản mới"}
          </button>
        </fieldset>
        <p role="alert">{message}</p>
      </form>
    </section>
  );
}
