// Xem đúng trang gốc của tài liệu (PDF, ảnh). Phím ← → PgUp PgDn Home End; chữ của trang để sao chép; hỏi ngay về trang.
import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, Download, MessageSquare, Type, ZoomIn, ZoomOut } from 'lucide-react';
import { getDocumentChunks, pageUrl, sourceFileUrl } from '../../services/api';
import { useStillReadable } from '../../utils/stillReadable';
import type { ChunkInfo } from '../../types';
import { pageInfo } from '../../utils/pages';
import { FileIcon } from '../FileIcon';
import { StudioModal } from '../StudioModal';
import '../../styles/library-2026.css';

type Props = { sourceId: string; page?: number; onClose: () => void; onAsk?: (question: string) => void };

export function PageViewer({ sourceId, page = 1, onClose, onAsk }: Props) {
  const info = pageInfo(sourceId);
  const total = Math.max(1, info?.pages || 1);
  const [at, setAt] = useState(Math.min(Math.max(1, page), total));
  const [state, setState] = useState<'load' | 'ok' | 'error'>('load');
  const [retry, setRetry] = useState(0);
  const [big, setBig] = useState(false);
  const [words, setWords] = useState(false);
  const [chunks, setChunks] = useState<ChunkInfo[] | null>(null);
  const view = useRef<HTMLDivElement>(null);
  useStillReadable(sourceId, onClose);
  const go = (n: number) => setAt(Math.min(Math.max(1, n), total));
  const src = pageUrl(sourceId, at);

  useEffect(() => { setState('load'); view.current?.scrollTo({ top: 0, left: 0 }); }, [src, retry]);
  // tải sẵn trang kế để bấm sang là thấy ngay
  useEffect(() => { if (state === 'ok' && at < total) new Image().src = pageUrl(sourceId, at + 1); }, [state, at, total, sourceId]);
  useEffect(() => {
    if (!words || chunks) return;
    let alive = true;
    getDocumentChunks(sourceId).then(c => alive && setChunks(c)).catch(() => alive && setChunks([]));
    return () => { alive = false; };
  }, [words, sourceId]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest?.('input,textarea,select') || e.ctrlKey || e.metaKey || e.altKey) return;
      const to = { ArrowLeft: at - 1, PageUp: at - 1, ArrowRight: at + 1, PageDown: at + 1, Home: 1, End: total }[e.key];
      if (to !== undefined) { e.preventDefault(); go(to); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [at, total]);

  const name = info?.name ?? 'Tài liệu';
  const text = chunks?.filter((_, i) => (info?.file === 'image' && info.pages <= 1) || info?.of[i] === at).map(c => c.content.replace(/^\[(?:Slide|Page|Trang)\s+\d+\]\s*/i, '')).join('\n\n').trim();
  return createPortal(<StudioModal labelId="pv-title" icon={<FileIcon name={name} size={22} />} title={name.replace(/\.[^.]+$/, '').replace(/_/g, ' ')} onClose={onClose}
    actions={<span className="pv-acts">
      <button type="button" className="pv-b" aria-pressed={words} onClick={() => setWords(v => !v)} title="Chữ trên trang" aria-label="Chữ trên trang"><Type size={18} /></button>
      <button type="button" className="pv-b" aria-pressed={big} onClick={() => setBig(v => !v)} title={big ? 'Vừa khung' : 'Phóng to'} aria-label={big ? 'Vừa khung' : 'Phóng to'}>{big ? <ZoomOut size={18} /> : <ZoomIn size={18} />}</button>
      {!info?.secret && <a className="pv-b" href={sourceFileUrl(sourceId)} download={name} title="Tải tệp gốc" aria-label="Tải tệp gốc"><Download size={18} /></a>}
      {onAsk && <button type="button" className="pv-ask" onClick={() => onAsk(total > 1 ? `Trang ${at} của tài liệu ${name} nói về điều gì?` : `Nội dung chính của tài liệu ${name} là gì?`)}><MessageSquare size={16} /><span>Hỏi trang này</span></button>}
    </span>}>
    <div className={`pv${words ? ' has-text' : ''}`}>
      <div className={`pv-view${big ? ' is-big' : ''}`} ref={view} tabIndex={0} role="region" aria-label={`Trang ${at} trên ${total}`}>
        {state === 'error' ? <div className="pv-err" role="alert"><b>Không hiện được trang này</b><button type="button" className="pv-ask" onClick={() => setRetry(n => n + 1)}>Thử lại</button></div>
          : <img key={`${src}-${retry}`} src={src} alt={`Trang ${at} của ${name}`} className={state === 'ok' ? 'is-ok' : ''} onLoad={() => setState('ok')} onError={() => setState('error')} />}
        {state === 'load' && <span className="pv-wait" role="status" aria-label="Đang mở trang"><i className="spin is-dark" /></span>}
      </div>
      {words && <aside className="pv-text" aria-label="Chữ trên trang">{!chunks ? <p className="pv-mute">Đang tải…</p> : text ? <pre>{text}</pre> : <p className="pv-mute">Trang này không có chữ đọc được.</p>}</aside>}
      {total > 1 && <div className="pv-nav">
        <button type="button" className="pv-b" onClick={() => go(at - 1)} disabled={at <= 1} aria-label="Trang trước"><ChevronLeft size={20} /></button>
        <label><span className="sr">Số trang</span><input key={at} type="text" inputMode="numeric" defaultValue={at} onBlur={e => { const n = parseInt(e.target.value, 10); if (n) go(n); else e.target.value = String(at); }}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); (e.target as HTMLInputElement).blur(); } }} /> / {total}</label>
        <button type="button" className="pv-b" onClick={() => go(at + 1)} disabled={at >= total} aria-label="Trang sau"><ChevronRight size={20} /></button>
      </div>}
    </div>
  </StudioModal>, document.querySelector('.st-app') ?? document.body);
}
