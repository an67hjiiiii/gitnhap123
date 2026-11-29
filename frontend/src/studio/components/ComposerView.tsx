// Trang Soạn thảo AI đa tài liệu — Thiết kế tối giản 1 chạm (Zero-Clutter Hero + Clean Document Paper).
// Vận hành bởi đội ngũ 11 Agent thật (OFFICE_PACK): 1 cú bấm tự lập cấu trúc, truy xuất riêng từng mục,
// kiểm định trích dẫn & số liệu gốc, sửa trực tiếp ngay trên mặt giấy và xuất Word/PDF/Markdown.
import { lengthLabel, partLabel } from '../utils/pages';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  Download,
  FileCheck2,
  FilePenLine,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  HardDrive,
  History,
  ListChecks,
  Maximize2,
  Minimize2,
  Pencil,
  Plus,
  Printer,
  RefreshCw,
  Save,
  Search,
  SlidersHorizontal,
  Sparkles,
  Square,
  Table2,
  Trash2,
  Upload,
  Wand2,
  X,
} from 'lucide-react';
import {
  addComposerSection,
  canSaveReports,
  Classification,
  ComposerOutlineSection,
  ComposerRewriteMode,
  ComposerSectionResult,
  ComposerSourceRef,
  ComposerSpecialist,
  ComposerTemplateId,
  ComposerToneId,
  exportDocx,
  getChunk,
  getComposerTemplates,
  getReport,
  listReports,
  OrgTerms,
  rewriteComposerSection,
  SavedReport,
  saveReport,
  streamComposerGenerate,
  suggestComposerOutline,
  updateReport,
  WorkspaceId,
} from '../services/api';
import type { DocumentInfo } from '../types';
import { ACADEMIC_KIND_LABEL, DOC_KIND_LABEL, loadDocTemplate, saveDocTemplate } from '../utils/docTemplate';
import { Markdown } from '../utils/markdown';
import { printPdf, saveBlob } from './analysis/exporters';
import { download } from './analysis/shared';
import { FileIcon } from './FileIcon';
import { GoogleDriveModal } from './GoogleDriveModal';
import { RemoteImportModal } from './RemoteImportModal';
import { StudioModal } from './StudioModal';
import '../styles/composer.css';

interface ComposerViewProps {
  docs: DocumentInfo[];
  workspaceId?: WorkspaceId;
  initialReportId?: string | null;
  onClearInitialReport?: () => void;
  onUploadFile: (file: File) => Promise<void>;
  onImportRemote?: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onRefreshDocs?: () => Promise<void> | void;
  remoteImportEnabled?: boolean;
  inOrg?: boolean;
  orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE';
  terms?: OrgTerms;
}

const TEMPLATE_CHIPS: { id: ComposerTemplateId; label: string; prompt: string; docxKind: string; Icon: typeof FileText }[] = [
  { id: 'report', label: 'Báo cáo / Tờ trình', prompt: 'Soạn báo cáo tổng hợp và tờ trình đề xuất từ các tài liệu đã chọn', docxKind: 'to_trinh', Icon: FileSpreadsheet },
  { id: 'announcement', label: 'Thông báo / Email', prompt: 'Soạn thông báo phổ biến các quy định và mốc thời gian quan trọng trong tài liệu', docxKind: 'thong_bao', Icon: FilePenLine },
  { id: 'comparison', label: 'So sánh phương án', prompt: 'Lập bảng so sánh chi tiết ưu nhược điểm và đề xuất lựa chọn từ các tài liệu', docxKind: 'bao_cao', Icon: Table2 },
  { id: 'plan', label: 'Kế hoạch', prompt: 'Lập kế hoạch triển khai theo từng giai đoạn, phân công và kiểm soát rủi ro', docxKind: 'bao_cao', Icon: ListChecks },
  { id: 'compliance', label: 'Biên bản rà soát', prompt: 'Lập biên bản rà soát tuân thủ, chỉ rõ điểm đạt, điểm thiếu và kiến nghị khắc phục', docxKind: 'bien_ban', Icon: FileCheck2 },
  { id: 'briefing', label: 'Tổng hợp nhanh', prompt: 'Tổng hợp toàn bộ ý chính, số liệu và điểm cần lưu ý từ các tài liệu nguồn', docxKind: 'bao_cao', Icon: FileText },
  { id: 'custom', label: 'Dàn ý tự do', prompt: 'Soạn văn bản theo đúng các tiêu đề mục tôi tự đặt bên dưới, bám sát tài liệu đã chọn', docxKind: 'bao_cao', Icon: Wand2 },
];

// 28/11: người dùng gõ "soạn thông báo…" mà mẫu vẫn để mặc định Báo cáo → tự chọn mẫu theo lời yêu cầu (chưa bấm chip nào)
function inferTemplate(text: string): ComposerTemplateId | null {
  const t = text.toLowerCase();
  if (/thông báo|email|thư mời|công văn|thư gửi/.test(t)) return 'announcement';
  if (/biên bản|rà soát tuân thủ/.test(t)) return 'compliance';
  if (/so sánh (?:phương án|ưu|lựa chọn)|ưu nhược/.test(t)) return 'comparison';
  if (/kế hoạch|lộ trình triển khai/.test(t)) return 'plan';
  if (/tóm tắt|tổng hợp nhanh/.test(t)) return 'briefing';
  return null;
}

const CUSTOM_STARTER_OUTLINE: ComposerOutlineSection[] = [
  { id: 'custom_1', title: 'Tổng quan bối cảnh & mục tiêu', guidance: 'Tóm lược bối cảnh chính và phạm vi các tài liệu nguồn', agent_id: 'auto' },
  { id: 'custom_2', title: 'Phân tích số liệu & quy định trọng tâm', guidance: 'Đối chiếu số liệu, điều khoản và điểm nổi bật trong tài liệu', agent_id: 'auto' },
  { id: 'custom_3', title: 'Đề xuất & kế hoạch hành động tiếp theo', guidance: 'Nêu rõ khuyến nghị cụ thể, trách nhiệm và mốc triển khai', agent_id: 'auto' },
];

function cleanHeadingTitle(raw: string): string {
  return (raw || '').replace(/^(?:(?:phần|mục|chương)\s+)?(?:\d+(?:\.\d+)*|[IVXLCDM]+)\s*[.):\-–]\s+/i, '').trim() || raw;
}

const TONES: { id: ComposerToneId; label: string }[] = [
  { id: 'formal', label: 'Trang trọng' },
  { id: 'concise', label: 'Súc tích' },
  { id: 'technical', label: 'Chuyên sâu' },
];

function slugifyFile(title: string): string {
  const clean = (title || 'soan-thao-ai')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 60);
  return clean || 'soan-thao-ai';
}

export const ComposerView: React.FC<ComposerViewProps> = ({
  docs,
  workspaceId,
  initialReportId,
  onClearInitialReport,
  onUploadFile,
  onImportRemote,
  onRefreshDocs,
  remoteImportEnabled = true,
  inOrg = false,
  orgLevel,
  terms,
}) => {
  const [specialists, setSpecialists] = useState<ComposerSpecialist[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [docSearch, setDocSearch] = useState('');

  // Thiết lập siêu gọn
  const [templateId, setTemplateId] = useState<ComposerTemplateId>('report');
  const templateTouched = useRef(false);
  const [tone, setTone] = useState<ComposerToneId>('formal');
  const [instruction, setInstruction] = useState('');
  const [reviewOutlineFirst, setReviewOutlineFirst] = useState(false);

  // Popover điều khiển (mặc định đóng kín, giao diện siêu thoáng)
  const [openPop, setOpenPop] = useState<null | 'sources' | 'options' | 'drafts' | 'export'>(null);
  const [docxFormMode, setDocxFormMode] = useState<null | 'admin' | 'academic'>(null);
  const [docxMeta, setDocxMeta] = useState(() => ({
    ...loadDocTemplate(),
    kind: 'bao_cao',
    title: '',
    include_charts: true,
  }));
  const [exporting, setExporting] = useState(false);

  // Viết bổ sung 1 mục mới ngay cuối tờ giấy
  const [addSecOpen, setAddSecOpen] = useState(false);
  const [newSecTitle, setNewSecTitle] = useState('');
  const [newSecGuidance, setNewSecGuidance] = useState('');
  const [newSecAgent, setNewSecAgent] = useState('auto');
  const [addingSec, setAddingSec] = useState(false);

  // Dàn ý tùy chọn (chỉ hiện nếu người dùng bật 'Chỉnh dàn ý trước khi viết')
  const [outlineDraft, setOutlineDraft] = useState<ComposerOutlineSection[] | null>(null);
  const [outlining, setOutlining] = useState(false);

  // Tờ giấy văn bản
  const [docTitle, setDocTitle] = useState('');
  const [sections, setSections] = useState<ComposerSectionResult[]>([]);
  const [liveStatus, setLiveStatus] = useState('');
  const [stats, setStats] = useState<{ totalTokens: number; totalLatencyMs: number } | null>(null);
  const [generating, setGenerating] = useState(false);

  // Sửa / Viết lại từng mục trực tiếp trên giấy
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [rewritingId, setRewritingId] = useState<string | null>(null);
  const [customRewriteId, setCustomRewriteId] = useState<string | null>(null);
  const [customRewriteText, setCustomRewriteText] = useState('');

  // Lưu & mở bản nháp
  const [savedReportId, setSavedReportId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [drafts, setDrafts] = useState<SavedReport[]>([]);

  // Modal nguồn trích dẫn & nạp tài liệu
  const [inspectChunk, setInspectChunk] = useState<{ ref: ComposerSourceRef; text: string; loading: boolean; error?: string } | null>(null);
  const [driveOpen, setDriveOpen] = useState(false);
  const [urlOpen, setUrlOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const knownDocIdsRef = useRef<Set<string>>(new Set());
  const autoSelectNewRef = useRef(false);

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const hasPaper = generating || sections.length > 0;

  useEffect(() => {
    let alive = true;
    getComposerTemplates()
      .then(data => { if (alive && data.specialists?.length) setSpecialists(data.specialists); })
      .catch(() => undefined);
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    const valid = new Set(docs.map(d => String(d.id)));
    const prevKnown = knownDocIdsRef.current;
    const newlyAdded = docs.map(d => String(d.id)).filter(id => !prevKnown.has(id));
    knownDocIdsRef.current = valid;

    setSelectedIds(prev => {
      const kept = prev.filter(id => valid.has(id));
      if (autoSelectNewRef.current && newlyAdded.length > 0) {
        autoSelectNewRef.current = false;
        return Array.from(new Set([...kept, ...newlyAdded]));
      }
      return kept.length > 0 ? kept : docs.slice(0, 6).map(d => String(d.id));
    });
  }, [docs]);

  const refreshDrafts = () => {
    if (!canSaveReports()) { setDrafts([]); return; }
    listReports('composer').then(setDrafts).catch(() => undefined);
  };
  useEffect(() => { refreshDrafts(); }, [workspaceId]);

  // Đóng popover khi nhấn Esc hoặc bấm ra ngoài vùng popover
  useEffect(() => {
    if (!openPop) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpenPop(null); };
    const onDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && !target.closest('.cmp-pop-anchor')) setOpenPop(null);
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('mousedown', onDown);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('mousedown', onDown);
    };
  }, [openPop]);

  useEffect(() => () => { abortRef.current?.abort(); }, []);

  const loadSavedDraft = async (reportId: string) => {
    setError('');
    setNotice('');
    try {
      const r = await getReport(reportId);
      const p = r.payload || {};
      setSavedReportId(r.report_id);
      setDocTitle(r.title || p.title || 'Bản nháp đã lưu');
      if (p.template_id) { setTemplateId(p.template_id); templateTouched.current = true; }
      if (p.tone) setTone(p.tone);
      if (typeof p.instruction === 'string') setInstruction(p.instruction);
      if (Array.isArray(p.source_ids) && p.source_ids.length) {
        const valid = new Set(docs.map(d => String(d.id)));
        const matched = p.source_ids.filter((id: string) => valid.has(id));
        if (matched.length) setSelectedIds(matched);
      }
      setSections(Array.isArray(p.sections) ? p.sections : []);
      setStats(p.stats || null);
      setOutlineDraft(null);
      setOpenPop(null);
      setNotice(`Đã mở bản nháp “${r.title}”.`);
    } catch (e: any) {
      setError(e?.message || 'Không mở được bản nháp.');
    }
  };

  useEffect(() => {
    if (!initialReportId) return;
    void loadSavedDraft(initialReportId);
    onClearInitialReport?.();
  }, [initialReportId]);

  const filteredDocs = useMemo(() => {
    const q = docSearch.trim().toLowerCase();
    return q ? docs.filter(d => d.source_file.toLowerCase().includes(q)) : docs;
  }, [docs, docSearch]);

  const toggleDoc = (id: string) => {
    setSelectedIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]));
  };

  const resetToHero = () => {
    abortRef.current?.abort();
    setGenerating(false);
    setSections([]);
    setDocTitle('');
    setLiveStatus('');
    setStats(null);
    setSavedReportId(null);
    setOutlineDraft(null);
    setEditingId(null);
    setCustomRewriteId(null);
    setOpenPop(null);
    setError('');
    setNotice('');
  };

  // Bấm 'Soạn ngay' (1 chạm!) hoặc lập dàn ý nếu người dùng chủ động bật tùy chọn
  const startCompose = async (customOutline?: ComposerOutlineSection[]) => {
    if (!selectedIds.length) {
      setError('Kho chưa có tài liệu nào được chọn. Hãy bấm “Tài liệu” để chọn hoặc nạp tệp từ máy / Google Drive.');
      setOpenPop('sources');
      return;
    }
    const tpl = templateTouched.current ? templateId : (inferTemplate(instruction) ?? templateId);
    if (tpl !== templateId) setTemplateId(tpl);

    if (reviewOutlineFirst && !customOutline && !outlineDraft) {
      setOutlining(true);
      setError('');
      try {
        const res = await suggestComposerOutline({
          source_ids: selectedIds,
          template_id: tpl,
          instruction,
        });
        setDocTitle(res.title || '');
        setOutlineDraft(res.sections || []);
      } catch (e: any) {
        setError(e?.message || 'Không tạo được dàn ý. Kiểm tra Ollama đang chạy.');
      } finally {
        setOutlining(false);
      }
      return;
    }

    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;

    setGenerating(true);
    setOpenPop(null);
    setError('');
    setNotice('');
    setEditingId(null);
    setCustomRewriteId(null);
    setSections([]);
    setStats(null);
    setSavedReportId(null);
    setLiveStatus('Orchestrator đang phân tích tài liệu nguồn…');

    const chosenOutline = customOutline ?? outlineDraft ?? [];
    setOutlineDraft(null);

    try {
      await streamComposerGenerate(
        {
          title: docTitle.trim(),
          template_id: tpl,
          tone,
          instruction: instruction.trim() || TEMPLATE_CHIPS.find(c => c.id === tpl)?.prompt || '',
          source_ids: selectedIds,
          sections: chosenOutline.map(s => ({
            id: s.id,
            title: s.title.trim(),
            guidance: s.guidance.trim(),
            agent_id: s.agent_id || 'auto',
          })),
        },
        ev => {
          if (ev.type === 'outline_thinking') {
            setLiveStatus(ev.message);
          } else if (ev.type === 'outline_ready') {
            if (ev.title) setDocTitle(ev.title);
            setLiveStatus(`Đã lập ${ev.sections.length} mục — đội ngũ 11 Agent bắt đầu viết…`);
          } else if (ev.type === 'session_start') {
            if (ev.title) setDocTitle(ev.title);
          } else if (ev.type === 'section_thinking') {
            setLiveStatus(`${ev.agent_name} đang viết mục ${ev.index + 1}: “${ev.title}”…`);
          } else if (ev.type === 'section_done') {
            setSections(prev => {
              const i = prev.findIndex(x => x.section_id === ev.section.section_id);
              return i >= 0 ? prev.map((x, idx) => (idx === i ? ev.section : x)) : [...prev, ev.section];
            });
          } else if (ev.type === 'section_error') {
            setError(ev.error);
          } else if (ev.type === 'session_done') {
            setStats({ totalTokens: ev.total_tokens, totalLatencyMs: ev.total_latency_ms });
            setLiveStatus('');
          }
        },
        ac.signal,
      );
    } catch (e: any) {
      if (e?.name === 'AbortError') {
        setNotice('Đã dừng soạn thảo. Các mục viết xong vẫn được giữ lại.');
      } else {
        setError(e?.message || 'Quá trình soạn thảo gặp sự cố.');
      }
    } finally {
      setGenerating(false);
      setLiveStatus('');
    }
  };

  const handleRewriteSection = async (sec: ComposerSectionResult, mode: ComposerRewriteMode, customInst = '') => {
    setRewritingId(sec.section_id);
    setError('');
    try {
      const updated = await rewriteComposerSection({
        doc_title: docTitle.trim() || 'Văn bản tổng hợp',
        section_id: sec.section_id,
        section_title: sec.title,
        current_content: sec.content,
        mode,
        custom_instruction: customInst,
        tone,
        agent_id: sec.agent_id,
        source_ids: selectedIds,
      });
      setSections(prev => prev.map(x => (x.section_id === sec.section_id ? updated : x)));
      setCustomRewriteId(null);
      setCustomRewriteText('');
    } catch (e: any) {
      setError(e?.message || 'Không viết lại được mục này.');
    } finally {
      setRewritingId(null);
    }
  };

  const openCitationChunk = async (ref: ComposerSourceRef) => {
    setInspectChunk({ ref, text: ref.excerpt, loading: true });
    try {
      const ch = await getChunk(ref.chunk_id);
      setInspectChunk({ ref, text: ch.text || ref.excerpt, loading: false });
    } catch (e: any) {
      setInspectChunk({ ref, text: ref.excerpt, loading: false, error: e?.message });
    }
  };

  const fullMarkdown = useMemo(() => {
    if (!sections.length) return '';
    const uniqueNames = Array.from(
      new Set(sections.flatMap(s => (s.sources || []).map(r => r.source_name))),
    );
    const body = sections.map((s, idx) => `## ${idx + 1}. ${cleanHeadingTitle(s.title)}\n\n${s.content.trim()}`).join('\n\n');
    const refs = uniqueNames.length ? `\n\n## Tài liệu căn cứ\n\n${uniqueNames.map(n => `- ${n}`).join('\n')}` : '';
    return `# ${docTitle.trim() || 'Văn bản tổng hợp'}\n\n${body}${refs}\n`;
  }, [docTitle, sections]);

  const handleSaveDraft = async () => {
    if (!sections.length) return;
    if (!canSaveReports()) {
      setError('Bản nháp chỉ lưu được ở Không gian cá nhân. Ở Không gian tổ chức, hãy xuất trực tiếp ra Word / PDF.');
      return;
    }
    setSaving(true);
    setError('');
    const payload = {
      title: docTitle.trim() || 'Văn bản soạn thảo AI',
      template_id: templateId,
      tone,
      instruction,
      source_ids: selectedIds,
      sections,
      stats,
      markdown: fullMarkdown,
    };
    try {
      if (savedReportId) {
        await updateReport(savedReportId, payload, payload.title);
        setNotice('Đã cập nhật bản nháp.');
      } else {
        const res = await saveReport({
          kind: 'composer',
          title: payload.title,
          workspace_id: typeof workspaceId === 'string' && workspaceId.startsWith('ws_') ? workspaceId : null,
          payload,
        });
        setSavedReportId(res.report_id);
        setNotice('Đã lưu vào mục Kết quả & công việc.');
      }
      refreshDrafts();
    } catch (e: any) {
      setError(e?.message || 'Không lưu được bản nháp.');
    } finally {
      setSaving(false);
    }
  };

  const handleExportWord = async (mode: 'plain' | 'admin' | 'academic') => {
    setExporting(true);
    setError('');
    try {
      const filename = `${slugifyFile(docTitle)}.docx`;
      if (mode === 'plain') {
        saveBlob(filename, await exportDocx(fullMarkdown, undefined, true));
      } else {
        saveDocTemplate({
          org: docxMeta.org,
          unit: docxMeta.unit || '',
          place: docxMeta.place,
          signer: docxMeta.signer,
          advisor: docxMeta.advisor || '',
        });
        saveBlob(
          filename,
          await exportDocx(fullMarkdown, {
            mode,
            org: docxMeta.org,
            unit: docxMeta.unit || '',
            place: docxMeta.place,
            kind: docxMeta.kind,
            title: docxMeta.title || docTitle,
            signer: docxMeta.signer,
            advisor: docxMeta.advisor || '',
            include_charts: docxMeta.include_charts,
          }),
        );
      }
      setDocxFormMode(null);
      setOpenPop(null);
      setNotice(
        mode === 'academic'
          ? 'Đã xuất tệp Word mẫu Tiểu luận / Báo cáo học thuật (kèm trang bìa, mục lục, số trang và biểu đồ).'
          : 'Đã xuất tệp Word (.docx) thành công.',
      );
    } catch (e: any) {
      setError(e?.message || 'Không xuất được tệp Word.');
    } finally {
      setExporting(false);
    }
  };

  const handleAddNewSection = async (e: React.FormEvent) => {
    e.preventDefault();
    const titleTrim = newSecTitle.trim();
    if (!titleTrim || addingSec) return;
    if (!selectedIds.length) {
      setError('Cần chọn ít nhất 1 tài liệu nguồn trước khi viết bổ sung mục mới.');
      return;
    }
    setAddingSec(true);
    setError('');
    try {
      const created = await addComposerSection({
        doc_title: docTitle.trim() || 'Văn bản tổng hợp',
        template_id: templateId,
        tone,
        instruction: instruction.trim(),
        section_title: titleTrim,
        section_guidance: newSecGuidance.trim(),
        agent_id: newSecAgent,
        source_ids: selectedIds,
        existing_titles: sections.map(s => s.title),
      });
      setSections(prev => [...prev, created]);
      setNewSecTitle('');
      setNewSecGuidance('');
      setNewSecAgent('auto');
      setAddSecOpen(false);
      setNotice(`Đã viết nối thêm mục “${created.title}” bởi ${created.agent_name}.`);
    } catch (err: any) {
      setError(err?.message || 'Không thể viết thêm mục mới.');
    } finally {
      setAddingSec(false);
    }
  };

  const handleQuickUpload = async (list: FileList | null) => {
    const files = Array.from(list ?? []);
    if (!files.length) return;
    setUploading(true);
    setError('');
    autoSelectNewRef.current = true;
    try {
      for (const f of files) await onUploadFile(f);
      setNotice(`Đã nạp thêm ${files.length} tài liệu và tự động chọn làm nguồn.`);
    } catch (e: any) {
      autoSelectNewRef.current = false;
      setError(e?.message || 'Không tải được tệp lên.');
    } finally {
      setUploading(false);
    }
  };

  const completeCount = sections.filter(s => s.status === 'COMPLETE').length;
  const toneLabel = TONES.find(t => t.id === tone)?.label || 'Trang trọng';

  const renderSourcesPopover = (alignRight = false) => (
    <div className={`cmp-pop${alignRight ? ' is-right' : ''}`} role="dialog" aria-label="Chọn tài liệu nguồn">
      <div className="cmp-pop-head">
        <span>Tài liệu nguồn ({selectedIds.length}/{docs.length})</span>
        {docs.length > 0 && (
          <button
            type="button"
            className="cmp-link-btn"
            onClick={() => setSelectedIds(selectedIds.length === docs.length ? [] : docs.map(d => String(d.id)))}
          >
            {selectedIds.length === docs.length ? 'Bỏ chọn' : 'Chọn hết'}
          </button>
        )}
      </div>
      {docs.length > 4 && (
        <label className="cmp-doc-search">
          <Search size={13} />
          <input value={docSearch} onChange={e => setDocSearch(e.target.value)} placeholder="Tìm tài liệu…" />
        </label>
      )}
      {docs.length === 0 ? (
        <p style={{ margin: '6px 0', fontSize: 12.6, color: 'var(--muted)' }}>Kho chưa có tài liệu. Hãy tải tệp lên hoặc mở Google Drive.</p>
      ) : (
        <ul className="cmp-doc-list">
          {filteredDocs.map(d => {
            const id = String(d.id);
            const on = selectedIds.includes(id);
            return (
              <li key={id}>
                <label className={`cmp-doc-item${on ? ' is-on' : ''}`}>
                  <input type="checkbox" checked={on} onChange={() => toggleDoc(id)} />
                  <FileIcon name={d.source_file} size={18} />
                  <span className="cmp-doc-item-name">
                    <b title={d.source_file}>{d.source_file}</b>
                    <small>{lengthLabel(d)}</small>
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      )}
      <div className="cmp-pop-foot">
        <button type="button" className="btn btn-ghost is-sm" onClick={() => fileRef.current?.click()} disabled={uploading}>
          <Upload size={13} />{uploading ? 'Đang nạp…' : 'Tải tệp'}
        </button>
        {remoteImportEnabled && (
          <button type="button" className="btn btn-ghost is-sm" onClick={() => { setOpenPop(null); setDriveOpen(true); }}>
            <HardDrive size={13} />Google Drive
          </button>
        )}
      </div>
    </div>
  );

  return (
    <main className="pg cmp-shell">
      <input
        ref={fileRef}
        type="file"
        hidden
        multiple
        accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.sql,.png,.jpg,.jpeg"
        onChange={e => { const fs = e.target.files; e.target.value = ''; void handleQuickUpload(fs); }}
      />

      {!hasPaper ? (
        /* ==================== MÀN HÌNH 1: KHỞI TẠO TRUNG TÂM TỐI GIẢN ==================== */
        <div className="cmp-hero-wrap">
          <header className="cmp-hero-head">
            <h1>Bạn muốn soạn văn bản gì?</h1>
            <p>Nhập ngắn gọn mục tiêu hoặc chọn nhanh một mẫu — đội ngũ 11 Agent sẽ tự tổng hợp từ tài liệu của bạn kèm trích dẫn kiểm chứng.</p>
          </header>

          {error && <div className="note is-error" role="alert" style={{ width: '100%' }}><AlertCircle size={16} /><span>{error}</span></div>}
          {notice && <div className="note is-ok" role="status" style={{ width: '100%' }}><CheckCircle2 size={16} /><span>{notice}</span></div>}

          <div className="cmp-prompt-box">
            <textarea
              className="cmp-prompt-input"
              value={instruction}
              onChange={e => setInstruction(e.target.value)}
              onKeyDown={e => {
                if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !outlining) {
                  e.preventDefault();
                  void startCompose();
                }
              }}
              placeholder="Ví dụ: Soạn tờ trình tổng hợp tình hình tài chính Q4 và đề xuất điều chỉnh phúc lợi nhân sự 2026…"
              aria-label="Mô tả văn bản cần soạn"
            />
            <div className="cmp-prompt-bar">
              <div className="cmp-prompt-left">
                <div className="cmp-pop-anchor">
                  <button
                    type="button"
                    className={`cmp-pill-btn${openPop === 'sources' ? ' is-on' : ''}`}
                    onClick={() => setOpenPop(openPop === 'sources' ? null : 'sources')}
                  >
                    <FolderOpen size={14} />
                    <span>Tài liệu</span>
                    <em>{selectedIds.length}</em>
                  </button>
                  {openPop === 'sources' && renderSourcesPopover(false)}
                </div>

                <div className="cmp-pop-anchor">
                  <button
                    type="button"
                    className={`cmp-pill-btn${openPop === 'options' ? ' is-on' : ''}`}
                    onClick={() => setOpenPop(openPop === 'options' ? null : 'options')}
                  >
                    <SlidersHorizontal size={14} />
                    <span>{toneLabel}</span>
                    <ChevronDown size={13} />
                  </button>
                  {openPop === 'options' && (
                    <div className="cmp-pop" role="dialog" aria-label="Tùy chọn soạn thảo">
                      <div className="cmp-opt-row">
                        <span>Giọng văn</span>
                        <div className="cmp-tones">
                          {TONES.map(t => (
                            <button
                              key={t.id}
                              type="button"
                              className={`cmp-tone${tone === t.id ? ' is-on' : ''}`}
                              onClick={() => setTone(t.id)}
                            >
                              {t.label}
                            </button>
                          ))}
                        </div>
                      </div>
                      <label className="cmp-check-row">
                        <input
                          type="checkbox"
                          checked={reviewOutlineFirst}
                          onChange={e => { setReviewOutlineFirst(e.target.checked); if (!e.target.checked) setOutlineDraft(null); }}
                        />
                        <span>Cho tôi xem và chỉnh dàn ý trước khi viết</span>
                      </label>
                    </div>
                  )}
                </div>
              </div>

              <button
                type="button"
                className="cmp-go-btn"
                onClick={() => void startCompose()}
                disabled={outlining || !selectedIds.length}
              >
                {outlining ? <><span className="spin" />Đang lập dàn ý…</> : <><Sparkles size={15} />Soạn ngay</>}
              </button>
            </div>
          </div>

          {/* Hàng 6 chip mẫu 1 dòng siêu gọn */}
          <div className="cmp-chips" role="radiogroup" aria-label="Chọn nhanh loại văn bản">
            {TEMPLATE_CHIPS.map(({ id, label, prompt, Icon }) => {
              const active = templateId === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  className={`cmp-chip${active ? ' is-on' : ''}`}
                  onClick={() => {
                    setTemplateId(id);
                    templateTouched.current = true;
                    if (!instruction.trim() || TEMPLATE_CHIPS.some(c => c.prompt === instruction.trim())) {
                      setInstruction(prompt);
                    }
                    if (id === 'custom') {
                      setOutlineDraft(prev => prev && prev.length > 0 ? prev : CUSTOM_STARTER_OUTLINE.map(s => ({ ...s })));
                    } else if (!reviewOutlineFirst) {
                      setOutlineDraft(null);
                    }
                  }}
                >
                  <Icon size={14} />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>

          {/* Tùy chọn chỉnh dàn ý (chỉ hiện nếu người dùng chủ động bật) */}
          {outlineDraft && (
            <section className="cmp-outline-sheet">
              <div className="cmp-outline-sheet-head">
                <b>Dàn ý đề xuất ({outlineDraft.length} mục) — chỉnh nhanh hoặc bấm viết ngay</b>
                <button type="button" className="cmp-ico-btn" onClick={() => setOutlineDraft(null)} aria-label="Đóng dàn ý"><X size={15} /></button>
              </div>
              <div className="cmp-outline-list">
                {outlineDraft.map((row, idx) => (
                  <div key={row.id} className="cmp-outline-row">
                    <span className="cmp-outline-num">{idx + 1}</span>
                    <input
                      value={row.title}
                      onChange={e => setOutlineDraft(prev => prev ? prev.map((x, i) => (i === idx ? { ...x, title: e.target.value } : x)) : prev)}
                      aria-label={`Tiêu đề mục ${idx + 1}`}
                    />
                    <select
                      value={row.agent_id || 'auto'}
                      onChange={e => setOutlineDraft(prev => prev ? prev.map((x, i) => (i === idx ? { ...x, agent_id: e.target.value } : x)) : prev)}
                    >
                      <option value="auto">Tự động</option>
                      {specialists.map(sp => <option key={sp.agent_id} value={sp.agent_id}>{sp.agent_name}</option>)}
                    </select>
                    <button
                      type="button"
                      className="cmp-ico-btn"
                      onClick={() => setOutlineDraft(prev => (prev && prev.length > 1 ? prev.filter((_, i) => i !== idx) : prev))}
                      disabled={outlineDraft.length <= 1}
                      aria-label="Xóa mục"
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                ))}
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-ghost is-sm"
                  onClick={() => setOutlineDraft(prev => [...(prev || []), { id: `sec_${Date.now().toString(36)}`, title: 'Mục mới', guidance: '', agent_id: 'auto' }])}
                >
                  <Plus size={14} />Thêm mục
                </button>
                <button type="button" className="cmp-go-btn" onClick={() => void startCompose(outlineDraft)}>
                  <Wand2 size={14} />Viết theo dàn ý này
                </button>
              </div>
            </section>
          )}

          {/* Bản nháp gần đây (tối đa 3 thẻ gọn) */}
          {canSaveReports() && drafts.length > 0 && (
            <div className="cmp-recent">
              <span>Tiếp tục bản nháp gần đây</span>
              <div className="cmp-recent-grid">
                {drafts.slice(0, 3).map(d => (
                  <button key={d.report_id} type="button" className="cmp-recent-item" onClick={() => void loadSavedDraft(d.report_id)}>
                    <b title={d.title}>{d.title}</b>
                    <small>{new Date(d.updated_at ?? d.created_at).toLocaleString('vi-VN')}</small>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        /* ==================== MÀN HÌNH 2: TỜ GIẤY VĂN BẢN SẠCH ==================== */
        <div className="cmp-doc-wrap">
          <header className="cmp-toolbar">
            <div className="cmp-tb-left">
              <button type="button" className="btn btn-ghost is-sm" onClick={resetToHero}>
                <Plus size={14} />Soạn mới
              </button>
              <div className="cmp-pop-anchor">
                <button type="button" className="btn btn-ghost is-sm" onClick={() => setOpenPop(openPop === 'sources' ? null : 'sources')}>
                  <FolderOpen size={14} />Nguồn ({selectedIds.length})
                </button>
                {openPop === 'sources' && renderSourcesPopover(false)}
              </div>
              {canSaveReports() && drafts.length > 0 && (
                <div className="cmp-pop-anchor">
                  <button type="button" className="btn btn-ghost is-sm" onClick={() => { refreshDrafts(); setOpenPop(openPop === 'drafts' ? null : 'drafts'); }}>
                    <History size={14} />Bản nháp
                  </button>
                  {openPop === 'drafts' && (
                    <div className="cmp-pop" role="menu">
                      <div className="cmp-pop-head"><span>Bản nháp đã lưu</span></div>
                      <ul className="cmp-doc-list">
                        {drafts.slice(0, 10).map(d => (
                          <li key={d.report_id}>
                            <button type="button" className="cmp-export-item" onClick={() => void loadSavedDraft(d.report_id)}>
                              <FileText size={14} />
                              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{d.title}</span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="cmp-tb-right">
              {generating ? (
                <>
                  <span className="cmp-badge-busy"><span className="spin is-dark" />Đang viết…</span>
                  <button type="button" className="btn btn-ghost is-sm" onClick={() => abortRef.current?.abort()}>
                    <Square size={13} />Dừng
                  </button>
                </>
              ) : (
                <>
                  {sections.length > 0 && (
                    <span className="cmp-badge-ok">
                      <CheckCircle2 size={13} />{completeCount}/{sections.length} đủ căn cứ
                    </span>
                  )}
                  {canSaveReports() && sections.length > 0 && (
                    <button type="button" className="btn btn-ghost is-sm" onClick={() => void handleSaveDraft()} disabled={saving}>
                      {saving ? <span className="spin is-dark" /> : <Save size={14} />}
                      <span>{savedReportId ? 'Cập nhật' : 'Lưu'}</span>
                    </button>
                  )}
                  {sections.length > 0 && (
                    <div className="cmp-pop-anchor">
                      <button
                        type="button"
                        className="btn btn-dark is-sm"
                        onClick={() => { setDocxFormMode(null); setOpenPop(openPop === 'export' ? null : 'export'); }}
                        disabled={exporting}
                      >
                        <Download size={14} />Xuất tệp <ChevronDown size={13} />
                      </button>
                      {openPop === 'export' && (
                        <div className={`cmp-pop is-right cmp-export-menu${docxFormMode ? ' is-wide' : ''}`} role="menu">
                          {!docxFormMode ? (
                            <>
                              <button type="button" className="cmp-export-item" onClick={() => void handleExportWord('plain')} disabled={exporting}>
                                <FileText size={15} /><span>Tải Word (.docx)</span><small>+ Biểu đồ</small>
                              </button>
                              <button
                                type="button"
                                className="cmp-export-item"
                                onClick={() => {
                                  setDocxMeta({ ...loadDocTemplate(), kind: 'tieu_luan', title: docTitle, include_charts: true });
                                  setDocxFormMode('academic');
                                }}
                              >
                                <BookOpen size={15} /><span>Word mẫu Tiểu luận / Báo cáo</span>
                              </button>
                              <button
                                type="button"
                                className="cmp-export-item"
                                onClick={() => {
                                  const tplKind = TEMPLATE_CHIPS.find(c => c.id === templateId)?.docxKind || 'bao_cao';
                                  setDocxMeta({ ...loadDocTemplate(), kind: tplKind, title: docTitle, include_charts: true });
                                  setDocxFormMode('admin');
                                }}
                              >
                                <FileSpreadsheet size={15} /><span>Word mẫu hành chính</span><small>NĐ 30</small>
                              </button>
                              <button type="button" className="cmp-export-item" onClick={() => { setOpenPop(null); try { printPdf(docTitle || 'Văn bản', fullMarkdown); } catch (e: any) { setError(e.message); } }}>
                                <Printer size={15} /><span>In / Lưu thành PDF</span>
                              </button>
                              <button type="button" className="cmp-export-item" onClick={() => { setOpenPop(null); download(`${slugifyFile(docTitle)}.md`, fullMarkdown, 'text/markdown'); }}>
                                <Download size={15} /><span>Tải Markdown (.md)</span>
                              </button>
                            </>
                          ) : docxFormMode === 'academic' ? (
                            <div className="cmp-tpl-form">
                              <div className="cmp-pop-head">
                                <span>Mẫu Tiểu luận / Báo cáo học thuật</span>
                                <button type="button" className="cmp-ico-btn" onClick={() => setDocxFormMode(null)} aria-label="Quay lại"><X size={14} /></button>
                              </div>
                              <label>Loại tài liệu
                                <select value={docxMeta.kind} onChange={e => setDocxMeta({ ...docxMeta, kind: e.target.value })}>
                                  {Object.entries(ACADEMIC_KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                                </select>
                              </label>
                              <label>Trường / Cơ quan chủ quản
                                <input value={docxMeta.org} onChange={e => setDocxMeta({ ...docxMeta, org: e.target.value })} placeholder="VD: Trường Đại học Duy Tân" />
                              </label>
                              <label>Khoa / Đơn vị
                                <input value={docxMeta.unit || ''} onChange={e => setDocxMeta({ ...docxMeta, unit: e.target.value })} placeholder="VD: Khoa Công nghệ Thông tin" />
                              </label>
                              <label>Giảng viên hướng dẫn / Người duyệt
                                <input value={docxMeta.advisor || ''} onChange={e => setDocxMeta({ ...docxMeta, advisor: e.target.value })} placeholder="VD: ThS. Lê Văn Tịnh" />
                              </label>
                              <label>Sinh viên / Nhóm thực hiện
                                <input value={docxMeta.signer} onChange={e => setDocxMeta({ ...docxMeta, signer: e.target.value })} placeholder="VD: Nhóm C1SE.27" />
                              </label>
                              <label>Địa danh
                                <input value={docxMeta.place} onChange={e => setDocxMeta({ ...docxMeta, place: e.target.value })} placeholder="Đà Nẵng" />
                              </label>
                              <label className="cmp-check-row">
                                <input type="checkbox" checked={docxMeta.include_charts} onChange={e => setDocxMeta({ ...docxMeta, include_charts: e.target.checked })} />
                                <span>Nhúng biểu đồ Word thật từ bảng số liệu</span>
                              </label>
                              <button type="button" className="btn btn-dark is-sm" onClick={() => void handleExportWord('academic')} disabled={exporting}>
                                {exporting ? 'Đang tạo…' : 'Tải Word Tiểu luận / Báo cáo'}
                              </button>
                            </div>
                          ) : (
                            <div className="cmp-tpl-form">
                              <div className="cmp-pop-head">
                                <span>Mẫu hành chính (Nghị định 30)</span>
                                <button type="button" className="cmp-ico-btn" onClick={() => setDocxFormMode(null)} aria-label="Quay lại"><X size={14} /></button>
                              </div>
                              <label>Loại văn bản
                                <select value={docxMeta.kind} onChange={e => setDocxMeta({ ...docxMeta, kind: e.target.value })}>
                                  {Object.entries(DOC_KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                                </select>
                              </label>
                              <label>Cơ quan / Đơn vị
                                <input value={docxMeta.org} onChange={e => setDocxMeta({ ...docxMeta, org: e.target.value })} placeholder="VD: Công ty ABC" />
                              </label>
                              <label>Địa danh
                                <input value={docxMeta.place} onChange={e => setDocxMeta({ ...docxMeta, place: e.target.value })} placeholder="Đà Nẵng" />
                              </label>
                              <label>Người ký
                                <input value={docxMeta.signer} onChange={e => setDocxMeta({ ...docxMeta, signer: e.target.value })} placeholder="Họ và tên" />
                              </label>
                              <label className="cmp-check-row">
                                <input type="checkbox" checked={docxMeta.include_charts} onChange={e => setDocxMeta({ ...docxMeta, include_charts: e.target.checked })} />
                                <span>Nhúng biểu đồ Word thật từ bảng số liệu</span>
                              </label>
                              <button type="button" className="btn btn-dark is-sm" onClick={() => void handleExportWord('admin')} disabled={exporting}>
                                {exporting ? 'Đang tạo…' : 'Tải Word theo mẫu'}
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          </header>

          {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
          {notice && <div className="note is-ok" role="status"><CheckCircle2 size={16} /><span>{notice}</span></div>}

          <article className="cmp-paper" aria-label="Bản thảo văn bản">
            <textarea
              className="cmp-paper-title"
              rows={1}
              value={docTitle}
              onChange={e => setDocTitle(e.target.value)}
              placeholder="Đang tạo tiêu đề văn bản…"
              aria-label="Tiêu đề văn bản"
            />
            <div className="cmp-paper-meta">
              <span>{selectedIds.length} tài liệu nguồn</span>
              <span>Giọng văn: {toneLabel}</span>
              {stats && <span>{(stats.totalLatencyMs / 1000).toFixed(1)}s · {stats.totalTokens.toLocaleString('vi-VN')} token</span>}
            </div>

            {sections.map((sec, idx) => {
              const isEditing = editingId === sec.section_id;
              const isRewriting = rewritingId === sec.section_id;
              const isCustom = customRewriteId === sec.section_id;
              const dotCls = sec.status === 'COMPLETE' ? 'is-ok' : sec.status === 'PARTIAL' ? 'is-warn' : 'is-none';
              const dotText = sec.status === 'COMPLETE' ? 'Đủ căn cứ' : sec.status === 'PARTIAL' ? 'Cần đối chiếu' : 'Thiếu tài liệu';

              return (
                <section key={sec.section_id} className={`cmp-block${isEditing ? ' is-editing' : ''}${isCustom ? ' is-custom' : ''}`}>
                  <div className="cmp-block-head">
                    <h2>{idx + 1}. {cleanHeadingTitle(sec.title)}</h2>
                    <div className="cmp-block-tools">
                      {isEditing ? (
                        <>
                          <button type="button" className="cmp-act is-on" onClick={() => { setSections(prev => prev.map(x => (x.section_id === sec.section_id ? { ...x, content: editDraft, edited: true } : x))); setEditingId(null); }}>
                            <Check size={12} />Xong
                          </button>
                          <button type="button" className="cmp-act" onClick={() => setEditingId(null)}>Hủy</button>
                        </>
                      ) : (
                        <>
                          <button type="button" className="cmp-act" onClick={() => { setEditingId(sec.section_id); setEditDraft(sec.content); }} disabled={isRewriting || generating}><Pencil size={11} />Sửa</button>
                          <button type="button" className="cmp-act" onClick={() => void handleRewriteSection(sec, 'shorten')} disabled={isRewriting || generating}><Minimize2 size={11} />Rút gọn</button>
                          <button type="button" className="cmp-act" onClick={() => void handleRewriteSection(sec, 'expand')} disabled={isRewriting || generating}><Maximize2 size={11} />Chi tiết</button>
                          <button type="button" className="cmp-act" onClick={() => void handleRewriteSection(sec, 'table')} disabled={isRewriting || generating}><Table2 size={11} />Bảng</button>
                          <button type="button" className={`cmp-act${isCustom ? ' is-on' : ''}`} onClick={() => { setCustomRewriteId(isCustom ? null : sec.section_id); setCustomRewriteText(''); }} disabled={isRewriting || generating}><RefreshCw size={11} />Viết lại</button>
                          <button type="button" className="cmp-ico-btn" onClick={() => setSections(prev => prev.filter(x => x.section_id !== sec.section_id))} disabled={isRewriting || generating} aria-label="Xóa mục"><Trash2 size={13} /></button>
                        </>
                      )}
                    </div>
                  </div>

                  {isCustom && (
                    <form
                      className="cmp-rewrite-bar"
                      onSubmit={e => { e.preventDefault(); void handleRewriteSection(sec, 'custom', customRewriteText); }}
                    >
                      <input
                        value={customRewriteText}
                        onChange={e => setCustomRewriteText(e.target.value)}
                        placeholder="Nhập yêu cầu chỉnh sửa cho riêng mục này…"
                        autoFocus
                      />
                      <button type="submit" className="btn btn-dark is-sm" disabled={isRewriting || !customRewriteText.trim()}>Áp dụng</button>
                    </form>
                  )}

                  <div className="cmp-block-body">
                    {isRewriting ? (
                      <div className="cmp-skel" role="status"><i /><i /><i /></div>
                    ) : isEditing ? (
                      <textarea className="cmp-edit-area" value={editDraft} onChange={e => setEditDraft(e.target.value)} aria-label={`Sửa mục ${sec.title}`} />
                    ) : (
                      <div className="md"><Markdown text={sec.content} enableCharts /></div>
                    )}
                  </div>

                  {((sec.warnings?.length ?? 0) > 0 || (sec.missing_info?.length ?? 0) > 0) && (
                    <div className="cmp-warn-inline">
                      <b>Kiểm định căn cứ:</b>{' '}
                      {[...(sec.warnings || []), ...(sec.missing_info || []).map(m => `Thiếu nguồn: ${m}`)].join(' · ')}
                    </div>
                  )}

                  <footer className="cmp-block-foot">
                    <span className={`cmp-dot ${dotCls}`}>{dotText}</span>
                    <span>· {sec.agent_name}{sec.edited ? ' · Đã chỉnh tay' : ''}</span>
                    {(sec.sources || []).map(ref => (
                      <button key={ref.chunk_id} type="button" className="cmp-cite-pill" onClick={() => void openCitationChunk(ref)}>
                        <FileText size={11} /><span>{ref.source_name} · {partLabel(ref.chunk_id)}</span>
                      </button>
                    ))}
                  </footer>
                </section>
              );
            })}

            {liveStatus && (
              <div>
                <div className="cmp-live-row" role="status"><span className="spin is-dark" /><span>{liveStatus}</span></div>
                <div className="cmp-skel"><i /><i /><i /></div>
              </div>
            )}

            {/* Nút viết bổ sung mục mới ngay cuối tờ giấy */}
            {!generating && sections.length > 0 && (
              <div className="cmp-add-sec">
                {!addSecOpen ? (
                  <button type="button" className="cmp-add-sec-btn" onClick={() => setAddSecOpen(true)}>
                    <Plus size={15} />
                    <span>Thêm mục mới để 11 Agent viết tiếp</span>
                  </button>
                ) : (
                  <form className="cmp-add-sec-form" onSubmit={e => void handleAddNewSection(e)}>
                    <div className="cmp-add-sec-head">
                      <b>Viết nối thêm mục mới (không ảnh hưởng các mục trên)</b>
                      <button type="button" className="cmp-ico-btn" onClick={() => { if (!addingSec) setAddSecOpen(false); }} aria-label="Đóng"><X size={14} /></button>
                    </div>
                    <div className="cmp-add-sec-row">
                      <input
                        value={newSecTitle}
                        onChange={e => setNewSecTitle(e.target.value)}
                        placeholder="Nhập tiêu đề mục muốn bổ sung (VD: Phân tích rủi ro & phương án dự phòng)…"
                        disabled={addingSec}
                        autoFocus
                        required
                      />
                      <select value={newSecAgent} onChange={e => setNewSecAgent(e.target.value)} disabled={addingSec} aria-label="Chọn chuyên gia viết">
                        <option value="auto">Tự động (11 Agent)</option>
                        {specialists.map(sp => <option key={sp.agent_id} value={sp.agent_id}>{sp.agent_name}</option>)}
                      </select>
                    </div>
                    <div className="cmp-add-sec-row">
                      <input
                        value={newSecGuidance}
                        onChange={e => setNewSecGuidance(e.target.value)}
                        placeholder="Gợi ý trọng tâm cho mục này (tùy chọn)…"
                        disabled={addingSec}
                      />
                      <button type="submit" className="cmp-go-btn" style={{ height: 34, padding: '0 16px', fontSize: 13 }} disabled={addingSec || !newSecTitle.trim()}>
                        {addingSec ? <><span className="spin" />Đang viết…</> : <><Sparkles size={13} />Viết mục này</>}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </article>
        </div>
      )}

      {/* Modal xem đoạn gốc khi bấm chip trích dẫn */}
      {inspectChunk && (
        <StudioModal
          labelId="cmp-chunk-title"
          icon={<FileIcon name={inspectChunk.ref.source_name} size={20} />}
          title={inspectChunk.ref.source_name}
          subtitle={`Đoạn #${inspectChunk.ref.index + 1} · Mã trích dẫn: ${inspectChunk.ref.chunk_id}`}
          onClose={() => setInspectChunk(null)}
          footer={<button type="button" className="btn btn-dark" onClick={() => setInspectChunk(null)}>Đóng</button>}
        >
          {inspectChunk.loading && <p className="muted-line"><span className="spin is-dark" />Đang tải đoạn gốc…</p>}
          {inspectChunk.error && <p className="note is-error">{inspectChunk.error}</p>}
          <pre className="cmp-chunk-pre">{inspectChunk.text}</pre>
        </StudioModal>
      )}

      {/* Hộp thoại Google Drive Picker */}
      <GoogleDriveModal
        open={driveOpen}
        onClose={() => setDriveOpen(false)}
        workspaceId={workspaceId}
        onImported={async count => {
          autoSelectNewRef.current = true;
          await onRefreshDocs?.();
          setNotice(`Đã nhập ${count} tài liệu từ Google Drive và tự động chọn làm nguồn.`);
        }}
        onUploadFile={onUploadFile}
        onImportUrl={onImportRemote}
        onOpenUrlImport={onImportRemote ? () => setUrlOpen(true) : undefined}
        inOrg={inOrg}
        orgLevel={orgLevel}
        terms={terms}
      />

      {onImportRemote && (
        <RemoteImportModal
          open={urlOpen}
          onClose={() => setUrlOpen(false)}
          onImport={onImportRemote}
          onOpenGoogleDrive={() => setDriveOpen(true)}
          inOrg={inOrg}
          orgLevel={orgLevel}
          terms={terms}
        />
      )}
    </main>
  );
};
