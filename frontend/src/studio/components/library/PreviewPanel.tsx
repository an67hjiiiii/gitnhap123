// Khung xem tài liệu cạnh danh sách: nội dung thật đã trích, thông tin, vấn đề cần xem và việc làm tiếp. Không rời trang.
import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, FileSearch, MessageSquare, X } from 'lucide-react';
import { DOC_TYPES, DocValidity, getDocumentChunks } from '../../services/api';
import type { ChunkInfo, DocumentInfo } from '../../types';
import { Markdown } from '../../utils/markdown';
import { FileIcon } from '../FileIcon';
import { canEdit, CLS, dateOf, idOf, sizeOf, titleOf, typeName } from './shared';

type Props = { doc: DocumentInfo; type: string; validity?: DocValidity; issues: string[]; menu: React.ReactNode; onType: (t: string) => void; onRead: () => void; onAsk: () => void; onProfile: () => void; onClose: () => void };

export function PreviewPanel({ doc, type, validity, issues, menu, onType, onRead, onAsk, onProfile, onClose }: Props) {
  const id = idOf(doc);
  const [chunks, setChunks] = useState<ChunkInfo[] | null>(null);
  const [error, setError] = useState('');
  const [more, setMore] = useState(false);
  const [retry, setRetry] = useState(0);
  const body = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let alive = true;
    setChunks(null); setError(''); setMore(false); body.current?.scrollTo({ top: 0 });
    getDocumentChunks(id).then(c => alive && setChunks(c)).catch(e => alive && setError(e.message));
    return () => { alive = false; };
  }, [id, retry]);
  const facts = [
    ['Số đoạn', String(doc.chunks_count)], ['Dung lượng', sizeOf(doc)], ['Ngày thêm', dateOf(doc)],
    ['Người tải', doc.mine ? 'Bạn' : doc.owner ?? ''], ['Mức mật', doc.classification ? CLS[doc.classification] ?? doc.classification : ''],
    ['Hiệu lực', validity?.status === 'REPLACED' ? validity.status_note || 'Đã bị thay thế' : validity?.replaces.length ? `Thay thế ${validity.replaces.join(', ')}` : ''],
  ].filter(f => f[1]);
  return <aside className="dl-pv" aria-label={`Xem ${doc.source_file}`}>
    <header>
      <FileIcon name={doc.source_file} size={28} />
      <h2 title={doc.source_file}>{titleOf(doc.source_file)}</h2>
      {menu}
      <button type="button" className="dl-ic" onClick={onClose} aria-label="Đóng khung xem" title="Đóng (Esc)"><X size={18} /></button>
    </header>
    <div className="dl-pv-acts">
      <button type="button" className="dl-pri" onClick={onAsk}><MessageSquare size={16} />Hỏi</button>
      <button type="button" className="dl-sec" onClick={onRead}><BookOpen size={16} />Đọc</button>
      <button type="button" className="dl-sec" onClick={onProfile}><FileSearch size={16} />Hồ sơ</button>
    </div>
    <div className="dl-pv-body" ref={body} tabIndex={0} role="region" aria-label="Thông tin và nội dung">
      {issues.length > 0 && <div className="dl-note" role="note">{issues.map(m => <p key={m}>{m}</p>)}</div>}
      <dl>
        <div><dt>Loại</dt><dd>{canEdit(doc) ? <select aria-label={`Loại tài liệu của ${doc.source_file}`} value={type} onChange={e => onType(e.target.value)}>
          {!type && <option value="">Chưa phân loại</option>}{Object.entries(DOC_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select> : typeName(type)}</dd></div>
        {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      <div className="dl-paper">
        {error ? <p className="dl-err" role="alert">{error} <button type="button" className="dl-tx" onClick={() => setRetry(n => n + 1)}>Thử lại</button></p>
          : !chunks ? <div className="dl-sk" role="status" aria-label="Đang tải nội dung"><i /><i /><i /><i /><i /></div>
          : !chunks.length ? <p className="dl-mute">Tài liệu không có nội dung chữ.</p>
          : <div className="md">{(more ? chunks : chunks.slice(0, 3)).map(c => <Markdown key={c.id} text={c.content} />)}</div>}
        {chunks && chunks.length > 3 && !more && <button type="button" className="dl-tx" onClick={() => setMore(true)}>Xem thêm {chunks.length - 3} đoạn</button>}
      </div>
    </div>
  </aside>;
}

/** Trang xem trước ở dạng lưới: chữ mở đầu thật. Tài liệu Mật/Hạn chế không tự mở (mỗi lần đọc đều ghi nhật ký). */
export function DocThumb({ doc, locked }: { doc: DocumentInfo; locked: boolean }) {
  const id = idOf(doc);
  const ref = useRef<HTMLSpanElement>(null);
  const [text, setText] = useState('');
  useEffect(() => {
    if (locked || !ref.current) return;
    let alive = true;
    const io = new IntersectionObserver(es => {
      if (!es.some(e => e.isIntersecting)) return;
      io.disconnect();
      getDocumentChunks(id).then(c => alive && setText((c[0]?.content ?? '').replace(/[#*|`_>]+/g, ' ').replace(/[ \t]+/g, ' ').trim().slice(0, 420))).catch(() => undefined);
    }, { rootMargin: '120px' });
    io.observe(ref.current);
    return () => { alive = false; io.disconnect(); };
  }, [id, locked]);
  return <span ref={ref} className={`dl-th${text ? '' : ' is-ico'}`} aria-hidden="true">{text ? <span>{text}</span> : <FileIcon name={doc.source_file} size={50} />}</span>;
}
