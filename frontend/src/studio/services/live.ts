// Kênh báo tức thì: máy chủ báo "có thay đổi" thì các trang đang mở tự tải lại phần của mình (qua API đã kiểm quyền).
// Cửa sổ bị ẩn thì ngắt để không chiếm kết nối; hiện lại thì nối lại và cập nhật ngay. Mất kênh thì các lượt hỏi theo giờ vẫn chạy.
import { useEffect, useRef } from 'react';

const LIVE = 'oq-live';
const GAP = 800; // thay đổi dồn dập: báo ngay lần đầu, các lần sau gộp lại

/** Chạy fn ngay ở lần gọi đầu; các lần gọi trong `gap` mili giây kế tiếp gộp thành một lần ở cuối. */
export function burst(fn: () => void, gap = GAP): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let again = false;
  const run = () => {
    if (timer) { again = true; return; }
    fn();
    timer = setTimeout(() => { timer = undefined; if (again) { again = false; run(); } }, gap);
  };
  return run;
}

export function startLive(): () => void {
  let es: EventSource | null = null;
  let retry: number | undefined;
  let wait = 5000;
  let fresh = true; // lần nối đầu: trang vừa tự tải dữ liệu, không cần tải lại
  const tell = burst(() => window.dispatchEvent(new Event(LIVE)));
  const close = () => { window.clearTimeout(retry); es?.close(); es = null; };
  const open = () => {
    if (es || document.hidden) return;
    const me = es = new EventSource('/api/events');
    me.onopen = () => { wait = 5000; if (!fresh) tell(); fresh = false; };
    me.addEventListener('change', tell);
    // trình duyệt tự nối lại khi rớt mạng, nhưng bỏ hẳn khi máy chủ trả lỗi (đang khởi động lại) hoặc kênh bị tắt: thử lại thưa dần
    me.onerror = () => {
      if (me.readyState !== EventSource.CLOSED || es !== me) return;
      close(); fresh = false;
      retry = window.setTimeout(open, wait); wait = Math.min(wait * 2, 60_000);
    };
  };
  const onVisible = () => {
    if (document.hidden) { close(); return; }
    fresh = true; // cập nhật ngay, không chờ nối xong
    tell(); open();
  };
  open();
  document.addEventListener('visibilitychange', onVisible);
  return () => { document.removeEventListener('visibilitychange', onVisible); close(); };
}

/** Gọi fn mỗi khi có thay đổi từ máy chủ hoặc khi người dùng quay lại cửa sổ. */
export function useLive(fn: () => void): void {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    const on = () => ref.current();
    window.addEventListener(LIVE, on);
    return () => window.removeEventListener(LIVE, on);
  }, []);
}
