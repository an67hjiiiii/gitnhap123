// Sức khỏe kho: số thật từ máy chủ (kiểm tra chất lượng, luật hiệu lực văn bản), không ước tính. Mở từ Công cụ.
import React, { useState } from 'react';
import { Activity, AlertTriangle, ArrowUpRight, CheckCircle2, Copy, HelpCircle, History, XCircle } from 'lucide-react';
import type { libraryHealth } from '../../utils/libraryHealth';
import { FileIcon } from '../FileIcon';

type Props = { h: ReturnType<typeof libraryHealth> | null; error: boolean; total: number; failed: number; untyped: number; replaced: number; onRetry: () => void; onOpen: (id: string) => void };
const TAG = { failed: ['is-fail', 'Lỗi nạp', XCircle], quality: ['is-q', 'Chất lượng', AlertTriangle], type: ['is-q', 'Phân loại', HelpCircle] } as const;

export function HealthPanel({ h, error, total, failed, untyped, replaced, onRetry, onOpen }: Props) {
  const [all, setAll] = useState(false);
  const stats = [
    { n: h ? h.quality : null, label: 'Vấn đề chất lượng', tone: 'warn', Icon: AlertTriangle },
    { n: h ? h.duplicates.length : null, label: 'Nhóm có thể trùng', tone: 'warn', Icon: Copy },
    { n: failed, label: 'Lỗi lập chỉ mục', tone: 'bad', Icon: XCircle },
    { n: untyped, label: 'Chưa phân loại', tone: 'warn', Icon: HelpCircle },
    { n: replaced, label: 'Bản đã bị thay thế', tone: 'info', Icon: History },
  ];
  const rows = h ? (all ? h.rows : h.rows.slice(0, 4)) : [];
  const dups = h ? (all ? h.duplicates : h.duplicates.slice(0, 3)) : [];
  const hidden = h ? h.rows.length - rows.length + h.duplicates.length - dups.length : 0;
  return <section className="lib-health hx2" aria-label="Sức khỏe kho tài liệu">
    <header className="hx2-head">
      <span className="hx2-ico" aria-hidden="true"><Activity size={18} /></span>
      <span className="hx2-title"><b>{total} tài liệu</b><small>của không gian đang mở</small></span>
      {error ? <button type="button" className="hx2-go" onClick={onRetry}>Không kiểm tra được. Thử lại</button>
        : <span className={`hx2-pill is-${!h ? 'idle' : h.attention ? 'warn' : 'ok'}`} role="status">
          {!h ? 'Đang kiểm tra…' : h.attention ? `${h.attention}/${total} tài liệu cần xem` : <><CheckCircle2 size={14} />Ổn định</>}</span>}
    </header>
    <div className="hx2-stats">{stats.map(({ n, label, tone, Icon }) => <div key={label} className={`hx2-stat is-${n === null ? 'idle' : n ? tone : 'ok'}`}>
      <span className="hx2-stat-ico" aria-hidden="true">{n === 0 ? <CheckCircle2 size={15} /> : <Icon size={15} />}</span>
      <b>{n === null ? (error ? '–' : '…') : n}</b><small>{label}</small></div>)}</div>
    {(rows.length > 0 || dups.length > 0) && <ul className="hx2-list">
      {dups.map(d => <li key={d.key} className="hx2-row">
        <span className="hx2-tag is-dup"><Copy size={13} />Trùng</span>
        <div className="hx2-body">
          <div className="hx2-pair">{d.names.slice(0, 4).map((n, k) => <React.Fragment key={`${n}-${k}`}>{k > 0 && <span className="hx2-vs" aria-hidden="true">≈</span>}
            <span className="hx2-doc"><FileIcon name={n} size={18} /><span>{n}</span></span></React.Fragment>)}{d.names.length > 4 && <small>và {d.names.length - 4} tài liệu khác</small>}</div>
          <small>Nội dung giống nhau {Math.round(d.score * 100)}%. Nên giữ một bản hoặc đánh dấu bản cũ đã bị thay thế.</small>
        </div>
      </li>)}
      {rows.map(r => { const [cls, label, Icon] = TAG[r.reasons[0].kind]; return <li key={r.id} className="hx2-row">
        <span className={`hx2-tag ${cls}`}><Icon size={13} />{label}</span>
        <div className="hx2-body">
          <span className="hx2-doc"><FileIcon name={r.name} size={18} /><span>{r.name}</span></span>
          {r.reasons.map(x => <small key={x.message}>{x.message}</small>)}
        </div>
        <button type="button" className="hx2-go" onClick={() => onOpen(r.id)}>Xem hồ sơ<ArrowUpRight size={14} /></button>
      </li>; })}
    </ul>}
    {(hidden > 0 || all) && <button type="button" className="hx2-go hx2-more" aria-expanded={all} onClick={() => setAll(v => !v)}>{all ? 'Thu gọn' : `Xem thêm ${hidden} mục`}</button>}
    {h && h.template > 0 && <p className="hx2-note">{h.template} tài liệu cùng mẫu với tài liệu khác nhưng khác số liệu. Không phải bản trùng, hãy giữ cả.</p>}
    {h && h.short > 0 && <p className="hx2-note">{h.short} tài liệu ngắn (dưới 150 từ). Dùng bình thường, không cần sửa.</p>}
  </section>;
}
