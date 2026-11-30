// Thông tin điền sẵn cho Word theo mẫu (hành chính & tiểu luận/báo cáo học thuật). Lưu cục bộ trên trình duyệt.
export type DocTemplateInfo = { org: string; unit?: string; place: string; signer: string; advisor?: string };
const KEY = 'oq-doc-template';

export function loadDocTemplate(): DocTemplateInfo {
  try { return { org: '', unit: '', place: '', signer: '', advisor: '', ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch { return { org: '', unit: '', place: '', signer: '', advisor: '' }; }
}

export function saveDocTemplate(v: DocTemplateInfo): void {
  try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { /* chặn lưu trữ: lần sau điền lại */ }
}

export const DOC_KIND_LABEL: Record<string, string> = { to_trinh: 'Tờ trình', bien_ban: 'Biên bản', thong_bao: 'Thông báo', bao_cao: 'Báo cáo', quyet_dinh: 'Quyết định', cong_van: 'Công văn' };
export const ACADEMIC_KIND_LABEL: Record<string, string> = {
  tieu_luan: 'Tiểu luận / Báo cáo nghiên cứu',
  bao_cao: 'Báo cáo tổng hợp / Chuyên đề',
  de_cuong: 'Đề cương nghiên cứu',
};
