import { motionAllowed } from './utils/motion';
import { OcrReviewHost } from './components/OcrReviewHost';
import { UploadScopeHost, askUploadScope } from './components/UploadScope';
import { flushSync } from 'react-dom';
import { percent } from './utils/measurement';
import { safeNext, searchForTab, tabFromSearch } from './utils/tabUrl';
import './styles/studio-2026.css';
import '@fontsource-variable/inter-tight';
import './styles/studio-glass.css';
import './styles/studio-system.css';
import { StudioBackdrop, useStudioMotion } from './components/StudioMotion';
import { Command, CommandPalette } from './components/CommandPalette';
import { armIntro, shouldPlayIntro, StudioIntro } from './components/StudioIntro';
import { PageGuide } from './components/PageGuide';
import gsap from 'gsap';
import { Bell, BookOpen, Bot, Brain, FilePenLine, FolderOpen, Inbox, Users, BarChart3, ClipboardCheck, Shield, EyeOff, FileSearch, FlaskConical, GitCompareArrows, MessageSquarePlus, MessagesSquare, Sparkles } from 'lucide-react';
import React, { useState, useEffect, useRef, lazy, Suspense } from 'react';
import { Routes, Route, Navigate, Link, useLocation, useNavigate } from 'react-router-dom';
import { Scale, Wrench } from 'lucide-react';
import { PageBoundary } from '../PageBoundary';
import type { SavedReport, UploadScope } from './services/api';
import { NoticeCards } from './components/ux/NoticeCards';
import { startLive, useLive } from './services/live';
import { REPORT_TOOL, setPendingReport } from './utils/pendingReport';
import { Topbar } from './components/Topbar';
import { Header } from './components/Header';
import { LeftPanel } from './components/LeftPanel';
import { Workspace as WorkspaceView } from './components/Workspace';
import { ConversationHistory } from './components/ConversationHistory';
import './components/profile/tools.css';
import { DocumentChunksModal } from './components/DocumentChunksModal';
import { RetrievalPlaygroundModal } from './components/RetrievalPlaygroundModal';
import './components/profile/profile.css';
import './components/casework.css';
import { AdminPortal } from './components/admin/AdminPortal';
import './styles/pages-2b.css';
import { OrgView } from './components/OrgView';
import './styles/composer.css';
import './styles/results-hub.css';
import './styles/avatar.css';
import { MemoryModal } from './components/MemoryModal';
import './styles/compare.css';
import './styles/org.css';
import './styles/studio-shell.css';
import './components/brand-logo.css';
import './styles/admin-portal.css';
import { ResultsHub, HubTab } from './components/ResultsHub';
import { orgNoteText } from './components/Header';
// mỗi trang một gói mã, chỉ tải khi mở (AUD-09). CSS vẫn nạp sẵn ở trên theo thứ tự cũ để không đổi lớp đè kiểu dáng.
const BenchmarkLab = lazy(() => import('./components/BenchmarkLab').then(m => ({ default: m.BenchmarkLab })));
const DatabaseExplorer = lazy(() => import('./components/DatabaseExplorer').then(m => ({ default: m.DatabaseExplorer })));
const ToolkitView = lazy(() => import('./components/ToolkitView').then(m => ({ default: m.ToolkitView })));
const EvaluationView = lazy(() => import('./components/EvaluationView').then(m => ({ default: m.EvaluationView })));
const DoiChungView = lazy(() => import('./components/doichung/DoiChungView').then(m => ({ default: m.DoiChungView })));
const BlindRatingView = lazy(() => import('./components/BlindRatingView').then(m => ({ default: m.BlindRatingView })));
const UsersAdminView = lazy(() => import('./components/UsersAdminView').then(m => ({ default: m.UsersAdminView })));
const ConsistencyView = lazy(() => import('./components/ConsistencyView').then(m => ({ default: m.ConsistencyView })));
const DocumentProfileView = lazy(() => import('./components/DocumentProfileView').then(m => ({ default: m.DocumentProfileView })));
const OverviewView = lazy(() => import('./components/OverviewView').then(m => ({ default: m.OverviewView })));
const LibraryView = lazy(() => import('./components/LibraryView').then(m => ({ default: m.LibraryView })));
const ComposerView = lazy(() => import('./components/ComposerView').then(m => ({ default: m.ComposerView })));
const SavedResultsView = lazy(() => import('./components/SavedResultsView').then(m => ({ default: m.SavedResultsView })));
const TasksView = lazy(() => import('./components/TasksView').then(m => ({ default: m.TasksView })));
const SettingsView = lazy(() => import('./components/SettingsView').then(m => ({ default: m.SettingsView })));
const CompareView = lazy(() => import('./components/CompareView').then(m => ({ default: m.CompareView })));
const NotificationsView = lazy(() => import('./components/NotificationsView').then(m => ({ default: m.NotificationsView })));
const QuickGuideView = lazy(() => import('./components/QuickGuideView').then(m => ({ default: m.QuickGuideView })));
const LandingPage = lazy(() => import('./pages/LandingPage').then(module => ({default: module.LandingPage}))); 
const LandingNew = lazy(() => import('./pages/LandingNew').then(m => ({ default: m.LandingNew })));
const ThuChuongPage = lazy(() => import('./pages/ThuChuongPage').then(m => ({ default: m.ThuChuongPage })));
const ThuHuongPage = lazy(() => import('./pages/ThuHuongPage').then(m => ({ default: m.ThuHuongPage })));
const LandingCalm = lazy(() => import('./pages/LandingCalm').then(m => ({ default: m.LandingCalm })));
// Văn phòng 3D (three.js) nằm ở gói riêng, chỉ tải khi mở trang này
const loadOffice = () => import('./office3d/OfficeView');
const OfficeView = lazy(loadOffice);
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { ForgotPasswordPage } from './pages/ForgotPasswordPage';
import { RobotProvider, useRobotAssistant } from './components/robot/RobotContext';
import './styles/shell-2026.css';  // khung mới (Đợt 1–2): nạp sau CSS của các thành phần
import './styles/calm-2026.css';   // bảng màu tiết chế (20/11): nạp cuối cùng
import './styles/composer-2026.css'; // khung chat trang chính (24/11)
import './styles/topbar-2026.css'; // cụm góc phải, ngày/đêm, trang Thông báo (21/11)
import './styles/context-2026.css'; // cột ngữ cảnh bên phải (21/11)
import { forgetPages } from './utils/pages';
import './styles/pages-2026.css'; // Sức khỏe kho, So sánh phiên bản (21/11)
import './styles/chat-2026.css';    // ô chat: quá trình xử lý, bảng, nguồn, ảnh dán (21/11)
import './styles/context-v2.css'; // cột ngữ cảnh bản 5 + thẻ Đang xử lý (05/12)
import { 
  analyzeQuery, 
  getReport,
  getDocuments, 
  uploadDocument, 
  importRemoteDocument,
  seedSampleDocs, 
  SAMPLE_PACKS,
  clearDocuments, 
  deleteDocument,
  getTelemetry, 
  listConversations,
  deleteWorkspace,
  Conversation,
  getHealth,
  getWorkspaces,
  createWorkspace,
  getMe,
  logout,
  libraryQuality,
  setOrgScope,
  setDomainPack,
  packLabel,
  renameWorkspace,
  updateSpace,
  DomainPack,
  isOrgId,
  joinSpace,
  Classification,
  orgTerms,
} from './services/api';
import { 
  DocumentInfo, 
  TelemetryRecord, 
  HealthResponse, 
  ExecutionMode, 
  ModeExecutionResult,
  NavigationTab,
  User,
  Workspace
} from './types';
function DashboardWorkspace({
  user,
  onLogout,
  onUserChange
}: {
  user: User | null;
  onLogout: () => void;
  onUserChange: (u: User) => void;
}) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [telemetryLogs, setTelemetryLogs] = useState<TelemetryRecord[]>([]);
  const [mode, setMode] = useState<ExecutionMode>('proposed_adaptive');
  // trang đang mở nằm trong URL (?tab=): tải lại, Back/Forward và gửi liên kết giữ đúng trang
  const { search } = useLocation();
  const navigate = useNavigate();
  const activeTab = tabFromSearch(search);
  const setActiveTab = React.useCallback((tab: NavigationTab) => {
    const next = searchForTab(window.location.search, tab);
    if (next !== window.location.search) navigate({ pathname: '/studio', search: next });
  }, [navigate]);
  // Văn phòng 3D: dựng một lần rồi giữ lại khi sang trang khác (ẩn đi, tự dừng vẽ), vào lại không phải dựng lại cảnh
  const [officeMounted, setOfficeMounted] = useState(false);
  useEffect(() => { if (activeTab === 'office') setOfficeMounted(true); }, [activeTab]);
  useEffect(() => {
    // tải sẵn mã văn phòng khi máy rảnh để lần bấm đầu không phải chờ tải gói three.js
    const w = window as Window & { requestIdleCallback?: (cb: () => void, o?: { timeout: number }) => number };
    const run = () => { void loadOffice(); };
    const id = w.requestIdleCallback ? w.requestIdleCallback(run, { timeout: 8000 }) : window.setTimeout(run, 4000);
    return () => { if (!w.requestIdleCallback) window.clearTimeout(id); };
  }, []);
  const [portal, setPortal] = useState<'research' | 'admin'>(() => { try { return localStorage.getItem('orchestriq-portal') === 'admin' ? 'admin' : 'research'; } catch { return 'research'; } });
  const adminMode = user?.role === 'admin' && portal === 'admin';
  const switchPortal = (p: 'research' | 'admin') => { setPortal(p); try { localStorage.setItem('orchestriq-portal', p); } catch { /* chế độ riêng tư */ } };
  const [prefill, setPrefill] = useState<{ text: string; key: number; sourceId?: string; sourceName?: string } | null>(null);
  // Câu người dùng gõ ở ô hỏi trên landing: đặt sẵn vào ô chat khi Studio mở, không tự gửi.
  useEffect(() => { try { const q = sessionStorage.getItem('orchestriq-ask'); if (q) { sessionStorage.removeItem('orchestriq-ask'); setPrefill({ text: q.slice(0, 500), key: Date.now() }); } } catch { /* trình duyệt chặn bộ nhớ phiên */ } }, []);
  const [isMobileDrawerOpen, setIsMobileDrawerOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  // thẻ So sánh trong chat → trang So sánh phiên bản với đúng cặp tài liệu
  const [comparePair, setComparePair] = useState<{ old: string; new: string } | null>(null);
  // việc cần xem xét → đúng tài liệu ở trang Tài liệu, đúng hai tệp ở trang Mâu thuẫn
  const [libraryFind, setLibraryFind] = useState('');
  const [conflictIds, setConflictIds] = useState<string[]>([]);
  useEffect(() => { if (activeTab !== 'library') setLibraryFind(''); if (activeTab !== 'consistency') setConflictIds([]); }, [activeTab]);
  const [composerReportId, setComposerReportId] = useState<string | null>(null);
  const [hubTab, setHubTab] = useState<HubTab>('saved');
  const [toolTarget, setToolTarget] = useState<{ pack: string; id: string; seed?: string; key?: number } | null>(null);
  useEffect(() => { if (activeTab !== 'toolkit') setToolTarget(null); }, [activeTab]);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [memoryRev, setMemoryRev] = useState(0);
  useEffect(() => {
    const on = (e: Event) => { const d = (e as CustomEvent).detail; if (d?.old && d?.new) { setComparePair({ old: d.old, new: d.new }); setActiveTab('compare'); } };
    window.addEventListener('oq-open-compare', on);
    // lối đi chung từ thẻ kỹ năng / lệnh "/" sang một trang hoặc một kỹ năng trong danh mục
    const go = (e: Event) => { const d = (e as CustomEvent).detail; if (typeof d === 'string') setActiveTab(d as NavigationTab); };
    const tool = (e: Event) => { const d = (e as CustomEvent).detail; if (d?.pack && d?.id) { setToolTarget({ pack: d.pack, id: d.id, seed: d.seed, key: Date.now() }); setActiveTab('toolkit'); } };
    const openMem = () => { if (user) setMemoryOpen(true); };
    window.addEventListener('oq-go', go); window.addEventListener('oq-open-tool', tool); window.addEventListener('oq-open-memory', openMem);
    return () => { window.removeEventListener('oq-open-compare', on); window.removeEventListener('oq-go', go); window.removeEventListener('oq-open-tool', tool); window.removeEventListener('oq-open-memory', openMem); };
  }, [user]);
  const [toast, setToast] = useState<{ text: string; tone: 'error' | 'ok' | 'warn' } | null>(null);
  const [freshDoc, setFreshDoc] = useState<{ id: string; name: string } | null>(null);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 6000);
    return () => window.clearTimeout(t);
  }, [toast]);

  // Robot Assistant Controls
  const { setState: setRobotState, speak: robotSpeak } = useRobotAssistant();

  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  // nhớ không gian vừa dùng (tiện ích riêng của trình duyệt); không còn quyền thì refreshState tự về không gian đầu tiên
  const wsKey = `orchestriq-ws-${user?.id ?? ''}`;
  const [currentWorkspaceId, setCurrentWorkspaceId] = useState<number | string>(() => { try { return localStorage.getItem(wsKey) || 0; } catch { return 0; } });
  useEffect(() => { try { if (currentWorkspaceId) localStorage.setItem(wsKey, String(currentWorkspaceId)); } catch { /* chế độ riêng tư */ } }, [currentWorkspaceId]);

  // Analysis & Ingestion States
  const [resultsMap, setResultsMap] = useState<Record<string, ModeExecutionResult>>({});
  const [isAblationRunning, setIsAblationRunning] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const refreshConversations = () => { if (user && currentWorkspaceId) listConversations(currentWorkspaceId).then(setConversations).catch(() => undefined); };
  const [isUploading, setIsUploading] = useState(false);
  const [isSeeding, setIsSeeding] = useState(false);

  // Knowledge Base Modals State (Phase 3)
  const [selectedDocForInspection, setSelectedDocForInspection] = useState<DocumentInfo | null>(null);
  const [isChunksModalOpen, setIsChunksModalOpen] = useState(false);
  const [isPlaygroundModalOpen, setIsPlaygroundModalOpen] = useState(false);
  const [playgroundInitialQuery, setPlaygroundInitialQuery] = useState('');

  setOrgScope(currentWorkspaceId);
  const totalChunks = documents.reduce((n, d) => n + (d.chunks_count || 0), 0);
  const currentWs = workspaces.find(w => w.id === currentWorkspaceId);
  const [profileSource, setProfileSource] = useState('');  // Thư viện → Hồ sơ tài liệu của đúng tài liệu
  // Việc cần làm chỉ có trong tổ chức: đổi sang không gian cá nhân thì về Không gian làm việc
  const inOrg = isOrgId(currentWorkspaceId);
  setDomainPack('office');
  // Đội ngũ 11 Agent 3D tự động định tuyến đa ngành, không khóa bộ lọc theo gói Phần mềm cũ
  const isSoftware = false;

  const refreshSequence = useRef(0);
  const selectedWorkspace = useRef(currentWorkspaceId);
  selectedWorkspace.current = currentWorkspaceId;
  const refreshState = async () => {
    const sequence = ++refreshSequence.current;
    try {
      const wsList = await getWorkspaces();
      if (sequence !== refreshSequence.current) return;
      setWorkspaces(wsList);
      if (!wsList.some(ws => ws.id === currentWorkspaceId)) {
        setCurrentWorkspaceId(wsList[0]?.id ?? 0); setActiveConversationId(null); // vừa bị gỡ khỏi tổ chức: không giữ hội thoại của nơi đó
        return;
      }
      const [h, docs] = await Promise.all([getHealth(currentWorkspaceId), getDocuments(currentWorkspaceId)]);
      if (sequence !== refreshSequence.current || selectedWorkspace.current !== currentWorkspaceId) return;
      setHealth(h); setDocuments(docs);
    } catch (err) {
      console.error('Không tải được trạng thái workspace:', err);
    }
  };

  useEffect(() => {
    setDocuments([]); setTelemetryLogs([]); setResultsMap({}); setHealth(null); setConversations([]);
    refreshConversations();
    setSelectedDocForInspection(null); setIsChunksModalOpen(false); setIsPlaygroundModalOpen(false);
    refreshState();
    const interval = setInterval(() => { if (!document.hidden) void refreshState(); }, 15000);
    return () => { clearInterval(interval); refreshSequence.current++; };
  }, [currentWorkspaceId]);
  // người khác vừa chia sẻ, đổi quyền, mời, gỡ…: cập nhật ngay; lượt hỏi 15 giây ở trên chỉ còn là dự phòng
  useEffect(() => (user ? startLive() : undefined), [user?.id]);
  useLive(() => { void refreshState(); refreshConversations(); });

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get('join');
    if (!token) return;
    navigate({ pathname: '/studio', search: '' }, { replace: true });
    joinSpace(token).then(r => { setToast({ text: `Đã gửi yêu cầu vào "${r.space_name}". Bạn vào được sau khi được duyệt.`, tone: 'ok' }); setActiveTab('organization'); })
      .catch(e => setToast({ text: e.message, tone: 'error' }));
  }, []);

  // Nhật ký lượt chạy chỉ cần ở trang Thực nghiệm.
  const refreshTelemetry = () => getTelemetry(currentWorkspaceId).then(setTelemetryLogs).catch(() => undefined);
  useEffect(() => { if (activeTab === 'benchmarks') void refreshTelemetry(); }, [activeTab]);
  const [intro, setIntro] = useState(shouldPlayIntro);
  useStudioMotion(activeTab, !intro);
  const endIntro = () => {
    setIntro(false);
    if (!!motionAllowed() && window.innerWidth >= 1024)
      gsap.fromTo('.st-app > .sb', { x: -36, opacity: 0 }, { x: 0, opacity: 1, duration: 0.7, ease: 'power3.out', clearProps: 'transform,opacity' });
  };
  const [paletteOpen, setPaletteOpen] = useState(false);
  // chế độ sáng/tối: tiện ích riêng của người xem, lưu trong trình duyệt (lỗi thì về sáng)
  const [theme, setTheme] = useState<'light' | 'dark'>(() => { try { return localStorage.getItem('studio-theme') === 'dark' ? 'dark' : 'light'; } catch { return 'light'; } });
  // đổi sáng/tối: giao diện mới lan ra thành vòng tròn từ đúng chỗ bấm (View Transitions API); trình duyệt không hỗ trợ thì đổi ngay
  const changeTheme = (t: 'light' | 'dark', at?: { x: number; y: number }) => {
    const apply = () => { flushSync(() => setTheme(t)); try { localStorage.setItem('studio-theme', t); } catch { /* bỏ qua */ } };
    const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };
    // trang đang ẩn (tab nền): không có khung hình để chạy hiệu ứng, đổi ngay để giao diện không kẹt
    if (t === theme || !doc.startViewTransition || !motionAllowed() || document.visibilityState !== 'visible') { apply(); return; }
    const x = at?.x ?? window.innerWidth - 40, y = at?.y ?? window.innerHeight - 40;
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    const vt = doc.startViewTransition(apply);
    vt.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 700, easing: 'cubic-bezier(.16,1,.3,1)', pseudoElement: '::view-transition-new(root)' } as KeyframeAnimationOptions,
    )).catch(() => { /* bỏ qua */ });
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(o => !o); } };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  // Execution Handlers
  const handleRunAblation = async (query: string) => {
    setIsAblationRunning(true);
    setRobotState('working');
    robotSpeak('Đang chạy lần lượt ba phương pháp đối chứng trên mô hình cục bộ...');
    try {
      const response = await analyzeQuery(
        query, 
        'ablation_comparison', 
        4, 
        currentWorkspaceId, 
        user?.id
      );
      if (selectedWorkspace.current !== currentWorkspaceId) return;
      setResultsMap(response.results);
      const updatedTelem = await getTelemetry(currentWorkspaceId).catch(() => []);
      if (selectedWorkspace.current !== currentWorkspaceId) return;
      setTelemetryLogs(updatedTelem);
      setRobotState('completed');
      robotSpeak('Đã hoàn tất đo lường thực nghiệm đối chứng 3 baseline!');
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Lỗi thực nghiệm đối chứng: ${err.message}`);
      setToast({ text: `Lỗi thực nghiệm đối chứng: ${err.message}`, tone: 'error' });
    } finally {
      setIsAblationRunning(false);
    }
  };

  useEffect(() => forgetPages, []); // đổi tài khoản: quên tên và số trang tài liệu của người trước

  const lastScope = useRef<{ ws: string; scope: UploadScope | null; at: number } | null>(null);
  const handleUpload = async (file: File, publish?: UploadScope): Promise<string | undefined> => {
    // ô chat, trang Tài liệu, Soạn thảo không có chỗ chọn người xem: Ban giám đốc được hỏi một lần cho cả loạt tệp
    if (inOrg && !publish && currentWs?.level === 'EXECUTIVE') {
      const ws = String(currentWorkspaceId), last = lastScope.current;
      const scope = last?.ws === ws && Date.now() - last.at < 500 ? last.scope
        : await askUploadScope({ name: file.name, spaceId: ws, level: currentWs.level, terms: orgTerms(currentWs) });
      lastScope.current = { ws, scope, at: Date.now() };
      if (!scope) throw new Error('Đã hủy, chưa tải tệp lên.');
      publish = { classification: scope.classification, department_id: scope.department_id };
    }
    setIsUploading(true);
    setRobotState('searching');
    robotSpeak(`Đang phân đoạn và lưu trữ bản sao ${file.name} vào CSDL & Vector DB...`);
    try {
      const up = await uploadDocument(file, currentWorkspaceId, publish);
      if (up.already) setToast({ text: `${file.name} đã có trong tổ chức ở mức “${orgTerms(currentWs).cls[up.already]}”. Hệ thống giữ bản đó, không tạo bản trùng.`, tone: 'ok' });
      await refreshState();
      setRobotState('happy');
      robotSpeak(`Đã chỉ mục thành công tài liệu ${file.name}!`);
      if (up.source_id) {
        const id = up.source_id;
        setFreshDoc({ id, name: file.name });
        // Kiểm tra chất lượng ngay sau khi nạp: báo tài liệu trùng, quá ngắn, không đọc được chữ, lỗi mã hóa.
        libraryQuality().then(q => {
          const bad = q.docs.find(d => d.source_id === id)?.issues.filter(i => i.level !== 'low') || [];
          if (bad.length) setToast({ text: `${file.name}: ${bad.map(i => i.message).join(' ')}`, tone: 'warn' });
        }).catch(() => {});
      }
      return up.source_id;
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Lỗi tải tệp: ${err.message}`);
      throw err; // để nơi gọi hiện lỗi, không báo "Đã thêm" khi máy chủ từ chối
    } finally {
      setIsUploading(false);
      if (lastScope.current) lastScope.current.at = Date.now();
    }
  };

  const handleImportRemote = async (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => {
    setIsUploading(true);
    setRobotState('searching');
    robotSpeak('Đang kiểm tra an toàn liên kết, tải và lập chỉ mục tài liệu về kho cục bộ…');
    try {
      const up = await importRemoteDocument(payload, currentWorkspaceId);
      await refreshState();
      setRobotState('happy');
      robotSpeak(`Đã nạp thành công "${up.filename}" (${up.chunks_created} đoạn) vào kho cục bộ!`);
      setToast({ text: `Đã nạp “${up.filename}” (${up.chunks_created} đoạn) vào kho cục bộ.`, tone: 'ok' });
      if (up.source_id) {
        setFreshDoc({ id: up.source_id, name: up.filename });
      }
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Không nạp được liên kết: ${err.message}`);
      throw err;
    } finally {
      setIsUploading(false);
    }
  };

  const handleSeedDocs = async (pack: string = 'software') => {
    setIsSeeding(true);
    setRobotState('working');
    robotSpeak('Đang nạp bộ tài liệu mẫu...');
    try {
      await seedSampleDocs(currentWorkspaceId, pack);
      await refreshState();
      setRobotState('happy');
      robotSpeak('Đã nạp xong bộ tài liệu mẫu. Hãy hỏi thử một câu về tài liệu.');
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Lỗi nạp mẫu: ${err.message}`);
      setToast({ text: `Không nạp được bộ mẫu: ${err.message}`, tone: 'error' });
    } finally {
      setIsSeeding(false);
    }
  };

  const handleChangeDomainPack = async (pack: DomainPack) => {
    if (!currentWs) return;
    if (isOrgId(currentWs.id)) await updateSpace(currentWs.id, { domain_pack: pack });
    else await renameWorkspace(currentWs.id, currentWs.name, currentWs.description ?? '', pack);
    setWorkspaces(prev => prev.map(w => w.id === currentWs.id ? { ...w, domain_pack: pack } : w));
  };

  const handleCreateWorkspace = async (name: string, description: string, pack: DomainPack = 'office') => {
    try {
      const newWs = await createWorkspace(name, description, pack);
      setWorkspaces(prev => [...prev, newWs]);
      setCurrentWorkspaceId(newWs.id);
      setActiveConversationId(null);
      setRobotState('happy');
      robotSpeak(`Đã khởi tạo thành công không gian làm việc mới: "${name}"!`);
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Lỗi tạo dự án: ${err.message}`);
      throw err;
    }
  };

  const handleDeleteWorkspace = async (wsId: number | string, deleteSources: boolean) => {
    try {
      const target = workspaces.find(w => w.id === wsId);
      const r = await deleteWorkspace(wsId, deleteSources);
      setWorkspaces(prev => prev.filter(w => w.id !== wsId));
      if (currentWorkspaceId === wsId) { setCurrentWorkspaceId(r.moved_to); setActiveConversationId(null); }
      setToast({ text: `Đã xóa không gian "${target?.name ?? ''}"${deleteSources ? ` và ${r.sources_deleted} tài liệu` : ''}.`, tone: 'ok' });
      void refreshState();
    } catch (err: any) {
      setToast({ text: err.message, tone: 'error' });
    }
  };

  // mở một không gian tổ chức (hoặc '' = quay về thư mục cá nhân đầu tiên) sau khi danh sách đã làm mới
  const openSpace = async (id: string) => {
    const list = await getWorkspaces().catch(() => workspaces);
    setWorkspaces(list);
    const next = id || list.find(w => w.kind !== 'org')?.id || list[0]?.id || 0;
    setCurrentWorkspaceId(next); setActiveConversationId(null);
  };

  const handleWorkspaceChange = (wsId: number | string) => {
    setCurrentWorkspaceId(wsId);
    setActiveConversationId(null);
    const targetWs = workspaces.find(w => w.id === wsId);
    setRobotState('searching');
    robotSpeak(`Đã chuyển sang "${targetWs?.name || 'không gian mới'}". Đang tải tài liệu…`);
  };


  const handleClearDocs = async () => {
    if (window.confirm('Bạn có chắc chắn muốn xóa toàn bộ tài liệu trong workspace hiện tại?')) {
      setRobotState('working');
      robotSpeak('Đang xóa tài liệu và vector thuộc workspace hiện tại...');
      try {
        await clearDocuments(currentWorkspaceId);
        setRobotState('idle');
        robotSpeak('Đã làm trống cơ sở dữ liệu tri thức.');
      } catch (err: any) {
        setRobotState('error');
        setToast({ text: `Lỗi xóa tài liệu: ${err.message}`, tone: 'error' });
      }
      await refreshState();
    }
  };

  // Phase 3 Knowledge Base Handlers
  const handleInspectDocument = (doc: DocumentInfo) => {
    setSelectedDocForInspection(doc);
    setIsChunksModalOpen(true);
    setRobotState('searching');
    robotSpeak(`Đang mở bảng soi chi tiết các phân đoạn Chunks của tài liệu "${doc.source_file}"...`);
  };

  const handleOpenPlayground = (initQuery?: string) => {
    setPlaygroundInitialQuery(initQuery || '');
    setIsPlaygroundModalOpen(true);
    setRobotState('thinking');
    robotSpeak('Đã mở Phòng thử nghiệm truy xuất vector (Retrieval Playground). Hãy nhập câu hỏi thử nghiệm.');
  };

  const handleDeleteSingleDoc = async (docId: number) => {
    setRobotState('working');
    robotSpeak('Đang xóa tài liệu và các điểm vector liên quan trong Qdrant...');
    try {
      await deleteDocument(docId);
      await refreshState();
      setRobotState('idle');
      robotSpeak('Đã xóa tài liệu thành công khỏi kho tri thức.');
    } catch (err: any) {
      setRobotState('error');
      robotSpeak(`Lỗi xóa tài liệu: ${err.message}`);
      setToast({ text: `Lỗi xóa tài liệu: ${err.message}`, tone: 'error' });
    }
  };

  const handleSearchingState = (isSearching: boolean, query?: string, resultSummary?: string) => {
    if (isSearching) {
      setRobotState('retrieving');
      robotSpeak(`Đang tính toán ma trận Cosine Similarity trong Qdrant cho truy vấn: "${query}"...`);
    } else {
      setRobotState('completed');
      robotSpeak(resultSummary || 'Đã hoàn thành kiểm tra truy xuất vector.');
    }
  };

  const handleEditWorkspace = async (wsId: number | string, name: string, description: string, pack: DomainPack) => {
    await renameWorkspace(wsId, name, description, pack);
    await refreshState();
    setToast({ text: `Đã cập nhật không gian "${name}".`, tone: 'ok' });
  };

  // thanh trên đã bỏ (20/11): các thành phần chia vào đầu/chân thanh bên; điện thoại còn dải mỏng
  const topbar = (slot: 'top' | 'bottom' | 'mobile' | 'cluster') => <Topbar activeTab={activeTab} onTabChange={setActiveTab} user={user} workspaces={workspaces} currentWorkspaceId={currentWorkspaceId}
          onWorkspaceChange={handleWorkspaceChange} onCreateWorkspace={handleCreateWorkspace} onEditWorkspace={handleEditWorkspace} onDeleteWorkspace={handleDeleteWorkspace}
          onLogout={onLogout} onUserChange={onUserChange} theme={theme} onThemeChange={changeTheme}
          onOpenPalette={() => setPaletteOpen(true)} onOpenMenu={() => setIsMobileDrawerOpen(true)} menuOpen={isMobileDrawerOpen}
          onOrgChanged={() => { void refreshState(); }} historyOpen={historyOpen} onHistoryOpen={setHistoryOpen}
          history={user && <ConversationHistory conversations={conversations} activeId={activeConversationId}
            onOpen={id => { setActiveConversationId(id); setActiveTab('orchestration'); setHistoryOpen(false); }}
            onNew={() => { setActiveConversationId(null); setActiveTab('orchestration'); setHistoryOpen(false); }}
            onChanged={refreshConversations} />} slot={slot} />;
  // Admin Portal: quản trị viên chuyển sang giao diện quản trị riêng (không robot, không chat); lựa chọn được nhớ.
  if (adminMode && user) return (
    <div className="st-app is-admin" data-theme={theme} data-motion={motionAllowed() ? 'full' : 'reduced'}>
      <AdminPortal user={user} theme={theme} onThemeChange={changeTheme} onLogout={onLogout} onExit={() => switchPortal('research')} />
      <NoticeCards />
      {toast && <div className={`st-toast is-${toast.tone}`} role="alert"><span>{toast.text}</span><button onClick={() => setToast(null)} aria-label="Đóng thông báo">×</button></div>}
    </div>
  );

  // mở lại một kết quả đã lưu đúng công cụ và đúng bản (trang Kết quả, cột phải trang Kỹ năng)
  const openReport = (tab: NavigationTab, r: SavedReport) => {
    // hồ sơ, sơ đồ tư duy: tên báo cáo là tên tệp → mở đúng tài liệu đó; so sánh: mở lại đúng cặp; soạn thảo AI: mở lại bản nháp
    const doc = (r.kind === 'doc_profile' || r.kind === 'mindmap') ? documents.find(d => d.source_file === r.title) : undefined;
    if (doc) setProfileSource(String(doc.id));
    if (r.kind === 'composer') setComposerReportId(r.report_id);
    if (r.kind === 'compare') getReport(r.report_id).then(x => { if (x.payload?.old?.source_id) setComparePair({ old: x.payload.old.source_id, new: x.payload.new.source_id }); }).catch(() => undefined);
    setPendingReport(r.report_id, r.kind, r.tool);
    const at = r.kind === 'skill' && r.tool ? { pack: r.tool.split(':')[0], id: r.tool.split(':')[1] } : REPORT_TOOL[r.kind];
    if (at) setToolTarget({ ...at, key: Date.now() });
    setActiveTab(tab);
  };

  const shortName = (raw?: string | null) => {
    const cleaned = (raw ?? '').replace(/\([^)]*\)/g, ' ').replace(/\s+/g, ' ').trim();
    return cleaned ? cleaned.split(' ').slice(-1)[0] : undefined;
  };

  return (
    <div className="st-app" data-theme={theme} data-tab={activeTab} data-motion={motionAllowed() ? 'full' : 'reduced'}>
      {activeTab !== 'office' && <StudioBackdrop />}
      {intro && user && <StudioIntro name={shortName(user.full_name)} onDone={endIntro} />}
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} commands={[
        ...([
          ['orchestration', 'Không gian làm việc', MessagesSquare],
          ['composer', 'Soạn thảo AI', FilePenLine],
          ['toolkit', 'Kỹ năng', Sparkles],
          ['office', 'Văn phòng Agent', Bot],
          ['library', 'Tài liệu', FolderOpen],
          ['results', 'Kết quả & công việc', Inbox],
          ['overview', 'Tổng quan', BarChart3],
          ['organization', 'Tổ chức', Users],
          ['documents', 'Hồ sơ tài liệu', FileSearch],
          ['consistency', 'Kiểm tra mâu thuẫn', GitCompareArrows],
          ['compare', 'So sánh phiên bản', GitCompareArrows],
          ['notifications', 'Thông báo', Bell],
          ['guide', 'Hướng dẫn nhanh', BookOpen],
          ['settings', 'Cài đặt', Wrench],
          ['doi-chung', 'Phòng đối chứng', Scale],
          ...(user?.role === 'admin' ? [['evaluation', 'Phòng đánh giá (cũ)', ClipboardCheck], ['benchmarks', 'Thực nghiệm (cũ)', FlaskConical],
            ['rating', 'Chấm mù (cũ)', EyeOff]] : []),
        ] as [NavigationTab, string, Command['Icon']][]).map(([id, label, Icon]) => ({ id: `go-${id}`, label, group: 'Đi đến', Icon, run: () => setActiveTab(id) })),
        ...(user?.role === 'admin' ? [{ id: 'go-admin-portal', label: 'Mở Cổng quản trị hệ thống (AdminPortal)', group: 'Quản trị', Icon: Shield, run: () => switchPortal('admin') }] : []),
        { id: 'new-chat', label: 'Cuộc trò chuyện mới', group: 'Thao tác', Icon: MessageSquarePlus, run: () => { setActiveConversationId(null); setActiveTab('orchestration'); } },
        ...(user ? [{ id: 'open-memory', label: 'Quản lý bộ nhớ dài hạn', group: 'Thao tác', Icon: Brain, run: () => setMemoryOpen(true) }] : []),
        ...Object.entries(SAMPLE_PACKS).map(([k, p]) => ({ id: `seed-${k}`, label: `Nạp bộ tài liệu mẫu: ${p.label}`, group: 'Thao tác', Icon: Sparkles, run: () => { void handleSeedDocs(k); } })),
        ...conversations.slice(0, 12).map(c => ({ id: `conv-${c.conversation_id}`, label: c.title || 'Không tên', group: 'Cuộc trò chuyện gần đây', Icon: MessagesSquare,
          run: () => { setActiveConversationId(c.conversation_id); setActiveTab('orchestration'); } })),
      ]} />
      <OcrReviewHost />
      <UploadScopeHost />
      <Header
        health={health}
        activeTab={activeTab}
        onTabChange={setActiveTab}
        user={user}
        isMobileDrawerOpen={isMobileDrawerOpen}
        onToggleMobileDrawer={() => setIsMobileDrawerOpen(prev => !prev)}
        onOpenPalette={() => { setIsMobileDrawerOpen(false); setPaletteOpen(true); }}
        onOpenAdmin={user?.role === 'admin' ? () => switchPortal('admin') : undefined}
        docCount={documents.length}
        chunkCount={totalChunks}
        bottom={user ? <div className="sb-kbx"><LeftPanel documents={documents} onUpload={async (f, p) => { await handleUpload(f, p); }} onClear={handleClearDocs} onInspectDocument={handleInspectDocument}
            onOpenPlayground={() => handleOpenPlayground()} onDeleteDocument={handleDeleteSingleDoc} isUploading={isUploading} totalChunks={totalChunks} user={user}
            orgLevel={inOrg ? currentWs?.level : undefined} terms={inOrg ? orgTerms(currentWs) : undefined} softwareFilter={isSoftware} spaceId={inOrg ? String(currentWorkspaceId) : undefined} /></div> : undefined}
      />

      <div className="st-main">
        {!intro && activeTab !== 'office' && <PageGuide page={activeTab} />}
        {topbar('mobile')}
        {topbar('cluster')}
        {!currentWorkspaceId && <div className="st-banner is-info">Bạn chưa chọn không gian làm việc. <button onClick={() => { const name = window.prompt('Tên không gian làm việc mới'); if (name?.trim()) void handleCreateWorkspace(name.trim(), ''); }}>Tạo không gian đầu tiên</button></div>}
        {inOrg && currentWs && <div className="st-banner is-info og-banner"><span><b>{currentWs.name}</b>{currentWs.level ? ` · ${orgTerms(currentWs).level[currentWs.level]}` : ''}: AI và các công cụ chỉ dùng tài liệu bạn được phép xem trong tổ chức này.</span>
          {activeTab !== 'organization' && <button onClick={() => setActiveTab('organization')}>Quản lý tổ chức</button>}</div>}
        {!user && (
          <div className="st-banner is-warn">
            <span><b>Chế độ khách:</b> đăng nhập để lưu lượt chạy và quản lý tài liệu.</span>
            <Link to="/login">Đăng nhập</Link>
          </div>
        )}
        {activeTab === 'orchestration' && <PageBoundary retry><WorkspaceView workspaceId={currentWorkspaceId} conversationId={activeConversationId} onConversation={setActiveConversationId} onChanged={refreshConversations} userName={user?.full_name}
          docCount={documents.length} chunkCount={totalChunks} modelOk={health?.ollama_status === 'CONNECTED'}
          workspaceName={workspaces.find(w => w.id === currentWorkspaceId)?.name} recent={conversations}
          onSeed={handleSeedDocs} onUploadFile={async f => { await handleUpload(f); }} docs={documents} prefill={prefill} freshDoc={freshDoc} onOpenToolkit={() => setActiveTab('toolkit')} /></PageBoundary>}
        <PageBoundary key={activeTab}><Suspense fallback={<div className="page-loading" role="status">Đang mở trang…</div>}>
        {activeTab === 'composer' && <ComposerView key={`cmp-ai-${currentWorkspaceId}`} docs={documents} workspaceId={currentWorkspaceId}
          initialReportId={composerReportId} onClearInitialReport={() => setComposerReportId(null)}
          onUploadFile={f => handleUpload(f)}
          onImportRemote={handleImportRemote}
          onRefreshDocs={refreshState}
          remoteImportEnabled={health?.remote_import_enabled !== false}
          inOrg={inOrg} orgLevel={inOrg ? currentWs?.level : undefined} terms={inOrg ? orgTerms(currentWs) : undefined} />}
        {activeTab === 'organization' && <OrgView workspaceId={currentWorkspaceId} docs={documents} onOpenSpace={id => { void openSpace(id); }} onChanged={refreshState} onAsk={() => setActiveTab('orchestration')} />}
        {activeTab === 'overview' && <OverviewView health={health} userName={user?.full_name} recent={conversations} docs={documents} spaceId={inOrg ? String(currentWorkspaceId) : undefined} onGo={setActiveTab}
          onOpenConversation={id => { setActiveConversationId(id); setActiveTab('orchestration'); }} onAsk={q => { setActiveConversationId(null); setPrefill({ text: q, key: Date.now() }); setActiveTab('orchestration'); }} />}
        {activeTab === 'documents' && <DocumentProfileView key={`doc-${currentWorkspaceId}-${profileSource}`} docs={documents} initialSourceId={profileSource || undefined}
          onAsk={(q, sourceId, sourceName) => { setActiveConversationId(null); setPrefill({ text: q, key: Date.now(), sourceId, sourceName }); setActiveTab('orchestration'); }} />}
        {activeTab === 'library' && <LibraryView key={`lib-${libraryFind}`} initialFind={libraryFind} docs={documents} loading={health === null} workspaceId={currentWorkspaceId} onUploadFile={async f => { await handleUpload(f); }}
          onDeleteDocument={user ? handleDeleteSingleDoc : undefined}
          onImportRemote={handleImportRemote}
          onRefreshDocs={refreshState}
          remoteImportEnabled={health?.remote_import_enabled !== false}
          inOrg={inOrg} orgLevel={inOrg ? currentWs?.level : undefined} terms={inOrg ? orgTerms(currentWs) : undefined}
          onOpenProfile={id => { setProfileSource(id); setActiveTab('documents'); }} onOpenConsistency={() => setActiveTab('consistency')}
          onOpenCompare={pair => { setComparePair(pair ?? null); setActiveTab('compare'); }}
          onAsk={(sourceId, name, question) => { setActiveConversationId(null); setPrefill({ text: question ?? `Nội dung chính của tài liệu ${name} là gì?`, key: Date.now(), sourceId, sourceName: name }); setActiveTab('orchestration'); }} />}
        {(activeTab === 'results' || activeTab === 'tasks') && <ResultsHub key={`rh-${currentWorkspaceId}`} tab={activeTab === 'tasks' ? 'requests' : hubTab}
          onTab={t => { setHubTab(t); setActiveTab('results'); }} spaceId={inOrg ? String(currentWorkspaceId) : undefined} onGo={setActiveTab}
          onOpenItem={item => {
            const [a, b] = item.source_ids;
            if (item.kind === 'conflict') { setConflictIds([a, b]); setActiveTab('consistency'); }
            else if (item.kind === 'quality') { setLibraryFind(documents.find(d => String(d.id) === a)?.source_file ?? item.title); setActiveTab('library'); }
            else { setComparePair({ old: a, new: b }); setActiveTab('compare'); }
          }}
          saved={<SavedResultsView onOpen={openReport} onGo={setActiveTab} />}
          requests={currentWs?.kind === 'org' ? <TasksView spaceId={String(currentWorkspaceId)} 
            onOpenOrg={() => setActiveTab('organization')}
            docIds={documents.map(d => String(d.id))} levelName={{ MANAGER: orgTerms(currentWs).level.MANAGER, EXECUTIVE: orgTerms(currentWs).level.EXECUTIVE }} /> : undefined} />}
        {activeTab === 'settings' && user && <SettingsView user={user} theme={theme} onThemeChange={t => changeTheme(t)}
          onChangeAvatar={() => window.dispatchEvent(new Event('oq-open-avatar'))} onOpenMemory={() => setMemoryOpen(true)} memoryRev={memoryRev}
          onUserChange={onUserChange} onOpenLibrary={() => setActiveTab('library')} onChanged={refreshState} health={health} docCount={documents.length} />}
        {activeTab === 'guide' && <QuickGuideView docCount={documents.length} onGo={setActiveTab}
          onTryQuestion={q => { setActiveConversationId(null); setPrefill({ text: q, key: Date.now() }); setActiveTab('orchestration'); }} />}
        </Suspense></PageBoundary>
        {officeMounted && <div className="office3d-keep" hidden={activeTab !== 'office'}><PageBoundary><Suspense fallback={<div className="office3d-page office3d-loading">Đang dựng văn phòng…</div>}><OfficeView docs={documents} workspaceName={currentWs?.name} domainPack={currentWs?.domain_pack} /></Suspense></PageBoundary></div>}
        <PageBoundary key={`b-${activeTab}`}><Suspense fallback={<div className="page-loading" role="status">Đang mở trang…</div>}>
        {activeTab === 'toolkit' && <ToolkitView key={`tk-${currentWorkspaceId}`} pack={currentWs?.domain_pack} workspaceId={currentWorkspaceId} docs={documents} initialTool={toolTarget} onGo={setActiveTab} onOpenReport={r => openReport(r.kind === 'compare' ? 'compare' : 'toolkit', r)}
          onAsk={q => { setActiveConversationId(null); setPrefill({ text: q, key: Date.now() }); setActiveTab('orchestration'); }} />}
        {activeTab === 'notifications' && user && <NotificationsView workspaces={workspaces} onGo={setActiveTab} onOrgChanged={() => { void refreshState(); }} />}
        {activeTab === 'compare' && <CompareView key={`cmp-${currentWorkspaceId}`} docs={documents} workspaceId={currentWorkspaceId} initial={comparePair} />}
        {activeTab === 'consistency' && <ConsistencyView key={`cons-${currentWorkspaceId}`} workspaceId={currentWorkspaceId} docs={documents} initialIds={conflictIds} />}
        {activeTab === 'doi-chung' && <DoiChungView />}
        {activeTab === 'rating' && <BlindRatingView />}
        {activeTab === 'evaluation' && <EvaluationView key={`eval-${currentWorkspaceId}`} docs={documents} />}
        {activeTab === 'benchmarks' && <div className="st-legacy"><BenchmarkLab resultsMap={resultsMap} telemetryLogs={telemetryLogs} onRefreshTelemetry={refreshTelemetry} onRunAblation={handleRunAblation} isAblationRunning={isAblationRunning} /></div>}
        {activeTab === 'users' && user?.role === 'admin' && <UsersAdminView currentUserId={String(user.id)} />}
        {activeTab === 'db_explorer' && user?.role === 'admin' && <div className="st-legacy"><DatabaseExplorer /></div>}
        </Suspense></PageBoundary>
      </div>

      {/* Phase 3 Modals: Chunks Inspection & Retrieval Playground */}
      <DocumentChunksModal
        document={selectedDocForInspection}
        isOpen={isChunksModalOpen}
        onClose={() => {
          setIsChunksModalOpen(false);
          setSelectedDocForInspection(null);
        }}
        onOpenPlaygroundWithQuery={(sourceFile) => {
          handleOpenPlayground(`Truy vấn ngữ cảnh liên quan đến tài liệu: ${sourceFile}`);
        }}
      />

      <NoticeCards />
      {toast && <div className={`st-toast is-${toast.tone}`} role="alert"><span>{toast.text}</span><button onClick={() => setToast(null)} aria-label="Đóng thông báo">×</button></div>}

      <RetrievalPlaygroundModal
        isOpen={isPlaygroundModalOpen}
        onClose={() => setIsPlaygroundModalOpen(false)}
        workspaceId={currentWorkspaceId}
        initialQuery={playgroundInitialQuery}
        onSearchingState={handleSearchingState}
      />

      {user && <MemoryModal open={memoryOpen} onClose={() => setMemoryOpen(false)} onChanged={() => setMemoryRev(v => v + 1)} />}
    </div>
  );
}

function AppContent() {
  const { setState: setRobotState, speak: robotSpeak } = useRobotAssistant();
  const { pathname, search } = useLocation();
  const needsSession = pathname.startsWith('/studio');

  const [user, setUser] = useState<User | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true); // còn true cho tới lần kiểm tra đầu: vào từ landing không bị đẩy nhầm sang đăng nhập
  useEffect(() => {
    if (!needsSession) return;
    if (user) {
      setSessionLoading(false);
      return;
    }
    let active = true;
    setSessionLoading(true);
    getMe().then(value => { if (active) setUser(value); }).catch(() => {
      if (active) setUser(null);
    }).finally(() => { if (active) setSessionLoading(false); });
    return () => { active = false; };
  }, [needsSession]);
  // Cookie phiên dùng chung cho mọi tab: đăng nhập tài khoản khác ở tab khác thì tab này đang hiện người cũ
  // nhưng máy chủ đã trả dữ liệu của người mới. Quay lại tab mà phiên đã đổi thì tải lại để khớp đúng người.
  const userRef = useRef(user);
  userRef.current = user;
  useEffect(() => {
    const check = () => {
      if (document.hidden || !userRef.current) return;
      getMe().then(me => { if (userRef.current && String(me.id) !== String(userRef.current.id)) window.location.reload(); })
        // đã đăng xuất ở tab khác thì tải lại (về trang đăng nhập); lỗi mạng thì bỏ qua, không tải lại liên tục
        .catch(e => { if (userRef.current && e?.message === 'Chưa đăng nhập') window.location.reload(); });
    };
    window.addEventListener('focus', check);
    document.addEventListener('visibilitychange', check);
    return () => { window.removeEventListener('focus', check); document.removeEventListener('visibilitychange', check); };
  }, []);

  const handleLoginSuccess = (loggedUser: User) => {
    armIntro();
    setUser(loggedUser);
    setRobotState('happy');
    robotSpeak(`Xin chào ${loggedUser.full_name}! Chạm vào khung bên dưới để bắt đầu nhé.`);
  };

  const handleLogout = async () => {
    if (!(await logout())) {  // máy chủ chưa hủy phiên mà báo "đã đăng xuất" thì người dùng sau vào được tài khoản này
      window.alert('Chưa đăng xuất được vì mất kết nối máy chủ. Phiên vẫn còn, hãy thử lại.');
      return;
    }
    setUser(null);
    setRobotState('idle');
    robotSpeak('Đã đăng xuất tài khoản. Bạn có thể đăng nhập lại bất kỳ lúc nào.');
  };

  return (
    <Routes>
      <Route path="/" element={<Suspense fallback={<div className="page-loading" role="status">Đang mở không gian C27…</div>}><LandingPage /></Suspense>} />
      <Route path="/landing-cu" element={<Suspense fallback={null}><LandingPage /></Suspense>} />
      <Route path="/landing-thu" element={<Suspense fallback={null}><LandingCalm /></Suspense>} />
      <Route path="/thu-chuong" element={<Suspense fallback={null}><ThuChuongPage /></Suspense>} />
      <Route path="/thu-huong" element={<Suspense fallback={null}><ThuHuongPage /></Suspense>} />
      <Route path="/landing-moi" element={<Suspense fallback={null}><LandingNew /></Suspense>} />
      <Route path="/landing-truoc" element={<Suspense fallback={null}><LandingPage next /></Suspense>} />
      <Route path="/studio" element={sessionLoading ? <div role="status" className="page-loading">Đang xác thực phiên làm việc…</div> : user ? <DashboardWorkspace key={user.id} user={user} onLogout={handleLogout} onUserChange={setUser} /> : <Navigate to={`/login?next=${encodeURIComponent(safeNext('/studio' + search))}`} replace />} />
      <Route path="/login" element={<LoginPage onLoginSuccess={handleLoginSuccess} />} />
      <Route path="/register" element={<RegisterPage onRegisterSuccess={handleLoginSuccess} />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="*" element={<main className="page-loading"><div style={{ textAlign: 'center', display: 'grid', gap: 12 }}>
        <h1>Không tìm thấy trang</h1><p>Đường dẫn {pathname} không tồn tại.</p>
        <p><Link to="/studio">Vào không gian làm việc</Link> · <Link to="/">Trang giới thiệu</Link></p></div></main>} />
    </Routes>
  );
}

export function App() {
  return (
    <RobotProvider>
      <AppContent />
    </RobotProvider>
  );
}

export default App;
