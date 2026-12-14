import React, { useEffect, useRef } from "react";
import { MoreHorizontal, X, FileText } from "lucide-react";

export function Modal({ title, onClose, children, wide = false }) {
  const dialog = useRef(null), close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const previous = document.activeElement, node = dialog.current;
    node.showModal();
    return () => { node.close(); if (previous?.isConnected) previous.focus(); };
  }, []);
  function trap(e) {
    if (e.key !== "Tab") return;
    const nodes = [...e.currentTarget.querySelectorAll('button,a[href],input,select,textarea,[tabindex="0"]')].filter(n => !n.matches(":disabled") && n.getClientRects().length);
    const first = nodes[0], last = nodes.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
  }
  return <dialog ref={dialog} className={`document-modal ${wide ? "document-modal-wide" : ""}`} aria-label={title} onKeyDown={trap} onCancel={e => { e.preventDefault(); close.current(); }}><header className="document-modal-heading"><h2>{title}</h2><button type="button" className="icon-button" aria-label="Đóng hộp thoại" onClick={onClose} autoFocus><X size={20}/></button></header>{children}</dialog>;
}

export function DocumentMenu({ name, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const outside = e => { if (ref.current && !ref.current.contains(e.target)) ref.current.open = false; };
    document.addEventListener("pointerdown", outside); return () => document.removeEventListener("pointerdown", outside);
  }, []);
  function key(e) {
    const node = ref.current;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); node.open = false; node.querySelector("summary").focus(); }
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault(); node.open = true;
      const items = [...node.querySelectorAll('button:not([disabled]),a[href]')];
      const at = items.indexOf(document.activeElement), next = e.key === "ArrowDown" ? (at + 1) % items.length : (at - 1 + items.length) % items.length;
      items[next]?.focus();
    }
  }
  return <details ref={ref} className="document-menu" onKeyDown={key} onToggle={() => { const node = ref.current; if (node?.open) { const rect = node.querySelector("summary").getBoundingClientRect(), popup = node.querySelector(".document-menu-popup"); popup.style.top = Math.min(rect.bottom + 5, window.innerHeight - 160) + "px"; popup.style.left = Math.max(8, Math.min(rect.right - 210, window.innerWidth - 220)) + "px"; } }}><summary aria-label={"Thao tác " + name}><MoreHorizontal size={20}/></summary><div className="document-menu-popup" onClick={() => { ref.current.open = false; ref.current.querySelector("summary").focus(); }}>{children}</div></details>;
}
export function PdfSymbol() { return <span className="pdf-file-symbol"><FileText size={24}/><span>PDF</span></span>; }
export const fileSize = bytes => bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB`;
export const uploadedDate = value => new Date(value).toLocaleDateString("vi-VN");
