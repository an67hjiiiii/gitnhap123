// Hộp thoại gọn để nạp tài liệu từ Đường dẫn Web (URL) công khai vào kho cục bộ.
import React, { useMemo, useState } from 'react';
import { AlertCircle, Link2, ShieldCheck } from 'lucide-react';
import { Classification, OrgTerms } from '../services/api';
import { ImportShell } from './library/ImportShell';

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
    <ImportShell active="url" onClose={() => { if (!busy) onClose(); }} onSwitch={onOpenGoogleDrive && !busy ? () => { onClose(); onOpenGoogleDrive(); } : undefined}
      heading="Dán đường dẫn" note="Trang web công khai hoặc tệp PDF, Word, Excel, tối đa 20 MB.">
      <form className="imp-form" onSubmit={submit}>
        <label className="imp-in"><Link2 size={18} aria-hidden="true" /><span className="sr">Đường dẫn trang web hoặc tệp công khai</span>
          <input data-autofocus type="url" value={url} onChange={e => { setUrl(e.target.value); setError(''); }} placeholder="https://…" disabled={busy} required /></label>
        {inOrg && allowedClasses.length > 0 && <label className="imp-in"><ShieldCheck size={18} aria-hidden="true" /><span className="sr">Mức mật khi nộp vào tổ chức</span>
          <select value={classification} onChange={e => setClassification(e.target.value as Classification)} disabled={busy}>
            {allowedClasses.map(cls => <option key={cls} value={cls}>{terms?.cls?.[cls] ?? cls}</option>)}</select></label>}
        {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
        <button type="submit" className="imp-go" disabled={busy || !url.trim()}>{busy ? <><span className="spin" />Đang nạp…</> : 'Thêm vào kho'}</button>
        <details><summary>Đặt tên khác</summary><label className="imp-in"><span className="sr">Tên lưu trong kho</span>
          <input type="text" value={title} onChange={e => setTitle(e.target.value)} placeholder="Để trống: lấy tiêu đề trang" maxLength={180} disabled={busy} /></label></details>
      </form>
    </ImportShell>
  );
};
