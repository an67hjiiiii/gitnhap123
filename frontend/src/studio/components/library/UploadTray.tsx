// Hàng đợi tải lên, đọc từ utils/uploadQueue: từng tệp có trạng thái thật, lý do lỗi và việc làm tiếp.
import React, { useSyncExternalStore } from 'react';
import { AlertCircle, CheckCircle2, Clock, RotateCcw, X } from 'lucide-react';
import { FileIcon } from '../FileIcon';
import { clearDone, dropUpload, getUploads, onUploads, startUpload } from '../../utils/uploadQueue';
import { fmtSize } from './shared';

const TEXT = { wait: 'Đang chờ', run: 'Đang nạp và lập chỉ mục…', done: 'Đã thêm vào kho', fail: 'Lỗi', same: 'Kho đã có tệp cùng tên', bad: 'Không gửi được' } as const;

export function UploadTray({ ws, note }: { ws: string; note?: string }) {
  const items = useSyncExternalStore(onUploads, getUploads).filter(i => i.ws === ws);
  if (!items.length) return null;
  const n = (s: keyof typeof TEXT) => items.filter(i => i.state === s).length;
  const left = n('wait') + n('run'), bad = n('fail') + n('bad'), ask = n('same');
  return <section className="dl-tray" aria-label="Tệp đang tải lên">
    <header>
      <b role="status">{left ? `Đang nạp, còn ${left} tệp` : `Đã thêm ${n('done')}/${items.length} tệp`}{bad ? ` · ${bad} lỗi` : ''}{ask ? ` · ${ask} chờ bạn` : ''}</b>
      {!left && <button type="button" className="dl-ic" aria-label="Đóng danh sách tải lên" title="Đóng" onClick={() => clearDone(ws)}><X size={17} /></button>}
    </header>
    {note && <p>{note}</p>}
    <ul>{items.map(i => <li key={i.key} className={`is-${i.state}`}>
      <FileIcon name={i.name} size={22} />
      <span><b title={i.name}>{i.name}</b><small>{fmtSize(i.size)} · {i.state === 'fail' || i.state === 'bad' ? i.error : TEXT[i.state]}</small></span>
      {i.state === 'fail' && <button type="button" className="dl-tx" onClick={() => void startUpload(i.key)}><RotateCcw size={14} />Thử lại</button>}
      {i.state === 'same' && <button type="button" className="dl-tx" onClick={() => void startUpload(i.key)}>Vẫn thêm</button>}
      {i.state === 'run' ? <span className="spin is-dark" aria-hidden="true" /> : i.state === 'done' ? <CheckCircle2 size={18} className="dl-ok" aria-hidden="true" />
        : <>{i.state === 'bad' && <AlertCircle size={17} className="dl-no" aria-hidden="true" />}{i.state === 'wait' && <Clock size={16} aria-hidden="true" />}
          <button type="button" className="dl-ic" aria-label={`Bỏ ${i.name}`} title="Bỏ" onClick={() => dropUpload(i.key)}><X size={16} /></button></>}
    </li>)}</ul>
  </section>;
}
