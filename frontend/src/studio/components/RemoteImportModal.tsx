// Hộp thoại gọn để nạp tài liệu từ Đường dẫn Web (URL) công khai vào kho cục bộ.
import React, { useState } from 'react';
import { AlertCircle, Link2, ShieldCheck } from 'lucide-react';
import { Classification, OrgTerms, WorkspaceId, orgTerms } from '../services/api';
import { ScopeSelect, useUploadScope } from './UploadScope';
import { ImportShell } from './library/ImportShell';

interface RemoteImportModalProps {
  open: boolean;
  onClose: () => void;
  onImport: (payload: { url: string; title?: string; classification?: Classification; department_id?: string | null }) => Promise<void>;
  onOpenGoogleDrive?: () => void;
  inOrg?: boolean;
  workspaceId?: WorkspaceId;
  orgLevel?: 'STAFF' | 'MANAGER' | 'EXECUTIVE';
  terms?: OrgTerms;
}

export const RemoteImportModal: React.FC<RemoteImportModalProps> = ({
  open,
  onClose,
  onImport,
  onOpenGoogleDrive,
  inOrg = false,
  workspaceId,
  orgLevel,
  terms,
}) => {
  const [url, setUrl] = useState('');
  const [title, setTitle] = useState('');
  const { scopes, scope, setKey: setScope } = useUploadScope(inOrg && open ? String(workspaceId) : undefined, inOrg ? orgLevel : undefined, terms ?? orgTerms());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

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
        ...(inOrg && scope ? { classification: scope.classification, department_id: scope.department_id } : {}),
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
        {inOrg && scopes.length > 0 && <label className="imp-in"><ShieldCheck size={18} aria-hidden="true" /><span className="sr">Ai được xem khi nộp vào tổ chức</span>
          <ScopeSelect scopes={scopes} value={scope?.key} onPick={setScope} disabled={busy} /></label>}
        {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span></div>}
        <button type="submit" className="imp-go" disabled={busy || !url.trim()}>{busy ? <><span className="spin" />Đang nạp…</> : 'Thêm vào kho'}</button>
        <details><summary>Đặt tên khác</summary><label className="imp-in"><span className="sr">Tên lưu trong kho</span>
          <input type="text" value={title} onChange={e => setTitle(e.target.value)} placeholder="Để trống: lấy tiêu đề trang" maxLength={180} disabled={busy} /></label></details>
      </form>
    </ImportShell>
  );
};
