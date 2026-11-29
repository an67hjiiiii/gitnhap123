// Trình duyệt Google Drive hợp nhất 1 cửa sổ duy nhất theo chuẩn Material 3 / NotebookLM:
// - Bỏ hoàn toàn khung iframe Google Picker cũ & không còn cửa sổ trung gian thừa.
// - Hiển thị trực tiếp tệp thật, ảnh thumbnail xem trước, thư mục & breadcrumb, tìm kiếm tức thì.
// - Đủ 5 tab: Gần đây (chia nhóm Hôm nay / Đầu tuần này / Tuần trước) · Drive của tôi · Được chia sẻ với tôi · Có gắn dấu sao · Máy tính.
// - Chọn nhiều tệp (tối đa 25 tệp/lần) và nạp hàng loạt qua Backend /api/integrations/google-drive/import.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ImportShell } from './library/ImportShell';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronRight,
  Copy,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Folder,
  HardDrive,
  Image as ImageIcon,
  KeyRound,
  LayoutGrid,
  List,
  LogOut,
  Presentation,
  RefreshCw,
  Search,
  Settings2,
  ShieldCheck,
  Star,
  Upload,
  X,
  XCircle,
} from 'lucide-react';
import {
  Classification,
  getGoogleDriveStatus,
  GoogleDriveImportEvent,
  GoogleDrivePickerFile,
  GoogleDriveStatus,
  OrgTerms,
  saveGoogleDriveConfig,
  streamGoogleDriveImport,
  WorkspaceId,
} from '../services/api';

declare global {
  interface Window {
    google?: any;
  }
}

interface GoogleDriveModalProps {
  open: boolean;
  onClose: () => void;
  workspaceId?: WorkspaceId;
  onImported: (count: number) => Promise<void> | void;
  onUploadFile?: (file: File) => Promise<void>;
  onImportUrl?: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onOpenUrlImport?: () => void;
  inOrg?: boolean;
  orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE';
  terms?: OrgTerms;
}

type DriveTab = 'recent' | 'my_drive' | 'shared' | 'starred' | 'computer';
type ViewMode = 'grid' | 'list';
type FileTone = 'docs' | 'sheets' | 'slides' | 'pdf' | 'image';

type DriveItem = {
  id: string;
  name: string;
  mimeType: string;
  thumbnailLink?: string;
  modifiedTime?: string;
  viewedByMeTime?: string;
  size?: string;
  starred?: boolean;
};

type FolderCrumb = { id: string; name: string };

type BatchRow = {
  file_id: string;
  name: string;
  mime_type?: string;
  state: 'pending' | 'running' | 'done' | 'error';
  chunks?: number;
  error?: string;
};

const FOLDER_MIME = 'application/vnd.google-apps.folder';
const DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.readonly';
const ORG_CLS_OPTIONS: Classification[] = ['PRIVATE', 'DEPARTMENT', 'COMPANY', 'RESTRICTED', 'SECRET'];
const MAX_SELECT = 25;

const SUPPORTED_DRIVE_MIMES = [
  'application/vnd.google-apps.document',
  'application/vnd.google-apps.spreadsheet',
  'application/vnd.google-apps.presentation',
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  'text/csv',
  'text/markdown',
  'text/plain',
  'image/png',
  'image/jpeg',
  'image/webp',
];

const SUPPORTED_FILES_Q = SUPPORTED_DRIVE_MIMES.map(m => `mimeType='${m}'`).join(' or ');

const TABS: { id: DriveTab; label: string }[] = [
  { id: 'recent', label: 'Gần đây' },
  { id: 'my_drive', label: 'Drive của tôi' },
  { id: 'shared', label: 'Được chia sẻ với tôi' },
  { id: 'starred', label: 'Có gắn dấu sao' },
  { id: 'computer', label: 'Máy tính' },
];

// Lưu tạm access_token trong bộ nhớ phiên trình duyệt (không ghi localStorage để bảo mật)
let cachedDriveAuth: { token: string; expiresAt: number } | null = null;

function getValidCachedToken(): string {
  if (cachedDriveAuth && cachedDriveAuth.expiresAt > Date.now()) {
    return cachedDriveAuth.token;
  }
  cachedDriveAuth = null;
  return '';
}

function extractDriveIdFromUrl(raw: string): string | null {
  const m = raw.match(/(?:drive\.google\.com\/(?:file\/d\/|open\?id=)|docs\.google\.com\/(?:document|spreadsheets|presentation)\/d\/)([A-Za-z0-9_-]{10,120})/);
  return m ? m[1] : null;
}

function DriveLogoSvg({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 87.3 78" aria-hidden="true" style={{ flex: 'none' }}>
      <path d="m6.6 66.85 3.85 6.65c.8 1.4 1.95 2.5 3.3 3.3l13.75-23.8h-27.5c0 1.55.4 3.1 1.2 4.5z" fill="#0066da" />
      <path d="m43.65 25-13.75-23.8c-1.35.8-2.5 1.9-3.3 3.3l-25.4 44a9.06 9.06 0 0 0-1.2 4.5h27.5z" fill="#00ac47" />
      <path d="m73.55 76.8c1.35-.8 2.5-1.9 3.3-3.3l1.6-2.75 7.65-13.25c.8-1.4 1.2-2.95 1.2-4.5h-27.502l5.852 11.5z" fill="#ea4335" />
      <path d="m43.65 25 13.75-23.8c-1.35-.8-2.9-1.2-4.5-1.2h-18.5c-1.6 0-3.15.45-4.5 1.2z" fill="#00832d" />
      <path d="m59.8 53h-32.3l-13.75 23.8c1.35.8 2.9 1.2 4.5 1.2h50.8c1.6 0 3.15-.45 4.5-1.2z" fill="#2684fc" />
      <path d="m73.4 26.5-12.7-22c-.8-1.4-1.95-2.5-3.3-3.3l-13.75 23.8 16.15 28h27.45c0-1.55-.4-3.1-1.2-4.5z" fill="#ffba00" />
    </svg>
  );
}

function kindMeta(name: string, mime = ''): { label: string; tone: FileTone; Icon: typeof FileText } {
  const m = (mime || '').toLowerCase();
  const n = (name || '').toLowerCase();
  if (m.includes('spreadsheet') || n.endsWith('.xlsx') || n.endsWith('.csv')) {
    return { label: m.includes('google-apps') ? 'Sheets' : 'Excel', tone: 'sheets', Icon: FileSpreadsheet };
  }
  if (m.includes('presentation') || n.endsWith('.pptx')) {
    return { label: 'Slides', tone: 'slides', Icon: Presentation };
  }
  if (m.includes('pdf') || n.endsWith('.pdf')) {
    return { label: 'PDF', tone: 'pdf', Icon: FileText };
  }
  if (m.startsWith('image/') || /\.(png|jpe?g|webp|bmp|tiff?)$/.test(n)) {
    return { label: 'Ảnh', tone: 'image', Icon: ImageIcon };
  }
  return { label: m.includes('google-apps') ? 'Docs' : 'Tài liệu', tone: 'docs', Icon: FileText };
}

function formatSize(bytesStr?: string, mime?: string): string {
  if (mime?.startsWith('application/vnd.google-apps.')) {
    if (mime.endsWith('.document')) return 'Google Docs';
    if (mime.endsWith('.spreadsheet')) return 'Google Sheets';
    if (mime.endsWith('.presentation')) return 'Google Slides';
  }
  const n = Number(bytesStr || 0);
  if (!n || Number.isNaN(n)) return '';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function timeBucket(iso?: string): string {
  if (!iso) return 'Cũ hơn';
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return 'Cũ hơn';
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const diffDays = (startToday - t) / 86_400_000;
  if (t >= startToday) return 'Hôm nay';
  if (diffDays <= 6) return 'Đầu tuần này';
  if (diffDays <= 14) return 'Tuần trước';
  if (diffDays <= 31) return 'Tháng này';
  return 'Cũ hơn';
}

function loadGisScript(): Promise<void> {
  const src = 'https://accounts.google.com/gsi/client';
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.oauth2) { resolve(); return; }
    const existing = document.querySelector<HTMLScriptElement>(`script[src="${src}"]`);
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true });
      existing.addEventListener('error', () => reject(new Error('Không tải được thư viện đăng nhập Google.')), { once: true });
      return;
    }
    const el = document.createElement('script');
    el.src = src;
    el.async = true;
    el.defer = true;
    el.onload = () => resolve();
    el.onerror = () => reject(new Error('Không tải được thư viện đăng nhập Google. Kiểm tra kết nối Internet.'));
    document.head.appendChild(el);
  });
}

export const GoogleDriveModal: React.FC<GoogleDriveModalProps> = ({
  open,
  onClose,
  workspaceId,
  onImported,
  onUploadFile,
  onImportUrl,
  onOpenUrlImport,
  inOrg = false,
  orgLevel,
  terms,
}) => {
  const [status, setStatus] = useState<GoogleDriveStatus | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(false);
  const [showConfig, setShowConfig] = useState(false);
  const [clientId, setClientId] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [savingCfg, setSavingCfg] = useState(false);
  const [copiedOrigin, setCopiedOrigin] = useState(false);

  const [tab, setTab] = useState<DriveTab>('recent');
  const [viewMode, setViewMode] = useState<ViewMode>('grid');
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [classification, setClassification] = useState<Classification>(inOrg ? 'DEPARTMENT' : 'PRIVATE');

  const [accessToken, setAccessToken] = useState<string>(() => getValidCachedToken());
  const [connecting, setConnecting] = useState(false);
  const [scopeHelpNeeded, setScopeHelpNeeded] = useState(false);

  const [items, setItems] = useState<DriveItem[]>([]);
  const [loadingFiles, setLoadingFiles] = useState(false);
  const [nextPageToken, setNextPageToken] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [folderStack, setFolderStack] = useState<FolderCrumb[]>([]);
  const [failedThumbs, setFailedThumbs] = useState<Record<string, true>>({});
  const [selected, setSelected] = useState<Record<string, DriveItem>>({});

  const [importing, setImporting] = useState(false);
  const [rows, setRows] = useState<BatchRow[]>([]);
  const [summary, setSummary] = useState<{ imported: number; failed: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const [uploadingLocal, setUploadingLocal] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const fileRef = useRef<HTMLInputElement>(null);
  const fetchSeq = useRef(0);
  const originHint = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:5173';
  const isUrlInput = /^https?:\/\//i.test(searchInput.trim());

  const allowedClasses = useMemo(() => {
    if (!inOrg) return [];
    if (orgLevel === 'STAFF') return ORG_CLS_OPTIONS.filter(c => c === 'PRIVATE' || c === 'DEPARTMENT');
    if (orgLevel === 'MANAGER') return ORG_CLS_OPTIONS.filter(c => c !== 'SECRET');
    return ORG_CLS_OPTIONS;
  }, [inOrg, orgLevel]);

  const selectedList = useMemo(() => Object.values(selected), [selected]);

  const loadStatus = useCallback(async () => {
    setLoadingStatus(true);
    setError('');
    try {
      const st = await getGoogleDriveStatus();
      setStatus(st);
      if (st.client_id) setClientId(st.client_id);
      if (st.api_key) setApiKey(st.api_key);
      setShowConfig(!st.configured && st.can_configure);
    } catch (e: any) {
      setError(e?.message || 'Không kiểm tra được trạng thái Google Drive.');
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    setRows([]);
    setSummary(null);
    setSelected({});
    setError('');
    setNotice('');
    setScopeHelpNeeded(false);
    setAccessToken(getValidCachedToken());
    void loadStatus();
  }, [open, loadStatus]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !importing) onClose();
      if (e.key !== 'Tab') return;  // giữ focus trong cửa sổ
      const items = [...document.querySelectorAll<HTMLElement>('.gd-m3-dialog :is(button:not(:disabled), input:not(:disabled), select, textarea, a[href])')].filter(x => x.offsetParent);
      const i = items.indexOf(document.activeElement as HTMLElement);
      if (items.length && (i < 0 || i === (e.shiftKey ? 0 : items.length - 1))) { e.preventDefault(); items[e.shiftKey ? items.length - 1 : 0].focus(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, importing, onClose]);

  // Debounce từ khóa tìm kiếm (bỏ qua nếu đang dán URL)
  useEffect(() => {
    const val = searchInput.trim();
    if (/^https?:\/\//i.test(val)) {
      setDebouncedQuery('');
      return;
    }
    const id = window.setTimeout(() => setDebouncedQuery(val), 320);
    return () => window.clearTimeout(id);
  }, [searchInput]);

  const fetchFiles = useCallback(async (
    token: string,
    activeTab: DriveTab,
    stack: FolderCrumb[],
    queryText: string,
    pageToken?: string | null,
  ) => {
    if (!token || activeTab === 'computer') return;
    const seq = ++fetchSeq.current;
    if (pageToken) setLoadingMore(true);
    else setLoadingFiles(true);
    setError('');
    setScopeHelpNeeded(false);

    const escaped = queryText.replace(/\\/g, '\\\\').replace(/'/g, "\\'");
    let q = '';
    let orderBy = 'folder,modifiedTime desc';

    if (escaped) {
      q = `trashed = false and name contains '${escaped}' and (mimeType='${FOLDER_MIME}' or (${SUPPORTED_FILES_Q}))`;
      orderBy = 'folder,modifiedTime desc';
    } else if (activeTab === 'recent') {
      q = `trashed = false and (${SUPPORTED_FILES_Q})`;
      orderBy = 'viewedByMeTime desc,modifiedTime desc';
    } else if (stack.length > 0) {
      const parentId = stack[stack.length - 1].id;
      q = `trashed = false and '${parentId}' in parents and (mimeType='${FOLDER_MIME}' or (${SUPPORTED_FILES_Q}))`;
      orderBy = 'folder,modifiedTime desc';
    } else if (activeTab === 'my_drive') {
      q = `trashed = false and 'root' in parents and (mimeType='${FOLDER_MIME}' or (${SUPPORTED_FILES_Q}))`;
      orderBy = 'folder,modifiedTime desc';
    } else if (activeTab === 'shared') {
      q = `trashed = false and sharedWithMe = true and (mimeType='${FOLDER_MIME}' or (${SUPPORTED_FILES_Q}))`;
      orderBy = 'folder,sharedWithMeTime desc,modifiedTime desc';
    } else if (activeTab === 'starred') {
      q = `trashed = false and starred = true and (mimeType='${FOLDER_MIME}' or (${SUPPORTED_FILES_Q}))`;
      orderBy = 'folder,modifiedTime desc';
    }

    const params = new URLSearchParams({
      q,
      orderBy,
      pageSize: '48',
      includeItemsFromAllDrives: 'true',
      supportsAllDrives: 'true',
      fields: 'nextPageToken,files(id,name,mimeType,thumbnailLink,modifiedTime,viewedByMeTime,size,starred)',
    });
    if (pageToken) params.set('pageToken', pageToken);

    try {
      const resp = await fetch(`https://www.googleapis.com/drive/v3/files?${params.toString()}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (seq !== fetchSeq.current) return;

      if (resp.status === 401) {
        cachedDriveAuth = null;
        setAccessToken('');
        setItems([]);
        setError('Phiên kết nối Google Drive đã hết hạn. Hãy bấm đăng nhập lại.');
        return;
      }
      if (resp.status === 403) {
        setScopeHelpNeeded(true);
        setItems([]);
        setError('Tài khoản chưa được cấp quyền đọc danh sách Drive (drive.readonly). Xem hướng dẫn 2 bước bên dưới.');
        return;
      }
      if (!resp.ok) {
        setError(`Google Drive trả về lỗi HTTP ${resp.status}. Hãy thử tải lại.`);
        return;
      }
      const data = await resp.json();
      const fetched: DriveItem[] = Array.isArray(data?.files) ? data.files : [];
      setItems(prev => (pageToken ? [...prev, ...fetched] : fetched));
      setNextPageToken(data?.nextPageToken || null);
    } catch {
      if (seq !== fetchSeq.current) return;
      setError('Không kết nối được tới máy chủ Google Drive. Kiểm tra kết nối Internet.');
    } finally {
      if (seq === fetchSeq.current) {
        setLoadingFiles(false);
        setLoadingMore(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!open || showConfig || !status?.configured || !accessToken || tab === 'computer' || rows.length > 0) return;
    void fetchFiles(accessToken, tab, folderStack, debouncedQuery, null);
  }, [open, showConfig, status?.configured, accessToken, tab, folderStack, debouncedQuery, rows.length, fetchFiles]);

  const handleConnectGoogle = async (promptMode: '' | 'select_account' | 'consent' = '') => {
    if (!status?.client_id) return;
    setConnecting(true);
    setError('');
    setScopeHelpNeeded(false);
    try {
      await loadGisScript();
      const tokenClient = window.google.accounts.oauth2.initTokenClient({
        client_id: status.client_id,
        scope: DRIVE_SCOPE,
        callback: (resp: any) => {
          setConnecting(false);
          if (resp?.error) {
            if (resp.error === 'access_denied') {
              setScopeHelpNeeded(true);
              setError('Bạn đã hủy cấp quyền hoặc ứng dụng chưa bật quyền drive.readonly trên Google Cloud.');
            } else {
              setError(`Google từ chối đăng nhập (${resp.error}).`);
            }
            return;
          }
          const tok = String(resp?.access_token || '');
          if (!tok) {
            setError('Không nhận được mã phiên từ Google.');
            return;
          }
          const ttlSec = Math.max(300, Number(resp?.expires_in || 3500) - 90);
          cachedDriveAuth = { token: tok, expiresAt: Date.now() + ttlSec * 1000 };
          setAccessToken(tok);
        },
        error_callback: (err: any) => {
          setConnecting(false);
          setError(err?.message || 'Cửa sổ đăng nhập Google bị đóng hoặc bị trình duyệt chặn.');
        },
      });
      tokenClient.requestAccessToken({ prompt: promptMode });
    } catch (e: any) {
      setConnecting(false);
      setError(e?.message || 'Không khởi tạo được đăng nhập Google.');
    }
  };

  const handleDisconnect = () => {
    cachedDriveAuth = null;
    setAccessToken('');
    setItems([]);
    setSelected({});
    setFolderStack([]);
    setNextPageToken(null);
  };

  const handleSwitchTab = (next: DriveTab) => {
    setTab(next);
    setFolderStack([]);
    setNextPageToken(null);
    setRows([]);
    setSummary(null);
    setError('');
  };

  const toggleSelect = (item: DriveItem) => {
    if (item.mimeType === FOLDER_MIME) {
      setFolderStack(prev => [...prev, { id: item.id, name: item.name }]);
      setSearchInput('');
      setDebouncedQuery('');
      return;
    }
    setSelected(prev => {
      if (prev[item.id]) {
        const next = { ...prev };
        delete next[item.id];
        return next;
      }
      if (Object.keys(prev).length >= MAX_SELECT) {
        setError(`Chỉ chọn tối đa ${MAX_SELECT} tệp trong một đợt nhập.`);
        return prev;
      }
      setError('');
      return { ...prev, [item.id]: item };
    });
  };

  const runBatchImport = async (token: string, files: GoogleDrivePickerFile[]) => {
    setImporting(true);
    setError('');
    setNotice('');
    setSummary(null);
    setRows(files.map(f => ({ file_id: f.id, name: f.name, mime_type: f.mime_type, state: 'pending' })));

    let importedCount = 0;
    try {
      await streamGoogleDriveImport(
        {
          access_token: token,
          files,
          classification: inOrg ? classification : undefined,
        },
        (ev: GoogleDriveImportEvent) => {
          if (ev.type === 'file_start') {
            setRows(prev => prev.map(r => (r.file_id === ev.file_id ? { ...r, state: 'running' } : r)));
          } else if (ev.type === 'file_done') {
            importedCount += 1;
            setRows(prev => prev.map(r => (r.file_id === ev.file_id ? { ...r, name: ev.source_name, state: 'done', chunks: ev.chunks_added } : r)));
          } else if (ev.type === 'file_error') {
            setRows(prev => prev.map(r => (r.file_id === ev.file_id ? { ...r, state: 'error', error: ev.error } : r)));
          } else if (ev.type === 'batch_done') {
            setSummary({ imported: ev.imported_count, failed: ev.failed_count });
          }
        },
        workspaceId,
      );
      if (importedCount > 0) {
        setSelected({});
        await onImported(importedCount);
        setNotice(`Đã nạp thành công ${importedCount} tài liệu từ Google Drive vào kho cục bộ.`);
      }
    } catch (e: any) {
      setError(e?.message || 'Lỗi khi nhập tài liệu từ Google Drive.');
    } finally {
      setImporting(false);
    }
  };

  const handleImportSelected = () => {
    if (!accessToken || selectedList.length === 0 || importing) return;
    const payload: GoogleDrivePickerFile[] = selectedList.map(f => ({
      id: f.id,
      name: f.name,
      mime_type: f.mimeType,
    }));
    void runBatchImport(accessToken, payload);
  };

  const handleSearchOrUrlSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const val = searchInput.trim();
    if (!val) return;
    if (/^https?:\/\//i.test(val)) {
      const driveId = extractDriveIdFromUrl(val);
      if (driveId && accessToken) {
        setSearchInput('');
        void runBatchImport(accessToken, [{ id: driveId, name: 'Tài liệu từ link Google Drive', mime_type: '' }]);
        return;
      }
      if (onImportUrl) {
        setImporting(true);
        setError('');
        setNotice('');
        try {
          await onImportUrl({ url: val, classification: inOrg ? classification : undefined });
          setSearchInput('');
          setNotice('Đã nạp thành công tài liệu từ đường dẫn vào kho cục bộ.');
          await onImported(1);
        } catch (err: any) {
          setError(err?.message || 'Không nạp được đường dẫn này.');
        } finally {
          setImporting(false);
        }
      }
    } else if (accessToken && tab !== 'computer') {
      setDebouncedQuery(val);
    }
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingCfg(true);
    setError('');
    try {
      await saveGoogleDriveConfig({ client_id: clientId.trim(), api_key: apiKey.trim() });
      await loadStatus();
      setShowConfig(false);
      setNotice('Đã lưu cấu hình Google Drive thành công!');
    } catch (e: any) {
      setError(e?.message || 'Không lưu được cấu hình Google Drive.');
    } finally {
      setSavingCfg(false);
    }
  };

  const handleCopyOrigin = () => {
    navigator.clipboard?.writeText(originHint).catch(() => undefined);
    setCopiedOrigin(true);
    window.setTimeout(() => setCopiedOrigin(false), 1800);
  };

  const handleLocalUpload = async (list: FileList | File[] | null) => {
    const files = Array.from(list ?? []);
    if (!files.length || !onUploadFile) return;
    setUploadingLocal(true);
    setError('');
    setNotice('');
    let okCount = 0;
    const errs: string[] = [];
    for (const f of files) {
      try {
        await onUploadFile(f);
        okCount += 1;
      } catch (e: any) {
        errs.push(`${f.name}: ${e?.message || 'Lỗi tải lên'}`);
      }
    }
    if (okCount > 0) setNotice(`Đã nạp ${okCount} tệp từ máy tính vào kho cục bộ.`);
    if (errs.length) setError(errs.join(' · '));
    setUploadingLocal(false);
  };

  // Tách thư mục & tệp, và gom nhóm thời gian cho tab Gần đây giống hệt NotebookLM
  const folders = useMemo(() => items.filter(i => i.mimeType === FOLDER_MIME), [items]);
  const files = useMemo(() => items.filter(i => i.mimeType !== FOLDER_MIME), [items]);

  const groupedRecent = useMemo(() => {
    if (tab !== 'recent' || debouncedQuery) return null;
    const order = ['Hôm nay', 'Đầu tuần này', 'Tuần trước', 'Tháng này', 'Cũ hơn'];
    const map: Record<string, DriveItem[]> = {};
    for (const f of files) {
      const b = timeBucket(f.viewedByMeTime || f.modifiedTime);
      (map[b] ||= []).push(f);
    }
    return order.filter(k => map[k]?.length).map(label => ({ label, list: map[label] }));
  }, [tab, debouncedQuery, files]);

  if (!open) return null;

  const renderFileCard = (f: DriveItem) => {
    const isSel = Boolean(selected[f.id]);
    const k = kindMeta(f.name, f.mimeType);
    const hasThumb = Boolean(f.thumbnailLink && !failedThumbs[f.id]);
    const dateStr = f.modifiedTime ? new Date(f.modifiedTime).toLocaleDateString('vi-VN') : '';
    const sizeStr = formatSize(f.size, f.mimeType);

    if (viewMode === 'list') {
      return (
        <button
          key={f.id}
          type="button"
          className={`gd-m3-listrow${isSel ? ' is-sel' : ''}`}
          onClick={() => toggleSelect(f)}
          aria-pressed={isSel}
        >
          <span className={`gd-m3-chk${isSel ? ' is-on' : ''}`}>{isSel && <Check size={12} />}</span>
          <span className={`gd-m3-mini-ico is-${k.tone}`}><k.Icon size={14} /></span>
          <span className="gd-m3-listname" title={f.name}>{f.name}</span>
          {f.starred && <Star size={13} className="gd-m3-star" aria-hidden="true" />}
          <span className="gd-m3-listmeta">{sizeStr}</span>
          <span className="gd-m3-listdate">{dateStr}</span>
        </button>
      );
    }

    return (
      <button
        key={f.id}
        type="button"
        className={`gd-m3-card is-pickable${isSel ? ' is-sel' : ''}`}
        onClick={() => toggleSelect(f)}
        aria-pressed={isSel}
      >
        <span className={`gd-m3-pick-badge${isSel ? ' is-on' : ''}`}>
          {isSel && <Check size={12} strokeWidth={3} />}
        </span>
        {hasThumb ? (
          <div className="gd-m3-thumb-img">
            <img
              src={f.thumbnailLink}
              alt=""
              referrerPolicy="no-referrer"
              loading="lazy"
              onError={() => setFailedThumbs(prev => ({ ...prev, [f.id]: true }))}
            />
          </div>
        ) : (
          <div className={`gd-m3-thumb is-${k.tone}`}>
            <k.Icon size={28} />
            <span>{k.label}</span>
          </div>
        )}
        <div className="gd-m3-card-foot">
          <span className={`gd-m3-mini-ico is-${k.tone}`}><k.Icon size={13} /></span>
          <div className="gd-m3-card-txt">
            <b title={f.name}>{f.name}</b>
          </div>
        </div>
      </button>
    );
  };

  const portalTarget = typeof document !== 'undefined'
    ? (document.querySelector('.st-app') || document.body)
    : null;

  const rootTabLabel = TABS.find(t => t.id === tab)?.label || 'Drive của tôi';

  const modalNode = (
    <div
      className="gd-m3-backdrop"
      onMouseDown={e => { if (e.target === e.currentTarget && !importing) onClose(); }}
    >
      <div className="gd-m3-dialog" role="dialog" aria-modal="true" aria-labelledby="gdrive-modal-title">
        {/* Header chuẩn Material 3 kiểu NotebookLM */}
        <header className="gd-m3-head">
          <div className="gd-m3-brand">
            <DriveLogoSvg />
            <h2 id="gdrive-modal-title">Chọn nhiều mục</h2>
          </div>

          <form className="gd-m3-search" onSubmit={handleSearchOrUrlSubmit}>
            <Search size={16} aria-hidden="true" />
            <input
              value={searchInput}
              onChange={e => { setSearchInput(e.target.value); setError(''); }}
              placeholder="Tìm trong Drive hoặc dán URL"
              aria-label="Tìm trong Drive hoặc dán URL"
              disabled={importing}
            />
            {searchInput && !isUrlInput && (
              <button type="button" className="gd-m3-clear" onClick={() => { setSearchInput(''); setDebouncedQuery(''); }} aria-label="Xóa từ khóa">
                <X size={14} />
              </button>
            )}
            {isUrlInput && (
              <button type="submit" className="gd-m3-search-go" disabled={importing}>
                {importing ? 'Đang nạp…' : 'Nạp URL'}
              </button>
            )}
          </form>

          <div className="gd-m3-head-acts">
            {accessToken && tab !== 'computer' && !showConfig && (
              <>
                <button
                  type="button"
                  className="gd-m3-ico"
                  onClick={() => void fetchFiles(accessToken, tab, folderStack, debouncedQuery, null)}
                  title="Tải lại danh sách"
                  aria-label="Tải lại danh sách"
                  disabled={loadingFiles}
                >
                  <RefreshCw size={16} className={loadingFiles ? 'gd-spin-svg' : ''} />
                </button>
                <button
                  type="button"
                  className="gd-m3-ico"
                  onClick={handleDisconnect}
                  title="Đổi tài khoản Google Drive"
                  aria-label="Đổi tài khoản Google Drive"
                >
                  <LogOut size={16} />
                </button>
              </>
            )}
            {status?.can_configure && !showConfig && (
              <button type="button" className="gd-m3-ico" onClick={() => setShowConfig(true)} title="Cấu hình Client ID / API Key" aria-label="Cấu hình khóa Google Drive">
                <Settings2 size={17} />
              </button>
            )}
            <button type="button" className="gd-m3-ico" onClick={() => { if (!importing) onClose(); }} aria-label="Đóng cửa sổ">
              <X size={19} />
            </button>
          </div>
        </header>

        {/* Thanh 5 tab ngang + nút chuyển Lưới/Danh sách y hệt NotebookLM */}
        {!showConfig && status?.enabled && (
          <div className="gd-m3-tabbar">
            <nav className="gd-m3-tabs" role="tablist" aria-label="Nguồn Google Drive">
              {TABS.map(t => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={tab === t.id}
                  className={`gd-m3-tab${tab === t.id ? ' is-on' : ''}`}
                  onClick={() => handleSwitchTab(t.id)}
                >
                  {t.label}
                </button>
              ))}
            </nav>

            <div className="gd-m3-viewtoggle" role="group" aria-label="Kiểu hiển thị">
              <button type="button" className={viewMode === 'list' ? 'is-on' : ''} onClick={() => setViewMode('list')} aria-label="Dạng danh sách" title="Danh sách">
                <List size={15} />
              </button>
              <button type="button" className={viewMode === 'grid' ? 'is-on' : ''} onClick={() => setViewMode('grid')} aria-label="Dạng lưới" title="Lưới">
                <LayoutGrid size={15} />
              </button>
            </div>
          </div>
        )}

        {/* Thân cửa sổ hợp nhất — hiển thị trực tiếp tệp thật */}
        <div className="gd-m3-body">
          {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
          {notice && <div className="note is-ok" role="status"><CheckCircle2 size={16} /><span>{notice}</span></div>}

          {loadingStatus ? (
            <div className="gd-center"><span className="spin is-dark" /><span>Đang kiểm tra kết nối Google Drive…</span></div>
          ) : !status?.enabled ? (
            <div className="note is-error" role="alert">
              <AlertCircle size={16} />
              <span>Chế độ mạng kín (Air-Gap) đang bật nên kết nối Google Drive bị vô hiệu hóa.</span>
            </div>
          ) : showConfig ? (
            <form className="gd-config" onSubmit={handleSaveConfig}>
              <div className="gd-guide">
                <div className="gd-guide-head"><KeyRound size={15} /><b>Kích hoạt Google Drive cho hệ thống</b></div>
                <ol>
                  <li>Vào <a href="https://console.cloud.google.com/apis/library" target="_blank" rel="noreferrer">Google Cloud Console <ExternalLink size={11} style={{ verticalAlign: '-1px' }} /></a> → bật <b>Google Drive API</b>.</li>
                  <li>Trong <b>Google Auth Platform → Data Access (Accès aux données)</b>, bật quyền đọc <code>.../auth/drive.readonly</code> để hiển thị trực tiếp danh sách tệp, ảnh xem trước và thư mục.</li>
                  <li>Tạo <b>OAuth Client ID</b> (Web) với Origin:
                    <span className="gd-origin">
                      <code>{originHint}</code>
                      <button type="button" onClick={handleCopyOrigin}>
                        {copiedOrigin ? <><Check size={12} />Đã chép</> : <><Copy size={12} />Chép</>}
                      </button>
                    </span>
                    và tạo <b>API Key</b> rồi dán vào 2 ô dưới.
                  </li>
                </ol>
              </div>

              <label className="rim-field">
                <span>Google OAuth Client ID</span>
                <input type="text" className="rim-text" value={clientId} onChange={e => setClientId(e.target.value)} placeholder="99734481680-xxxx.apps.googleusercontent.com" required />
              </label>
              <label className="rim-field">
                <span>Google API Key</span>
                <input type="text" className="rim-text" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder="AIzaSy..." required />
              </label>

              <div className="gd-cfg-acts">
                {status.configured && <button type="button" className="btn btn-ghost" onClick={() => setShowConfig(false)} disabled={savingCfg}>Quay lại</button>}
                <button type="submit" className="btn btn-dark" disabled={savingCfg || !clientId.trim() || !apiKey.trim()}>
                  {savingCfg ? <><span className="spin" />Đang lưu…</> : 'Lưu & Kích hoạt Google Drive'}
                </button>
              </div>
            </form>
          ) : tab === 'computer' ? (
            <div
              className={`gd-m3-drop${drag ? ' is-drag' : ''}`}
              onDragOver={e => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={e => { e.preventDefault(); setDrag(false); void handleLocalUpload(e.dataTransfer.files); }}
            >
              <input
                ref={fileRef}
                type="file"
                hidden
                multiple
                accept=".pdf,.docx,.xlsx,.csv,.md,.txt,.sql,.png,.jpg,.jpeg,.tif,.tiff"
                onChange={e => { const fs = e.target.files; e.target.value = ''; void handleLocalUpload(fs); }}
              />
              <span className="gd-m3-drop-ico"><Upload size={26} /></span>
              <b>{uploadingLocal ? 'Đang tải và lập chỉ mục tài liệu…' : 'Kéo thả nhiều tệp từ máy tính vào đây'}</b>
              <p>Hỗ trợ PDF, Word (.docx), Excel (.xlsx), CSV, Markdown, TXT và ảnh chụp văn bản (tối đa 20 MB/tệp).</p>
              <button type="button" className="gd-m3-cta" onClick={() => fileRef.current?.click()} disabled={uploadingLocal || !onUploadFile}>
                <Upload size={15} />Chọn tệp từ máy tính
              </button>
            </div>
          ) : !status.configured ? (
            <div className="gd-empty">
              <span className="gd-hero-ico"><HardDrive size={26} /></span>
              <b>Google Drive chưa được kích hoạt trên máy chủ này</b>
              <p>Hãy nhờ Quản trị viên (ADMIN) đăng nhập và dán <code>Client ID</code> + <code>API Key</code> 1 lần duy nhất.</p>
              {onOpenUrlImport && (
                <button type="button" className="btn btn-ghost" onClick={() => { onClose(); onOpenUrlImport(); }}>
                  Dùng tạm nhập từ đường dẫn công khai (URL)
                </button>
              )}
            </div>
          ) : rows.length > 0 ? (
            /* Tiến độ nhập hàng loạt ngay trong cùng cửa sổ */
            <section className="gd-m3-section">
              <div className="gd-m3-sec-head">
                <h3>Đang nhập vào kho ({rows.filter(r => r.state === 'done').length}/{rows.length})</h3>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  {summary && <span className="gd-summary">Hoàn tất {summary.imported} tệp{summary.failed > 0 ? ` · ${summary.failed} lỗi` : ''}</span>}
                  {!importing && (
                    <button type="button" className="cmp-link-btn" onClick={() => { setRows([]); setSummary(null); }}>
                      Chọn thêm tệp khác
                    </button>
                  )}
                </div>
              </div>
              <div className="gd-m3-cards is-list">
                {rows.map(r => {
                  const k = kindMeta(r.name, r.mime_type);
                  return (
                    <article key={r.file_id} className={`gd-m3-card is-${r.state}`}>
                      <div className="gd-m3-card-foot">
                        <span className="gd-row-ico">
                          {r.state === 'running' ? <span className="spin is-dark" />
                            : r.state === 'done' ? <CheckCircle2 size={16} />
                            : r.state === 'error' ? <XCircle size={16} />
                            : <k.Icon size={16} />}
                        </span>
                        <div className="gd-m3-card-txt">
                          <b title={r.name}>{r.name}</b>
                          <small className={r.state === 'error' ? 'is-err' : ''}>
                            {r.state === 'done' ? `${r.chunks ?? 0} đoạn · Đã vào kho cục bộ`
                              : r.state === 'running' ? 'Đang tải & lập chỉ mục…'
                              : r.state === 'error' ? r.error
                              : 'Đang chờ…'}
                          </small>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </section>
          ) : !accessToken ? (
            /* Màn kết nối 1 chạm nằm ngay trong cửa sổ duy nhất */
            <div className="gd-m3-connect">
              <div className="gd-m3-connect-logo"><DriveLogoSvg size={38} /></div>
              <h3>Kết nối tài khoản Google Drive</h3>
              <p>Hiển thị trực tiếp tệp Docs, Sheets, Slides, PDF, Word, Excel và ảnh xem trước ngay tại đây để chọn nhiều tệp chỉ trong 1 bước.</p>
              <button
                type="button"
                className="gd-m3-cta"
                onClick={() => void handleConnectGoogle('')}
                disabled={connecting}
              >
                {connecting ? <><span className="spin" />Đang kết nối Google…</> : 'Đăng nhập Google để xem tài liệu'}
              </button>
              <small className="gd-m3-hint">
                Nếu Google hiện cảnh báo <i>"Ứng dụng chưa được xác minh"</i> (khi đang chạy bản đồ án/nội bộ), chọn <b>Nâng cao → Đi tới OrchestrIQ Drive</b>.
              </small>
              {scopeHelpNeeded && (
                <div className="gd-guide" style={{ textAlign: 'left', maxWidth: 620, marginTop: 6 }}>
                  <div className="gd-guide-head"><KeyRound size={15} /><b>Cần bật thêm 1 quyền đọc danh sách trên Google Cloud Console</b></div>
                  <ol>
                    <li>Vào <b>Google Auth Platform → Accès aux données (Data Access) → Thêm phạm vi</b>.</li>
                    <li>Tick chọn <code>https://www.googleapis.com/auth/drive.readonly</code> → bấm <b>Lưu</b> → quay lại bấm đăng nhập lại ở trên.</li>
                  </ol>
                </div>
              )}
            </div>
          ) : (
            /* Nội dung tệp thật của Google Drive (100% kiểu NotebookLM) */
            <div className="gd-m3-pane">
              {/* Breadcrumb thư mục khi đang ở trong thư mục con */}
              {folderStack.length > 0 && !debouncedQuery && (
                <nav className="gd-m3-crumbs" aria-label="Đường dẫn thư mục">
                  <button type="button" onClick={() => setFolderStack([])}>{rootTabLabel}</button>
                  {folderStack.map((c, idx) => (
                    <React.Fragment key={c.id}>
                      <ChevronRight size={14} aria-hidden="true" />
                      <button
                        type="button"
                        className={idx === folderStack.length - 1 ? 'is-cur' : ''}
                        onClick={() => setFolderStack(prev => prev.slice(0, idx + 1))}
                      >
                        {c.name}
                      </button>
                    </React.Fragment>
                  ))}
                </nav>
              )}

              {scopeHelpNeeded && (
                <div className="gd-guide">
                  <div className="gd-guide-head"><KeyRound size={15} /><b>Cần bật quyền đọc danh sách Drive (`drive.readonly`)</b></div>
                  <ol>
                    <li>Mở <b>Google Cloud Console → Google Auth Platform → Data Access (Accès aux données)</b>.</li>
                    <li>Bấm thêm phạm vi → tick chọn <code>.../auth/drive.readonly</code> → <b>Lưu</b>, sau đó bấm nút dưới để cấp lại quyền.</li>
                  </ol>
                  <button type="button" className="gd-m3-cta" style={{ marginTop: 8, height: 34 }} onClick={() => void handleConnectGoogle('consent')}>
                    Cấp quyền lại với Google
                  </button>
                </div>
              )}

              {loadingFiles ? (
                <div className="gd-m3-skel-grid">
                  {Array.from({ length: 8 }).map((_, i) => (
                    <div key={i} className="gd-m3-skel-card">
                      <div className="gd-m3-skel-box" />
                      <div className="gd-m3-skel-line" />
                    </div>
                  ))}
                </div>
              ) : items.length === 0 ? (
                <div className="gd-m3-empty">
                  <Folder size={30} aria-hidden="true" />
                  <b>{debouncedQuery ? `Không tìm thấy tệp nào khớp "${debouncedQuery}"` : 'Chưa có tài liệu hỗ trợ nào trong mục này'}</b>
                  <p>
                    {debouncedQuery
                      ? 'Thử từ khóa ngắn hơn hoặc chuyển sang tab khác.'
                      : 'Hệ thống tự lọc chỉ hiện Docs, Sheets, Slides, PDF, Word, Excel, CSV, Markdown, TXT và ảnh chụp văn bản.'}
                  </p>
                </div>
              ) : (
                <>
                  {/* Thư mục (nếu có) */}
                  {folders.length > 0 && (
                    <section className="gd-m3-section">
                      <div className="gd-m3-sec-head">
                        <h3>Thư mục</h3>
                        <span>{folders.length}</span>
                      </div>
                      <div className="gd-m3-folders">
                        {folders.map(fl => (
                          <button key={fl.id} type="button" className="gd-m3-folder" onClick={() => toggleSelect(fl)} title={`Mở thư mục ${fl.name}`}>
                            <Folder size={17} aria-hidden="true" />
                            <span>{fl.name}</span>
                            <ChevronRight size={14} className="gd-m3-folder-arr" aria-hidden="true" />
                          </button>
                        ))}
                      </div>
                    </section>
                  )}

                  {/* Tab Gần đây: chia nhóm Hôm nay / Đầu tuần này / Tuần trước y hệt NotebookLM */}
                  {groupedRecent ? (
                    groupedRecent.map(grp => (
                      <section key={grp.label} className="gd-m3-section">
                        <div className="gd-m3-sec-head">
                          <h3>{grp.label}</h3>
                          <span>{grp.list.length}</span>
                        </div>
                        <div className={`gd-m3-cards is-${viewMode}`}>
                          {grp.list.map(renderFileCard)}
                        </div>
                      </section>
                    ))
                  ) : files.length > 0 ? (
                    <section className="gd-m3-section">
                      <div className="gd-m3-sec-head">
                        <h3>{debouncedQuery ? `Kết quả tìm kiếm cho "${debouncedQuery}"` : 'Tệp'}</h3>
                        <span>{files.length}</span>
                      </div>
                      <div className={`gd-m3-cards is-${viewMode}`}>
                        {files.map(renderFileCard)}
                      </div>
                    </section>
                  ) : null}

                  {nextPageToken && (
                    <div className="gd-m3-more">
                      <button
                        type="button"
                        className="btn btn-ghost is-sm"
                        onClick={() => void fetchFiles(accessToken, tab, folderStack, debouncedQuery, nextPageToken)}
                        disabled={loadingMore}
                      >
                        {loadingMore ? <><span className="spin is-dark" />Đang tải thêm…</> : 'Tải thêm tài liệu'}
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>

        {/* Chân cửa sổ kiểu NotebookLM: hiển thị số tệp đã chọn & nút Chèn thẳng 1 chạm */}
        <footer className="gd-m3-foot">
          <div className="gd-m3-foot-left">
            {selectedList.length > 0 && rows.length === 0 ? (
              <>
                <span className="gd-m3-sel-pill">Đã chọn {selectedList.length} tệp</span>
                <button type="button" className="cmp-link-btn" onClick={() => setSelected({})} disabled={importing}>
                  Bỏ chọn
                </button>
              </>
            ) : (
              <span className="gd-m3-shield">
                <ShieldCheck size={14} aria-hidden="true" />
                <span>Chỉ đọc tài liệu bạn chọn · Tối đa {MAX_SELECT} tệp/lần · Lưu cục bộ</span>
              </span>
            )}
            {inOrg && allowedClasses.length > 0 && tab !== 'computer' && (
              <select
                className="gd-m3-cls"
                value={classification}
                onChange={e => setClassification(e.target.value as Classification)}
                disabled={importing}
                aria-label="Mức mật tài liệu"
              >
                {allowedClasses.map(cls => <option key={cls} value={cls}>{terms?.cls?.[cls] ?? cls}</option>)}
              </select>
            )}
          </div>

          <div className="gd-m3-foot-right">
            {selectedList.length > 0 && rows.length === 0 ? (
              <button type="button" className="gd-m3-cta" onClick={handleImportSelected} disabled={importing}>
                {importing ? <><span className="spin" />Đang nhập…</> : `Chèn ${selectedList.length} tệp`}
              </button>
            ) : (
              <button type="button" className="btn btn-dark is-sm" onClick={onClose} disabled={importing}>
                {summary ? 'Hoàn tất' : 'Đóng'}
              </button>
            )}
          </div>
        </footer>
      </div>
    </div>
  );

  // mới mở, chưa kết nối: cửa sổ gọn cùng khung với "Từ đường dẫn"; kết nối xong mới mở trình chọn tệp đầy đủ
  if (!accessToken && !showConfig && tab !== 'computer' && rows.length === 0) return (
    <ImportShell active="drive" onClose={onClose} onSwitch={onOpenUrlImport ? () => { onClose(); onOpenUrlImport(); } : undefined}
      heading="Kết nối Google Drive" note={`Chọn tối đa ${MAX_SELECT} tệp mỗi lần. Hệ thống chỉ đọc tệp bạn chọn.`}>
      {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
      {loadingStatus ? <div className="gd-center"><span className="spin is-dark" /><span>Đang kiểm tra kết nối…</span></div>
        : !status?.enabled ? <div className="note is-error" role="alert"><AlertCircle size={16} /><span>Máy chủ đang ở chế độ mạng kín nên không dùng được Google Drive.</span></div>
        : !status.configured ? <p className="imp-note" role="status">Quản trị viên chưa kích hoạt Google Drive trên máy chủ này.</p>
        : <button type="button" className="imp-go" data-autofocus onClick={() => void handleConnectGoogle('')} disabled={connecting}>{connecting ? <><span className="spin" />Đang kết nối…</> : 'Đăng nhập Google'}</button>}
      <div className="imp-more">
        {onUploadFile && status?.enabled && <button type="button" onClick={() => handleSwitchTab('computer')}>Tải từ máy tính</button>}
        {status?.can_configure && <button type="button" onClick={() => setShowConfig(true)}>Cấu hình khóa</button>}
      </div>
      {status?.configured && <details open={scopeHelpNeeded}><summary>Google báo chưa xác minh?</summary>
        <p>Chọn <b>Nâng cao</b>, rồi <b>Đi tới OrchestrIQ Drive</b>.{scopeHelpNeeded && <> Nếu vẫn thiếu quyền, quản trị viên mở Google Auth Platform, mục Data Access, bật <code>drive.readonly</code> rồi đăng nhập lại.</>}</p></details>}
    </ImportShell>
  );

  return portalTarget ? createPortal(modalNode, portalTarget) : modalNode;
};
