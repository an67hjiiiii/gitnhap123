// Thành phần của trang Tài liệu (29/11): đồng hồ sức khỏe kho, trang bìa xem trước.
import React, { useEffect, useRef, useState } from 'react';
import { Lock } from 'lucide-react';
import { DOC_TYPES, getDocumentChunks, pageUrl } from '../../services/api';
import type { DocumentInfo } from '../../types';
import { FileIcon } from '../FileIcon';

// cùng bảng màu ô biểu tượng của thanh bên: sáng, giữa, đậm
const HUE: Record<string, [string, string, string]> = {
  blue: ['#b4d6ff', '#6aa8f7', '#2f6fd0'], teal: ['#b0f0e8', '#4ad9c7', '#0e869c'], amber: ['#ffe3b5', '#f5bf6a', '#d98a1c'], pink: ['#ffc9d3', '#ff8fa3', '#d9466a'],
  orange: ['#ffdcb5', '#ffb562', '#e2772a'], green: ['#b7f5cb', '#62e392', '#1ca451'], violet: ['#cfc9fb', '#9c90f5', '#5b4bd0'], slate: ['#dbe4ef', '#a3b4c9', '#5b7089'],
};
const OF: Record<string, string> = { lecture: 'blue', software_spec: 'teal', contract: 'pink', quotation: 'green', regulation: 'violet', internal_rules: 'violet', internal_policy: 'orange', legal_doc: 'pink', transcript: 'teal', minutes: 'amber', report: 'amber' };
export const hue = (name: string) => {
  const [a, b, c] = HUE[name] ?? HUE.slate;
  return { '--h1': a, '--h2': b, '--h3': c } as React.CSSProperties;
};
export const hueOf = (type: string) => hue(OF[type] ?? 'slate');
export const typeLabel = (t: string) => DOC_TYPES[t] ?? 'Chưa phân loại';
export const titleOf = (name: string) => name.replace(/\.[a-z0-9]{1,5}$/i, '');

const ARC = 'M 22 122 A 100 100 0 0 1 222 122';
/** Nửa vòng: phần ổn định, phần cần xem, phần lỗi. Số lấy từ máy chủ; chưa có thì để trống. */
type GaugeDoc = { name: string; text?: string };
const GAUGE_LABEL: Record<string, string> = { ok: 'Dùng tốt', warn: 'Nên xem lại', bad: 'Có lỗi' };
/** 10/12: rê chuột (hoặc focus chú giải) vào từng phần để thấy đúng tài liệu nào thuộc phần đó và vì sao. */
export function Gauge({ total, warn, bad, state, groups }: { total: number; warn: number; bad: number; state: 'ready' | 'wait' | 'error'; groups?: Record<'ok' | 'warn' | 'bad', GaugeDoc[]> }) {
  const ok = Math.max(0, total - warn - bad);
  const [hov, setHov] = React.useState<'ok' | 'warn' | 'bad' | null>(null);
  const shown = hov && groups ? groups[hov] : [];
  const parts = state !== 'ready' || !total ? [] : [{ k: 'ok', n: ok }, { k: 'warn', n: warn }, { k: 'bad', n: bad }].filter(p => p.n);
  const gap = parts.length > 1 ? 7 : 0;
  let at = 0;
  return <div className="lx-gauge-wrap"><div className="lx-gauge">
    <svg viewBox="0 0 244 136" aria-hidden="true">
      <defs><linearGradient id="lx-ok" x1="0" x2="1"><stop offset="0" stopColor="#1d66c9" /><stop offset=".55" stopColor="#4a9bf2" /><stop offset="1" stopColor="#4ad9c7" /></linearGradient></defs>
      {Array.from({ length: 41 }, (_, i) => { const a = Math.PI * (1 - i / 40), c = Math.cos(a), s = Math.sin(a); return <line key={i} className="lx-tick" x1={122 + 81 * c} y1={122 - 81 * s} x2={122 + (i % 10 ? 77 : 73) * c} y2={122 - (i % 10 ? 77 : 73) * s} />; })}
      <path d={ARC} className="lx-arc-bg" pathLength={100} />
      {parts.map((p, i) => {
        const left = i ? gap / 2 : 0, right = i < parts.length - 1 ? gap / 2 : 0, len = p.n / total * 100, from = at;
        at += len;
        return <path key={p.k} d={ARC} pathLength={100} className={`lx-arc is-${p.k}${hov === p.k ? ' is-hov' : ''}`} style={{ strokeDasharray: `${Math.max(.5, len - left - right)} 200`, strokeDashoffset: -(from + left) }}
          onPointerEnter={() => setHov(p.k as 'ok')} onPointerLeave={() => setHov(null)} />;
      })}
    </svg>
    <div className="lx-gauge-n"><b>{state === 'ready' ? ok : state === 'error' ? '–' : '…'}</b><small>{total ? `/ ${total} dùng tốt` : 'Chưa có tài liệu'}</small></div>
    </div>
    {groups && parts.length > 1 && <ul className="lx-gauge-key" aria-label="Chú giải">{parts.map(p => <li key={p.k}>
      <button type="button" className={`is-${p.k}`} aria-pressed={hov === p.k} onPointerEnter={() => setHov(p.k as 'ok')} onPointerLeave={() => setHov(null)} onFocus={() => setHov(p.k as 'ok')} onBlur={() => setHov(null)}>
        <i aria-hidden="true" />{GAUGE_LABEL[p.k]}<b>{p.n}</b></button></li>)}</ul>}
    {hov && shown.length > 0 && <div className={`lx-gauge-pop is-${hov}`} role="status">
      <b>{GAUGE_LABEL[hov]} · {shown.length} tài liệu</b>
      <ul>{shown.slice(0, 6).map((d, i) => <li key={i}><span>{titleOf(d.name)}</span>{d.text && <small>{d.text}</small>}</li>)}</ul>
      {shown.length > 6 && <small className="lx-gauge-more">và {shown.length - 6} tài liệu khác</small>}
    </div>}
  </div>;
}

/** Trang bìa: tên và chữ mở đầu thật đã trích. Tài liệu Mật/Hạn chế không tự mở vì mỗi lần đọc đều ghi nhật ký. */
export function Cover({ doc, type }: { doc: DocumentInfo; type: string }) {
  const id = String(doc.id);
  const locked = doc.classification === 'SECRET' || doc.classification === 'RESTRICTED';
  const ref = useRef<HTMLSpanElement>(null);
  const [text, setText] = useState('');
  const [broken, setBroken] = useState(false);
  const real = !locked && !broken && (doc.file_kind === 'pdf' || doc.file_kind === 'image');
  useEffect(() => {
    if (locked || real || !ref.current) return;
    let alive = true;
    const io = new IntersectionObserver(es => {
      if (!es.some(e => e.isIntersecting)) return;
      io.disconnect();
      getDocumentChunks(id).then(c => alive && setText((c[0]?.content ?? '').replace(/[#*|`_>]+|https?:\/\/\S+|\S+@\S+/g, ' ').replace(/[^\S\n]+/g, ' ').replace(/(\n ?)+/g, '\n').replace(/\[(Slide|Page|Trang) \d+\]/gi, ' ').trim().slice(0, 520))).catch(() => undefined);
    }, { rootMargin: '160px' });
    io.observe(ref.current);
    return () => { alive = false; io.disconnect(); };
  }, [id, locked, real]);
  const [head, ...rest] = text.split('\n').map(l => l.trim()).filter(Boolean);
  return <span ref={ref} className="lx-cover" style={hueOf(type)} aria-hidden="true">
    {real ? <img src={pageUrl(id, 1, 'cover')} alt="" loading="lazy" onError={() => setBroken(true)} /> : locked ? <span className="lx-cover-x"><Lock size={26} /></span> : head
      ? <span className={`lx-sheet${text.length < 110 ? ' is-mid' : ''}`}><b>{head}</b><span>{rest.join('\n')}</span></span>
      : <span className="lx-cover-x"><FileIcon name={doc.source_file} size={48} /></span>}
  </span>;
}

export const DriveLogo = ({ size = 22 }: { size?: number }) => <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path fill="#1ea362" d="M8.3 3h7.4L8 16.4 4.3 22 .9 16z" /><path fill="#ffcf48" d="M8.3 3h7.4l7.6 13h-7.3z" /><path fill="#4688f4" d="M7.9 16h15.4l-3.6 6H4.3z" /></svg>;
