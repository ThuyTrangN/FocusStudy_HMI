import React, { useEffect, useRef, useState } from "react";
import { useApiScope } from "./useApiScope";
import { Icon, Logo } from "./Brand";
import { privacyTitle, privacyIntro, privacySections } from "./privacyPolicy";

function PasswordField({ id, label, confirm = false, register, error }) {
  const [shown, setShown] = useState(false);
  return <div className="auth-field"><label htmlFor={id}>{label} <span className="required">*</span></label><div className="input-icon"><Icon name="lock"/><input id={id} name={confirm ? "confirmation" : "password"} type={shown ? "text" : "password"} autoComplete={register ? "new-password" : "current-password"} required minLength={register ? 4 : undefined} aria-invalid={Boolean(error)} aria-describedby={error ? "confirmation-error" : register ? "password-hint" : undefined} placeholder={confirm ? "Nhập lại mật khẩu" : register ? "Tạo mật khẩu" : "Nhập mật khẩu"}/><button type="button" className="icon-button" aria-label={`${shown ? "Ẩn" : "Hiện"} ${label.toLowerCase()}`} aria-pressed={shown} onClick={() => setShown(v => !v)}><Icon name={shown ? "eyeOff" : "eye"}/></button></div>{error && <p className="field-error" id="confirmation-error">{error}</p>}</div>;
}

export default function AuthMenu({ onLogin }) {
  const { api, alive } = useApiScope();
  const lock = useRef(false), dialog = useRef(null), policyTrigger = useRef(null), form = useRef(null);
  const [register, setRegister] = useState(false), [busy, setBusy] = useState(false), [message, setMessage] = useState("");
  const [errors, setErrors] = useState({}), [accepted, setAccepted] = useState(false);
  useEffect(() => { const node = dialog.current; return () => node?.close(); }, []);
  function closePolicy() { dialog.current.close(); policyTrigger.current?.focus(); }
  function trapPolicyFocus(e) {
    if (e.key !== "Tab") return;
    const buttons = dialog.current.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), [tabindex="0"]');
    const first = buttons[0], last = buttons[buttons.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  async function submit(e) {
    e.preventDefault(); if (lock.current) return;
    const f = new FormData(e.currentTarget), email = f.get("email"), password = f.get("password");
    const next = {};
    if (register && password !== f.get("confirmation")) next.confirmation = "Mật khẩu xác nhận chưa khớp.";
    if (register && !accepted) next.policy = "Bạn cần đọc và đồng ý với chính sách trước khi tạo tài khoản.";
    setErrors(next); setMessage("");
    if (Object.keys(next).length) { form.current.querySelector(next.confirmation ? "[name=confirmation]" : "[name=policy]")?.focus(); return; }
    lock.current = true; setBusy(true);
    try {
      if (register) { await api("/auth/register", "POST", { email, name: f.get("name"), password }); setRegister(false); setAccepted(false); }
      await api("/auth/login", "POST", { email, password });
      await onLogin();
    } catch (e) { if (alive() && e.name !== "AbortError") setMessage(e.message); }
    finally { lock.current = false; if (alive()) setBusy(false); }
  }
  return <div className="auth-layout">
    <aside className="auth-branding" aria-label="FocusStudy"><Logo/><div className="auth-brand-copy"><h1>Vào nhịp học<br/>của bạn.</h1><span className="apricot-rule"/><p>Một không gian riêng để học tốt hơn.</p></div><img src="/study-corner.png" alt="" className="study-illustration" onError={e => { e.currentTarget.hidden = true; }}/></aside>
    <section className="auth-form-panel"><div className="auth-form-inner"><p className="eyebrow">KHÔNG GIAN HỌC CỦA BẠN</p><h2>{register ? "Tạo tài khoản FocusStudy" : "Đăng nhập vào FocusStudy"}</h2><p className="auth-subtitle">{register ? "Bắt đầu hành trình học theo nhịp của bạn." : "Chào mừng trở lại. Sẵn sàng cho một phiên học mới?"}</p>
      <form ref={form} onSubmit={submit} onInput={() => { setErrors({}); setMessage(""); }}><fieldset disabled={busy}>
        {register && <div className="auth-field"><label htmlFor="auth-name">Họ và tên <span className="required">*</span></label><div className="input-icon"><Icon name="user"/><input id="auth-name" name="name" autoComplete="name" required maxLength={100} placeholder="Nhập họ và tên"/></div></div>}
        <div className="auth-field"><label htmlFor="auth-email">Email <span className="required">*</span></label><div className="input-icon"><Icon name="mail"/><input id="auth-email" name="email" type="email" autoComplete="username" required placeholder="Nhập email của bạn"/></div></div>
        <PasswordField id="auth-password" label="Mật khẩu" register={register}/>
        {register && <><PasswordField id="auth-confirmation" label="Xác nhận mật khẩu" register confirm error={errors.confirmation}/><p className="password-hint" id="password-hint"><Icon name="help" size={16}/> Mật khẩu có tối thiểu 4 ký tự.</p><div className="policy-choice"><input id="auth-policy" name="policy" type="checkbox" checked={accepted} onChange={e => setAccepted(e.target.checked)} aria-invalid={Boolean(errors.policy)} aria-describedby={errors.policy ? "policy-error" : undefined}/><label htmlFor="auth-policy">Tôi đã đọc và đồng ý với <button type="button" className="text-button" ref={policyTrigger} onClick={() => dialog.current.showModal()}>Chính sách quyền riêng tư</button> của FocusStudy. <span className="required">*</span></label></div>{errors.policy && <p className="field-error" id="policy-error">{errors.policy}</p>}</>}
        <p role="alert" className="form-error">{message}</p><button className="primary auth-submit">{busy ? "Đang xử lý…" : register ? "Tạo tài khoản" : "Đăng nhập"}<Icon name="arrow" size={17}/></button>
        <p className="auth-switch">{register ? "Đã có tài khoản?" : "Chưa có tài khoản?"} <button type="button" className="text-button" onClick={() => { setRegister(v => !v); setErrors({}); setMessage(""); setAccepted(false); }}>{register ? "Đăng nhập" : "Tạo tài khoản"}</button></p>
      </fieldset></form>
      {!register && <p className="auth-camera-note"><Icon name="book"/><span>Camera là tùy chọn, có thể bật khi tạo phiên học nếu bạn muốn sử dụng hỗ trợ trong quá trình học.</span></p>}
    </div></section>
    <dialog className="privacy-dialog" ref={dialog} onKeyDown={trapPolicyFocus} aria-labelledby="privacy-heading" onCancel={() => policyTrigger.current?.focus()}><div className="privacy-top"><span className="eyebrow">QUYỀN RIÊNG TƯ</span><button type="button" className="icon-button" aria-label="Đóng chính sách" onClick={closePolicy} autoFocus><Icon name="close"/></button></div><h2 id="privacy-heading">{privacyTitle}</h2><p className="draft-note">Bản dự thảo dành cho thử nghiệm.</p><p>{privacyIntro}</p>{privacySections.map(([title, text]) => <section key={title}><h3>{title}</h3><p>{text}</p></section>)}<button type="button" className="primary" onClick={closePolicy}>Đóng và quay lại đăng ký</button></dialog>
  </div>;
}
