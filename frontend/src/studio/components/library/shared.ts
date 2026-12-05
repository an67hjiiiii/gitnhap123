import type { DocumentInfo } from '../../types';
import { DOC_TYPES, DocValidity, getDocumentChunks } from '../../services/api';

export const CLS: Record<string, string> = { PRIVATE: 'Riêng tư', COMPANY: 'Toàn tổ chức', DEPARTMENT: 'Nội bộ phòng', RESTRICTED: 'Hạn chế', SECRET: 'Mật' };
export const extOf = (name: string) => name.includes('.') ? name.split('.').pop()!.toLowerCase() : '';
export const titleOf = (name: string) => name.replace(/\.[a-z0-9]{1,5}$/i, '');
export const fmtSize = (bytes: number) => bytes < 1048576 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1048576).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} MB`;
export const sizeOf = (d: DocumentInfo) => d.file_size_kb ? fmtSize(d.file_size_kb * 1024) : '';
export const dateOf = (d: DocumentInfo) => d.created_at ? new Date(d.created_at).toLocaleDateString('vi-VN') : '';
export const idOf = (d: DocumentInfo) => String(d.id);
export const isSecret = (d: DocumentInfo) => d.classification === 'SECRET' || d.classification === 'RESTRICTED';
// tài liệu cá nhân luôn là của mình; tài liệu tổ chức: chỉ người tải lên sửa nhãn, quyền xóa do máy chủ báo (khớp backend)
export const isPersonal = (d: DocumentInfo) => d.classification === undefined;
export const canEdit = (d: DocumentInfo) => isPersonal(d) || d.mine === true;
export const canDelete = (d: DocumentInfo) => isPersonal(d) || d.can_delete === true;
export const typeName = (t: string) => DOC_TYPES[t] ?? 'Chưa phân loại';

export type Flag = { text: string; tone: 'bad' | 'warn' | 'mute' | 'ok'; title?: string };
export function flagsOf(d: DocumentInfo, v?: DocValidity): Flag[] {
  const out: Flag[] = [];
  if (d.status === 'failed') out.push({ text: 'Lỗi lập chỉ mục', tone: 'bad', title: 'Chưa lập chỉ mục được. Hãy tải lại tệp.' });
  if (d.classification) out.push({ text: CLS[d.classification] ?? d.classification, tone: isSecret(d) ? 'bad' : 'mute' });
  if (v?.status === 'REPLACED') out.push({ text: 'Bản cũ', tone: 'mute', title: v.status_note });
  else if (v?.replaces.length) out.push({ text: 'Bản mới', tone: 'ok', title: `Thay thế ${v.replaces.join(', ')}` });
  return out;
}

/** Tải bản chữ hệ thống đã trích. Máy chủ không lưu tệp gốc nên không tải lại bản PDF/Word được. */
export async function saveText(docs: DocumentInfo[]) {
  const parts: string[] = [];
  for (const d of docs) {
    const body = (await getDocumentChunks(idOf(d))).map(c => c.content).join('\n\n');
    parts.push((docs.length > 1 ? `===== ${d.source_file} =====\n\n` : '') + body);
  }
  const url = URL.createObjectURL(new Blob([String.fromCharCode(0xfeff), parts.join('\n\n\n')], { type: 'text/plain;charset=utf-8' }));
  Object.assign(document.createElement('a'), { href: url, download: docs.length > 1 ? `${docs.length}-tai-lieu.txt` : `${titleOf(docs[0].source_file)}.txt` }).click();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
