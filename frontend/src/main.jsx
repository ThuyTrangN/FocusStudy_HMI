import DocumentsPanel from './DocumentsPanel';
import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

function Status() {
  const [message, setMessage] = useState('Đang kiểm tra backend…');
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      try {
        const response = await fetch('/api/v1/health', {signal: controller.signal});
        if (!response.ok || (await response.json()).status !== 'ok') throw new Error();
        setMessage('Backend đang hoạt động.');
      } catch {
        if (!controller.signal.aborted) setMessage('Không kết nối được backend.');
      }
    }
    check();
    return () => controller.abort();
  }, []);
  return <><h1>FocusStudy</h1><p role="status">{message}</p><DocumentsPanel/></>;
}
createRoot(document.getElementById('root')).render(<Status/>);
