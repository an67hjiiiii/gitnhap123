// Kết quả đã lưu (đợt 6, mục 2b): mở lại những gì AI đã làm (hồ sơ tài liệu, mâu thuẫn, gói thiết kế, đánh giá…).
// Báo cáo lưu ở backend (/studio/reports) theo từng người; mở = đi tới công cụ đã tạo ra nó (công cụ tự nạp bản đã lưu).
import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowUpRight,
  BookOpen,
  ClipboardCheck,
  FileDown,
  FilePenLine,
  FileSearch,
  GitCompareArrows,
  Layers,
  ListChecks,
  MessageSquareText,
  Network,
  Pencil,
  Save,
  Search,
  ShieldAlert,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import { deleteReport, exportDocx, getChunk, getReport, listAllReports, SavedReport, updateReport } from '../services/api';
import { StudioModal } from './StudioModal';
import { Markdown } from '../utils/markdown';
import { saveBlob } from './analysis/exporters';
import type { NavigationTab } from '../types';
import '../styles/pages-2b.css';
import { hue } from './library/LibraryParts';
import '../styles/results-hub.css';

type KindMeta = {
  label: string;
  tab?: NavigationTab;
  hue: string;
  Icon: typeof FileSearch;
};

// loại báo cáo → tên hiển thị, trang công cụ mở lại được, màu nhận diện, biểu tượng nhất quán
const KINDS: Record<string, KindMeta> = {
  doc_profile: { label: 'Hồ sơ tài liệu', tab: 'documents', hue: 'orange', Icon: FileSearch },
  mindmap: { label: 'Sơ đồ tư duy', tab: 'documents', hue: 'orange', Icon: Network },
  consistency: { label: 'Kiểm tra mâu thuẫn', tab: 'consistency', hue: 'pink', Icon: GitCompareArrows },
  evaluation: { label: 'Phòng đánh giá', tab: 'evaluation', hue: 'green', Icon: ClipboardCheck },
  eval_set: { label: 'Bộ câu hỏi đánh giá', tab: 'evaluation', hue: 'green', Icon: ListChecks },
  design: { label: 'Gói thiết kế', tab: 'toolkit', hue: 'violet', Icon: Layers },
  req_quality: { label: 'Chất lượng yêu cầu', tab: 'toolkit', hue: 'violet', Icon: ClipboardCheck },
  security_review: { label: 'Rà soát bảo mật', tab: 'toolkit', hue: 'pink', Icon: ShieldAlert },
  traceability: { label: 'Rà soát theo tiêu chí', tab: 'toolkit', hue: 'violet', Icon: ListChecks },
  criteria: { label: 'Danh mục tiêu chí', tab: 'toolkit', hue: 'violet', Icon: ListChecks },
  answer: { label: 'Câu trả lời', hue: 'blue', Icon: MessageSquareText }, // mở ngay tại đây, sửa trước khi xuất
  compare: { label: 'So sánh phiên bản', tab: 'compare', hue: 'teal', Icon: GitCompareArrows },
  composer: { label: 'Soạn thảo AI', tab: 'composer', hue: 'teal', Icon: FilePenLine },
};

// những công cụ tạo ra kết quả lưu được
const MAKERS: { tab: NavigationTab; title: string; desc: string; hue: string; Icon: typeof FileSearch }[] = [
  { tab: 'composer', title: 'Soạn thảo AI', desc: 'Viết từ nhiều tài liệu', hue: 'teal', Icon: FilePenLine },
  { tab: 'documents', title: 'Hồ sơ tài liệu', desc: 'Tóm tắt, sơ đồ tư duy', hue: 'orange', Icon: FileSearch },
  { tab: 'consistency', title: 'Kiểm tra mâu thuẫn', desc: 'Câu trái nhau giữa các tài liệu', hue: 'pink', Icon: GitCompareArrows },
  { tab: 'toolkit', title: 'Kỹ năng', desc: 'Xét duyệt, rà soát, thiết kế', hue: 'amber', Icon: Wand2 },
  { tab: 'evaluation', title: 'Phòng đánh giá', desc: 'Đo trên bộ câu hỏi chuẩn', hue: 'green', Icon: ClipboardCheck },
];

type SortMode = 'newest' | 'oldest' | 'name';

const when = (r: SavedReport) => new Date(r.updated_at ?? r.created_at);
const SPAN = 14; // số ngày trên biểu đồ nhịp làm việc
const WEEKDAY = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
const dayKey = (d: Date) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
const ago = (n: number) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - n); return d; };
const dayName = (d: Date) => dayKey(d) === dayKey(ago(0)) ? 'Hôm nay' : dayKey(d) === dayKey(ago(1)) ? 'Hôm qua' : d.toLocaleDateString('vi-VN');
const hour = (d: Date) => d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });

/** Số kết quả lưu mỗi ngày trong 14 ngày; bấm một cột để chỉ xem ngày đó. */
function Rhythm({ rows, day, onDay }: { rows: SavedReport[]; day: string; onDay: (k: string) => void }) {
  const days = Array.from({ length: SPAN }, (_, i) => ago(SPAN - 1 - i));
  const count = rows.reduce<Record<string, number>>((m, r) => { const k = dayKey(when(r)); m[k] = (m[k] || 0) + 1; return m; }, {});
  const top = Math.max(1, ...days.map(d => count[dayKey(d)] || 0));
  return <div className="rz-days" role="group" aria-label="Số kết quả mỗi ngày trong 14 ngày">{days.map(d => {
    const k = dayKey(d), n = count[k] || 0;
    return <button key={k} type="button" disabled={!n} aria-pressed={day === k} aria-label={`${dayName(d)}: ${n} kết quả`} title={`${dayName(d)}: ${n} kết quả`} className={dayKey(ago(0)) === k ? 'is-today' : ''} onClick={() => onDay(day === k ? '' : k)}>
      <span>{n > 0 && <b>{n}</b>}<i style={{ height: n ? `${24 + n / top * 76}%` : undefined }} /></span><small>{d.getDate()}</small></button>;
  })}</div>;
}

type Props = { onOpen: (tab: NavigationTab, report: SavedReport) => void; onGo: (tab: NavigationTab) => void };

/** Câu trả lời đã lưu: sửa nội dung trước khi xuất Word; nguồn đi kèm tệp. Mở đoạn nguồn thì máy chủ kiểm quyền lại. */
function AnswerViewer({ id, onClose }: { id: string; onClose: () => void }) {
  const [r, setR] = useState<SavedReport | null>(null);
  const [text, setText] = useState('');
  const [edit, setEdit] = useState(false);
  const [msg, setMsg] = useState('');
  const [src, setSrc] = useState<Record<string, string>>({});
  useEffect(() => {
    getReport(id)
      .then((x) => {
        setR(x);
        setText(x.payload?.markdown ?? '');
      })
      .catch((e) => setMsg(e.message));
  }, [id]);
  const cites: string[] = r?.payload?.citations ?? [];
  const openCite = (c: string) =>
    getChunk(c)
      .then((x) => setSrc((s) => ({ ...s, [c]: `${x.source_name}: ${x.text.slice(0, 400)}` })))
      .catch((e) => setSrc((s) => ({ ...s, [c]: e.message })));
  const withSources = () =>
    `# ${r?.payload?.question || r?.title}\n\n${text}` +
    (cites.length ? `\n\n## Nguồn\n\n${cites.map((c) => `- ${c}`).join('\n')}` : '');
  return (
    <StudioModal
      labelId="sav-answer"
      icon={<BookOpen size={18} />}
      title={r?.title || 'Câu trả lời đã lưu'}
      subtitle={r ? `Lưu lúc ${new Date(r.updated_at ?? r.created_at).toLocaleString('vi-VN')}` : 'Đang tải…'}
      onClose={onClose}
      footer={
        <>
          {msg && <span className="sav-msg">{msg}</span>}
          <button type="button" className="btn btn-ghost" onClick={() => setEdit((e) => !e)}>
            <Pencil size={14} />
            {edit ? 'Xem' : 'Sửa'}
          </button>
          {edit && (
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() =>
                r &&
                updateReport(r.report_id, { ...r.payload, markdown: text })
                  .then(() => setMsg('Đã lưu thay đổi'))
                  .catch((e) => setMsg(e.message))
              }
            >
              <Save size={14} />
              Lưu thay đổi
            </button>
          )}
          <button
            type="button"
            className="btn rh-btn-primary"
            disabled={!r}
            onClick={async () => {
              try {
                saveBlob(`tra-loi_${id.slice(-8)}.docx`, await exportDocx(withSources()));
              } catch (e: any) {
                setMsg(e.message);
              }
            }}
          >
            <FileDown size={14} />
            Xuất Word kèm nguồn
          </button>
        </>
      }
    >
      {r?.payload?.question && (
        <p className="sav-q">
          <b>Câu hỏi:</b> {r.payload.question}
        </p>
      )}
      {edit ? (
        <textarea
          className="sav-edit"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={14}
          aria-label="Sửa nội dung câu trả lời"
        />
      ) : (
        <div className="md">
          <Markdown text={text} />
        </div>
      )}
      {cites.length > 0 && (
        <div className="sav-cites">
          <b>Nguồn</b>
          {cites.map((c) => (
            <div key={c}>
              <button type="button" className="skc-cite" onClick={() => openCite(c)}>
                {r?.payload?.sources?.[cites.indexOf(c)] ?? c}
              </button>
              {src[c] && <small>{src[c]}</small>}
            </div>
          ))}
        </div>
      )}
    </StudioModal>
  );
}

/** Đoạn mở đầu thật của kết quả gần nhất (nếu loại đó có chữ để đọc). */
const excerpt = (p: any): string => [p?.markdown, p?.summary, p?.request, p?.question].find(x => typeof x === 'string' && x.trim()) ?? '';

export const SavedResultsView: React.FC<Props> = ({ onOpen, onGo }) => {
  const [viewing, setViewing] = useState<string | null>(null);
  const [rows, setRows] = useState<SavedReport[] | null>(null);
  const [kind, setKind] = useState('');
  const [day, setDay] = useState('');
  const [q, setQ] = useState('');
  const [sort, setSort] = useState<SortMode>('newest');
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [lead, setLead] = useState<{ id: string; text: string } | null>(null);
  const [error, setError] = useState('');

  const load = () => { setError(''); listAllReports().then(setRows).catch(e => setError(e.message)); };
  useEffect(load, []);

  const all = rows ?? [];
  const byKind = useMemo(() => Object.entries(all.reduce<Record<string, number>>((m, r) => ({ ...m, [r.kind]: (m[r.kind] || 0) + 1 }), {})).sort((a, b) => b[1] - a[1]), [all]);
  const shown = useMemo(() => {
    const k = q.trim().toLowerCase();
    return all.filter(r => (!kind || r.kind === kind) && (!day || dayKey(when(r)) === day)
      && (!k || r.title.toLowerCase().includes(k) || (KINDS[r.kind]?.label ?? r.kind).toLowerCase().includes(k)))
      .sort((a, b) => sort === 'name' ? a.title.localeCompare(b.title, 'vi') : (sort === 'oldest' ? 1 : -1) * (when(a).getTime() - when(b).getTime()));
  }, [all, kind, day, q, sort]);
  const groups = useMemo(() => shown.reduce<{ key: string; date: Date | null; list: SavedReport[] }[]>((acc, r) => {
    const d = when(r), key = sort === 'name' ? 'name' : dayKey(d), last = acc[acc.length - 1];
    if (last?.key === key) last.list.push(r);
    else acc.push({ key, date: sort === 'name' ? null : d, list: [r] });
    return acc;
  }, []), [shown, sort]);
  const latest = useMemo(() => all.length ? all.reduce((a, b) => (when(b) > when(a) ? b : a)) : null, [all]);
  const latestId = latest?.report_id;
  useEffect(() => {
    let live = true;
    if (latestId) getReport(latestId).then(r => { if (live) setLead({ id: latestId, text: excerpt(r.payload).slice(0, 420) }); }).catch(() => undefined);
    return () => { live = false; };
  }, [latestId]);

  const canOpen = (r: SavedReport) => r.kind === 'answer' || Boolean(KINDS[r.kind]?.tab);
  const openReport = (r: SavedReport) => {
    const k = KINDS[r.kind];
    if (r.kind === 'answer') setViewing(r.report_id);
    else if (k?.tab) onOpen(k.tab, r);
  };
  const confirmDelete = async (r: SavedReport) => {
    setDeletingId(r.report_id); setError('');
    try { await deleteReport(r.report_id); setRows(v => (v ?? []).filter(x => x.report_id !== r.report_id)); setConfirmId(null); }
    catch (e: any) { setError(e.message); } finally { setDeletingId(null); }
  };
  const clear = () => { setKind(''); setDay(''); setQ(''); };

  const row = (r: SavedReport) => {
    const meta = KINDS[r.kind], Icon = meta?.Icon ?? FileSearch, asking = confirmId === r.report_id, dt = when(r);
    return (
      <li key={r.report_id} className={`rz-row${asking ? ' is-asking' : ''}`}>
        <button type="button" className="rz-row-main" disabled={!canOpen(r) || asking} onClick={() => openReport(r)}>
          <span className="lx-tile" style={hue(meta?.hue ?? 'slate')} aria-hidden="true"><Icon size={18} /></span>
          <span className="rz-txt"><b title={r.title}>{r.title}</b><small>{meta?.label ?? r.kind}<time dateTime={dt.toISOString()}>{sort === 'name' ? `${hour(dt)}, ${dayName(dt)}` : hour(dt)}</time></small></span>
        </button>
        <span className="rz-acts">{asking ? <span className="rz-confirm" role="group" aria-label={`Xác nhận xóa ${r.title}`}>
            <button type="button" className="is-del" disabled={deletingId === r.report_id} onClick={() => confirmDelete(r)}>{deletingId === r.report_id ? 'Đang xóa…' : 'Xóa'}</button>
            <button type="button" disabled={deletingId === r.report_id} onClick={() => setConfirmId(null)}>Hủy</button></span>
          : <>{canOpen(r) && <button type="button" className="rz-open" onClick={() => openReport(r)}>Mở</button>}
            <button type="button" className="rz-ic" onClick={() => setConfirmId(r.report_id)} aria-label={`Xóa ${r.title}`} title="Xóa kết quả này"><Trash2 size={17} aria-hidden="true" /></button></>}</span>
      </li>);
  };

  return (
    <div className="rz-cols">
      {viewing && <AnswerViewer id={viewing} onClose={() => setViewing(null)} />}
      <section className="rz-paper" aria-label="Danh sách kết quả đã lưu">
        {error && <p className="note is-error" role="alert">{error} <button type="button" className="rz-link" onClick={load}>Thử lại</button></p>}
        {all.length > 0 && <>
          <div className="rz-beat">
            <header><h2>Nhịp làm việc</h2><small>14 ngày gần đây{all.length >= 100 ? ', tính trên 100 kết quả mới nhất' : ''}</small></header>
            <Rhythm rows={all} day={day} onDay={setDay} />
          </div>
          <div className="rz-tools">
            <label className="rz-find"><Search size={17} aria-hidden="true" /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm kết quả…" aria-label="Tìm theo tên kết quả" />
              {q && <button type="button" className="rz-ic" onClick={() => setQ('')} aria-label="Xóa từ khóa tìm kiếm"><X size={15} /></button>}</label>
            <select value={kind} onChange={e => setKind(e.target.value)} aria-label="Lọc theo loại"><option value="">Mọi loại</option>{byKind.map(([k, n]) => <option key={k} value={k}>{KINDS[k]?.label ?? k} ({n})</option>)}</select>
            <select value={sort} onChange={e => setSort(e.target.value as SortMode)} aria-label="Sắp xếp kết quả"><option value="newest">Mới nhất</option><option value="oldest">Cũ nhất</option><option value="name">Tên A–Z</option></select>
          </div>
          {Boolean(kind || day || q.trim()) && <p className="rz-meta"><span>{shown.length} trong {all.length} kết quả</span><button type="button" className="rz-link" onClick={clear}>Xóa lọc</button></p>}
        </>}
        {rows === null && !error && <div className="rz-skel" role="status" aria-label="Đang tải kết quả"><i /><i /><i /></div>}
        {rows && all.length === 0 && <div className="rz-empty"><span className="rz-empty-art" aria-hidden="true"><i /><i /><i><FileSearch size={24} /></i></span>
          <b>Chưa lưu kết quả nào</b><p>Bấm “Lưu” ở ô chat, hồ sơ tài liệu hoặc một kỹ năng, kết quả sẽ nằm ở đây.</p>
          <button type="button" className="rz-cta" onClick={() => onGo('documents')}><FileSearch size={17} />Lập hồ sơ tài liệu</button></div>}
        {all.length > 0 && shown.length === 0 && <div className="rz-empty"><p>Không có kết quả khớp bộ lọc.</p><button type="button" className="rz-open" onClick={clear}>Hiện tất cả {all.length} kết quả</button></div>}
        <ol className="rz-log">{groups.map(g => <li key={g.key}>
          {g.date && <span className={`rz-date${dayKey(g.date) === dayKey(ago(0)) ? ' is-today' : ''}`} title={dayName(g.date)}><b>{g.date.getDate()}</b><small>{WEEKDAY[g.date.getDay()]}</small><em className="sr">{dayName(g.date)}</em></span>}
          <ul>{g.list.map(row)}</ul></li>)}</ol>
      </section>

      <aside className="rz-side" aria-label="Mở lại và tạo mới">
        {latest && <section className="rz-last"><h2>Gần nhất</h2>
          <button type="button" disabled={!canOpen(latest)} onClick={() => openReport(latest)}><span className="rz-sheet"><b>{latest.title}</b>{lead?.id === latest.report_id && lead.text ? <span className="md"><Markdown text={lead.text} /></span> : <span className="rz-lines" aria-hidden="true"><i /><i /><i /><i /></span>}</span>
            <span className="rz-last-ft"><span>{KINDS[latest.kind]?.label ?? latest.kind}<small>{hour(when(latest))}, {dayName(when(latest)).toLowerCase()}</small></span><i><ArrowUpRight size={18} /></i></span></button></section>}
        <section className="rz-make"><h2>Tạo kết quả mới</h2>
          <ul>{MAKERS.map(({ tab, title, desc, hue: h, Icon }) => <li key={tab}><button type="button" title={title} onClick={() => onGo(tab)}><span className="lx-tile" style={hue(h)} aria-hidden="true"><Icon size={17} /></span><span><b>{title}</b><small>{desc}</small></span></button></li>)}</ul></section>
      </aside>
    </div>
  );
};
