import React, { useState } from 'react';

function csrfToken() {
  const c = document.cookie.split('; ').find(x => x.startsWith('csrf_token='));
  return c ? decodeURIComponent(c.split('=')[1]) : '';
}

export default function DocumentsPanel() {
  const [items, setItems] = useState([]), [message, setMessage] = useState('Cần đăng nhập qua Auth để sử dụng.'), [query, setQuery] = useState('');
  async function call(url, options = {}) {
    const method = (options.method || 'GET').toUpperCase();
    const headers = { ...(options.headers || {}), ...(method === 'GET' ? {} : { 'X-CSRF-Token': csrfToken() }) };
    const response = await fetch(url, { credentials: 'same-origin', ...options, headers });
    if (!response.ok) { const data = await response.json(); throw new Error(data.error?.message || `HTTP ${response.status}`); }
    return response.status === 204 ? null : response.json();
  }
  async function load() { try { const data = await call('/api/v1/documents?limit=100&query=' + encodeURIComponent(query)); setItems(data.items); setMessage(data.next_cursor ? 'Đang hiển thị 100 tài liệu đầu. Thu hẹp tìm kiếm để xem tiếp.' : 'Đã tải danh sách.'); } catch (e) { setMessage(e.message); } }
  async function upload(event) { event.preventDefault(); const data = new FormData(event.currentTarget); try { await call('/api/v1/documents', { method: 'POST', body: data }); await load(); } catch (e) { setMessage(e.message); } }
  async function remove(id) { if (!window.confirm('Xóa PDF này?')) return; try { await call('/api/v1/documents/' + id, { method: 'DELETE' }); await load(); } catch (e) { setMessage(e.message); } }
  return <section><h2>Thử module Documents</h2><p>PDF tối đa 100 MB.</p><form onSubmit={upload}><input aria-label="Chọn PDF" name="file" type="file" accept="application/pdf" required /><button>Tải lên</button></form><input aria-label="Tìm tên tài liệu" value={query} onChange={e => setQuery(e.target.value)} /><button onClick={load}>Tìm / làm mới</button><p role="status">{message}</p><ul>{items.map(d => <li key={d.id}><a href={'/api/v1/documents/' + d.id + '/file'} target="_blank" rel="noreferrer">{d.filename}</a> ({d.page_count} trang) <button onClick={() => remove(d.id)}>Xóa</button></li>)}</ul></section>;
}