// Báo cáo chờ mở: trang Kết quả ghi vào, công cụ tương ứng tự mở khi danh sách báo cáo của nó tải xong.
let pending: { id: string; kind: string } | null = null;

export const setPendingReport = (id: string, kind: string) => { pending = { id, kind }; };
export const pendingKind = () => pending?.kind;
export function takePendingReport(ids: string[]): string | null {
  if (!pending || !ids.includes(pending.id)) return null;
  const { id } = pending;
  pending = null;
  return id;
}

// Loại báo cáo → kỹ năng tạo ra nó (bộ, id) trong trang Kỹ năng.
export const REPORT_TOOL: Record<string, { pack: string; id: string }> = {
  traceability: { pack: 'software', id: 'criteria' },
  security_review: { pack: 'software', id: 'criteria' },
  criteria: { pack: 'general', id: 'criteria' },
  req_quality: { pack: 'software', id: 'req_quality' },
  design: { pack: 'software', id: 'design' },
};
