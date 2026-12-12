import React, { useEffect, useRef, useState } from "react";
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
GlobalWorkerOptions.workerSrc = workerUrl;

function Page({ pdf, number, width, height, visible }) {
  const canvas = useRef(null);
  useEffect(() => {
    if (!visible) return;
    let disposed = false, task;
    pdf.getPage(number).then(page => {
      if (disposed) return;
      const viewport = page.getViewport({ scale: width / page.getViewport({ scale: 1 }).width });
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      const node = canvas.current;
      node.width = Math.floor(viewport.width * ratio);
      node.height = Math.floor(viewport.height * ratio);
      task = page.render({ canvasContext: node.getContext("2d"), viewport,
        transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0] });
      return task.promise;
    }).catch(error => { if (!disposed && error.name !== "RenderingCancelledException") console.error(error); });
    return () => { disposed = true; task?.cancel(); };
  }, [pdf, number, width, visible]);
  return <div className="pdf-page" data-page={number} style={{ width, height }} aria-label={"Trang " + number}>
    <canvas ref={canvas} role="img" aria-label={"Nội dung PDF trang " + number} style={{ width: "100%", height: "100%" }} />
    <span className="pdf-page-number">{number}</span>
  </div>;
}

export default function PdfPages({ url, target, onPage, onError }) {
  const [pdf, setPdf] = useState(null), [sizes, setSizes] = useState([]);
  const [width, setWidth] = useState(600), [nearby, setNearby] = useState(new Set());
  const container = useRef(null), callback = useRef(onPage), failure = useRef(onError);
  const restored = useRef(false), previousTarget = useRef(null);
  callback.current = onPage; failure.current = onError;
  useEffect(() => {
    let disposed = false;
    const task = getDocument({ url });
    task.promise.then(async doc => {
      const dimensions = [];
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i), viewport = page.getViewport({ scale: 1 });
        if (disposed) return;
        dimensions.push(viewport.height / viewport.width);
      }
      if (!disposed) { setPdf(doc); setSizes(dimensions); }
    }).catch(e => { if (!disposed) failure.current(e.message); });
    return () => { disposed = true; task.destroy(); };
  }, [url]);
  useEffect(() => {
    const observer = new ResizeObserver(entries => setWidth(Math.max(100, Math.min(900, entries[0].contentRect.width - 32))));
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!pdf || !target) return;
    if (target === previousTarget.current) return;
    previousTarget.current = target;
    restored.current = false;
    const node = container.current.querySelector(`[data-page="${Math.min(target.page, pdf.numPages)}"]`);
    if (node) container.current.scrollTop = node.offsetTop - 16;
    const timer = setTimeout(() => { restored.current = true; report(); }, 100);
    return () => clearTimeout(timer);
  }, [pdf, sizes, target, width]);
  function report() {
    const box = container.current;
    if (!box || !restored.current) return;
    const rect = box.getBoundingClientRect();
    let best = 1, max = -1;
    for (const node of box.querySelectorAll("[data-page]")) {
      const r = node.getBoundingClientRect();
      const overlap = Math.max(0, Math.min(r.bottom, rect.bottom) - Math.max(r.top, rect.top));
      if (overlap > max) { max = overlap; best = Number(node.dataset.page); }
    }
    callback.current(best);
  }
  useEffect(() => {
    if (!pdf) return;
    const observer = new IntersectionObserver(entries => setNearby(old => {
      const next = new Set(old);
      for (const entry of entries) { const n = Number(entry.target.dataset.page); entry.isIntersecting ? next.add(n) : next.delete(n); }
      return next;
    }), { root: container.current, rootMargin: "800px" });
    container.current.querySelectorAll("[data-page]").forEach(node => observer.observe(node));
    return () => observer.disconnect();
  }, [pdf, sizes]);
  return <div className="pdf-scroll" ref={container} onScroll={report} tabIndex={0} role="region" aria-label="Nội dung PDF cuộn để chuyển trang">
    {!pdf ? <p role="status">Đang hiển thị PDF…</p> : sizes.map((ratio, i) => <Page key={i} pdf={pdf} number={i + 1} width={width} height={width * ratio} visible={nearby.has(i + 1)} />)}
  </div>;
}
