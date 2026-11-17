import React, { useState } from 'react';

async function post(url, body) {
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(data?.error?.message || `HTTP ${response.status}`);
  }
}

export default function AuthMenu({ onLogin }) {
  const [register, setRegister] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const email = f.get('email'), password = f.get('password');
    try {
      if (register) await post('/api/v1/auth/register', { email, name: f.get('name'), password });
      await post('/api/v1/auth/login', { email, password });
      onLogin();
    } catch (err) {
      setMessage(err.message);
    }
  }
  return <form onSubmit={submit}>
    <input name="email" type="email" aria-label="Email" required />
    {register && <input name="name" aria-label="Tên" required />}
    <input name="password" type="password" aria-label="Mật khẩu" required />
    <button>{register ? 'Đăng ký' : 'Đăng nhập'}</button>
    <button type="button" onClick={() => { setRegister(!register); setMessage(''); }}>{register ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'}</button>
    <p role="status">{message}</p>
  </form>;
}
