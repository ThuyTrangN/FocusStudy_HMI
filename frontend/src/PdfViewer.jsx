import React, { useEffect, useState } from "react";
import { request } from "./api";
export default function PdfViewer({ documentId, name }) {
  const [url, setUrl] = useState(""),
    [error, setError] = useState(""),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    let objectUrl = "";
    setUrl("");
    setError("");
    request("/documents/" + documentId + "/file", {
      signal: c.signal,
      responseType: "blob",
    })
      .then((blob) => {
        if (c.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => {
      c.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId, retry]);
  return (
    <section className="reader" aria-label="Vùng đọc PDF">
      <div className="reader-heading">
        <h3>{name || "Tài liệu đang đọc"}</h3>
        <a
          href={"/api/v1/documents/" + documentId + "/file"}
          target="_blank"
          rel="noreferrer"
        >
          Mở PDF ở tab riêng
        </a>
      </div>
      {error ? (
        <div role="alert">
          <p>{error}</p>
          <button onClick={() => setRetry((n) => n + 1)}>
            Thử tải lại PDF
          </button>
        </div>
      ) : url ? (
        <iframe
          key={url}
          title={"Đọc PDF: " + (name || "tài liệu")}
          src={url}
          onError={() =>
            setError("Trình duyệt chưa hiển thị được PDF. Hãy mở ở tab riêng.")
          }
        />
      ) : (
        <p role="status">Đang tải PDF…</p>
      )}
      <p className="muted">
        Dùng trình đọc PDF của trình duyệt. Nếu thiết bị không hiển thị nội
        dung, hãy mở ở tab riêng.
      </p>
    </section>
  );
}
