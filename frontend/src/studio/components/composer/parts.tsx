// Trang Soạn thảo AI (30/11): kiểu dữ liệu, giấy mẫu thu nhỏ và cách ráp văn bản dùng chung cho ba màn hình.
import React from 'react';
import { langOf } from './LetterFrame';
import type { ComposerLayout, ComposerSectionResult, ComposerTemplate, ComposerTemplateId } from '../../services/api';

/** Mục trên giấy: ngoài trạng thái của máy chủ còn có "lỗi/chưa viết" và "đã sửa tay, chưa kiểm lại". */
export type Sec = Omit<ComposerSectionResult, 'status'> & { status: ComposerSectionResult['status'] | 'FAILED' | 'EDITED'; error?: string };
export type Version = { at: string; label: string; title: string; sections: Sec[] };

export const GROUPS: [string, string][] = [['admin', 'Hành chính'], ['work', 'Công việc'], ['knowledge', 'Kiến thức'], ['check', 'Đối chiếu'], ['custom', 'Khác']];
export const TONES = [['formal', 'Trang trọng'], ['concise', 'Súc tích'], ['technical', 'Chuyên sâu']] as const;
export const LENGTHS = [['short', 'Ngắn'], ['standard', 'Vừa'], ['long', 'Dài']] as const;
export const STATUS: Record<Sec['status'], [string, string]> = {
  COMPLETE: ['ok', 'Đủ căn cứ'], PARTIAL: ['warn', 'Cần đối chiếu'], NO_EVIDENCE: ['none', 'Thiếu tài liệu'], FAILED: ['bad', 'Chưa viết được'], EDITED: ['edit', 'Đã sửa, chưa kiểm lại'],
  USER_INPUT: ['user', 'Viết theo lời bạn'],
};

/** Đoán loại văn bản từ lời yêu cầu (chưa bấm chọn loại nào). */
export function inferTemplate(text: string): ComposerTemplateId | null {
  const t = text.toLowerCase();
  const rules: [RegExp, ComposerTemplateId][] = [
    [/công văn/, 'official_letter'], [/quyết định/, 'decision'], [/biên bản (?:cuộc )?họp|họp giao ban/, 'minutes'],
    [/(?:đơn|giấy)\s+(?:xin|đề nghị|đăng ký|khiếu nại|xác nhận|cam kết|tường trình)/, 'petition'],
    [/xin (?:việc|(?:vào |đi |được )?thực tập)|ứng tuyển|thư xin|cover letter/, 'application'],
    [/email|e-mail|thư (?:gửi|mời|điện tử)|viết thư/, 'email'], [/thông báo/, 'announcement'], [/tiến độ|báo cáo (?:tuần|tháng)/, 'progress'],
    [/rà soát|tuân thủ|biên bản/, 'compliance'], [/so sánh|ưu nhược|đối chiếu phương án/, 'comparison'], [/kế hoạch|lộ trình/, 'plan'],
    [/tờ trình|báo cáo/, 'report'], [/đề xuất/, 'proposal'], [/hướng dẫn|quy trình từng bước/, 'guide'], [/hỏi đáp|faq/, 'faq'],
    [/bài giảng|giáo án|đề cương/, 'lesson'], [/tóm tắt|tổng hợp/, 'briefing'],
  ];
  // thể thức được gọi tên trước là loại văn bản: "biên bản họp…; quyết định giao Lan" là biên bản
  const named = rules.slice(0, 7).map(([re, id]) => [t.search(re), id] as const).filter(([at]) => at >= 0).sort((a, b) => a[0] - b[0]);
  return named[0]?.[1] ?? rules.find(([re]) => re.test(t))?.[1] ?? null;
}

export const cleanTitle = (raw: string) => (raw || '').replace(/^(?:(?:phần|mục|chương)\s+)?(?:\d+(?:\.\d+)*|[IVXLCDM]+)\s*[.):\-–]\s+/i, '').trim() || raw;
export const slug = (s: string) => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'van-ban';
export const words = (s: string) => (s.trim().match(/\S+/g) ?? []).length;

/** Danh sách nguồn đánh số thống nhất cho cả văn bản: cùng một đoạn gốc luôn mang một số. */
export function refsOf(sections: Sec[]) {
  const list: { chunk_id: string; source_id: string; source_name: string; excerpt: string; index: number }[] = [];
  for (const s of sections) for (const r of s.sources ?? []) if (!list.some(x => x.chunk_id === r.chunk_id)) list.push(r);
  return { list, no: (id: string) => list.findIndex(x => x.chunk_id === id) + 1 };
}

/** Văn bản cuối để xuất: mục còn lỗi thì bỏ; thư không có đề mục mà có lời chào, lời kết. */
export function toMarkdown(title: string, sections: Sec[], layout: ComposerLayout, details: Record<string, string>, cites: boolean): string {
  const done = sections.filter(s => s.status !== 'FAILED' && s.content.trim());
  const refs = refsOf(done);
  const mark = (s: Sec) => (cites && s.sources?.length ? ` ${s.sources.map(r => `[${refs.no(r.chunk_id)}]`).join('')}` : '');
  const withMark = (s: Sec) => { const c = s.content.trim(); return /\|\s*$/.test(c) ? (mark(s) ? `${c}\n\nNguồn:${mark(s)}` : c) : c + mark(s); };
  const tail = cites && refs.list.length ? `\n\n## Tài liệu căn cứ\n\n${refs.list.map((r, i) => `[${i + 1}] ${r.source_name}, đoạn ${r.index + 1}`).join('\n\n')}\n` : '\n';
  if (layout === 'petition') {
    const v = (k: string) => details[k]?.trim(), me = v('pronoun')?.toLowerCase() === 'em' ? 'Em' : 'Tôi';
    const lines = [v('signer') && `${me} tên là: ${v('signer')}`, v('birthday') && `Ngày sinh: ${v('birthday')}`, v('study') && `Hiện là: ${v('study')}`, v('phone') && `Điện thoại: ${v('phone')}`, v('email') && `Email: ${v('email')}`].filter(Boolean);
    return `# ${title}\n\n${v('recipient') ? `Kính gửi: ${v('recipient')}\n\n` : ''}${lines.length ? `${lines.join('\n\n')}\n\n` : ''}${done.map(withMark).join('\n\n')}\n\nNgười làm đơn${v('signer') ? `\n\n**${v('signer')}**` : ''}${tail}`;
  }
  if (layout === 'letter') {
    const to = details.recipient?.trim(), by = details.signer?.trim();
    if (langOf(done.map(s => s.content).join(' ')) === 'en') return `# ${title}\n\n${details.position ? 'Dear Hiring Manager,' : 'Dear Sir or Madam,'}\n\n${done.map(withMark).join('\n\n')}\n\nYours sincerely,${by ? `\n\n**${by}**` : ''}${tail}`;
    return `# ${title}\n\n${to ? `Kính gửi: ${to}\n\n` : ''}${done.map(withMark).join('\n\n')}\n\nTrân trọng,${by ? `\n\n**${by}**` : ''}${tail}`;
  }
  return `# ${title}\n\n${done.map((s, i) => `## ${i + 1}. ${cleanTitle(s.title)}\n\n${withMark(s)}`).join('\n\n')}${tail}`;
}

/** Chỉ phần thân, dùng khi phần đầu và chữ ký do mẫu thư, đơn in ra. */
export function bodyMarkdown(sections: Sec[], cites: boolean): string {
  return toMarkdown('', sections, 'letter', {}, cites).replace(/^# \n\n/, '').replace(/^Dear [^\n]+\n\n/, '').replace(/\n\n(?:Trân trọng|Yours sincerely),(?=\n|$)/, '');
}

/** Đầu tờ giấy theo thể thức: văn bản hành chính có quốc hiệu, email có khung thư, còn lại chỉ có tên loại. Có onOrg thì điền thẳng trên giấy. */
export function PaperHead({ cur, org, place, onOrg, onPlace, onDone }: { cur?: ComposerTemplate; org: string; place: string; onOrg?: (v: string) => void; onPlace?: (v: string) => void; onDone?: () => void }) {
  const d = new Date(), date = `ngày ${String(d.getDate()).padStart(2, '0')} tháng ${String(d.getMonth() + 1).padStart(2, '0')} năm ${d.getFullYear()}`;
  if (!cur) return null;
  if (cur.group !== 'admin') return null;
  const kind = KIND[cur.id] ?? '';
  return <div className="cz-ph"><div><div>{onOrg ? <input value={org} maxLength={120} onChange={e => onOrg(e.target.value)} onBlur={onDone} placeholder="TÊN CƠ QUAN, TỔ CHỨC" aria-label="Tên cơ quan" /> : <b>{org || 'TÊN CƠ QUAN, TỔ CHỨC'}</b>}<i /><small>Số: ......../........</small></div>
    <div><b>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</b><strong>Độc lập - Tự do - Hạnh phúc</strong><i /><small>{onPlace ? <input value={place} maxLength={60} size={Math.max(8, place.length)} onChange={e => onPlace(e.target.value)} onBlur={onDone} placeholder="Địa danh" aria-label="Địa danh" /> : place || '........'}, {date}</small></div></div>{kind && <p>{kind}</p>}</div>;
}
const KIND: Record<string, string> = { report: 'TỜ TRÌNH', announcement: 'THÔNG BÁO', decision: 'QUYẾT ĐỊNH', minutes: 'BIÊN BẢN' };

/** Bản nháp thu nhỏ: chữ thật của bài. */
export function DraftThumb({ title, text }: { title: string; text: string }) {
  return <span className="cz-dt" aria-hidden="true"><b>{title}</b><span>{text}</span></span>;
}
export const byId = (list: ComposerTemplate[], id: string) => list.find(t => t.id === id);
