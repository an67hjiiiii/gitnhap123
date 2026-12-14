// Phần dùng chung của các trang phân tích (truy vết, gói thiết kế, rà soát bảo mật, đánh giá).
import { canView, pageOf, partLabel, sourceOf } from '../../utils/pages';
import { PageViewer } from '../library/PageViewer';
import { takePendingReport } from '../../utils/pendingReport';
import React, { useEffect, useState } from 'react';
import { exportDocx, getChunk, getDocuments, listReports, SavedReport } from '../../services/api';
import { ChevronDown, FolderOpen, Search, X } from 'lucide-react';
import { FileIcon } from '../FileIcon';
import { studioToast } from '../ux/StudioToast';
import { Specimen } from '../tools/Specimens';
import '../../styles/skills-2026.css';
import '../../styles/specimens-2026.css';
import { StudioModal } from '../StudioModal';

export type Doc = { id?: number | string; source_file: string; chunks_count?: number; doc_type?: string | null };
export const docId = (d: Doc) => String(d.id ?? '');
export const baseName = (name: string) => name.replace(/\.[^.]+$/, '') || 'tai-lieu';
export const chunkLabel = (id: string, name?: string) =>
  `${(name ?? id).replace(/\.[^.]+$/, '').replace(/_/g, ' ')} · ${partLabel(id)}`;
export const csvCell = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
export const fmtSeconds = (ms: number) => (ms / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 1 });

export function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  a.click(); URL.revokeObjectURL(url);
}

/** Báo cáo viết bằng Markdown, tải về thành tệp Word để người không rành kỹ thuật mở được ngay. */
export async function downloadWord(name: string, markdown: string) {
  const md = markdown.replace(/^- \[x\] /gm, '- ☑ ').replace(/^- \[ \] /gm, '- ☐ ').replace(/^_(.+)_$/gm, '$1');
  try {
    const url = URL.createObjectURL(await exportDocx(md, undefined, false));
    const a = Object.assign(document.createElement('a'), { href: url, download: `${name}.docx` });
    a.click(); URL.revokeObjectURL(url);
  } catch (e: any) { studioToast.error(e.message); }
}

/** Mọi tài liệu của tài khoản (để chọn tài liệu ở không gian khác) và báo cáo đã lưu theo loại. */
export function useAnalysisData(kind: string) {
  const [allDocs, setAllDocs] = useState<Doc[]>([]);
  const [saved, setSaved] = useState<SavedReport[]>([]);
  useEffect(() => {
    getDocuments().then(setAllDocs).catch(() => setAllDocs([]));
    listReports(kind).then(setSaved).catch(() => setSaved([]));
  }, [kind]);
  const refreshSaved = async () => setSaved(await listReports(kind));
  return { allDocs, saved, setSaved, refreshSaved };
}

/** Đoạn tài liệu gốc khi bấm vào một căn cứ. */
export function useChunkViewer() {
  const [chunk, setChunk] = useState<{ id: string; source?: string; text?: string; error?: string } | null>(null);
  const [page, setPage] = useState<{ sid: string; n: number } | null>(null);
  const show = async (id: string) => {
    setChunk({ id });
    try { const c = await getChunk(id); setChunk({ id, source: c.source_name, text: c.text }); } catch (e: any) { setChunk({ id, error: e.message }); }
  };
  const sid = chunk ? sourceOf(chunk.id) : undefined, at = chunk ? pageOf(chunk.id) : undefined;
  const modal = page ? <PageViewer sourceId={page.sid} page={page.n} onClose={() => setPage(null)} /> : chunk && (
    <StudioModal labelId="analysis-chunk" size="md" title="Đoạn tài liệu được trích" subtitle={[chunk.source, at && `trang ${at}`].filter(Boolean).join(' · ')} onClose={() => setChunk(null)}
      footer={sid && canView(sid) ? <button type="button" className="btn btn-dark" onClick={() => setPage({ sid, n: at ?? 1 })}>Xem {at ? `trang ${at}` : 'tệp gốc'}</button> : undefined}>
      {chunk.error ? <p className="note is-error">{chunk.error}</p> : chunk.text ? <pre className="chunk-pre">{chunk.text}</pre> : <p className="muted-line"><span className="spin is-dark" />Đang tải…</p>}
    </StudioModal>
  );
  return { show, modal };
}

export const plainName = (name: string) => baseName(name).replace(/_/g, ' ');
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
const SHOWN = 4;

/** Chọn tài liệu: bình thường chỉ hiện các tệp đang dùng, bấm "Đổi tài liệu" mới mở danh sách (có ô tìm).
 * expanded: nơi gọi đã có nút mở riêng nên hiện thẳng danh sách. */
export function DocPicker({ docs, selected, onChange, exclude, disabled, legend, expanded }: {
  docs: Doc[]; selected: Set<string>; onChange: (next: Set<string>) => void; exclude?: string; disabled?: boolean; legend: string; expanded?: boolean;
}) {
  const [opened, setOpened] = useState(false);
  const [q, setQ] = useState('');
  const list = docs.filter(d => docId(d) !== exclude);
  const picked = list.filter(d => selected.has(docId(d)));
  const open = expanded || opened || (list.length > 0 && picked.length === 0);
  // tệp đang chọn đứng đầu lúc mở danh sách; bấm chọn không làm các dòng nhảy chỗ
  const first = React.useMemo(() => (open ? new Set(selected) : null), [open]);
  const rows = (first ? [...list].sort((a, b) => Number(first.has(docId(b))) - Number(first.has(docId(a)))) : list)
    .filter(d => fold(plainName(d.source_file)).includes(fold(q.trim())));
  const set = (ids: string[], on: boolean) => { const n = new Set(selected); ids.forEach(i => (on ? n.add(i) : n.delete(i))); onChange(n); };
  const on = rows.filter(d => selected.has(docId(d))).length;
  return (
    <fieldset className="tv-field tv-picker dpk" disabled={disabled}>
      <legend>{legend} <span className="tv-count">{picked.length}/{list.length}</span></legend>
      {list.length === 0 && <p className="dpk-none">Kho chưa có tài liệu. Tải tệp lên ở trang Tài liệu rồi quay lại.</p>}
      {!expanded && picked.length > 0 && <div className="dpk-sum">
        <ul>{picked.slice(0, SHOWN).map(d => <li key={docId(d)} title={d.source_file}><FileIcon name={d.source_file} size={22} /><span>{plainName(d.source_file)}</span>
          {picked.length > 1 && <button type="button" onClick={() => set([docId(d)], false)} aria-label={`Bỏ ${plainName(d.source_file)}`}><X size={14} /></button>}</li>)}
          {picked.length > SHOWN && <li className="is-more">và {picked.length - SHOWN} tệp khác</li>}</ul>
        <button type="button" className="dpk-swap" aria-expanded={open} onClick={() => { setOpened(v => !v); setQ(''); }}>{open ? 'Xong' : 'Đổi tài liệu'}<ChevronDown size={15} aria-hidden="true" /></button>
      </div>}
      {open && list.length > 0 && <div className="dpk-box">
        <div className="dpk-bar">
          {list.length > 6 && <label className="dpk-find"><Search size={15} aria-hidden="true" /><input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm theo tên tệp" aria-label="Tìm theo tên tệp" /></label>}
          <button type="button" onClick={() => set(rows.map(docId), true)} disabled={on === rows.length}>Chọn tất cả</button>
          <button type="button" onClick={() => set(rows.map(docId), false)} disabled={on === 0}>Bỏ chọn</button>
        </div>
        <ul className="dpk-list">{rows.map(d => <li key={docId(d)}><label title={d.source_file}>
          <input type="checkbox" checked={selected.has(docId(d))} onChange={e => set([docId(d)], e.target.checked)} /><FileIcon name={d.source_file} size={22} /><span>{plainName(d.source_file)}</span></label></li>)}
          {rows.length === 0 && <li className="dpk-none">Không có tệp nào tên như vậy.</li>}</ul>
      </div>}
    </fieldset>
  );
}

export function SavedReportsSelect({ saved, onLoad, disabled }: { saved: SavedReport[]; onLoad: (id: string) => void; disabled?: boolean }) {
  useEffect(() => { const id = takePendingReport(saved.map(s => s.report_id)); if (id) onLoad(id); }, [saved]);
  if (saved.length === 0) return null;
  return (
    <label className="tv-saved"><span className="sr">Báo cáo đã lưu</span>
      <FolderOpen size={14} aria-hidden="true" />
      <select value="" onChange={e => e.target.value && onLoad(e.target.value)} disabled={disabled}>
        <option value="">Mở báo cáo đã lưu ({saved.length})</option>
        {saved.map(s => <option key={s.report_id} value={s.report_id}>{s.title}</option>)}
      </select>
    </label>
  );
}

// ---------------- Khung trình bày chung của các công cụ
export type Tone = 'trace' | 'design' | 'security' | 'consistency' | 'evaluation';
type IconType = React.ComponentType<{ size?: number }>;

/** Tiêu đề công cụ: ô biểu tượng theo màu nhận diện của công cụ, tên, mô tả và thao tác bên phải. */
// Dòng nhóm phía trên tiêu đề, cùng kiểu với landing (gạch nhấn + chữ xanh).
const KICKER: Record<string, string> = {
  'Tổng quan': 'Hoạt động của hệ thống', 'Hồ sơ tài liệu': 'Công cụ phân tích', 'Đối chiếu yêu cầu': 'Bộ công cụ', 'Chất lượng yêu cầu': 'Bộ công cụ', 'Gói thiết kế kỹ thuật': 'Bộ công cụ',
  'Rà soát bảo mật': 'Bộ công cụ', 'Rà soát theo tiêu chí': 'Bộ công cụ', 'Kiểm tra điều kiện': 'Bộ công cụ', 'Quy trình từng bước': 'Bộ công cụ',
  'Xét duyệt theo danh sách': 'Bộ công cụ', 'Tạo câu hỏi ôn tập': 'Bộ công cụ', 'Tra cứu quy chế theo Điều': 'Bộ công cụ', 'Tính phép năm và tiền làm thêm giờ': 'Bộ công cụ',
  'Duyệt đơn từ': 'Bộ công cụ', 'Hỏi đáp chính sách cho nhân viên': 'Bộ công cụ', 'Rà soát hợp đồng': 'Bộ công cụ', 'Hồ sơ thủ tục': 'Bộ công cụ', 'Hiệu lực văn bản': 'Bộ công cụ', 'Kiểm tra mâu thuẫn': 'Công cụ phân tích', 'Phòng đối chứng': 'Nghiên cứu', 'Phòng đánh giá': 'Nghiên cứu', 'Chấm mù': 'Nghiên cứu', 'Thực nghiệm': 'Nghiên cứu', 'Cơ sở dữ liệu': 'Quản trị', 'Người dùng': 'Quản trị', 'Tổ chức': 'Cộng tác', 'Kết quả đã lưu': 'Lưu trữ cá nhân', 'Thư viện tài liệu': 'Kho tri thức', 'Cài đặt': 'Tài khoản và hệ thống', 'Thông báo': 'Tài khoản', 'Việc cần làm': 'Đơn từ và thông báo',
};
/** Khóa kỹ năng đang mở ("bộ:id"): đầu trang vẽ thêm tờ kết quả mẫu để biết trước sẽ nhận được gì. */
export const SkillKey = React.createContext('');
export function ToolHeader({ Icon, title, desc, right }: { Icon: IconType; title: string; desc: string; right?: React.ReactNode }) {
  const skill = React.useContext(SkillKey);
  return (
    <header className={`tl-head${skill ? ' has-demo' : ''}`}>
      <span className="tl-mark" aria-hidden="true"><Icon size={20} /></span>
      <div className="tl-text"><p className="tl-kicker"><Icon size={14} aria-hidden="true" />{KICKER[title] ?? 'OrchestrIQ Studio'}</p><h1>{title}</h1><p>{desc}</p>{skill && right}</div>
      {skill && <figure className="tl-demo"><Specimen id={skill} /><figcaption>Kết quả mẫu</figcaption></figure>}
      {!skill && right && <div className="tl-right">{right}</div>}
    </header>
  );
}

/** Các bước thật của quy trình, sáng dần theo tiến độ. */
export function ProcessRail({ steps }: { steps: { label: string; state: 'done' | 'current' | 'todo' }[] }) {
  return (
    <ol className="tl-rail" aria-label="Tiến trình">
      {steps.map((s, i) => (
        <li key={s.label} className={`is-${s.state}`} aria-current={s.state === 'current' ? 'step' : undefined}>
          <span className="tl-dot">{s.state === 'done' ? '✓' : i + 1}</span><span className="tl-label">{s.label}</span>
        </li>
      ))}
    </ol>
  );
}

/** Thanh phân bố kết quả (xanh/vàng/đỏ theo tỷ lệ) kèm chú thích số và dòng số đo phụ. */
export function DistributionBar({ segments, meta }: { segments: { label: string; value: number; tone: 'ok' | 'warn' | 'bad' | 'muted' }[]; meta?: React.ReactNode }) {
  const total = segments.reduce((n, s) => n + s.value, 0) || 1;
  return (
    <section className="tl-dist" aria-label="Phân bố kết quả">
      <div className="tl-bar">{segments.filter(s => s.value > 0).map(s => <i key={s.label} className={`is-${s.tone}`} style={{ flexGrow: s.value }} title={`${s.label}: ${s.value}`} />)}</div>
      <div className="tl-legend">
        {segments.map(s => <span key={s.label}><i className={`is-${s.tone}`} /><b>{s.value}</b> {s.label} <em>{Math.round((s.value / total) * 100)}%</em></span>)}
        {meta && <span className="tl-meta">{meta}</span>}
      </div>
    </section>
  );
}

export function EmptyState({ Icon, title, text, action }: { Icon: IconType; title: string; text: string; action?: React.ReactNode }) {
  return (
    <div className="tl-empty">
      <span className="tl-mark" aria-hidden="true"><Icon size={22} /></span>
      <h2>{title}</h2><p>{text}</p>{action}
    </div>
  );
}
