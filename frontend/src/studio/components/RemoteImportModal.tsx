// Hộp thoại gọn để nạp tài liệu từ Đường dẫn Web (URL) công khai vào kho cục bộ.
import React, { useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, Globe, HardDrive, Link2, ShieldCheck } from 'lucide-react';
import { Classification, OrgTerms } from '../services/api';
import { StudioModal } from './StudioModal';

interface RemoteImportModalProps {
  open: boolean;
  onClose: () => void;
  onImport: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onOpenGoogleDrive?: () => void;
  inOrg?: boolean;
  orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE';
  terms?: OrgTerms;
}

const ORG_CLS_OPTIONS: Classification[] = ['PRIVATE', 'DEPARTMENT', 'COMPANY', 'RESTRICTED', 'SECRET'];

export const RemoteImportModal: React.FC<RemoteImportModalProps> = ({
  open,
  onClose,
  onImport,
  onOpenGoogleDrive,
  inOrg = false,
  orgLevel,
  terms,
}) => {
  const [url, setUrl] = useState('');
  const [title, setTitle] = useState('');
  const [classification, setClassification] = useState<Classification>(inOrg ? 'DEPARTMENT' : 'PRIVATE');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const allowedClasses = useMemo(() => {
    if (!inOrg) return [];
    if (orgLevel === 'STAFF') return ORG_CLS_OPTIONS.filter(c => c === 'PRIVATE' || c === 'DEPARTMENT');
    if (orgLevel === 'MANAGER') return ORG_CLS_OPTIONS.filter(c => c !== 'SECRET');
    return ORG_CLS_OPTIONS;
  }, [inOrg, orgLevel]);

  if (!open) return null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = url.trim();
    if (!cleaned) {
      setError('Vui lòng dán đường dẫn trang web hoặc tệp công khai.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await onImport({
        url: cleaned,
        title: title.trim() || undefined,
        classification: inOrg ? classification : undefined,
      });
      setUrl('');
      setTitle('');
      onClose();
    } catch (err: any) {
      setError(err?.message || 'Không thể nạp tài liệu từ đường dẫn này.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <StudioModal
      labelId="remote-import-title"
      icon={<Globe size={19} />}
      title="Nhập tài liệu từ đường dẫn Web (URL)"
      subtitle="Tải và làm sạch nội dung từ trang quy chế, bài viết công khai hoặc link tệp PDF/Word/Excel."
      onClose={() => { if (!busy) onClose(); }}
      footer={
        <>
          <span className="mo-note"><ShieldCheck size={14} style={{ verticalAlign: '-2px', marginRight: 5 }} />Chống SSRF · Tối đa 20 MB · Lưu cục bộ</span>
          {onOpenGoogleDrive && !busy && (
            <button type="button" className="btn btn-ghost is-sm" onClick={() => { onClose(); onOpenGoogleDrive(); }}>
              <HardDrive size={14} />Mở Google Drive
            </button>
          )}
          <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>Hủy</button>
          <button type="submit" form="remote-import-form" className="btn btn-dark" disabled={busy || !url.trim()}>
            {busy ? <><span className="spin" />Đang nạp…</> : 'Nạp vào kho'}
          </button>
        </>
      }
    >
      <form id="remote-import-form" className="rim-form" onSubmit={submit}>
        <label className="rim-field">
          <span>Đường dẫn trang web hoặc tệp công khai</span>
          <div className="rim-input-wrap">
            <Link2 size={15} aria-hidden="true" />
            <input
              data-autofocus
              type="url"
              value={url}
              onChange={e => { setUrl(e.target.value); setError(''); }}
              placeholder="https://cong-thong-tin.edu.vn/quy-che-2026 hoặc link .pdf / .docx"
              disabled={busy}
              required
            />
          </div>
        </label>

        <label className="rim-field">
          <span>Tên lưu trong kho <em>(tùy chọn)</em></span>
          <input
            type="text"
            className="rim-text"
            value={title}
            onChange={e => setTitle(e.target.value)}
            placeholder="Bỏ trống để tự lấy tiêu đề trang"
            maxLength={180}
            disabled={busy}
          />
        </label>

        {inOrg && allowedClasses.length > 0 && (
          <label className="rim-field">
            <span>Mức mật khi nộp vào tổ chức</span>
            <select
              className="rim-select"
              value={classification}
              onChange={e => setClassification(e.target.value as Classification)}
              disabled={busy}
            >
              {allowedClasses.map(cls => (
                <option key={cls} value={cls}>{terms?.cls?.[cls] ?? cls}</option>
              ))}
            </select>
          </label>
        )}

        <div className="rim-guide">
          <div className="rim-guide-head"><CheckCircle2 size={14} /><b>Hỗ trợ tự động</b></div>
          <p>Trang web công khai (tự loại bỏ quảng cáo/menu, giữ nguyên đề mục & bảng) và link trực tiếp <code>.pdf</code>, <code>.docx</code>, <code>.xlsx</code>, <code>.csv</code>, <code>.md</code>, <code>.txt</code>.</p>
        </div>

        {error && (
          <div className="note is-error" role="alert">
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}
      </form>
    </StudioModal>
  );
};
