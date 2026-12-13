import { useEffect, useRef, useState } from 'react';
import { StudioModal } from './StudioModal';
import type { ReviewRequest } from '../services/ocrReview';

export function OcrReviewHost() {
  const [request, setRequest] = useState<ReviewRequest | null>(null);
  const [text, setText] = useState('');
  const [page, setPage] = useState(1);
  const [localUrl, setLocalUrl] = useState('');
  const pending = useRef<ReviewRequest | null>(null);
  useEffect(() => {
    const receive = (event: Event) => {
      const next = (event as CustomEvent<ReviewRequest>).detail;
      pending.current = next;
      setRequest(next); setText(next.preview.text); setPage(1);
    };
    window.addEventListener('oq-review-ocr', receive);
    return () => { window.removeEventListener('oq-review-ocr', receive); pending.current?.resolve(null); };
  }, []);
  useEffect(() => {
    if (!request) return;
    const url = URL.createObjectURL(request.file); setLocalUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [request]);
  if (!request) return null;
  const markers = (value: string) => value.split(/\r?\n/).map(line => line.trim()).filter(line => /^\[Trang \d+\]$/.test(line));
  const pagesSame = JSON.stringify(markers(text)) === JSON.stringify(markers(request.preview.text));
  const close = (value: string | null) => { request.resolve(value); pending.current = null; setRequest(null); };
  const src = request.preview.preview_id ? `/api/ocr-preview/${encodeURIComponent(request.preview.preview_id)}/pages/${page}` : localUrl;
  return <StudioModal title={`Kiểm tra chữ nhận dạng: ${request.name}`} labelId="ocr-review-title" onClose={() => close(null)}
    subtitle="Đối chiếu dấu tiếng Việt, số tiền, ngày tháng và thứ tự đọc. Có thể sửa chữ trước khi sử dụng. Giữ nguyên các mốc [Trang n]."
    footer={<><button type="button" className="btn btn-ghost" onClick={() => close(null)}>Hủy</button><button type="button" className="btn btn-dark" disabled={!text.trim() || !pagesSame} onClick={() => close(text)}>Xác nhận văn bản</button></>}>
    <div className="ocr-review-grid">
      <section aria-label="Ảnh gốc để đối chiếu"><div className="ocr-review-nav"><button type="button" disabled={page <= 1} onClick={() => setPage(p => p-1)}>Trang trước</button><span>Trang {page}/{request.preview.pages}</span><button type="button" disabled={page >= request.preview.pages} onClick={() => setPage(p => p+1)}>Trang sau</button></div><img src={src} alt={`Trang gốc ${page}`} /></section>
      <label>Văn bản sẽ sử dụng<textarea aria-label="Văn bản OCR đã đối chiếu" value={text} onChange={e => setText(e.target.value)} /></label>
    </div>
    {!pagesSame && <p role="alert">Hãy giữ nguyên các mốc [Trang n] và thứ tự trang để trích dẫn đúng vị trí.</p>}
    <p role="status">{request.preview.warnings.join(' ') || 'Hãy đối chiếu nội dung với tài liệu gốc trước khi xác nhận.'}</p>
  </StudioModal>;
}
