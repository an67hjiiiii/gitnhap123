import { FileIcon } from './FileIcon';
import React, { useRef, useState, useMemo, useEffect } from 'react';
import { Plus, MoreHorizontal, Search, Zap, Trash2, Eye, Database, Lock, UploadCloud, Globe, UsersRound, ShieldCheck, ShieldAlert, FilePen, ChevronDown, Check } from 'lucide-react';
import { DocumentInfo, User } from '../types';
import { useDismiss } from './Header';
import { ClassBadge } from './OrgView';
import { DeleteIconButton, useUndoDelete } from './DocumentDeleteUndo';
import { SidebarKnowledgeDropzone, SidebarUploadAnim } from './ux/SidebarKnowledgeDropzone';
import { Classification, MemberLevel, OrgAudience, OrgTerms, SCOPE_ORDER, SETTABLE, classChoices, getAudience, orgTerms, scopeTitle } from '../services/api';
import { useLive } from '../services/live';

const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

const SCOPE_ICON: Record<Classification, React.ElementType> = { COMPANY: Globe, DEPARTMENT: UsersRound, RESTRICTED: ShieldCheck, SECRET: ShieldAlert, PRIVATE: FilePen };

interface LeftPanelProps {
  documents: DocumentInfo[];
  onUpload: (file: File, publish?: { classification: Classification }) => Promise<void>;
  onClear: () => Promise<void>;
  onInspectDocument?: (doc: DocumentInfo) => void;
  onOpenPlayground?: () => void;
  onDeleteDocument?: (docId: number) => Promise<void>;
  isUploading: boolean;
  totalChunks: number;
  user?: User | null;
  isMobileDrawerOpen?: boolean;
  onCloseMobileDrawer?: () => void;
  /** cấp bậc trong không gian tổ chức đang mở; có thì phải chọn mức mật trước khi tải */
  orgLevel?: MemberLevel;
  /** tên gọi theo lĩnh vực của không gian tổ chức đang mở (chỉ hiển thị) */
  terms?: OrgTerms;
  /** bộ lọc Dữ liệu/API/Bảo mật chỉ có nghĩa với không gian ngành Phần mềm */
  softwareFilter?: boolean;
  /** mã không gian tổ chức đang mở, để đếm số người xem được ở từng phạm vi */
  spaceId?: string;
}

type Domain = 'all' | 'database' | 'api' | 'security';
const DOMAIN_LABEL: Record<Domain, string> = { all: 'Tất cả', database: 'Dữ liệu', api: 'API', security: 'Bảo mật' };

// Suy ra miền chính của tài liệu từ tên tệp và nhãn (giữ quy tắc cũ).
function domainOf(doc: DocumentInfo): Exclude<Domain, 'all'> | null {
  // Bỏ dấu và dấu nối để tên tiếng Việt ("Thiết kế CSDL", "chinh_sach_bao_mat") cũng nhận ra được.
  const fn = ' ' + doc.source_file.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/[^a-z0-9]+/g, ' ') + ' ';
  const tags = doc.domain_tags.map(t => t.toLowerCase());
  if (/ (api|endpoint|webhook) /.test(fn)) return 'api';
  if (/ (schema|sql|ledger|db|database|csdl)| co so du lieu /.test(fn)) return 'database';
  if (/ (security|auth|policy)| bao mat | phan quyen | xac thuc /.test(fn)) return 'security';
  if (tags.some(t => t.includes('api'))) return 'api';
  if (tags.some(t => t.includes('database') || t.includes('csdl'))) return 'database';
  if (tags.some(t => t.includes('security') || t.includes('bảo mật'))) return 'security';
  return null;
}


// Kho tri thức hiển thị như một mục trong thanh bên.
export const LeftPanel: React.FC<LeftPanelProps> = ({
  documents, onUpload, onClear, onInspectDocument, onOpenPlayground, onDeleteDocument, isUploading, totalChunks, user, orgLevel, terms, spaceId, softwareFilter = true,
}) => {
  // Mỗi người chỉ thấy và xóa được tài liệu của chính mình (máy chủ kiểm tra quyền sở hữu).
  const canDelete = !!user;
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);
  const dragDepthRef = useRef(0);
  const [uploadAnim, setUploadAnim] = useState<SidebarUploadAnim | null>(null);
  const animIdRef = useRef(0);
  const rafRef = useRef(0);
  const timersRef = useRef<number[]>([]);
  const mountedRef = useRef(true);
  const uploadBusyRef = useRef(false);
  const wasEmptyUploadRef = useRef(false);
  const [status, setStatus] = useState<{ text: string; tone: 'info' | 'ok' | 'error' } | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [domain, setDomain] = useState<Domain>('all');
  const { restoredId, isPending, requestDelete, undoPill } = useUndoDelete<number>(onDeleteDocument);
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = React.useCallback(() => setMenuOpen(false), []);
  const menuRef = useDismiss(menuOpen, closeMenu);
  // mức mật chọn TRƯỚC khi tải: tài liệu Mật không bao giờ hiện cho phòng ban dù một khoảnh khắc
  const t = terms ?? orgTerms();
  const levels = orgLevel ? classChoices(t, SETTABLE[orgLevel]).sort((a, b) => SCOPE_ORDER.indexOf(a) - SCOPE_ORDER.indexOf(b)) : [];
  const [aud, setAud] = useState<OrgAudience | null>(null);
  // đếm lại khi đổi không gian hoặc số tài liệu đổi (thường đi kèm thành viên, đơn vị thay đổi)
  React.useEffect(() => { setAud(null); if (spaceId) getAudience(spaceId).then(setAud).catch(() => setAud(null)); }, [spaceId, documents.length]);
  useLive(() => { if (spaceId) getAudience(spaceId).then(setAud).catch(() => undefined); });
  const blocked = (c: Classification) => aud?.counts[c] === null;
  const [scopeOpen, setScopeOpen] = useState(false);
  const [scopeDrop, setScopeDrop] = useState({ up: false, max: 360 });  // hướng mở và chiều cao theo chỗ trống trên màn hình
  const closeScope = React.useCallback(() => setScopeOpen(false), []);
  const scopeRef = useDismiss(scopeOpen, closeScope);  // mức cần đơn vị mà bạn không thuộc đơn vị nào
  const safeDefault = orgLevel === 'EXECUTIVE' && levels.includes('COMPANY') ? 'COMPANY' : 'DEPARTMENT';
  const [level, setLevel] = useState<Classification>(safeDefault);
  // đổi không gian (cấp bậc khác) thì về mặc định an toàn: Ban giám đốc thường không thuộc phòng nên mặc định Toàn công ty
  React.useEffect(() => { if (orgLevel) setLevel(safeDefault); }, [orgLevel, safeDefault]);
  React.useEffect(() => { if (blocked(level)) setLevel(levels.find(c => !blocked(c)) ?? 'PRIVATE'); }, [aud]);

  // mở/thu kho trong thanh bên; nhớ theo trình duyệt (chỉ là tiện ích, lỗi bộ nhớ thì mặc định thu gọn)
  const [open, setOpen] = useState(() => { try { return localStorage.getItem('studio-kb-open') === '1'; } catch { return false; } });
  const toggle = (v: boolean) => { setOpen(v); try { localStorage.setItem('studio-kb-open', v ? '1' : '0'); } catch { /* bỏ qua */ } };

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelAnimationFrame(rafRef.current);
      timersRef.current.forEach(t => clearTimeout(t));
      timersRef.current = [];
    };
  }, []);

  const sleep = (ms: number) =>
    new Promise<void>(resolve => {
      const id = window.setTimeout(() => {
        timersRef.current = timersRef.current.filter(x => x !== id);
        resolve();
      }, ms);
      timersRef.current.push(id);
    });

  const isReducedMotion = () =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
    Boolean(document.querySelector('.st-app[data-motion="reduced"]'));

  const animateProgress = (
    id: number,
    from: number,
    to: number,
    durationMs: number,
    delayMs: number,
    easing: (t: number) => number,
    onSample: (val: number) => void,
  ) => {
    cancelAnimationFrame(rafRef.current);
    const startAt = performance.now() + delayMs;
    const step = (now: number) => {
      if (!mountedRef.current) return;
      const t = durationMs <= 0 ? 1 : Math.max(0, Math.min(1, (now - startAt) / durationMs));
      const val = from + (to - from) * easing(t);
      onSample(val);
      setUploadAnim(prev => (prev && prev.id === id ? { ...prev, progress: val } : prev));
      if (t < 1) rafRef.current = requestAnimationFrame(step);
    };
    rafRef.current = requestAnimationFrame(step);
  };

  // nhiều tệp: nạp lần lượt (Ollama nhúng từng tệp), tệp lỗi không chặn tệp sau
  const processFiles = async (list: FileList | File[]) => {
    const files = Array.from(list);
    if (!files.length || uploadBusyRef.current) return;
    uploadBusyRef.current = true;
    if (!open) toggle(true);
    wasEmptyUploadRef.current = documents.length === 0;
    setStatus(null);
    const rm = isReducedMotion();
    const errors: string[] = [];

    try {
      for (const [i, file] of files.entries()) {
        if (!mountedRef.current) break;
        const id = ++animIdRef.current;
        const isLast = i === files.length - 1;
        const batchLabel = files.length > 1 ? `${i + 1}/${files.length}` : undefined;
        let currentPct = 0;

        setUploadAnim({
          id,
          fileName: file.name,
          fileSize: file.size,
          phase: 'uploading',
          progress: 0,
          batchLabel,
        });

        if (file.size > MAX_UPLOAD_BYTES) {
          animateProgress(id, 0, 18, rm ? 120 : 420, 0, t => 1 - Math.pow(1 - t, 2), v => { currentPct = v; });
          await sleep(rm ? 140 : 460);
          cancelAnimationFrame(rafRef.current);
          if (!mountedRef.current) break;
          setUploadAnim(prev => (prev && prev.id === id ? { ...prev, phase: 'error', progress: 18, errorText: 'Vượt quá 20 MB' } : prev));
          errors.push(`${file.name}: Tệp vượt quá 20 MB.`);
          await sleep(isLast ? (rm ? 700 : 1500) : (rm ? 400 : 950));
          if (isLast && mountedRef.current) {
            setUploadAnim(prev => (prev && prev.id === id ? { ...prev, phase: 'exiting' } : prev));
            await sleep(rm ? 80 : 320);
          }
          continue;
        }

        const startedAt = performance.now();
        animateProgress(
          id,
          0,
          88,
          rm ? 250 : 1200,
          rm ? 0 : 380,
          t => 1 - Math.pow(1 - t, 2.2),
          v => { currentPct = v; },
        );

        let uploadErr: string | null = null;
        try {
          await onUpload(file, orgLevel ? { classification: level } : undefined);
        } catch (err: any) {
          uploadErr = err?.message || 'Lỗi tải tệp';
        }

        const minMs = rm ? 180 : 750;
        const waitMore = Math.max(0, minMs - (performance.now() - startedAt));
        if (waitMore > 0) await sleep(waitMore);
        cancelAnimationFrame(rafRef.current);
        if (!mountedRef.current) break;

        if (uploadErr) {
          const shortErr = uploadErr.length > 44 ? 'Không thể nạp tệp' : uploadErr;
          errors.push(`${file.name}: ${uploadErr}`);
          setUploadAnim(prev => (prev && prev.id === id ? { ...prev, phase: 'error', errorText: shortErr } : prev));
          await sleep(isLast ? (rm ? 700 : 1500) : (rm ? 400 : 950));
        } else {
          const finishMs = rm ? 80 : 240;
          animateProgress(id, currentPct, 100, finishMs, 0, t => 1 - Math.pow(1 - t, 3), v => { currentPct = v; });
          await sleep(finishMs + 20);
          cancelAnimationFrame(rafRef.current);
          if (!mountedRef.current) break;
          setUploadAnim(prev => (prev && prev.id === id ? { ...prev, phase: 'done', progress: 100 } : prev));
          await sleep(isLast ? (rm ? 650 : 1250) : (rm ? 320 : 650));
        }

        if (isLast && mountedRef.current) {
          setUploadAnim(prev => (prev && prev.id === id ? { ...prev, phase: 'exiting' } : prev));
          await sleep(rm ? 80 : 320);
        }
      }
    } finally {
      cancelAnimationFrame(rafRef.current);
      uploadBusyRef.current = false;
      wasEmptyUploadRef.current = false;
      if (mountedRef.current) {
        setUploadAnim(null);
        if (errors.length) {
          const ok = files.length - errors.length;
          setStatus({
            text: `${ok ? `Đã thêm ${ok}/${files.length} tệp. ` : ''}Lỗi: ${errors.join('; ')}`,
            tone: 'error',
          });
          const tid = window.setTimeout(() => {
            if (mountedRef.current) setStatus(null);
          }, 6000);
          timersRef.current.push(tid);
        }
      }
    }
  };

  const onDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter') {
      dragDepthRef.current += 1;
      if (!uploadBusyRef.current) setDragActive(true);
    } else if (e.type === 'dragover') {
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      if (!uploadBusyRef.current && !dragActive) setDragActive(true);
    } else if (e.type === 'dragleave') {
      dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
      if (dragDepthRef.current === 0 || !e.currentTarget.contains(e.relatedTarget as Node)) {
        dragDepthRef.current = 0;
        setDragActive(false);
      }
    }
  };
  const onDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragDepthRef.current = 0;
    setDragActive(false);
    if (e.dataTransfer.files?.length) await processFiles(e.dataTransfer.files);
  };
  const failed = documents.filter(d => d.status === 'failed').length;
  const busy = documents.filter(d => d.status === 'processing').length;
  const ready = documents.length - failed - busy;
  const state = isUploading || status?.tone === 'info' ? { tone: 'warn', text: 'Đang nạp tài liệu…' }
    : failed ? { tone: 'bad', text: `${failed} tệp lỗi xử lý` }
    : busy ? { tone: 'warn', text: `Đang xử lý ${busy} tệp` }
    : documents.length ? { tone: 'ok', text: 'Sẵn sàng truy xuất' } : { tone: 'idle', text: 'Chưa có tài liệu' };
  const upload = <button id="knowledge-upload-dropzone" className="icon-btn is-sm" disabled={isUploading || uploadAnim !== null} onClick={() => fileInputRef.current?.click()} aria-label="Tải lên tài liệu" title="Thêm tài liệu (PDF, Word, Excel, CSV, Markdown, TXT, SQL)"><Plus size={16} /></button>;
  const fileInput = <input ref={fileInputRef} type="file" accept=".pdf,.docx,.xlsx,.csv,.md,.markdown,.sql,.txt,.png,.jpg,.jpeg,.tif,.tiff" multiple hidden onChange={async e => { const fs = Array.from(e.target.files ?? []); e.target.value = ''; if (fs.length) await processFiles(fs); }} />;

  const docs = useMemo(() => documents.filter(doc =>
    (!softwareFilter || domain === 'all' || domainOf(doc) === domain || doc.domain_tags.some(t => t.toLowerCase().includes(domain))) &&
    doc.source_file.toLocaleLowerCase('vi').includes(searchTerm.trim().toLocaleLowerCase('vi'))
  ), [documents, domain, searchTerm]);

  if (!open) return (
    <>
      <div className={`kb is-folded${dragActive ? ' is-drag' : ''}`} onDragEnter={onDrag} onDragOver={onDrag} onDragLeave={onDrag} onDrop={onDrop}>
        {fileInput}
        <div className="kb-sum">
          <button type="button" className="kb-sum-main" onClick={() => toggle(true)} aria-expanded="false" title="Mở danh sách tài liệu">
            <span className="sb-ico" data-tone="kb" aria-hidden="true"><Database size={16} strokeWidth={2} /></span>
            <span className="kb-sum-t"><b>Kho tri thức</b><small>{documents.length} tài liệu · {totalChunks} đoạn</small></span>
            <span className="kb-bar" role="progressbar" aria-label="Tài liệu đã lập chỉ mục" aria-valuemin={0} aria-valuemax={documents.length} aria-valuenow={ready}>
              <i style={{ width: documents.length ? `${(ready / documents.length) * 100}%` : '0%' }} /></span>
            <span className={`kb-state is-${state.tone}`} role="status"><i aria-hidden="true" />{state.text}
              {documents.length > 0 && <em title="Đã lập chỉ mục / tổng số">{ready}/{documents.length}</em>}
              <ChevronDown size={15} className="kb-caret" aria-hidden="true" /></span>
          </button>
          {upload}
        </div>
        {status?.tone === 'error' && <p className="kb-status is-error" role="status">{status.text}</p>}
        {dragActive && <div className="kb-drop" aria-hidden="true"><UploadCloud size={22} />Thả tệp để thêm vào kho</div>}
      </div>
      {undoPill}
    </>
  );

  const showEmptyDropzone = documents.length === 0 || (wasEmptyUploadRef.current && uploadAnim !== null);

  return (
    <div className={`kb${dragActive ? ' is-drag' : ''}`} onDragEnter={onDrag} onDragOver={onDrag} onDragLeave={onDrag} onDrop={onDrop}>
      {fileInput}
      <div className="kb-head">
        <button type="button" className="kb-toggle" onClick={() => toggle(false)} aria-expanded="true" title="Thu gọn kho tri thức">
          <ChevronDown size={15} className="kb-caret" aria-hidden="true" />
          <span className="kb-title">Kho tri thức</span>
          <span className="kb-count" title={`${totalChunks} phân đoạn`}>{documents.length}</span>
        </button>
        {upload}
        <div className="sb-pop" ref={menuRef}>
          <button className="icon-btn is-sm" onClick={() => setMenuOpen(!menuOpen)} aria-label="Thêm thao tác với kho tri thức" aria-expanded={menuOpen} aria-haspopup="menu"><MoreHorizontal size={16} /></button>
          {menuOpen && (
            <div className="pop is-right" role="menu">
              {onOpenPlayground && <button role="menuitem" className="pop-item" onClick={() => { setMenuOpen(false); onOpenPlayground(); }}><Zap size={15} />Thử truy xuất</button>}
              {documents.length > 0 && (canDelete
                ? <button role="menuitem" className="pop-item is-danger" onClick={() => { setMenuOpen(false); void onClear(); }}><Trash2 size={15} />Xóa toàn bộ tài liệu</button>
                : <span className="pop-item is-off" title="Chỉ Trưởng nhóm hoặc Quản trị viên được xóa"><Lock size={15} />Xóa toàn bộ (không có quyền)</span>)}
            </div>
          )}
        </div>
      </div>

      {orgLevel && (() => { const Cur = SCOPE_ICON[level]; const n = aud?.counts[level];
        return <div className={`og-scope${scopeOpen ? ' is-open' : ''}`} ref={scopeRef}>
          <span className="og-scope-label" id="og-scope-label">Tài liệu tải lên sẽ hiện với</span>
          <button type="button" className={`og-scope-cur is-${level.toLowerCase()}`} aria-haspopup="listbox" aria-expanded={scopeOpen} aria-labelledby="og-scope-label og-scope-cur" id="og-scope-cur"
            onClick={e => {
              const r = e.currentTarget.getBoundingClientRect(), below = innerHeight - r.bottom - 16, above = r.top - 48;
              const up = below < 300 && above > below;
              setScopeDrop({ up, max: Math.max(140, up ? above : below) }); setScopeOpen(v => !v);
            }}>
            <span className="og-scope-ico" aria-hidden="true"><Cur size={15} /></span>
            <span className="og-scope-txt"><b>{scopeTitle(t, level, aud?.unit_name)}</b>
              <small>{level === 'PRIVATE' ? 'Bản nháp, công bố sau' : typeof n === 'number' ? `${n} người xem được` : t.cls[level]}</small></span>
            <ChevronDown size={15} className="og-scope-caret" aria-hidden="true" />
          </button>
          {scopeOpen && <div className={`og-scope-list${scopeDrop.up ? ' is-up' : ''}`} style={{ maxHeight: scopeDrop.max }} role="listbox" aria-labelledby="og-scope-label">
            {levels.map(c => { const Icon = SCOPE_ICON[c]; const k = aud?.counts[c]; const off = blocked(c);
              return <button key={c} type="button" role="option" aria-selected={level === c} disabled={off}
                className={`og-scope-opt is-${c.toLowerCase()}${level === c ? ' is-on' : ''}`} onClick={() => { setLevel(c); setScopeOpen(false); }}>
                <span className="og-scope-ico" aria-hidden="true"><Icon size={15} /></span>
                <span className="og-scope-txt"><b>{scopeTitle(t, c, aud?.unit_name)}</b>
                  <small>{off ? `Cần thuộc một ${t.unit} để chọn mức này`
                    : c === 'PRIVATE' ? 'Bản nháp, công bố sau'
                    : typeof k === 'number' ? `${k} người xem được · ${t.cls[c]}` : t.cls[c]}</small></span>
                {level === c && <Check size={15} className="og-scope-check" aria-hidden="true" />}
              </button>; })}
          </div>}
        </div>; })()}

      {!showEmptyDropzone && documents.length > 0 && <>
        <label className="kb-search"><Search size={14} /><span className="sr">Tìm trong tài liệu</span>
          <input id="knowledge-search" type="search" value={searchTerm} onChange={e => setSearchTerm(e.target.value)} placeholder="Tìm tài liệu" />
        </label>
        {softwareFilter && <div className="kb-filter" role="group" aria-label="Lọc theo chuyên môn">
          {(Object.keys(DOMAIN_LABEL) as Domain[]).map(d => <button key={d} aria-pressed={domain === d} className={domain === d ? 'is-on' : ''} onClick={() => setDomain(d)}>{DOMAIN_LABEL[d]}</button>)}
        </div>}
      </>}

      {(status || (isUploading && !uploadAnim)) && !uploadAnim && <p className={`kb-status is-${status?.tone ?? 'info'}`} role="status">{status?.text ?? 'Đang trích xuất vector…'}</p>}

      <div className="kb-list" role="region" aria-label="Danh sách tài liệu trong kho" tabIndex={0}>
        {showEmptyDropzone ? (
          <SidebarKnowledgeDropzone
            mode="empty"
            isDrag={dragActive}
            upload={uploadAnim}
            onPickFiles={() => fileInputRef.current?.click()}
            disabled={isUploading || uploadAnim !== null}
          />
        ) : docs.length === 0 ? <p className="kb-none">Không có tài liệu khớp.</p> : docs.map((doc, idx) => {
          const gone = isPending(doc.id);
          const back = doc.id != null && restoredId === doc.id;
          return (
            <div key={doc.id || idx} className={`dw-del-row${gone ? ' is-gone' : ''}${back ? ' is-back' : ''}`}>
              <div>
                <div className="kb-row dw-del-inner" title={doc.owner ? `${doc.source_file}\nTải lên bởi: ${doc.mine ? 'bạn' : doc.owner}` : doc.source_file}>
                  <span className="kb-ic is-file"><FileIcon name={doc.source_file} size={24} /></span>
                  <span className="kb-doc-text">
                    {onInspectDocument ? <button type="button" className="kb-name kb-doc-open" onClick={() => onInspectDocument(doc)}>{doc.source_file}</button>
                      : <span className="kb-name">{doc.source_file}</span>}
                    {doc.classification && <ClassBadge value={doc.classification} terms={t} />}
                  </span>
                  <span className="kb-meta">{doc.status === 'processing' ? <i className="dot is-warn" title="Đang xử lý" /> : doc.status === 'failed' ? <i className="dot is-bad" title="Lỗi xử lý" /> : doc.chunks_count}</span>
                  <span className="kb-acts">
                    {onInspectDocument && <button onClick={() => onInspectDocument(doc)} aria-label={`Xem phân đoạn của ${doc.source_file}`} title="Xem phân đoạn"><Eye size={14} /></button>}
                    {onDeleteDocument && doc.id != null && canDelete && doc.can_delete !== false && (
                      <DeleteIconButton
                        label={`Xóa ${doc.source_file}`}
                        title="Xóa tài liệu (hoàn tác trong 5 giây)"
                        disabled={gone}
                        onClick={e => requestDelete({ id: doc.id!, name: doc.source_file }, e.detail === 0)}
                      />
                    )}
                  </span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      {!showEmptyDropzone && (dragActive || uploadAnim !== null) && (
        <SidebarKnowledgeDropzone
          mode="overlay"
          isDrag={dragActive}
          upload={uploadAnim}
          onPickFiles={() => fileInputRef.current?.click()}
          disabled={isUploading || uploadAnim !== null}
        />
      )}
      {undoPill}
    </div>
  );
};
