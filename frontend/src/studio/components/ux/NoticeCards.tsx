// Thẻ báo việc của tổ chức (mời, chia sẻ, thu hồi…) hiện ngay dưới cụm góc phải, cạnh chuông.
// Vòng mảnh quanh nút đóng là thời gian còn lại; rê chuột hoặc chuyển tiêu điểm vào thẻ thì dừng đếm.
import React, { useEffect, useState } from 'react';
import { Check, X } from 'lucide-react';
import { Avatar } from '../Avatar';
import { FileIcon } from '../FileIcon';
import '../../styles/notice-cards.css';

export interface Notice {
  id: string;
  who?: string;
  text: string;
  note?: string;
  file?: string;
  avatar?: string | null;
  Icon: React.ComponentType<{ size?: number; strokeWidth?: number }>;
  quiet?: boolean; // mất quyền, bị gỡ: huy hiệu trầm thay vì xanh
  /** Trả về câu xác nhận để thẻ chuyển sang trạng thái xong; undefined thì đóng thẻ; ném lỗi thì hiện lỗi ngay trong thẻ. */
  actions?: { label: string; run: () => Promise<string | undefined> }[];
}

let list: Notice[] = [];
const subs = new Set<() => void>();
const set = (next: Notice[]) => { list = next; subs.forEach(f => f()); };
export const pushNotice = (n: Notice) => set([n, ...list.filter(x => x.id !== n.id)].slice(0, 4));

export function NoticeCards() {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick(n => n + 1); subs.add(f); return () => { subs.delete(f); set([]); }; }, []);
  return <div className="nc-zone" role="region" aria-label="Thông báo mới" aria-live="polite">
    {list.map(n => <Card key={n.id} n={n} />)}
  </div>;
}

function Card({ n }: { n: Notice }) {
  const [leaving, setLeaving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState('');
  const [error, setError] = useState('');
  const gone = () => set(list.filter(x => x.id !== n.id));
  // hẹn giờ thay vì chờ transitionend: tắt chuyển động thì sự kiện đó không xảy ra
  useEffect(() => { if (!leaving) return; const t = window.setTimeout(gone, 340); return () => window.clearTimeout(t); }, [leaving]);
  const act = async (run: () => Promise<string | undefined>) => {
    setBusy(true); setError('');
    try { const said = await run(); if (said) setDone(said); else setLeaving(true); }
    catch (e: any) { setError(e.message || 'Chưa làm được, thử lại nhé.'); }
    finally { setBusy(false); }
  };
  const seconds = done ? 3 : n.actions ? 30 : 9;
  return <div className={`nc-slot${leaving ? ' is-leaving' : ''}`}><div className="nc-clip">
    <article className={`nc${done ? ' is-done' : ''}${n.quiet ? ' is-quiet' : ''}`}>
      <span className="nc-face">
        {done ? <span className="nc-ok"><Check size={22} strokeWidth={3} /></span>
          : n.who ? <Avatar value={n.avatar} className="nc-av">{n.who.trim().split(/\s+/).pop()!.charAt(0)}</Avatar>
            : <span className="nc-av is-icon"><n.Icon size={21} /></span>}
        {n.who && !done && <i className="nc-badge" aria-hidden="true"><n.Icon size={12} strokeWidth={2.4} /></i>}
      </span>
      <div className="nc-body">
        {done ? <p className="nc-text"><b>{done}</b></p> : <>
          <p className="nc-text">{n.who && <b>{n.who} </b>}{n.text}</p>
          {n.note && <p className="nc-note">{n.note}</p>}
          {n.file && <p className="nc-file"><FileIcon name={n.file} size={20} /><span title={n.file}>{n.file.replace(/\.[^.]+$/, '').replace(/_/g, ' ')}</span></p>}
        </>}
        {error && <p className="nc-err" role="alert">{error}</p>}
      </div>
      <button type="button" className="nc-x" onClick={() => setLeaving(true)} aria-label="Đóng thông báo">
        <svg viewBox="0 0 30 30" aria-hidden="true"><circle key={String(!!done)} cx="15" cy="15" r="13.5" pathLength={1} style={{ animationDuration: `${seconds}s` }}
          onAnimationEnd={() => { if (!busy) setLeaving(true); }} /></svg>
        <X size={14} strokeWidth={2.4} />
      </button>
      {n.actions && <div className="nc-fold" aria-hidden={!!done} inert={!!done}><div><div className="nc-acts">
        {n.actions.map(a => <button key={a.label} type="button" disabled={busy} onClick={() => void act(a.run)}>{a.label}</button>)}
      </div></div></div>}
    </article>
  </div></div>;
}
