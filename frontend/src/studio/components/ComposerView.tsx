// Trang Soạn thảo AI (dựng lại 30/11): chọn loại → điền đề bài trên tờ giấy sống → viết, sửa, kiểm chứng, xuất.
// Mọi trạng thái căn cứ do máy chủ kiểm; sửa tay thì mất nhãn "Đủ căn cứ" cho tới khi kiểm lại. Bài tự lưu (không gian cá nhân).
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity, ArrowDown, ArrowLeft, ArrowRight, ArrowUp, CalendarRange, ChartColumn, Check, CheckCircle2, ChevronDown, BriefcaseBusiness, ClipboardCheck, FileSignature, FolderOpen, Copy, Download, FileText, Gavel, GraduationCap, HardDrive, History,
  Layers, Lightbulb, ListOrdered, Mail, Maximize2, Megaphone, MessageCircleQuestion, Minimize2, PenLine, Pencil, Plus, Stamp, Users,
  Printer, RotateCcw, Search, Sparkles, Square, Table2, Trash2, Type, Undo2, Upload, Wand2, X,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import {
  addComposerSection, checkComposerSection, ComposerMatch, ComposerNotes, exportPdf, savedHere, Classification, ComposerLength, ComposerOutlineSection, ComposerRewriteMode, ComposerSourceRef, ComposerTemplate,
  ComposerTemplateId, ComposerToneId, deleteReport, exportDocx, getChunk, getComposerTemplates, getReport, listReports, OrgTerms, pickComposerSources, rewriteComposerSection,
  rewriteComposerText, SavedReport, saveReport, streamComposerGenerate, suggestComposerOutline, updateReport, WorkspaceId,
} from '../services/api';
import type { DocumentInfo } from '../types';
import { ACADEMIC_KIND_LABEL, DOC_KIND_LABEL, loadDocTemplate, saveDocTemplate } from '../utils/docTemplate';
import { Markdown } from '../utils/markdown';
import { canView, lengthLabel, pageOf, partLabel } from '../utils/pages';
import { serverDate } from '../utils/time';
import { mdToHtml, printPdf, saveBlob } from './analysis/exporters';
import { download } from './analysis/shared';
import { EvidencePanel, FitPanel, markOnPaper, OpenSourceLabel, QuotedText } from './composer/Evidence';
import { HistoryModal } from './composer/History';
import { langOf, letterHtml, LetterHead, LetterTail } from './composer/LetterFrame';
import { DocumentReader } from './DocumentReader';
import { PageViewer } from './library/PageViewer';
import { bodyMarkdown, byId, cleanTitle, DraftThumb, GROUPS, inferTemplate, LENGTHS, PaperHead, refsOf, Sec, slug, STATUS, toMarkdown, TONES, Version, words } from './composer/parts';
import { FileIcon } from './FileIcon';
import { GoogleDriveModal } from './GoogleDriveModal';
import { hue } from './library/LibraryParts';
import { RemoteImportModal } from './RemoteImportModal';
import { StudioModal } from './StudioModal';
import { DiffHunkReview } from './ux/DiffHunkReview';
import { InlineTitleEdit } from './ux/InlineTitleEdit';
import { studioToast } from './ux/StudioToast';
import '../styles/library-2026.css';
import '../styles/composer.css';
import '../styles/composer-studio.css';

interface Props {
  docs: DocumentInfo[]; workspaceId?: WorkspaceId; initialReportId?: string | null; onClearInitialReport?: () => void;
  onUploadFile: (file: File) => Promise<string | undefined>;
  onImportRemote?: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onRefreshDocs?: () => Promise<void> | void; remoteImportEnabled?: boolean; inOrg?: boolean; orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE'; terms?: OrgTerms;
}
type Stage = 'home' | 'paper';
const TYPE_ICON: Record<string, [LucideIcon, string]> = {
  report: [ChartColumn, 'blue'], announcement: [Megaphone, 'blue'], official_letter: [Stamp, 'blue'], decision: [Gavel, 'blue'], minutes: [Users, 'blue'],
  plan: [CalendarRange, 'teal'], email: [Mail, 'teal'], application: [BriefcaseBusiness, 'teal'], petition: [FileSignature, 'teal'], proposal: [Lightbulb, 'teal'], progress: [Activity, 'teal'],
  briefing: [Layers, 'violet'], guide: [ListOrdered, 'violet'], faq: [MessageCircleQuestion, 'violet'], lesson: [GraduationCap, 'violet'],
  comparison: [Table2, 'orange'], compliance: [ClipboardCheck, 'orange'], custom: [PenLine, 'slate'],
};
const MAX_SOURCES = 40;
const PERSONAL: string[] = ['application', 'petition'];
const ASK_HINT: Record<string, string> = {
  application: 'Ví dụ: viết thư xin thực tập dựa trên CV của em và tin tuyển dụng này',
  petition: 'Ví dụ: đơn xin thực tập dựa trên CV và giới thiệu công ty; hoặc đơn xin nghỉ phép ngày 20/12 vì việc gia đình',
  email: 'Ví dụ: email nhắc đối tác ký lại hợp đồng trước ngày 30',
};
const nid = () => `sec_${Math.random().toString(36).slice(2, 10)}`;
const blank = (id: string, title: string, guidance: string, agent_id: string, error: string): Sec => ({
  section_id: id, title, guidance, agent_id, agent_name: '', agent_title_vi: '', content: '', status: 'FAILED', citations: [], sources: [], missing_info: [], warnings: [],
  unsupported_numbers: [], unsupported_articles: [], evidence_chunks: 0, latency_ms: 0, total_tokens: 0, error,
});
const when = (iso: string) => serverDate(iso).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' });

export const ComposerView: React.FC<Props> = ({ docs, workspaceId, initialReportId, onClearInitialReport, onUploadFile, onImportRemote, onRefreshDocs, remoteImportEnabled = true, inOrg = false, orgLevel, terms }) => {
  const [templates, setTemplates] = useState<ComposerTemplate[]>([]);
  const [stage, setStage] = useState<Stage>('home');
  const [lib, setLib] = useState<'type' | 'draft'>('type');
  const [old, setOld] = useState(false); // máy chủ bản cũ: danh sách loại thiếu nhóm và ô điền
  const touchedType = useRef(false), touchedPlan = useRef(false);
  const [tpl, setTpl] = useState<ComposerTemplateId>('report');
  const [instruction, setInstruction] = useState('');
  const [details, setDetails] = useState<Record<string, string>>({});
  const [tone, setTone] = useState<ComposerToneId>('formal');
  const [len, setLen] = useState<ComposerLength>('standard');
  const [outline, setOutline] = useState<ComposerOutlineSection[]>([]);
  const [outlining, setOutlining] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [auto, setAuto] = useState(true); // nguồn do hệ thống tự chọn theo yêu cầu; bấm chọn tay thì tắt
  const [picking, setPicking] = useState(false);
  const [srcOpen, setSrcOpen] = useState(false);
  const [q, setQ] = useState('');

  const [title, setTitle] = useState('');
  const [secs, setSecs] = useState<Sec[]>([]);
  const [versions, setVersions] = useState<Version[]>([]);
  const [live, setLive] = useState<{ i: number; total: number; text: string; agent?: string } | null>(null);
  const [gen, setGen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null); // mục đang viết lại / kiểm lại
  const [edit, setEdit] = useState<{ id: string; text: string } | null>(null);
  const [menu, setMenu] = useState<string | null>(null);
  const [ask, setAsk] = useState<{ id: string; text: string } | null>(null);
  const [tab, setTab] = useState<'check' | 'fit' | 'src' | 'ver'>('check');
  const [focus, setFocus] = useState<string | null>(null); // mục đang xem căn cứ ở bảng bên
  const [match, setMatch] = useState<ComposerMatch[]>([]);
  const [notes, setNotes] = useState<ComposerNotes>({});
  const [history, setHistory] = useState(false);
  const [peek, setPeek] = useState<Version | null>(null);
  const [origin, setOrigin] = useState<ComposerSourceRef | null>(null);
  const [whole, setWhole] = useState('');
  const [drop, setDrop] = useState(false);
  const autoFilled = useRef<Record<string, string>>({}); // ô hệ thống tự điền từ hồ sơ: viết lại với hồ sơ khác thì điền lại, không giữ tên người cũ
  const [sel, setSel] = useState<{ id: string; text: string; x: number; y: number } | null>(null);
  const [adding, setAdding] = useState<{ title: string; guidance: string } | null>(null);
  const [cites, setCites] = useState(true);
  const [exp, setExp] = useState<null | 'menu' | 'admin' | 'academic'>(null);
  const [meta, setMeta] = useState(() => ({ ...loadDocTemplate(), kind: 'bao_cao', title: '', include_charts: true }));
  const [exporting, setExporting] = useState(false);
  const [chunk, setChunk] = useState<{ ref: ComposerSourceRef; text: string; loading: boolean; error?: string } | null>(null);

  const [drafts, setDrafts] = useState<(SavedReport & { body?: string })[] | null>(null);
  const [saved, setSaved] = useState<'idle' | 'dirty' | 'saving' | 'ok' | 'error'>('idle');
  const [pendingDiffs, setPendingDiffs] = useState<Record<string, { label: string; oldText: string; newText: string; updatedSec?: Sec; oldSel?: string; newSel?: string }>>({});
  const [err, setErr] = useState('');
  const [note, setNote] = useState('');
  const [drive, setDrive] = useState(false);
  const [url, setUrl] = useState(false);
  const [uploading, setUploading] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);
  const known = useRef<Set<string> | null>(null);
  const takeNew = useRef(false);
  const reportId = useRef<string | null>(null);
  const saving = useRef<Promise<void>>(Promise.resolve());
  const session = useRef(0); // đổi mỗi lần sang bài khác: kết quả về muộn của bài cũ bị bỏ
  const paperRef = useRef<HTMLDivElement>(null);

  const cur = byId(templates, tpl);
  const layout = cur?.layout ?? 'numbered';
  const say = (m: string) => { setNote(m); setErr(''); studioToast.success(m); };
  const fail = (e: any, m: string) => { const msg = e?.message || m; setErr(msg); setNote(''); studioToast.error('Thao tác chưa hoàn tất', msg); };
  useEffect(() => { if (!note) return; const t = window.setTimeout(() => setNote(''), 5000); return () => window.clearTimeout(t); }, [note]);

  useEffect(() => { let on = true; getComposerTemplates().then(d => { if (!on) return; setOld(!d.templates[0]?.fields); setTemplates(d.templates.map(t => ({ ...t, group: t.group ?? 'work', layout: t.layout ?? 'numbered', fields: t.fields ?? [] }))); }).catch(e => on && fail(e, 'Không tải được các loại văn bản.')); return () => { on = false; }; }, []);
  useEffect(() => {
    const ids = docs.map(d => String(d.id)), fresh = known.current ? ids.filter(i => !known.current!.has(i)) : [];
    known.current = new Set(ids);
    // đọc và tắt cờ ngoài hàm cập nhật: React có thể chạy hàm đó hai lần, lần sau sẽ mất tệp vừa thêm
    const take = takeNew.current && fresh.length > 0; if (take) takeNew.current = false;
    setPicked(p => { const keep = p.filter(i => ids.includes(i)); return take ? [...new Set([...keep, ...fresh])].slice(0, MAX_SOURCES) : keep.length === p.length ? p : keep; });
  }, [docs]);

  const loadDrafts = () => {
    listReports('composer').then(list => {
      setDrafts(list);
      // chữ thật cho ảnh thu nhỏ của vài bản đầu
      void Promise.all(list.slice(0, 6).map(async d => { try { const p = (await getReport(d.report_id)).payload as any; return [d.report_id, String(p?.sections?.find((x: Sec) => x.content)?.content ?? '').replace(/[#*|`_>]/g, ' ').slice(0, 260)] as const; } catch { return [d.report_id, ''] as const; } }))
        .then(x => { const m = new Map(x); setDrafts(old => old && old.map(d => ({ ...d, body: m.get(d.report_id) ?? d.body }))); });
    }).catch(() => setDrafts([]));
  };
  useEffect(loadDrafts, [workspaceId]);

  // ---- nguồn: tự chọn theo yêu cầu (bỏ cách cũ lấy đại sáu tài liệu đầu kho)
  useEffect(() => {
    if (!auto || stage === 'paper') return;
    const text = `${instruction} ${Object.values(details).join(' ')}`.trim();
    if (instruction.trim().length < 6) { setPicked([]); return; }
    if (!docs.length) return;
    setPicking(true);
    let on = true;
    const t = window.setTimeout(() => pickComposerSources({ instruction: text, template_id: tpl, source_ids: docs.map(d => String(d.id)) }).then(r => on && setPicked(r.source_ids)).catch(() => undefined).finally(() => on && setPicking(false)), 450);
    return () => { on = false; window.clearTimeout(t); };
  }, [instruction, tpl, auto, stage, docs.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (id: string) => { setAuto(false); setPicked(p => p.includes(id) ? p.filter(x => x !== id) : p.length >= MAX_SOURCES ? (setErr(`Mỗi bài dùng tối đa ${MAX_SOURCES} tài liệu.`), p) : [...p, id]); };

  // ---- tự lưu
  const snap = useRef({ title, secs, tpl, tone, len, instruction, details, picked, versions, match, notes });
  snap.current = { title, secs, tpl, tone, len, instruction, details, picked, versions, match, notes };
  const save = () => {
    const s = snap.current;
    if (!s.secs.some(x => x.content.trim())) return Promise.resolve();
    // DS-13: chụp cả session lẫn reportId tại thời điểm lên lịch lưu để tránh ghi đè bài vừa mở hoặc đổi nhầm reportId.current
    const name = (s.title.trim() || 'Văn bản soạn thảo AI').slice(0, 200), mine = session.current, targetId = reportId.current;
    const wsId = typeof workspaceId === 'string' && workspaceId.startsWith('ws_') ? workspaceId : null;
    const payload = { title: name, template_id: s.tpl, tone: s.tone, length: s.len, instruction: s.instruction, details: s.details, source_ids: s.picked, sections: s.secs, match: s.match, notes: s.notes, versions: s.versions.slice(0, 8).map(v => ({ ...v, sections: v.sections.map(({ evidence: _e, ...x }) => x) })), markdown: toMarkdown(name, s.secs, byId(templates, s.tpl)?.layout ?? 'numbered', s.details, true) };
    saving.current = saving.current.then(async () => {
      const sameSession = mine === session.current;
      const effectiveId = targetId ?? (sameSession ? reportId.current : null);
      if (sameSession) setSaved('saving');
      if (effectiveId) {
        await updateReport(effectiveId, payload, name);
      } else {
        const created = await saveReport({ kind: 'composer', title: name, workspace_id: wsId, payload });
        if (mine === session.current) reportId.current = created.report_id;
      }
      if (mine === session.current) setSaved('ok');
    }).catch(() => { if (mine === session.current) setSaved('error'); });
    return saving.current;
  };
  const saveRef = useRef(save); saveRef.current = save;
  const dirty = useRef(false);
  useEffect(() => {
    if (stage !== 'paper' || !dirty.current) return;
    setSaved('dirty');
    const t = window.setTimeout(() => { dirty.current = false; void saveRef.current(); }, 1200);
    return () => window.clearTimeout(t);
  }, [secs, title, details, stage, gen]);
  useEffect(() => () => { abort.current?.abort(); if (dirty.current) void saveRef.current(); }, []);
  useEffect(() => {
    const risk = gen || edit !== null || saved === 'dirty' || saved === 'saving';
    if (!risk) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener('beforeunload', h); return () => window.removeEventListener('beforeunload', h);
  }, [gen, edit, saved, secs.length]);
  const touch = (f: (p: Sec[]) => Sec[]) => { dirty.current = true; setSecs(f); };
  const keep = (label: string) => setVersions(v => [{ at: new Date().toISOString(), label, title: snap.current.title, sections: snap.current.secs }, ...v].slice(0, 20));
  const restore = (v: Version) => { keep('Trước khi khôi phục'); dirty.current = true; setSecs(v.sections); setTitle(v.title); setEdit(null); say(`Đã quay về bản “${v.label}”.`); };
  const undo = () => { const [v, ...rest] = versions; if (!v) return; dirty.current = true; setSecs(v.sections); setTitle(v.title); setVersions(rest); setEdit(null); };

  // ---- chuyển màn hình
  const leave = async () => { abort.current?.abort(); if (dirty.current) { dirty.current = false; await save(); } session.current++; };
  /** Quay lại sửa đề bài: giữ nguyên lời yêu cầu, tài liệu, ô đã điền. Bài vừa viết vẫn nằm trong Lịch sử. */
  const revise = async () => {
    const plan = secs.map(x => ({ id: nid(), title: x.title, guidance: x.guidance ?? '', agent_id: 'auto' }));
    await leave(); touchedType.current = true;
    if (layout === 'letter' || layout === 'petition' || !outline.length) setOutline(plan);
    setStage('home'); setGen(false); setLive(null); setEdit(null); setErr(''); setNote(''); setExp(null); setPendingDiffs({}); setAuto(false); setTitle(''); loadDrafts();
  };
  const home = async () => { await leave(); setMatch([]); setNotes({}); setPendingDiffs({}); setStage('home'); setSecs([]); setTitle(''); setVersions([]); setOutline([]); setTpl('report'); touchedType.current = false; touchedPlan.current = false; setInstruction(''); setDetails({}); setAuto(true); setPicked([]); reportId.current = null; setSaved('idle'); setGen(false); setLive(null); setEdit(null); setErr(''); setNote(''); setExp(null); loadDrafts(); };
  const choose = (id: ComposerTemplateId) => {
    const t = byId(templates, id); if (!t) return;
    touchedPlan.current = false;
    setTpl(id); setTitle(''); setErr('');
    setDetails(d => Object.fromEntries(Object.entries(d).filter(([k]) => t.fields.some(f => f.key === k)))); // ô trùng tên (người nhận, người ký) giữ chữ đã điền
    setOutline(t.sections.map(x => ({ id: nid(), title: x.title, guidance: x.guidance, agent_id: 'auto' })));
    setCites(t.layout === 'numbered'); // thư, đơn gửi đi không kèm số nguồn, muốn thì tick lại lúc xuất
    setTone(id === 'email' || id === 'announcement' ? 'concise' : 'formal');
  };
  const setPlan = (f: (o: ComposerOutlineSection[]) => ComposerOutlineSection[]) => { touchedPlan.current = true; setOutline(f); };
  useEffect(() => { if (templates.length && stage === 'home' && !outline.length) choose(tpl); }, [templates, stage]); // eslint-disable-line react-hooks/exhaustive-deps
  // chưa tự chọn loại và chưa sửa dàn ý: tờ giấy đổi theo lời yêu cầu
  useEffect(() => { if (stage !== 'home' || touchedType.current || touchedPlan.current) return; const t = inferTemplate(instruction); if (t && t !== tpl && byId(templates, t)) choose(t); }, [instruction, templates]); // eslint-disable-line react-hooks/exhaustive-deps
  const openDraft = async (id: string) => {
    try {
      const r = await getReport(id), p: any = r.payload || {};
      await leave();
      reportId.current = savedHere(r) ? r.report_id : null; dirty.current = false;
      setMatch(p.match ?? []); setNotes(p.notes ?? {}); setFocus(null); setHistory(false); setPendingDiffs({}); setGen(false); setLive(null); setEdit(null); setOutline([]); setAdding(null); setWhole('');
      setCites((byId(templates, p.template_id)?.layout ?? 'numbered') === 'numbered');
      setTitle(r.title || p.title || ''); setTpl(p.template_id || 'report'); setTone(p.tone || 'formal'); setLen(p.length || 'standard'); setInstruction(p.instruction || ''); setDetails(p.details || {});
      const ids = new Set(docs.map(d => String(d.id))), had: string[] = p.source_ids ?? [];
      setAuto(false); setPicked(had.filter(x => ids.has(x)));
      setSecs(p.sections ?? []); setVersions(p.versions ?? []); setSaved('ok'); setStage('paper'); setTab('check'); setErr('');
      const gone = had.filter(x => !ids.has(x)).length;
      setNote(gone ? `${gone} tài liệu nguồn của bài này không còn trong kho.` : '');
    } catch (e: any) { fail(e, 'Không mở được bản nháp.'); }
  };
  useEffect(() => { if (initialReportId) { void openDraft(initialReportId); onClearInitialReport?.(); } }, [initialReportId]); // eslint-disable-line react-hooks/exhaustive-deps
  const removeDraft = async (d: SavedReport) => { if (!window.confirm(`Xóa hẳn bản nháp “${d.title}”? Không khôi phục được.`)) return; try { await deleteReport(d.report_id); setDrafts(x => x && x.filter(i => i.report_id !== d.report_id)); } catch (e: any) { fail(e, 'Không xóa được.'); } };

  // ---- viết
  const makeOutline = async () => {
    if (!picked.length && instruction.trim().length < 12) { setErr('Hãy chọn tài liệu, hoặc nói rõ bạn cần viết gì.'); return; }
    setOutlining(true); setErr('');
    try { const r = await suggestComposerOutline({ source_ids: picked, template_id: tpl, instruction, length: len, details }); if (r.title && !title.trim()) setTitle(r.title); touchedPlan.current = true; setOutline(r.sections.map(s => ({ ...s, id: nid() }))); }
    catch (e: any) { fail(e, 'Không lập được dàn ý.'); } finally { setOutlining(false); }
  };
  const write = async (useOutline: boolean, t: ComposerTemplateId = tpl, src: string[] = picked) => {
    const plan = useOutline ? outline.filter(s => s.title.trim()) : [];
    if (useOutline && !plan.length) { setErr('Dàn ý cần ít nhất một mục có tiêu đề.'); return; }
    if (!src.length && instruction.trim().length < 12) { setErr('Hãy chọn tài liệu, hoặc nói rõ hơn việc cần viết để hệ thống viết theo lời bạn.'); return; }
    const own = Object.fromEntries(Object.entries(details).filter(([k, v]) => v.trim() && autoFilled.current[k] !== v));
    const ac = new AbortController(), mine = ++session.current; abort.current = ac; reportId.current = null;
    setMatch([]); setNotes({}); setFocus(null); setPendingDiffs({}); setAdding(null); setWhole('');
    setStage('paper'); setTab('check'); setSecs([]); setVersions([]); setEdit(null); setErr(''); setNote(''); setGen(true); setSaved('idle'); setLive({ i: 0, total: plan.length, text: 'Đang đọc tài liệu nguồn' });
    document.querySelector('.st-main')?.scrollTo?.(0, 0);
    let list = plan.map(s => ({ id: s.id, title: s.title.trim(), guidance: s.guidance.trim(), agent_id: s.agent_id || 'auto' })), ended = false, stopped = false;
    const put = (s: Sec) => touch(p => { const i = p.findIndex(x => x.section_id === s.section_id); return i >= 0 ? p.map((x, k) => k === i ? s : x) : [...p, s]; });
    try {
      await streamComposerGenerate({ title: title.trim().slice(0, 220), template_id: t, tone, length: len, details: own, instruction: instruction.trim() || byId(templates, t)?.short_desc || '', source_ids: src, sections: list }, ev => {
        if (mine !== session.current) return;
        if (ev.type === 'outline_thinking') setLive({ i: 0, total: 0, text: ev.message.replace(/^Orchestrator đang/, 'Đang').replace(/…$/, '') });
        else if (ev.type === 'details') { setDetails(ev.details); autoFilled.current = Object.fromEntries(ev.filled.map(k => [k, ev.details[k]])); setMatch(ev.match); setNotes(ev.notes); if (ev.filled.length) setNote(`Đã điền ${ev.filled.length} thông tin lấy từ ${ev.has_profile ? 'hồ sơ và tài liệu' : 'lời bạn'}. Bạn sửa thẳng trên giấy được.`); }
        else if (ev.type === 'outline_ready') { list = ev.sections.map(s => ({ id: s.id, title: s.title, guidance: s.guidance, agent_id: s.agent_id || 'auto' })); setOutline(ev.sections); if (ev.title) setTitle(ev.title); }
        else if (ev.type === 'session_start') { if (ev.title) setTitle(ev.title); }
        else if (ev.type === 'section_thinking') setLive({ i: ev.index, total: list.length, text: ev.title, agent: ev.agent_title_vi });
        else if (ev.type === 'section_done') put(ev.section);
        else if (ev.type === 'section_skipped') { list = list.filter(x => x.id !== ev.section_id); setOutline(o => o.filter(x => x.id !== ev.section_id)); }
        else if (ev.type === 'section_error') { const s = list.find(x => x.id === ev.section_id); put(blank(ev.section_id, ev.title, s?.guidance ?? '', s?.agent_id ?? 'auto', ev.error)); }
        else if (ev.type === 'session_done') ended = true;
      }, ac.signal);
      if (!ended) setErr('Kết nối bị ngắt giữa chừng. Các mục đã viết vẫn còn; bấm “Viết mục này” ở mục còn thiếu.');
    } catch (e: any) { stopped = e?.name === 'AbortError'; if (mine === session.current) { if (stopped) say('Đã dừng. Các mục viết xong vẫn giữ lại.'); else fail(e, 'Không soạn được văn bản.'); } }
    finally {
      if (mine === session.current) {
        // mục chưa kịp viết vẫn nằm trên giấy để viết tiếp, không biến mất
        touch(p => [...p, ...list.filter(s => !p.some(x => x.section_id === s.id)).map(s => blank(s.id, s.title, s.guidance, s.agent_id, 'Mục này chưa được viết.'))]);
        setGen(false); setLive(null);
      }
    }
  };
  const go = async () => {
    if (instruction.trim().length < 6 && !picked.length) { setErr('Hãy nói ngắn gọn bạn cần viết gì.'); return; }
    // chưa sửa dàn ý thì để hệ thống lập theo tài liệu; thư và văn bản có thể thức cố định thì giữ nguyên khung; không có tài liệu thì viết theo lời người dùng, không ép đủ mục
    await write(touchedPlan.current || (picked.length > 0 && ['email', 'official_letter', 'decision', 'minutes', 'announcement', 'faq'].includes(tpl)));
  };
  const common = () => ({ doc_title: (title.trim() || 'Văn bản').slice(0, 220), tone, source_ids: picked, template_id: tpl, instruction, details });
  const needSrc = () => { if (picked.length || secs.some(s => s.status === 'USER_INPUT')) return true; setErr('Bài này không còn tài liệu nguồn nào. Hãy chọn nguồn trước.'); setSrcOpen(true); return false; };
  const rewrite = async (s: Sec, mode: ComposerRewriteMode, custom = '') => {
    if (!needSrc() || busy) return;
    const mine = session.current; setMenu(null); setAsk(null); setBusy(s.section_id); setErr('');
    const label = { shorten: 'Rút gọn', expand: 'Viết chi tiết', table: 'Đổi thành bảng', formal: 'Trang trọng hơn', simple: 'Dễ hiểu hơn', fix: 'Sửa theo cảnh báo', custom: 'Viết lại' }[mode];
    try {
      const r = await rewriteComposerSection({ ...common(), section_id: s.section_id, section_title: s.title, current_content: s.content.slice(0, 20000), mode, custom_instruction: mode === 'fix' ? [...s.warnings, ...s.missing_info].join(' ').slice(0, 1400) : custom, agent_id: s.agent_id });
      if (mine !== session.current) return;
      if (r.content.trim() === s.content.trim() && mode !== 'fix') { say(`Mục “${cleanTitle(s.title)}” không có gì cần đổi.`); return; }
      setPendingDiffs(prev => ({
        ...prev,
        [s.section_id]: {
          label: `${label}: ${cleanTitle(s.title)}`,
          oldText: s.content,
          newText: r.content,
          updatedSec: { ...r, guidance: s.guidance },
        },
      }));
    } catch (e: any) { if (mine === session.current) fail(e, 'Không viết lại được mục này.'); } finally { setBusy(null); }
  };
  /** Sửa cả bài theo một yêu cầu: viết lại lần lượt từng mục, mỗi mục là một đề xuất để duyệt. */
  const rewriteAll = async () => {
    const want = whole.trim(), mine = session.current; if (want.length < 3) return;
    for (const s of snap.current.secs) { if (mine !== session.current) return; if (s.status !== 'FAILED' && s.content.trim()) await rewrite(s, 'custom', want); }
    if (mine === session.current) setWhole('');
  };
  const acceptDiff = (id: string) => {
    const diff = pendingDiffs[id]; if (!diff) return;
    keep(diff.label);
    touch(p => p.map(x => x.section_id !== id ? x : diff.updatedSec ? diff.updatedSec : diff.oldSel !== undefined && diff.newSel !== undefined
      ? { ...x, content: x.content.replace(diff.oldSel, () => diff.newSel!), edited: true, status: picked.length ? 'EDITED' : 'USER_INPUT', warnings: [], missing_info: [], evidence: undefined } : x));
    setPendingDiffs(prev => { const next = { ...prev }; delete next[id]; return next; });
  };
  const writeOne = async (s: Pick<Sec, 'section_id' | 'title' | 'guidance' | 'agent_id'>, fresh = false) => {
    if (!needSrc() || busy) return false;
    const mine = session.current; setBusy(s.section_id); setErr('');
    try {
      const r = await addComposerSection({ ...common(), section_title: s.title, section_guidance: s.guidance ?? '', agent_id: s.agent_id || 'auto', section_id: s.section_id, existing_titles: secs.filter(x => x.content && x.section_id !== s.section_id).map(x => x.title).slice(0, 15), existing_text: secs.filter(x => x.content && x.section_id !== s.section_id).map(x => x.content).join('\n\n').slice(0, 20000), length: len });
      if (mine !== session.current) return false;
      keep(fresh ? `Thêm mục: ${s.title}` : `Viết mục: ${s.title}`); touch(p => p.some(x => x.section_id === s.section_id) ? p.map(x => x.section_id === s.section_id ? r : x) : [...p, r]); return true;
    } catch (e: any) { if (mine === session.current) fail(e, 'Không viết được mục này.'); return false; } finally { setBusy(null); }
  };
  const recheck = async (s: Sec) => {
    if (!needSrc() || busy) return;
    const mine = session.current; setBusy(s.section_id); setErr('');
    try { const r = await checkComposerSection({ section_title: s.title, content: s.content.slice(0, 20000), template_id: tpl, source_ids: picked, details, instruction }); if (mine === session.current) { touch(p => p.map(x => x.section_id === s.section_id ? { ...x, ...r, removed: undefined } : x)); setFocus(s.section_id); } }
    catch (e: any) { if (mine === session.current) fail(e, 'Không kiểm lại được.'); } finally { setBusy(null); }
  };
  const finishEdit = () => {
    if (!edit) return;
    const s = secs.find(x => x.section_id === edit.id);
    if (s && s.content !== edit.text) { keep(`Sửa tay: ${cleanTitle(s.title)}`); touch(p => p.map(x => x.section_id === edit.id ? { ...x, content: edit.text, edited: true, status: !edit.text.trim() ? 'FAILED' : picked.length ? 'EDITED' : 'USER_INPUT', error: 'Mục đang trống.', warnings: [], missing_info: [], evidence: undefined, removed: undefined } : x)); }
    setEdit(null);
  };
  const move = (i: number, d: number) => touch(p => { const n = [...p], [x] = n.splice(i, 1); n.splice(i + d, 0, x); return n; });

  // ---- bôi đen một đoạn trên giấy
  const onSelect = (s: Sec) => window.setTimeout(() => {
    const g = window.getSelection(), text = g?.toString().trim() ?? '';
    if (!g || g.isCollapsed || text.length < 4 || text.length > 2500 || gen || busy || edit) { setSel(null); return; }
    const r = g.getRangeAt(0).getBoundingClientRect(), box = paperRef.current?.getBoundingClientRect();
    if (box) setSel({ id: s.section_id, text, x: Math.max(130, Math.min(box.width - 130, r.left + r.width / 2 - box.left)), y: r.top - box.top });
  }, 0);
  useEffect(() => { const h = (e: MouseEvent) => { if (!(e.target as Element).closest?.('.cz-sel,.cz-body')) setSel(null); if (!(e.target as Element).closest?.('.cz-mn')) setMenu(null); if (!(e.target as Element).closest?.('.cz-ex')) setExp(x => x === 'menu' ? null : x); }; const k = (e: KeyboardEvent) => { if (e.key === 'Escape') { setSel(null); setMenu(null); setExp(null); setAsk(null); } }; window.addEventListener('mousedown', h); window.addEventListener('keydown', k); return () => { window.removeEventListener('mousedown', h); window.removeEventListener('keydown', k); }; }, []);
  const rewriteSel = async (mode: 'shorten' | 'formal' | 'simple' | 'expand') => {
    const s = secs.find(x => x.section_id === sel?.id); if (!sel || !s || !needSrc()) return;
    // chữ bôi đen phải khớp đúng một chỗ trong bản gốc (chữ đậm, bảng, gạch đầu dòng nhiều dòng thì không khớp)
    const at = s.content.indexOf(sel.text);
    if (at < 0 || s.content.indexOf(sel.text, at + 1) >= 0) { setErr('Hãy bôi đen trọn trong một câu hoặc một đoạn chữ thường, hoặc dùng nút “Viết lại” của cả mục.'); setSel(null); return; }
    const oldSelText = sel.text;
    const mine = session.current; setSel(null); setBusy(s.section_id); setErr('');
    try {
      const r = await rewriteComposerText({ text: oldSelText, context: s.content.slice(0, 20000), mode, source_ids: picked });
      if (mine !== session.current) return;
      setPendingDiffs(prev => ({
        ...prev,
        [s.section_id]: {
          label: `Sửa một đoạn: ${cleanTitle(s.title)}`,
          oldText: oldSelText,
          newText: r.text,
          oldSel: oldSelText,
          newSel: r.text,
        },
      }));
    } catch (e: any) { if (mine === session.current) fail(e, 'Không viết lại được đoạn này.'); } finally { setBusy(null); }
  };

  // ---- xuất
  const name = title.trim() || 'Văn bản';
  const refs = useMemo(() => refsOf(secs), [secs]);
  const lang = useMemo(() => langOf(secs.map(s => s.content).join(' ')), [secs]);
  const framed = layout === 'petition' || (layout === 'letter' && cur?.group !== 'admin');
  const setD = (k: string, v: string) => { dirty.current = true; setDetails(d => ({ ...d, [k]: v })); };
  const md = useMemo(() => toMarkdown(name, secs, layout, details, cites), [name, secs, layout, details, cites]);
  const bad = secs.filter(s => s.status === 'FAILED').length, good = secs.filter(s => s.status === 'COMPLETE').length, own = secs.length > 0 && !picked.length && secs.some(s => s.status === 'USER_INPUT');
  /** Tệp xuất ra giống tờ giấy đang thấy: thư, đơn có phần đầu và chữ ký; văn bản hành chính có quốc hiệu. */
  const paperFile = (): [string, Parameters<typeof exportDocx>[1]] => {
    const base = { org: meta.org, unit: '', place: details.place ?? meta.place, kind: cur?.docx_kind && DOC_KIND_LABEL[cur.docx_kind] ? cur.docx_kind : 'bao_cao', title: name, signer: details.signer ?? meta.signer ?? '', advisor: '', include_charts: true };
    if (framed) return [bodyMarkdown(secs, cites) || ' ', { ...base, mode: layout === 'petition' ? 'petition' : 'letter', lang, details: { ...details, place: base.place, ...(tpl === 'email' ? { no_date: '1' } : {}) } }];
    if (cur?.group === 'admin') return [md, { ...base, mode: 'admin' }];
    return [md, undefined];
  };
  const pdf = async () => {
    setExporting(true); setErr('');
    try {
      const [text, t] = paperFile(), blob = await exportPdf(text, t);
      if (blob) { saveBlob(`${slug(name)}.pdf`, blob); say('Đã tải tệp PDF.'); }
      else printPdf(name, md, framed ? letterHtml(layout, name, mdToHtml(text), t?.details ?? details, lang) : undefined);
      setExp(null);
    } catch (e: any) { fail(e, 'Không tạo được PDF.'); } finally { setExporting(false); }
  };
  const word = async (mode: 'plain' | 'admin' | 'academic') => {
    setExporting(true); setErr('');
    try {
      if (mode === 'plain') saveBlob(`${slug(name)}.docx`, await exportDocx(...paperFile()));
      else { saveDocTemplate({ org: meta.org, unit: meta.unit || '', place: meta.place, signer: meta.signer, advisor: meta.advisor || '' }); saveBlob(`${slug(name)}.docx`, await exportDocx(md, { ...meta, unit: meta.unit || '', advisor: meta.advisor || '', mode, title: meta.title || name })); }
      setExp(null); say('Đã tải tệp Word.');
    } catch (e: any) { fail(e, 'Không xuất được tệp Word.'); } finally { setExporting(false); }
  };
  const copy = async () => { try { await navigator.clipboard.writeText(md.replace(/^#+ /gm, '').replace(/\*\*/g, '')); say('Đã chép cả văn bản.'); } catch { setErr('Trình duyệt không cho chép. Hãy dùng Xuất tệp.'); } };
  const openRef = async (ref: ComposerSourceRef) => { setChunk({ ref, text: ref.excerpt, loading: true }); try { setChunk({ ref, text: (await getChunk(ref.chunk_id)).text || ref.excerpt, loading: false }); } catch (e: any) { setChunk({ ref, text: ref.excerpt, loading: false, error: e?.message }); } };
  const upload = async (fs: FileList | null) => {
    const list = [...(fs ?? [])]; if (!list.length) return;
    // tệp vừa đưa vào là căn cứ của bài: nguồn hệ thống tự đoán trước đó thì bỏ, nguồn người dùng tự chọn thì giữ
    const base = auto ? [] : picked, ids: string[] = [], bad: string[] = [];
    setUploading(true); setAuto(false); setErr('');
    for (const f of list) {
      try { const id = await onUploadFile(f); if (id) { ids.push(String(id)); setPicked([...new Set([...base, ...ids])].slice(0, MAX_SOURCES)); } }
      catch (e: any) { bad.push(`${f.name}: ${e?.message || 'không tải được'}`); }
    }
    setUploading(false);
    if (ids.length) { dirty.current = stage === 'paper'; say(`Đã thêm ${ids.length} tài liệu và chọn làm căn cứ.`); }
    if (bad.length) fail(null, bad.join(' '));
  };

  const shownDocs = docs.filter(d => d.source_file.toLowerCase().includes(q.trim().toLowerCase()));
  const msgs = <>{err && <div className="cz-msg is-bad" role="alert"><span>{err}</span><button type="button" onClick={() => setErr('')} aria-label="Đóng"><X size={16} /></button></div>}{note && <div className="cz-msg" role="status"><CheckCircle2 size={17} /><span>{note}</span></div>}</>;
  const tpLabel = cur?.name ?? 'Văn bản';
  const jump = (id: string) => document.getElementById(`cz-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });

  const paperTitle = <div className="cz-tt" style={{ minHeight: 42 }}>
    <InlineTitleEdit value={title || name} maxLength={220} ariaLabel="Tiêu đề văn bản" placeholder="Tiêu đề văn bản" onSave={next => { dirty.current = true; setTitle(next); studioToast.success('Đã đổi tiêu đề văn bản', next); }} />
  </div>;

  return <main className={`pg cz${drop ? ' is-drop' : ''}`} onDragOver={e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDrop(true); } }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDrop(false); }} onDrop={e => { if (e.dataTransfer.files.length) { e.preventDefault(); setDrop(false); void upload(e.dataTransfer.files); } }}>
    {drop && <div className="cz-dz" aria-hidden="true"><Upload size={26} />Thả tệp để dùng làm căn cứ</div>}
    <input ref={file} type="file" hidden multiple accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.sql,.png,.jpg,.jpeg" onChange={e => { const fs = e.target.files; void upload(fs).then(() => undefined); e.target.value = ''; }} />

    {stage === 'home' && <div className="cz-w">
      <header className="cz-top"><h1>Soạn thảo AI</h1><button type="button" className="cz-hb" onClick={() => setHistory(true)}><History size={17} />Lịch sử</button></header>
      {msgs}{old && <div className="cz-msg is-bad" role="alert"><span>Máy chủ đang chạy bản cũ nên thiếu loại văn bản. Tắt rồi chạy lại bằng Ctrl+Shift+B.</span></div>}
      <div className="cz-table">
        <nav className="cz-lib" aria-label="Loại văn bản và bản nháp">
          <Seg list={[['type', 'Loại văn bản'], ['draft', 'Bài đã viết']]} value={lib} onPick={v => setLib(v as 'type' | 'draft')} label="Danh sách" />
          {lib === 'type' ? <div className="cz-ty">{GROUPS.map(([g, n]) => { const list = templates.filter(t => t.group === g); return list.length > 0 && <section key={g}><h2>{n}</h2><ul>{list.map(t => { const [I, c] = TYPE_ICON[t.id] ?? TYPE_ICON.custom; return <li key={t.id}><button type="button" aria-pressed={t.id === tpl} onClick={() => { touchedType.current = true; choose(t.id); }}><span className="lx-tile" style={hue(c)} aria-hidden="true"><I size={16} /></span>{t.name}</button></li>; })}</ul></section>; })}</div>
            : <div className="cz-dr">{drafts && !drafts.length ? <p className="cz-mut">Văn bản viết xong sẽ tự lưu ở đây để bạn mở lại sửa tiếp.</p>
                : <ul>{(drafts ?? []).slice(0, 8).map(d => <li key={d.report_id}><button type="button" disabled={d.locked} onClick={() => void openDraft(d.report_id)}><DraftThumb title={d.title} text={d.body ?? ''} /><span><b>{d.title}</b><small>{when(d.updated_at ?? d.created_at)}</small></span></button><button type="button" className="cz-del" onClick={() => void removeDraft(d)} aria-label={`Xóa ${d.title}`}><Trash2 size={15} /></button></li>)}</ul>}{(drafts?.length ?? 0) > 8 && <button type="button" className="cz-sky" onClick={() => setHistory(true)}>Xem tất cả</button>}</div>}
        </nav>

        <div className="cz-mat"><article className={`cz-pp is-set is-${cur?.group ?? ''}`} key={tpl}>
          <PaperHead cur={cur} org={meta.org} place={meta.place} onOrg={v => setMeta(m => ({ ...m, org: v }))} onPlace={v => setMeta(m => ({ ...m, place: v }))} onDone={() => saveDocTemplate({ org: meta.org, unit: meta.unit || '', place: meta.place, signer: meta.signer, advisor: meta.advisor || '' })} />
          <textarea className="cz-tt" rows={1} value={title} maxLength={220} onChange={e => setTitle(e.target.value.replace(/\n/g, ' '))} placeholder={cur ? cur.default_title : ''} aria-label="Tiêu đề, để trống thì AI tự đặt" />
          {!!cur?.fields.length && <div className="cz-fi">{cur.fields.map(f => <label key={f.key}><span>{f.label}:</span><input value={details[f.key] ?? ''} maxLength={300} onChange={e => setDetails(d => ({ ...d, [f.key]: e.target.value }))} placeholder={f.hint} /></label>)}</div>}
          <ol className="cz-ol">{outline.map((x, i) => <li key={x.id}><div><label>{layout === 'numbered' && <em>{i + 1}.</em>}<input value={x.title} maxLength={200} onChange={e => setPlan(o => o.map((y, k) => k === i ? { ...y, title: e.target.value } : y))} placeholder="Tên mục" aria-label={`Tên mục ${i + 1}`} /></label>
            <textarea rows={1} value={x.guidance} maxLength={800} onChange={e => setPlan(o => o.map((y, k) => k === i ? { ...y, guidance: e.target.value } : y))} placeholder="Cần viết gì ở mục này" aria-label={`Nội dung cần viết ở mục ${i + 1}`} /></div>
            <span><button type="button" disabled={!i} onClick={() => setPlan(o => { const n = [...o], [y] = n.splice(i, 1); n.splice(i - 1, 0, y); return n; })} aria-label={`Đưa mục ${i + 1} lên`}><ArrowUp size={15} /></button><button type="button" disabled={i === outline.length - 1} onClick={() => setPlan(o => { const n = [...o], [y] = n.splice(i, 1); n.splice(i + 1, 0, y); return n; })} aria-label={`Đưa mục ${i + 1} xuống`}><ArrowDown size={15} /></button><button type="button" disabled={outline.length < 2} onClick={() => setPlan(o => o.filter((_, k) => k !== i))} aria-label={`Xóa mục ${i + 1}`}><Trash2 size={15} /></button></span></li>)}</ol>
          <div className="cz-ola"><button type="button" onClick={() => setPlan(o => o.length < 10 ? [...o, { id: nid(), title: '', guidance: '', agent_id: 'auto' }] : o)} disabled={outline.length >= 10}><Plus size={16} />Thêm mục</button><button type="button" onClick={() => void makeOutline()} disabled={outlining || picking}>{outlining ? <span className="spin is-dark" /> : <Wand2 size={16} />}{outlining ? 'Đang lập dàn ý' : 'Lập dàn ý theo tài liệu'}</button></div>
          {layout !== 'numbered' && <p className="cz-sg"><span>{layout === 'petition' ? 'Người làm đơn' : 'Trân trọng,'}</span><b>{details.signer?.trim() || ' '}</b></p>}
        </article></div>

        <form className="cz-bar" onSubmit={e => { e.preventDefault(); void go(); }}>
          <section className="cz-ask"><h2>Bạn cần viết gì?</h2><textarea rows={4} maxLength={2000} value={instruction} onChange={e => setInstruction(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void go(); } }} placeholder={ASK_HINT[tpl] ?? 'Ví dụ: thông báo quy định nghỉ phép mới cho toàn bộ nhân viên'} aria-label="Bạn cần viết gì" /></section>
          <section><h2>Tài liệu căn cứ</h2><div className="cz-add2"><button type="button" onClick={() => file.current?.click()} disabled={uploading}>{uploading ? <span className="spin is-dark" /> : <Upload size={16} />}{uploading ? 'Đang thêm' : 'Thêm tệp'}</button><button type="button" onClick={() => setSrcOpen(true)}><FolderOpen size={16} />Chọn trong kho</button></div>
            {picked.length ? <ul className="cz-fl2">{picked.slice(0, 5).map(id => { const d = docs.find(x => String(x.id) === id); return d && <li key={id}><FileIcon name={d.source_file} size={26} /><span><b title={d.source_file}>{d.source_file.replace(/\.[^.]+$/, '').replace(/_/g, ' ')}</b><small>{lengthLabel(d)}</small></span><button type="button" onClick={() => toggle(id)} aria-label={`Bỏ ${d.source_file}`}><X size={15} /></button></li>; })}</ul>
              : <p className="cz-mut">{picking ? 'Đang tìm tài liệu hợp với đề bài' : PERSONAL.includes(tpl) ? 'Xin việc, thực tập thì thêm CV và tin tuyển dụng. Đơn khác có thể viết theo lời bạn.' : instruction.trim().length < 6 ? 'Nói việc cần viết, hệ thống tự tìm tài liệu trong kho.' : 'Chưa chọn tài liệu. Hệ thống sẽ chỉ viết theo lời bạn, chỗ thiếu để trống.'}</p>}
            {picked.length > 5 && <p className="cz-mut">và {picked.length - 5} tài liệu khác</p>}</section>
          <section><h2>Giọng văn</h2><Seg list={TONES} value={tone} onPick={v => setTone(v as ComposerToneId)} label="Giọng văn" /></section>
          <section><h2>{PERSONAL.includes(tpl) ? 'Độ dài' : 'Độ dài mỗi mục'}</h2><Seg list={LENGTHS} value={len} onPick={v => setLen(v as ComposerLength)} label="Độ dài" /></section>
          <button type="submit" className="cz-cta is-big" disabled={outlining || picking || uploading || !templates.length}><Sparkles size={18} />{uploading ? 'Đang thêm tệp' : picking ? 'Đang tìm tài liệu' : 'Viết văn bản'}</button>
        </form>
      </div></div>}

    {stage === 'paper' && <div className="cz-w">
      <header className="cz-top is-p"><button type="button" className="cz-back" onClick={() => void revise()} aria-label="Sửa đề bài" title="Sửa đề bài"><ArrowLeft size={18} /></button><h1>{tpLabel}</h1>
        <button type="button" className="cz-hb" onClick={() => void home()}><Plus size={17} />Bài mới</button><button type="button" className="cz-hb" onClick={() => setHistory(true)}><History size={17} />Lịch sử</button>
        <span className={`cz-sv is-${saved}`}>{saved === 'ok' ? 'Đã lưu' : saved === 'saving' || saved === 'dirty' ? 'Đang lưu' : saved === 'error' ? <button type="button" onClick={() => void save()}>Chưa lưu được, thử lại</button> : ''}</span></header>
      {msgs}
      <div className="cz-ed">
        <nav className="cz-nav" aria-label="Các mục">
          {gen ? <button type="button" className="cz-stop" onClick={() => abort.current?.abort()}><Square size={14} />Dừng</button> : <div className="cz-na"><button type="button" onClick={undo} disabled={!versions.length} title={versions[0] ? `Hoàn tác: ${versions[0].label}` : 'Chưa có gì để hoàn tác'}><Undo2 size={16} />Hoàn tác</button><button type="button" onClick={() => void copy()} disabled={!secs.length}><Copy size={16} />Chép</button></div>}
          <ol>{(gen && outline.length > secs.length ? outline.map(o => secs.find(s => s.section_id === o.id) ?? blank(o.id, o.title, '', '', '')) : secs).map((s, i) => { const on = secs.some(x => x.section_id === s.section_id), now = gen && live?.i === i && !on; return <li key={s.section_id} className={now ? 'is-now' : on ? `is-${STATUS[s.status][0]}` : 'is-wait'}><button type="button" onClick={() => jump(s.section_id)} disabled={!on}><i />{cleanTitle(s.title)}</button>{!gen && <span><button type="button" onClick={() => move(i, -1)} disabled={!i} aria-label={`Đưa ${s.title} lên`}><ArrowUp size={14} /></button><button type="button" onClick={() => move(i, 1)} disabled={i === secs.length - 1} aria-label={`Đưa ${s.title} xuống`}><ArrowDown size={14} /></button></span>}</li>; })}</ol>
          {gen && live && <div className="cz-prog" role="status"><b>{live.total ? `${live.i + 1} / ${live.total}` : ''}</b><span>{live.text}{live.agent ? `, ${live.agent} đang viết` : '…'}</span><div>{Array.from({ length: 24 }, (_, i) => <i key={i} className={live.total && i < (live.i + .5) / live.total * 24 ? 'is-on' : undefined} />)}</div></div>}
          {!gen && secs.length > 0 && <div className="cz-ex"><button type="button" className="cz-cta" onClick={() => setExp(exp === 'menu' ? null : 'menu')} aria-expanded={exp === 'menu'}><Download size={17} />Xuất tệp<ChevronDown size={15} /></button>
            {exp === 'menu' && <div className="cz-pop"><button type="button" onClick={() => void word('plain')} disabled={exporting}><FileText size={17} />Word</button><button type="button" onClick={() => void pdf()} disabled={exporting}><Printer size={17} />PDF</button><button type="button" onClick={() => { setMeta({ ...loadDocTemplate(), kind: cur?.docx_kind && DOC_KIND_LABEL[cur.docx_kind] ? cur.docx_kind : 'bao_cao', title: name, include_charts: true }); setExp('admin'); }}><FileText size={17} />Word hành chính, điền thể thức</button><button type="button" onClick={() => { setMeta({ ...loadDocTemplate(), kind: 'tieu_luan', title: name, include_charts: true }); setExp('academic'); }}><FileText size={17} />Word mẫu tiểu luận</button><button type="button" onClick={() => { setExp(null); download(`${slug(name)}.md`, md, 'text/markdown'); }}><Download size={17} />Markdown</button><label><input type="checkbox" checked={cites} onChange={e => setCites(e.target.checked)} />Kèm số nguồn [1] và danh sách căn cứ</label>{bad > 0 && <p>{bad} mục chưa viết sẽ bị bỏ khỏi tệp.</p>}</div>}</div>}
        </nav>

        <div className="cz-desk" ref={paperRef}><article className={`cz-pp is-doc is-${layout} is-${cur?.group ?? ''}`}>
          {framed && cur ? <LetterHead cur={cur} d={details} set={setD} place={meta.place} lang={lang}>{paperTitle}</LetterHead> : <>
            <PaperHead cur={cur} org={meta.org} place={details.place ?? meta.place} onOrg={v => setMeta(m => ({ ...m, org: v }))} onPlace={v => setD('place', v)} onDone={() => saveDocTemplate({ org: meta.org, unit: meta.unit || '', place: details.place ?? meta.place, signer: meta.signer, advisor: meta.advisor || '' })} />
            {paperTitle}
            {!!cur?.fields.length && <div className="cz-fi is-doc">{cur.fields.filter(f => layout !== 'letter' || f.key === 'recipient').map(f => <label key={f.key} className={details[f.key]?.trim() ? undefined : 'is-empty'}><span>{layout === 'letter' ? 'Kính gửi' : f.label}:</span><input value={details[f.key] ?? ''} maxLength={300} onChange={e => setD(f.key, e.target.value)} placeholder={f.hint} /></label>)}</div>}</>}
          {secs.map((s, i) => { const ed = edit?.id === s.section_id, wait = busy === s.section_id, [st, sl] = STATUS[s.status], diff = pendingDiffs[s.section_id];
            return <section key={s.section_id} id={`cz-${s.section_id}`} className={`cz-b is-${st}${ed ? ' is-ed' : ''}${menu === s.section_id ? ' is-op' : ''}`}>
              <header><h2>{layout !== 'numbered' ? <span>{cleanTitle(s.title)}</span> : `${i + 1}. ${cleanTitle(s.title)}`}</h2>
                {!gen && <div className="cz-mn">{ed ? <><button type="button" className="is-p" onClick={finishEdit}><Check size={15} />Xong</button><button type="button" onClick={() => setEdit(null)}>Bỏ</button></> : s.status !== 'FAILED' && <><button type="button" onClick={() => setEdit({ id: s.section_id, text: s.content })} disabled={!!busy}><Pencil size={15} />Sửa</button><button type="button" onClick={() => setMenu(menu === s.section_id ? null : s.section_id)} disabled={!!busy} aria-expanded={menu === s.section_id}><Sparkles size={15} />Viết lại</button></>}
                  <button type="button" onClick={() => { keep(`Xóa mục: ${cleanTitle(s.title)}`); touch(p => p.filter(x => x.section_id !== s.section_id)); }} disabled={!!busy} aria-label={`Xóa mục ${s.title}`}><Trash2 size={15} /></button>
                  {menu === s.section_id && <div className="cz-pop">{([['shorten', 'Rút gọn', Minimize2], ['expand', 'Chi tiết hơn', Maximize2], ['formal', 'Trang trọng hơn', Type], ['simple', 'Dễ hiểu hơn', Type], ['table', 'Đổi thành bảng', Table2]] as const).map(([m, n, I]) => <button key={m} type="button" onClick={() => void rewrite(s, m)}><I size={16} />{n}</button>)}<button type="button" onClick={() => { setMenu(null); setAsk({ id: s.section_id, text: '' }); }}><Pencil size={16} />Theo yêu cầu riêng</button></div>}</div>}</header>
              {ask?.id === s.section_id && <form className="cz-askb" onSubmit={e => { e.preventDefault(); if (ask.text.trim()) void rewrite(s, 'custom', ask.text); }}><input autoFocus value={ask.text} maxLength={1500} onChange={e => setAsk({ ...ask, text: e.target.value })} placeholder="Ví dụ: nhấn mạnh thời hạn nộp hồ sơ" aria-label="Yêu cầu viết lại" /><button type="submit" disabled={!ask.text.trim()}><ArrowRight size={17} /></button></form>}
              {diff && !wait && !ed && (
                <div style={{ marginBottom: 10 }}>
                  <DiffHunkReview
                    title="Đề xuất viết lại"
                    subtitle={diff.label}
                    oldText={diff.oldText}
                    newText={diff.newText}
                    onAccept={() => {
                      acceptDiff(s.section_id);
                      studioToast.success('Đã áp dụng bản viết lại', cleanTitle(s.title));
                    }}
                    onReject={() => {
                      setPendingDiffs(prev => { const next = { ...prev }; delete next[s.section_id]; return next; });
                      studioToast.info('Đã giữ nguyên bản cũ', cleanTitle(s.title));
                    }}
                  />
                </div>
              )}
              <div className="cz-body" onMouseUp={() => onSelect(s)}>{wait ? <div className="cz-wr" role="status"><i /><i /><i /><span className="sr">Đang xử lý mục này</span></div> : ed ? <textarea value={edit!.text} maxLength={20000} onChange={e => setEdit({ ...edit!, text: e.target.value })} onKeyDown={e => { if (e.key === 'Escape') setEdit(null); if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) finishEdit(); }} autoFocus aria-label={`Sửa mục ${s.title}`} /> : s.status === 'FAILED' ? <div className="cz-fail"><p>{s.error || 'Mục này chưa được viết.'}</p><button type="button" className="cz-sky" onClick={() => void writeOne(s)} disabled={!!busy || gen}><RotateCcw size={15} />Viết mục này</button></div> : <div className="md"><Markdown text={s.content} enableCharts /></div>}</div>
              {s.status !== 'FAILED' && !ed && <footer><button type="button" className={`cz-st is-${st}`} onClick={() => { setTab('check'); setFocus(s.section_id); if (window.innerWidth < 1024) window.setTimeout(() => document.querySelector('.cz-side')?.scrollIntoView({ behavior: 'smooth' }), 0); }} title="Xem căn cứ từng câu">{sl}</button>{s.sources?.map(r => <button key={r.chunk_id} type="button" className="cz-no" onClick={() => void openRef(r)} title={`${r.source_name}, ${partLabel(r.chunk_id)}`}>{refs.no(r.chunk_id)}</button>)}</footer>}
            </section>; })}
          {gen && <div className="cz-b is-live"><header><h2>{live?.total ? `${layout !== 'numbered' ? '' : `${live.i + 1}. `}${live.text}` : live?.text ?? ''}</h2></header><div className="cz-wr"><i /><i /><i /></div></div>}
          {layout !== 'numbered' && !gen && secs.length > 0 && <LetterTail layout={layout} d={details} set={setD} place={meta.place} lang={lang} />}
          {!gen && secs.length > 0 && <form className="cz-askb is-all" onSubmit={e => { e.preventDefault(); void rewriteAll(); }}><input value={whole} maxLength={1000} onChange={e => setWhole(e.target.value)} placeholder="Nhờ sửa cả bài, ví dụ: ngắn gọn hơn, nhấn mạnh kinh nghiệm làm nhóm" aria-label="Yêu cầu sửa cả bài" disabled={!!busy} /><button type="submit" disabled={whole.trim().length < 3 || !!busy} aria-label="Sửa cả bài">{busy ? <span className="spin" /> : <ArrowRight size={17} />}</button></form>}
          {Object.keys(pendingDiffs).length > 1 && !busy && <div className="cz-all"><span>{Object.keys(pendingDiffs).length} đề xuất đang chờ</span><button type="button" className="cz-cta" onClick={() => { const n = Object.keys(pendingDiffs); keep('Sửa cả bài'); touch(p => p.map(x => pendingDiffs[x.section_id]?.updatedSec ?? x)); setPendingDiffs({}); say(`Đã áp dụng ${n.length} mục.`); }}><Check size={16} />Nhận hết</button><button type="button" className="cz-sky" onClick={() => setPendingDiffs({})}>Bỏ hết</button></div>}
          {!gen && secs.length > 0 && (adding ? <form className="cz-add" onSubmit={async e => { e.preventDefault(); const t = adding.title.trim(); if (t && await writeOne({ section_id: nid(), title: t, guidance: adding.guidance, agent_id: 'auto' }, true)) setAdding(null); }}><input autoFocus value={adding.title} maxLength={200} onChange={e => setAdding({ ...adding, title: e.target.value })} placeholder="Tên mục mới" aria-label="Tên mục mới" /><input value={adding.guidance} maxLength={800} onChange={e => setAdding({ ...adding, guidance: e.target.value })} placeholder="Cần viết gì (không bắt buộc)" aria-label="Ghi chú mục mới" /><div><button type="submit" className="cz-cta" disabled={!adding.title.trim() || !!busy}>{busy ? <span className="spin" /> : <Sparkles size={16} />}Viết mục này</button><button type="button" className="cz-sky" onClick={() => setAdding(null)}>Thôi</button></div></form> : <button type="button" className="cz-plus" onClick={() => setAdding({ title: '', guidance: '' })}><Plus size={17} />Thêm mục</button>)}
        </article>
          {sel && <div className="cz-sel" style={{ left: sel.x, top: sel.y }} role="toolbar" aria-label="Sửa đoạn đang chọn">{([['shorten', 'Rút gọn'], ['simple', 'Dễ hiểu'], ['formal', 'Trang trọng'], ['expand', 'Rõ hơn']] as const).map(([m, n]) => <button key={m} type="button" onMouseDown={e => e.preventDefault()} onClick={() => void rewriteSel(m)}>{n}</button>)}</div>}
        </div>

        <aside className="cz-side">
          <Seg list={[['check', 'Căn cứ'], ...(match.length || Object.keys(notes).length ? [['fit', 'Yêu cầu']] as const : []), ['src', 'Nguồn'], ['ver', 'Phiên bản']]} value={tab} onPick={v => setTab(v as typeof tab)} label="Bảng bên" />
          {tab === 'check' && <><section className="cz-dark">{own ? <div><span>Bài viết theo lời bạn, không dùng tài liệu nào.</span></div> : <div><b>{good}</b><span>/ {secs.length} mục<br />đủ căn cứ</span></div>}<div className="cz-tk" aria-hidden="true">{secs.map(s => <i key={s.section_id} className={`is-${STATUS[s.status][0]}`} />)}</div><p>{words(secs.map(s => s.content).join(' ')).toLocaleString('vi-VN')} từ, {refs.list.length} trích dẫn từ {new Set(refs.list.map(r => r.source_id)).size} tài liệu</p></section>
            {secs.length > 0 && <EvidencePanel secs={secs} focus={focus} onFocus={setFocus} onOpen={r => void openRef(r)} onMark={markOnPaper} onCheck={s => void recheck(s)} onFix={s => void rewrite(s, 'fix')} onWrite={s => void writeOne(s)} busy={busy} gen={gen} own={own} />}</>}
          {tab === 'fit' && <FitPanel match={match} notes={notes} onCopy={t => void navigator.clipboard.writeText(t).then(() => say('Đã chép.'), () => undefined)} />}
          {tab === 'src' && <><button type="button" className="cz-wide" onClick={() => setSrcOpen(true)} disabled={gen}>{picked.length} tài liệu nguồn<span>Đổi</span></button>
            <ol className="cz-rf">{refs.list.map((r, i) => <li key={r.chunk_id}><button type="button" onClick={() => void openRef(r)}><em>{i + 1}</em><span><b><FileIcon name={r.source_name} size={18} />{r.source_name}</b><small>{partLabel(r.chunk_id)}</small><p>{r.excerpt}</p></span></button></li>)}</ol>{!refs.list.length && <p className="cz-mut">Chưa có trích dẫn nào.</p>}</>}
          {tab === 'ver' && <ol className="cz-vs"><li className="is-cur"><b>Bản đang mở</b><small>{words(secs.map(s => s.content).join(' ')).toLocaleString('vi-VN')} từ</small></li>{versions.map((v, i) => <li key={`${v.at}${i}`}><b>{v.label}</b><small>{when(v.at)}, {words(v.sections.map(s => s.content).join(' ')).toLocaleString('vi-VN')} từ</small><button type="button" className="cz-sky" onClick={() => setPeek(v)}>Xem</button></li>)}{!versions.length && <li className="is-no"><small>Mỗi lần viết lại, sửa hay xóa mục, bản trước được giữ ở đây.</small></li>}</ol>}
        </aside>
      </div></div>}

    {srcOpen && <StudioModal labelId="cz-src-t" title="Tài liệu nguồn" subtitle={`Đã chọn ${picked.length} / ${docs.length}`} onClose={() => setSrcOpen(false)} footer={<button type="button" className="btn btn-dark" onClick={() => setSrcOpen(false)}>Xong</button>}>
      <div className="cz-sm"><div className="cz-smh"><label className="cz-find"><Search size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm tài liệu" aria-label="Tìm tài liệu" /></label>
        <button type="button" className="cz-sky" onClick={() => { setAuto(false); setPicked(picked.length ? [] : docs.slice(0, MAX_SOURCES).map(d => String(d.id))); }} disabled={!docs.length}>{picked.length ? 'Bỏ hết' : 'Chọn hết'}</button>{stage !== 'paper' && <button type="button" className="cz-sky" onClick={() => setAuto(true)} disabled={auto}>Tự chọn theo đề bài</button>}
        <button type="button" className="cz-sky" onClick={() => file.current?.click()} disabled={uploading}><Upload size={15} />{uploading ? 'Đang thêm' : 'Thêm tệp'}</button>{remoteImportEnabled && <button type="button" className="cz-sky" onClick={() => { setSrcOpen(false); setDrive(true); }}><HardDrive size={15} />Google Drive</button>}</div>
        <ul>{shownDocs.map(d => { const id = String(d.id); return <li key={id}><label><input type="checkbox" checked={picked.includes(id)} onChange={() => toggle(id)} /><FileIcon name={d.source_file} size={24} /><span><b>{d.source_file}</b><small>{lengthLabel(d)}</small></span></label></li>; })}</ul>{!shownDocs.length && <p className="cz-mut">{docs.length ? 'Không có tài liệu nào khớp.' : 'Kho chưa có tài liệu. Thêm tệp hoặc lấy từ Google Drive.'}</p>}</div></StudioModal>}
    {(exp === 'admin' || exp === 'academic') && <StudioModal labelId="cz-ex-t" size="md" title={exp === 'admin' ? 'Word mẫu hành chính' : 'Word mẫu tiểu luận'} subtitle={exp === 'admin' ? 'Thể thức theo Nghị định 30/2020' : 'Có trang bìa, mục lục, số trang'} onClose={() => setExp(null)} footer={<button type="button" className="btn btn-dark" disabled={exporting} onClick={() => void word(exp)}>{exporting ? 'Đang tạo' : 'Tải Word'}</button>}>
      <div className="cz-fields is-m"><label><span>Loại văn bản</span><select value={meta.kind} onChange={e => setMeta({ ...meta, kind: e.target.value })}>{Object.entries(exp === 'admin' ? DOC_KIND_LABEL : ACADEMIC_KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {([['org', exp === 'admin' ? 'Cơ quan, đơn vị' : 'Trường, cơ quan chủ quản'], ...(exp === 'academic' ? [['unit', 'Khoa, đơn vị'], ['advisor', 'Người hướng dẫn']] : []), ['signer', exp === 'admin' ? 'Người ký' : 'Người thực hiện'], ['place', 'Địa danh']] as [keyof typeof meta, string][]).map(([k, n]) => <label key={k}><span>{n}</span><input value={String(meta[k] ?? '')} onChange={e => setMeta({ ...meta, [k]: e.target.value })} /></label>)}
        <label className="is-c"><input type="checkbox" checked={meta.include_charts} onChange={e => setMeta({ ...meta, include_charts: e.target.checked })} />Vẽ biểu đồ từ bảng số liệu</label></div></StudioModal>}
    {chunk && <StudioModal labelId="cz-ck-t" icon={<FileIcon name={chunk.ref.source_name} size={22} />} title={chunk.ref.source_name} subtitle={partLabel(chunk.ref.chunk_id)} onClose={() => setChunk(null)} footer={<button type="button" className="btn btn-dark" onClick={() => { setOrigin(chunk.ref); setChunk(null); }}><OpenSourceLabel canPage={canView(chunk.ref.source_id)} /></button>}>{chunk.loading && <p className="muted-line"><span className="spin is-dark" />Đang mở đoạn gốc</p>}{chunk.error && <p className="note is-error">{chunk.error}</p>}<QuotedText text={chunk.text} quote={chunk.ref.excerpt} /></StudioModal>}
    {history && <HistoryModal templates={templates} current={stage === 'paper' ? reportId.current : null} inOrg={inOrg} onClose={() => setHistory(false)} onOpen={id => { if (stage === 'paper' && id === reportId.current) setHistory(false); else void openDraft(id); }}
      onChanged={(gone, renamed) => { if (gone && gone === reportId.current) reportId.current = null; if (renamed) setTitle(renamed); loadDrafts(); }} />}
    {peek && <StudioModal labelId="cz-pk-t" title={peek.title || 'Bản trước'} subtitle={`${peek.label}, ${when(peek.at)}`} onClose={() => setPeek(null)} footer={<button type="button" className="btn btn-dark" disabled={gen || !!busy} onClick={() => { restore(peek); setPeek(null); }}>Quay về bản này</button>}><div className="md cz-pk"><Markdown text={peek.sections.filter(s => s.content).map(s => layout === 'numbered' ? `## ${cleanTitle(s.title)}\n\n${s.content}` : s.content).join('\n\n')} /></div></StudioModal>}
    {origin && (canView(origin.source_id) ? <PageViewer sourceId={origin.source_id} page={pageOf(origin.chunk_id)} onClose={() => setOrigin(null)} /> : <DocumentReader sourceId={origin.source_id} sourceName={origin.source_name} targetChunkId={origin.chunk_id} onClose={() => setOrigin(null)} />)}
    <GoogleDriveModal open={drive} onClose={() => setDrive(false)} workspaceId={workspaceId} onImported={async n => { takeNew.current = true; setAuto(false); await onRefreshDocs?.(); say(`Đã nhập ${n} tài liệu từ Google Drive và chọn làm nguồn.`); }} onUploadFile={async f => { await onUploadFile(f); }} onImportUrl={onImportRemote} onOpenUrlImport={onImportRemote ? () => setUrl(true) : undefined} inOrg={inOrg} orgLevel={orgLevel} terms={terms} />
    {onImportRemote && <RemoteImportModal open={url} onClose={() => setUrl(false)} onImport={onImportRemote} onOpenGoogleDrive={() => setDrive(true)} inOrg={inOrg} workspaceId={workspaceId} orgLevel={orgLevel} terms={terms} />}
  </main>;
};

function Seg({ list, value, onPick, label }: { list: readonly (readonly [string, string])[]; value: string; onPick: (v: string) => void; label: string }) {
  return <div className="cz-seg" role="group" aria-label={label} style={{ ['--i' as string]: list.findIndex(x => x[0] === value), ['--n' as string]: list.length }}>{list.map(([k, n]) => <button key={k} type="button" aria-pressed={k === value} onClick={() => onPick(k)}>{n}</button>)}</div>;
}
