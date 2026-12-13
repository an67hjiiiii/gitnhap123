export type OcrPreview = { preview_id?: string; text: string; pages: number; engine: string; warnings: string[] };
export type ReviewRequest = { preview: OcrPreview; file: Blob; name: string; resolve: (text: string | null) => void };
let active = false;
export function reviewOcr(preview: OcrPreview, file: Blob, name: string): Promise<string | null> {
  if (active) return Promise.reject(new Error('Hãy hoàn tất hoặc hủy phiếu OCR đang mở trước.'));
  active = true;
  return new Promise(resolve => window.dispatchEvent(new CustomEvent<ReviewRequest>('oq-review-ocr', { detail: { preview, file, name, resolve: text => { active = false; resolve(text); } } })));
}
