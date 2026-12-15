// Thư viện tài liệu (đợt 6, mục 2b): xem, lọc, sắp xếp mọi tài liệu; loại tài liệu AI nhận ra (sửa được); mức mật;
// lối vào Hồ sơ tài liệu, Kiểm tra cả kho và Kiểm tra mâu thuẫn (trước là trang riêng trên thanh bên).
import { FileIcon } from './FileIcon';
import React, { useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { lengthLabel } from '../utils/pages';
import { DocumentReader } from './DocumentReader';
import { PageViewer } from './library/PageViewer';
import { AlertTriangle, BookOpen, CheckCircle2, Download, ChevronRight, FileDiff, FileSearch, Globe, GitCompareArrows, LayoutGrid, List, MessageSquare, MoreVertical, Search, Trash2, Upload } from 'lucide-react';
import { Conflict, libraryHealth, savedConflicts, Trouble, TroubleAct, troubles } from '../utils/libraryHealth';
import { Classification, DOC_TYPES, OrgTerms, setDocType, libraryQuality, LibraryQuality, listWorkItems, documentValidity, DocValidity, getReport, listReports, sourceFileUrl, WorkspaceId } from '../services/api';
import type { DocumentInfo } from '../types';
import { StudioModal } from './StudioModal';
import { Cover, DriveLogo, Gauge, hueOf, titleOf, typeLabel } from './library/LibraryParts';
import { Menu } from './library/Menu';
import { GoogleDriveModal } from './GoogleDriveModal';
import { RemoteImportModal } from './RemoteImportModal';
import { DeleteIconButton, useUndoDelete } from './DocumentDeleteUndo';
import { useGridListFlip } from './ux/useGridListFlip';
import '../styles/pages-2b.css';
import '../styles/composer.css';
import '../styles/library-2026.css';

const CLS: Record<string, string> = { PRIVATE: 'Riêng tư', COMPANY: 'Toàn tổ chức', DEPARTMENT: 'Nội bộ phòng', RESTRICTED: 'Hạn chế', SECRET: 'Mật' };
// hàng lọc theo định dạng tệp: nhãn, tệp mẫu để lấy biểu tượng, các đuôi
const KINDS: [string, string, string[]][] = [['PDF', 'a.pdf', ['pdf']], ['Word', 'a.docx', ['docx', 'doc']], ['Excel', 'a.xlsx', ['xlsx', 'xls', 'csv']], ['Markdown', 'a.md', ['md', 'markdown']],
  ['Văn bản', 'a.txt', ['txt', 'sql']], ['Ảnh', 'a.png', ['png', 'jpg', 'jpeg', 'tif', 'tiff', 'webp', 'bmp']]];
const kindOf = (name: string) => { const e = (name.split('.').pop() || '').toLowerCase(); return KINDS.find(k => k[2].includes(e))?.[0] ?? 'Khác'; };
const PAGE = 48;
type Sort = 'name' | 'type' | 'chunks' | 'new';

type Props = {
  initialFind?: string;
  docs: DocumentInfo[];
  loading?: boolean;
  workspaceId?: WorkspaceId;
  onOpenProfile: (sourceId: string) => void;
  onOpenConsistency: () => void;
  onOpenCompare: (pair?: { old: string; new: string }) => void;
  onAsk: (sourceId: string, name: string, question?: string) => void;
  onUploadFile: (file: File) => Promise<void>;
  onDeleteDocument?: (docId: number) => Promise<void>;
  onImportRemote?: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onRefreshDocs?: () => Promise<void> | void;
  remoteImportEnabled?: boolean;
  inOrg?: boolean;
  orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE';
  terms?: OrgTerms;
};

export const LibraryView: React.FC<Props> = ({ initialFind, docs, loading = false, workspaceId, onOpenProfile, onOpenConsistency, onOpenCompare, onAsk, onUploadFile, onDeleteDocument, onImportRemote, onRefreshDocs, remoteImportEnabled = true, inOrg = false, orgLevel, terms }) => {
  const fileRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const { restoredId, isPending, requestDelete, undoPill } = useUndoDelete<number>(onDeleteDocument);
  const [driveOpen, setDriveOpen] = useState(false);
  const [remoteOpen, setRemoteOpen] = useState(false);
  const [q, setQ] = useState(initialFind ?? '');
  const [type, setType] = useState('');
  const [kind, setKind] = useState('');
  const [grid, setGrid] = useState(() => { try { return localStorage.getItem('oq-lib-view') === 'grid'; } catch { return false; } });
  const { containerRef: flipRef, captureBeforeFlip } = useGridListFlip(grid);
  const [limit, setLimit] = useState(PAGE);
  const [issuesOpen, setIssuesOpen] = useState(false);
  const [opened, setOpened] = useState<DocumentInfo | null>(null);
  const view = (g: boolean) => { captureBeforeFlip(); setGrid(g); try { localStorage.setItem('oq-lib-view', g ? 'grid' : 'list'); } catch { /* trình duyệt chặn lưu: dùng mặc định */ } };
  React.useEffect(() => { setType(''); setKind(''); setQ(initialFind ?? ''); }, [workspaceId]);
  // Word, Excel vừa tải đang được chuyển thành trang ở máy chủ: hỏi lại vài lần tới khi xong
  const waits = useRef(0);
  const pending = docs.some(d => d.file_kind === 'pending');
  React.useEffect(() => {
    if (!pending) { waits.current = 0; return; }
    if (waits.current >= 20) return;
    const t = window.setTimeout(() => { waits.current++; void onRefreshDocs?.(); }, 4000);
    return () => window.clearTimeout(t);
  }, [docs, pending]);
  const [sort, setSort] = useState<Sort>('name');
  React.useEffect(() => { setLimit(PAGE); }, [q, type, kind, sort, workspaceId]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [drag, setDrag] = useState(false);
  // Sức khỏe kho (Đợt 7): số thật từ máy chủ (kiểm tra chất lượng, luật hiệu lực văn bản), không ước tính
  const [health, setHealth] = useState<LibraryQuality | null>(null);
  const [settled, setSettled] = useState<Set<string>>(new Set());
  const [healthError, setHealthError] = useState(false);
  const [healthTry, setHealthTry] = useState(0);
  const [conflicts, setConflicts] = useState<Conflict[]>([]);
  const [validity, setValidity] = useState<Record<string, DocValidity>>({});
  const idsKey = docs.map(d => String(d.id)).join(',');
  React.useEffect(() => {
    if (!docs.length) { setHealth(null); setValidity({}); return; }
    let alive = true;
    setHealth(null); setHealthError(false);
    // tài liệu mà mọi việc đã được đánh dấu xử lý/bỏ qua ở trang Kết quả & công việc
    setSettled(new Set());
    listWorkItems().then(w => { const open = new Set(w.open.filter(i => i.kind !== 'conflict').flatMap(i => i.source_ids)); if (alive) setSettled(new Set(w.handled.flatMap(i => i.source_ids).filter(id => !open.has(id)))); }).catch(() => undefined);
    libraryQuality().then(q => alive && setHealth(q)).catch(() => alive && setHealthError(true));
    documentValidity(docs.slice(0, 60).map(d => String(d.id))).then(r => alive && setValidity(Object.fromEntries(r.documents.map(x => [x.source_id, x])))).catch(() => undefined);
    // mâu thuẫn: chỉ lấy kết quả người dùng đã chạy và lưu (không tự gọi mô hình); không gian tổ chức không lưu báo cáo
    setConflicts([]);
    if (!inOrg) listReports('consistency').then(l => Promise.all(l.slice(0, 5).map(r => getReport(r.report_id).then(x => x.payload))))
      .then(ps => alive && setConflicts(savedConflicts(ps))).catch(() => undefined);
    return () => { alive = false; };
  }, [idsKey, workspaceId, healthTry]);
  const replaced = Object.values(validity).filter(v => v.status === 'REPLACED').length;
  const upload = async (list?: FileList | File[] | null) => {
    const files = Array.from(list ?? []); if (!files.length) return; setUploading(true); setError('');
    const errors: string[] = [];
    for (const f of files) { try { await onUploadFile(f); } catch (err: any) { errors.push(`${f.name}: ${err.message || 'Không tải được tệp.'}`); } }
    if (errors.length) setError(errors.join(' · '));
    setUploading(false);
  };
  const dropProps = {
    onDragOver: (e: React.DragEvent) => { e.preventDefault(); setDrag(true); },
    onDragLeave: () => setDrag(false),
    onDrop: (e: React.DragEvent) => { e.preventDefault(); setDrag(false); void upload(e.dataTransfer.files); },
  };
  const typeOf = (d: DocumentInfo) => edits[String(d.id)] ?? d.doc_type ?? '';
  const counts = useMemo(() => docs.reduce<Record<string, number>>((m, d) => {
    const t = (edits[String(d.id)] ?? d.doc_type) || 'none';
    m[t] = (m[t] || 0) + 1;
    return m;
  }, {}), [docs, edits]);
  const shown = useMemo(() => {
    const k = q.trim().toLowerCase();
    const of = (d: DocumentInfo) => edits[String(d.id)] ?? d.doc_type ?? '';
    const list = docs.filter(d => (!k || d.source_file.toLowerCase().includes(k)) && (!type || (of(d) || 'none') === type) && (!kind || kindOf(d.source_file) === kind));
    const by: Record<Sort, (a: DocumentInfo, b: DocumentInfo) => number> = {
      name: (a, b) => a.source_file.localeCompare(b.source_file, 'vi', { numeric: true }),
      type: (a, b) => (DOC_TYPES[of(a)] ?? 'zz').localeCompare(DOC_TYPES[of(b)] ?? 'zz', 'vi'),
      chunks: (a, b) => (b.page_count || b.chunks_count || 0) - (a.page_count || a.chunks_count || 0),
      new: (a, b) => String(b.created_at ?? '').localeCompare(String(a.created_at ?? '')),
    };
    return [...list].sort(by[sort]);
  }, [docs, q, type, kind, sort, edits]);
  const change = async (d: DocumentInfo, t: string) => {
    setError('');
    try { await setDocType(String(d.id), t); setEdits(m => ({ ...m, [String(d.id)]: t })); }
    catch (e: any) { setError(e.message || 'Không đổi được loại tài liệu.'); }
  };
  // tài liệu cá nhân: luôn là của mình; tài liệu tổ chức: chỉ người tải lên sửa nhãn (khớp backend)
  const canEdit = (d: DocumentInfo) => d.classification === undefined || d.mine === true;

  const h = health && libraryHealth(health, docs.map(d => ({ id: String(d.id), name: d.source_file, failed: d.status === 'failed', typed: Boolean(typeOf(d)) })));
  const list = (h ? troubles(h, docs.map(d => ({ id: String(d.id), name: d.source_file })), conflicts) : []).filter(t => t.act === 'type' || t.bad || !settled.has(t.id));
  const trouble = new Map(list.map(t => [t.id, t]));
  const bad = list.filter(t => t.bad).length;
  const ACT: Record<TroubleAct, string> = { reload: 'Tải bản khác', compare: 'So sánh', conflict: 'Xem mâu thuẫn', profile: 'Xem hồ sơ', type: 'Chọn loại' };
  const act = (t: Trouble) => {
    setIssuesOpen(false);
    if (t.act === 'reload') fileRef.current?.click();
    else if (t.act === 'compare' && t.other) onOpenCompare({ old: t.id, new: t.other });
    else if (t.act === 'conflict') onOpenConsistency();
    else if (t.act === 'type') { setQ(t.name); setKind(''); setType(''); }
    else onOpenProfile(t.id);
  };
  const kinds = docs.reduce<Record<string, number>>((m, d) => { const k = kindOf(d.source_file); m[k] = (m[k] || 0) + 1; return m; }, {});
  const page = shown.slice(0, limit);
  const parts = KINDS.map(([k, icon]) => { const l = docs.filter(d => kindOf(d.source_file) === k); return { k, icon, n: l.length, chunks: l.reduce((a, d) => a + (d.chunks_count || 0), 0), pages: l.every(d => d.page_count) ? l.reduce((a, d) => a + (d.page_count || 0), 0) : 0 }; }).filter(p => p.n).sort((a, b) => b.n - a.n);
  const flags = (d: DocumentInfo) => { const v = validity[String(d.id)]; return <>
    {d.classification && <span className={`lib-cls is-${d.classification.toLowerCase()}`}>{CLS[d.classification] ?? d.classification}</span>}
    {v?.status === 'REPLACED' && <span className="lib-flag is-old" title={v.status_note}>Bản cũ</span>}
    {(v?.replaces.length ?? 0) > 0 && v.status !== 'REPLACED' && <span className="lib-flag is-new" title={`Thay thế ${v.replaces.join(', ')}`}>Bản mới</span>}</>; };
  // tệp cần xem: chỉ một chấm ở góc biểu tượng, rê chuột đọc lý do, bấm mở chi tiết
  const fileIco = (d: DocumentInfo, size: number) => { const t = trouble.get(String(d.id)); return <span className="lx-fi"><FileIcon name={d.source_file} size={size} />
    {t && <button type="button" className={`lx-mark${t.bad ? ' is-bad' : ''}`} title={t.text} aria-label={`${titleOf(d.source_file)}: ${t.text}`} onClick={() => setIssuesOpen(true)} />}</span>; };
  const typeBox = (d: DocumentInfo) => { const t = typeOf(d); return canEdit(d)
    ? <select className="lx-type" aria-label={`Loại tài liệu của ${d.source_file}`} value={t} onChange={e => change(d, e.target.value)}>
        {!t && <option value="">Chưa phân loại</option>}{Object.entries(DOC_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
    : <span>{typeLabel(t)}</span>; };
  const facts = (d: DocumentInfo) => [d.created_at ? new Date(d.created_at).toLocaleDateString('vi-VN') : '', d.owner && !d.mine ? `của ${d.owner}` : ''].filter(Boolean).join(' · ');
  const ask = (d: DocumentInfo) => onAsk(String(d.id), d.source_file);
  const tools = [
    { title: 'Hồ sơ', full: 'Hồ sơ tài liệu', hue: 'lecture', Icon: FileSearch, go: () => onOpenProfile(shown[0] ? String(shown[0].id) : '') },
    { title: 'Mâu thuẫn', full: 'Kiểm tra mâu thuẫn', hue: 'contract', Icon: GitCompareArrows, go: onOpenConsistency },
    { title: 'So sánh', full: 'So sánh phiên bản', hue: 'software_spec', Icon: FileDiff, go: () => onOpenCompare() },
  ];

  const viewable = (d: DocumentInfo) => d.file_kind === 'pdf' || d.file_kind === 'image';
  const more = (d: DocumentInfo) => <Menu label={`Thao tác với ${d.source_file}`} className="lx-ic" align="end" items={[
    { label: viewable(d) ? 'Xem trang' : 'Đọc', icon: <BookOpen size={17} />, onSelect: () => setOpened(d) },
    { label: 'Hồ sơ', icon: <FileSearch size={17} />, onSelect: () => onOpenProfile(String(d.id)) },
    { label: 'Hỏi', icon: <MessageSquare size={17} />, onSelect: () => ask(d) },
    ...(d.file_kind && d.classification !== 'SECRET' ? [{ label: 'Tải tệp gốc', icon: <Download size={17} />, onSelect: () => { Object.assign(document.createElement('a'), { href: sourceFileUrl(String(d.id)), download: d.source_file }).click(); } }] : []),
    ...(onDeleteDocument && d.id != null && d.can_delete !== false ? [{ label: 'Xóa tài liệu', icon: <Trash2 size={17} />, danger: true, onSelect: () => requestDelete({ id: d.id!, name: d.source_file }) }] : []),
  ]}><MoreVertical size={18} /></Menu>;

  return (
    <main className="pg tl tone-overview lib">
      <input ref={fileRef} type="file" hidden multiple accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.sql,.png,.jpg,.jpeg,.tif,.tiff"
        onChange={e => { const fs = Array.from(e.target.files ?? []); e.target.value = ''; void upload(fs); }} />
      <div className="lx-2">
        <div className="lx-main">
          <h1 className="sr">Thư viện tài liệu</h1>
          <label className="lx-find"><span aria-hidden="true"><Search size={18} /></span><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm tài liệu…" aria-label="Tìm theo tên tài liệu" /></label>
          <section aria-label="Thêm tài liệu">
            <div className="lx-top"><h2>Thêm tài liệu</h2><span className="lx-tools" role="group" aria-label="Công cụ">
              {tools.map(({ title, full, hue, Icon, go }) => <button key={title} type="button" className="lx-tool" aria-label={full} title={full} onClick={go}><span className="lx-tile" style={hueOf(hue)} aria-hidden="true"><Icon size={14} /></span>{title}</button>)}</span></div>
            <div className="lx-3">
              <button type="button" className="lx-card lx-src is-main" onClick={() => fileRef.current?.click()} disabled={uploading}><span className="lx-src-i">{uploading ? <i className="spin is-dark" /> : <Upload size={20} />}</span><b>{uploading ? 'Đang nạp…' : 'Tải tệp lên'}</b><small>PDF, Word, Excel, ảnh</small></button>
              {remoteImportEnabled && <button type="button" className="lx-card lx-src" onClick={() => setDriveOpen(true)} disabled={uploading}><span className="lx-src-i"><DriveLogo size={21} /></span><b>Google Drive</b><small>Chọn từ ổ của bạn</small></button>}
              {remoteImportEnabled && onImportRemote && <button type="button" className="lx-card lx-src" onClick={() => setRemoteOpen(true)} disabled={uploading}><span className="lx-src-i"><Globe size={20} /></span><b>Từ đường dẫn</b><small>Trang web, tệp công khai</small></button>}
            </div>
          </section>

          <section className="lx-files" aria-label="Danh sách tài liệu" {...dropProps}>
            <div className="lx-bar">
              <h2>Tài liệu</h2>
              <span className="lx-pills" role="group" aria-label="Lọc theo định dạng">
                <button type="button" className="lx-pill is-all" aria-pressed={!kind && !type} onClick={() => { setKind(''); setType(''); }}>Tất cả</button>
                {KINDS.filter(k => kinds[k[0]]).map(([k, icon]) => <button key={k} type="button" className="lx-pill" title={k} aria-label={k} aria-pressed={kind === k} onClick={() => setKind(kind === k ? '' : k)}><FileIcon name={icon} size={18} /><span>{k}</span></button>)}
              </span>
              <span className="lx-sp" />
              {Object.keys(counts).length > 1 && <select className="lx-sort" value={type} onChange={e => setType(e.target.value)} aria-label="Lọc theo loại tài liệu"><option value="">Mọi loại</option>
                {Object.keys(DOC_TYPES).filter(k => counts[k]).map(k => <option key={k} value={k}>{DOC_TYPES[k]} ({counts[k]})</option>)}{counts.none && <option value="none">Chưa phân loại ({counts.none})</option>}</select>}
              <select className="lx-sort" value={sort} onChange={e => setSort(e.target.value as Sort)} aria-label="Sắp xếp">
                <option value="name">Tên A–Z</option><option value="type">Theo loại</option><option value="chunks">Dài nhất</option>{docs.some(d => d.created_at) && <option value="new">Mới nhất</option>}</select>
              <span className="lx-seg" role="group" aria-label="Cách hiện">
                <button type="button" aria-pressed={!grid} aria-label="Danh sách" title="Danh sách" onClick={() => view(false)}><List size={17} /></button>
                <button type="button" aria-pressed={grid} aria-label="Lưới" title="Lưới" onClick={() => view(true)}><LayoutGrid size={16} /></button></span>
            </div>
            {error && <p className="note is-error" role="alert">{error}</p>}
            <div ref={flipRef} className={`lx-card lx-docs${drag ? ' is-drag' : ''}${grid && shown.length ? ' is-grid' : ''}`}>
            {loading && docs.length === 0 ? <p className="lx-none" role="status"><span className="spin is-dark" /> Đang tải danh sách tài liệu…</p> : docs.length === 0 ? <button type="button" className="lx-drop" onClick={() => fileRef.current?.click()} disabled={uploading}>
                <span aria-hidden="true"><FileIcon name="a.docx" size={42} /><FileIcon name="a.pdf" size={54} /><FileIcon name="a.xlsx" size={42} /></span>
                <b>{uploading ? 'Đang nạp tài liệu…' : 'Kéo thả tài liệu vào đây hoặc bấm để chọn tệp'}</b>
              </button>
              : shown.length === 0 ? <div className="lx-none"><span>Không có tài liệu khớp bộ lọc.</span><button type="button" className="lx-pill is-all" onClick={() => { setQ(''); setKind(''); setType(''); }}>Xóa lọc</button></div>
              : grid ? <ul className="lx-grid">{page.filter(d => !isPending(d.id)).map(d => <li key={String(d.id)} data-flip-doc={String(d.id)} className="lx-it">
                  <header>{fileIco(d, 21)}<b title={d.source_file}>{titleOf(d.source_file)}</b>{more(d)}</header>
                  <div className="lx-view"><button type="button" className="lx-open" aria-label={`Mở ${d.source_file}`} onClick={() => setOpened(d)}><Cover doc={d} type={typeOf(d)} /></button>
                    <button type="button" className="lx-ask" aria-label={`Hỏi về ${d.source_file}`} onClick={() => ask(d)}><MessageSquare size={16} />Hỏi</button></div>
                  <div className="lx-ft">{typeBox(d)}<span title={facts(d)}>{lengthLabel(d)}</span></div>
                  <div className="lx-fl">{flags(d)}</div>
                </li>)}</ul>
              : <><div className={`lx-hd${onDeleteDocument ? ' has-del' : ''}`} aria-hidden="true"><span /><span>Tên</span><span>Loại</span><span className="lx-n">Độ dài</span><span /></div>
                <ul className="lx-list">{page.map(d => {
                  const gone = isPending(d.id);
                  const back = d.id != null && restoredId === d.id;
                  return (
                    <li key={String(d.id)} data-flip-doc={String(d.id)} className={`dw-del-row dw-lx-item${gone ? ' is-gone' : ''}${back ? ' is-back' : ''}`}>
                      <div>
                        <div className="lx-row-grid dw-del-inner">
                          {fileIco(d, 25)}
                          <div className="lx-nm"><button type="button" className="lx-name" title={d.source_file} onClick={() => setOpened(d)}>{titleOf(d.source_file)}</button>{flags(d)}<small>{d.owner && !d.mine ? `của ${d.owner}` : ''}</small></div>
                          <span className="lx-type-w">{typeBox(d)}</span>
                          <span className="lx-n" title={facts(d)}>{lengthLabel(d)}</span>
                          <span className="lx-act">
                            <button type="button" className="lx-ic lx-askr" aria-label={`Hỏi về ${d.source_file}`} title="Hỏi" onClick={() => ask(d)}><MessageSquare size={17} /></button>
                            {onDeleteDocument && d.id != null && d.can_delete !== false && (
                              <DeleteIconButton
                                label={`Xóa ${d.source_file}`}
                                title="Xóa tài liệu (hoàn tác trong 5 giây)"
                                disabled={gone}
                                onClick={e => requestDelete({ id: d.id!, name: d.source_file }, e.detail === 0)}
                              />
                            )}
                            {more(d)}
                          </span>
                        </div>
                      </div>
                    </li>
                  );
                })}</ul></>}
            {shown.length > limit && <button type="button" className="lx-more" onClick={() => setLimit(n => n + PAGE)}>Hiện thêm {Math.min(PAGE, shown.length - limit)} tài liệu</button>}
            </div>
          </section>
        </div>

        <aside className="lx-side" aria-label="Tình trạng kho">
          <section className="lx-health hx2" aria-label="Sức khỏe kho tài liệu">
            <Gauge total={docs.length} warn={list.length - bad} bad={bad} state={!docs.length || h ? 'ready' : healthError ? 'error' : 'wait'}
              groups={{ ok: docs.filter(d => !list.some(t => t.id === String(d.id))).map(d => ({ name: d.source_file })), warn: list.filter(t => !t.bad), bad: list.filter(t => t.bad) }} />
            {docs.length > 0 && (healthError ? <button type="button" className="hx2-go" onClick={() => setHealthTry(n => n + 1)}>Không kiểm tra được. Thử lại</button>
              : !h ? <span className="hx2-pill is-idle" role="status">Đang kiểm tra…</span>
              : !list.length && <p className="lx-fine" role="status"><CheckCircle2 size={18} />Mọi tài liệu đều dùng tốt</p>)}
          </section>
          {parts.length > 0 && <section className="lx-parts" aria-label="Trong kho"><h2>Trong kho</h2>
            <ul>{parts.slice(0, list.length ? 4 : 3).map(p => <li key={p.k}><button type="button" aria-pressed={kind === p.k} onClick={() => setKind(kind === p.k ? '' : p.k)}><span className="lx-dot" aria-hidden="true"><FileIcon name={p.icon} size={21} /></span><span>{p.k}<small>{p.n} tệp</small></span><b>{(p.pages || p.chunks).toLocaleString('vi-VN')} {p.pages ? 'trang' : 'đoạn'}</b></button></li>)}</ul></section>}
          {list.length > 0 && <section className="lx-todo" aria-label="Tài liệu cần xem">
            <header><h2>Cần xem</h2><button type="button" onClick={() => setIssuesOpen(true)}>{list.length > (parts.length > 2 ? 2 : 3) ? `Tất cả ${list.length}` : 'Chi tiết'}<ChevronRight size={15} /></button></header>
            <ul>{list.slice(0, parts.length > 2 ? 2 : 3).map(t => <li key={t.id}><button type="button" onClick={() => onOpenProfile(t.id)}><FileIcon name={t.name} size={24} /><span><b>{titleOf(t.name)}</b><small>{t.text}</small></span></button></li>)}</ul>
          </section>}
          {!list.length && <div className="lx-cta">
            <span className="lx-cta-i" aria-hidden="true"><FileIcon name="a.docx" size={34} /><FileIcon name="a.pdf" size={46} /><FileIcon name="a.xlsx" size={34} /><i><MessageSquare size={17} /></i></span>
            <b>{docs.length ? 'Hỏi cả kho tài liệu' : 'Kho đang trống'}</b><small>{docs.length ? 'Câu trả lời kèm nguồn trích dẫn' : 'Thêm tệp đầu tiên để bắt đầu hỏi'}</small>
            <button type="button" onClick={() => docs.length ? window.dispatchEvent(new CustomEvent('oq-go', { detail: 'orchestration' })) : fileRef.current?.click()}>{docs.length ? 'Đặt câu hỏi' : 'Tải tệp lên'}</button>
          </div>}
        </aside>
      </div>

      {opened && (viewable(opened) ? <PageViewer sourceId={String(opened.id)} onClose={() => setOpened(null)} onAsk={t => { const d = opened; setOpened(null); onAsk(String(d.id), d.source_file, t); }} />
        : <DocumentReader sourceId={String(opened.id)} sourceName={opened.source_file} onClose={() => setOpened(null)} />)}
      {issuesOpen && h && createPortal(<StudioModal labelId="lx-issues" title="Tài liệu cần xem" subtitle={`${list.length} trong ${docs.length} tài liệu`} icon={<AlertTriangle size={18} />} onClose={() => setIssuesOpen(false)}>
        <div className="lx-issues"><ul>
          {list.map(t => <li key={t.id}><FileIcon name={t.name} size={28} /><span><b title={t.name}>{titleOf(t.name)}</b><small><i className={t.bad ? 'is-bad' : ''} aria-hidden="true" />{t.text}</small></span>
            <button type="button" onClick={() => act(t)}>{ACT[t.act]}</button></li>)}</ul>
          {h.template > 0 && <p>{h.template} tài liệu cùng mẫu với tài liệu khác nhưng khác số liệu. Không phải bản trùng, hãy giữ cả.</p>}
          {h.short > 0 && <p>{h.short} tài liệu ngắn (dưới 150 từ). Dùng bình thường, không cần sửa.</p>}
        </div></StudioModal>, document.querySelector('.st-app') ?? document.body)}
      <GoogleDriveModal
        open={driveOpen}
        onClose={() => setDriveOpen(false)}
        workspaceId={workspaceId}
        onImported={async () => { await onRefreshDocs?.(); }}
        onUploadFile={onUploadFile}
        onImportUrl={onImportRemote}
        onOpenUrlImport={onImportRemote ? () => setRemoteOpen(true) : undefined}
        inOrg={inOrg}
        orgLevel={orgLevel}
        terms={terms}
      />
      {onImportRemote && (
        <RemoteImportModal
          open={remoteOpen}
          onClose={() => setRemoteOpen(false)}
          onImport={onImportRemote}
          onOpenGoogleDrive={() => setDriveOpen(true)}
          inOrg={inOrg}
          workspaceId={workspaceId}
          orgLevel={orgLevel}
          terms={terms}
        />
      )}
      {undoPill}
    </main>
  );
};
