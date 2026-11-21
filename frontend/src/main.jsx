import EvaluationPanel from './EvaluationPanel';
import ReportsPanel from './ReportsPanel';
import DocumentsPanel from './DocumentsPanel';
import AuthMenu from './AuthMenu';
import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function Status() {
  const [message, setMessage] = useState('Đang kiểm tra backend…');
  const [auth, setAuth] = useState('checking');
  const [retry, setRetry] = useState(0);
  const [tab, setTab] = useState('documents');
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      try {
        setAuth('checking');
        setMessage('Đang kiểm tra đăng nhập…');
        const response = await fetch('/api/v1/auth/me', { credentials:'same-origin', signal: controller.signal });
        if (controller.signal.aborted) return;
        if (response.ok) {setAuth('authenticated');setMessage('Đã đăng nhập.');}
        else if (response.status === 401) {setAuth('anonymous');setMessage('Hãy đăng nhập để tiếp tục.');}
        else {setAuth('error');setMessage('Chưa kiểm tra được đăng nhập. Hãy thử lại.');}
      } catch {
        if (!controller.signal.aborted) {setAuth('error');setMessage('Không kết nối được máy chủ. Hãy thử lại.');}
      }
    }
    check();
    return () => controller.abort();
  }, [retry]);
  return <><h1>FocusStudy</h1><p role="status">{message}</p>{auth === 'authenticated' ? <><nav aria-label="Chức năng"><button aria-pressed={tab === 'documents'} onClick={()=>setTab('documents')}>Tài liệu PDF</button><button aria-pressed={tab === 'reports'} onClick={()=>setTab('reports')}>Báo cáo phiên học</button><button aria-pressed={tab === 'evaluation'} onClick={()=>setTab('evaluation')}>Buổi đánh giá</button></nav>{tab === 'documents' ? <DocumentsPanel /> : tab === 'evaluation' ? <EvaluationPanel /> : <ReportsPanel />}</> : auth === 'anonymous' ? <AuthMenu onLogin={() => {setAuth('authenticated');setMessage('Đã đăng nhập.');}} /> : auth === 'error' ? <button onClick={()=>setRetry(n=>n+1)}>Thử lại kết nối</button> : null}</>;
}
createRoot(document.getElementById('root')).render(<Status />);
