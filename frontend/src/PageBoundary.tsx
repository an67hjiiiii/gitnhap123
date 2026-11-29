import { Component, type ReactNode } from "react";

// Safari nhớ lần tải mã bị hỏng và dùng lại cả sau khi tải lại trang: tải mới các tệp đó trước.
async function reload() {
  const urls = [...document.querySelectorAll<HTMLLinkElement>('link[rel="modulepreload"]')].map((l) => l.href);
  await Promise.allSettled(urls.map((u) => fetch(u, { cache: "reload", signal: AbortSignal.timeout(4000) })));
  location.reload();
}

// Trang tải riêng có thể không tải được (mất mạng, vừa triển khai bản mới) hoặc lỗi khi hiển thị: báo rõ thay vì trắng trang.
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" style={{ minHeight: 240, padding: 24, display: "grid", gap: 12, placeContent: "center", justifyItems: "center", textAlign: "center", font: "500 15px system-ui, sans-serif" }}>
        <span>Không mở được trang này. Có thể mạng bị ngắt hoặc hệ thống vừa cập nhật bản mới.</span>
        <button type="button" onClick={() => void reload()} style={{ padding: "10px 18px", border: 0, borderRadius: 10, background: "#1d66c9", color: "#fff", font: "inherit", cursor: "pointer" }}>Tải lại trang</button>
      </div>
    );
  }
}
