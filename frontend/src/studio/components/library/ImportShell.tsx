// Khung chung của hai cửa sổ thêm tài liệu: Google Drive và Từ đường dẫn. Đổi qua lại bằng thanh chọn ở đầu.
import React from 'react';
import { createPortal } from 'react-dom';
import { Globe } from 'lucide-react';
import { StudioModal } from '../StudioModal';
import { DriveLogo } from './LibraryParts';
import '../../styles/library-2026.css';

type Props = { active: 'drive' | 'url'; onSwitch?: () => void; onClose: () => void; heading: string; note: string; children: React.ReactNode };

export function ImportShell({ active, onSwitch, onClose, heading, note, children }: Props) {
  const tab = (id: 'drive' | 'url', icon: React.ReactNode, label: string) => <button type="button" aria-pressed={active === id} onClick={() => active !== id && onSwitch?.()}>{icon}{label}</button>;
  return createPortal(<StudioModal labelId="imp-title" size="md" title="Thêm tài liệu" onClose={onClose}>
    <div className="imp">
      {onSwitch && <div className="imp-sw" role="group" aria-label="Nguồn tài liệu">{tab('drive', <DriveLogo size={17} />, 'Google Drive')}{tab('url', <Globe size={17} />, 'Đường dẫn')}</div>}
      <div className="imp-hero"><span aria-hidden="true">{active === 'drive' ? <DriveLogo size={32} /> : <Globe size={30} />}</span><b>{heading}</b><small>{note}</small></div>
      {children}
    </div>
  </StudioModal>, document.querySelector('.st-app') ?? document.body);
}
