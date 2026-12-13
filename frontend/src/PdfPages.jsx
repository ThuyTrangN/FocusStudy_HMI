import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
GlobalWorkerOptions.workerSrc = workerUrl;

function Page({ pdf, number, width, height, visible, onError }) {
  const canvas = useRef(null);
  useEffect(() => {
    if (!visible || !canvas.current) return;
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
    }).catch(error => { if (!disposed && error.name !== "RenderingCancelledException") onError(error.message); });
    return () => { disposed = true; task?.cancel(); };
  }, [pdf, number, width, visible]);
  return <div className="pdf-page" data-page={number} style={{ width, height }} aria-label={"Trang " + number}>
    {visible && <canvas ref={canvas} role="img" aria-label={"Nội dung PDF trang " + number} style={{ width: "100%", height: "100%" }} />}
    <span className="pdf-page-number">{number}</span>
  </div>;
}

export default function PdfPages({ url, target, onPage, onError, zoom = 100, fit = true, onScale, onLoaded, active = true }) {
  const [pdf, setPdf] = useState(null), [sizes, setSizes] = useState([]);
  const [available, setAvailable] = useState(600), [baseWidth, setBaseWidth] = useState(595), [nearby, setNearby] = useState(new Set());
  const container = useRef(null), callback = useRef(onPage), failure = useRef(onError);
  const horizontal = useRef(0);
  const restored = useRef(false), previousTarget = useRef(null), lastPage = useRef(1), fraction = useRef(0), scaleCallback = useRef(onScale), loadedCallback = useRef(onLoaded);
  scaleCallback.current = onScale; loadedCallback.current = onLoaded;
  const width = fit ? available : baseWidth * (4 / 3) * zoom / 100;
  callback.current = onPage; failure.current = onError;
  useEffect(() => {
    let disposed = false;
    const task = getDocument({ url });
    task.promise.then(async doc => {
      const dimensions = [];
      const firstPage = await doc.getPage(1);
      const nativeWidth = firstPage.getViewport({ scale: 1 }).width;
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i), viewport = page.getViewport({ scale: 1 });
        if (disposed) return;
        dimensions.push(viewport.height / viewport.width);
      }
      if (!disposed) { setBaseWidth(nativeWidth); setPdf(doc); setSizes(dimensions); loadedCallback.current?.(doc.numPages); }
    }).catch(e => { if (!disposed) failure.current(e.message); });
    return () => { disposed = true; task.destroy(); };
  }, [url]);
  useEffect(() => {
    const observer = new ResizeObserver(entries => { const width=entries[0].contentRect.width; if(active && width>0) setAvailable(Math.max(100,width-32)); });
    observer.observe(container.current);
    return () => observer.disconnect();
  }, [active]);
  useLayoutEffect(() => {
    if (!active || !pdf || !target) return;
    // Resize may clean up effects before the old delayed restore finishes.
    // Restore synchronously after layout and keep the page the user actually read,
    // rather than jumping back to the original target on each width change.
    const page = Math.max(1, Math.min(target === previousTarget.current ? lastPage.current : target.page, pdf.numPages));
    const offsetFraction = target === previousTarget.current ? fraction.current : 0;
    previousTarget.current = target;
    restored.current = false;
    const box = container.current;
    const node = box.querySelector(`[data-page="${page}"]`);
    if (!node) return;
    // offsetTop can be relative to the workspace, not this scroll container.
    const padding = parseFloat(getComputedStyle(box).paddingTop) || 0;
    box.scrollTop += node.getBoundingClientRect().top - box.getBoundingClientRect().top - box.clientTop - padding + offsetFraction * node.getBoundingClientRect().height;
    box.scrollLeft = horizontal.current;
    lastPage.current = page;
    restored.current = true;
    scaleCallback.current?.(Math.max(25, Math.min(400, Math.round(width / baseWidth * 75))));
    report();
  }, [pdf, sizes, target, width, active]);
  function report() {
    const box = container.current;
    if (!active || !box || !restored.current || !box.getClientRects().length) return;
    horizontal.current=box.scrollLeft;
    const rect = box.getBoundingClientRect();
    let best = 1, max = -1;
    for (const node of box.querySelectorAll("[data-page]")) {
      const r = node.getBoundingClientRect();
      const overlap = Math.max(0, Math.min(r.bottom, rect.bottom) - Math.max(r.top, rect.top));
      if (overlap > max) { max = overlap; best = Number(node.dataset.page); }
    }
    lastPage.current = best;
    const selected = box.querySelector(`[data-page="${best}"]`);
    if (selected) { const r = selected.getBoundingClientRect(); const padding = parseFloat(getComputedStyle(box).paddingTop) || 0; fraction.current = Math.max(-1, Math.min(.95, (rect.top + box.clientTop + padding - r.top) / r.height)); }
    callback.current(best);
  }
  useEffect(() => {
    if (!pdf || !active) return;
    let disposed=false;
    const observer = new IntersectionObserver(entries => setNearby(old => {
      if(disposed)return old;
      const next = new Set(old);
      for (const entry of entries) { const n = Number(entry.target.dataset.page); entry.isIntersecting ? next.add(n) : next.delete(n); }
      return next;
    }), { root: container.current, rootMargin: "800px" });
    container.current.querySelectorAll("[data-page]").forEach(node => observer.observe(node));
    return () => { disposed=true; observer.disconnect(); };
  }, [pdf, sizes, active]);
  return <div className="pdf-scroll" ref={container} onScroll={report} tabIndex={0} role="region" aria-label="Nội dung PDF cuộn để chuyển trang">
    {!pdf ? <p role="status">Đang hiển thị PDF…</p> : sizes.map((ratio, i) => <Page key={i} pdf={pdf} number={i + 1} width={width} height={width * ratio} visible={nearby.has(i + 1)} onError={failure.current} />)}
  </div>;
}
