// Căn cứ của từng câu: câu nào lấy từ dòng nào của tài liệu nào, bấm là mở đúng chỗ. Câu không có căn cứ thì nói thẳng.
import React, { useEffect, useState } from 'react';
import { CheckCircle2, ChevronDown, CircleHelp, FileSearch, MessageSquareText, MinusCircle, XCircle } from 'lucide-react';
import type { ComposerEvidence, ComposerMatch, ComposerNotes, ComposerSourceRef } from '../../services/api';
import { partLabel } from '../../utils/pages';
import { FileIcon } from '../FileIcon';
import { cleanTitle, Sec, STATUS } from './parts';

const asRef = (e: ComposerEvidence): ComposerSourceRef => ({ chunk_id: e.chunk_id!, source_id: e.source_id!, source_name: e.source_name!, index: e.index ?? 0, excerpt: e.quote ?? '' });
const OTHER: Record<'user' | 'wish' | 'none', string> = { user: 'Theo lời bạn', wish: 'Lời chào, nguyện vọng', none: 'Chưa có căn cứ trong tài liệu' };

export function EvidencePanel({ secs, focus, onFocus, onOpen, onMark, onCheck, onFix, onWrite, busy, gen, own }: {
  secs: Sec[]; focus: string | null; onFocus: (id: string | null) => void; onOpen: (r: ComposerSourceRef) => void; onMark: (id: string, text: string) => void;
  onCheck: (s: Sec) => void; onFix: (s: Sec) => void; onWrite: (s: Sec) => void; busy: string | null; gen: boolean; own: boolean;
}) {
  // chưa chọn mục nào thì mở sẵn mục cần chú ý nhất
  const open = focus ?? (secs.find(s => s.status !== 'COMPLETE' && s.status !== 'USER_INPUT') ?? secs[0])?.section_id;
  return <ul className="cz-ev">{secs.map(s => {
    const on = open === s.section_id, [st, label] = STATUS[s.status], id = `cz-ev-${s.section_id}`;
    const notes = [...s.warnings, ...s.missing_info.map(m => `Tài liệu chưa có: ${m}`)].slice(0, 6);
    return <li key={s.section_id} className={on ? 'is-on' : undefined}>
      <button type="button" className="cz-evh" aria-expanded={on} aria-controls={id} onClick={() => onFocus(on ? '' : s.section_id)}><i className={`is-${st}`} /><b>{cleanTitle(s.title)}</b><small>{label}</small><ChevronDown size={15} /></button>
      {on && <div id={id}>
        {s.status === 'FAILED' && <p className="cz-evn">{s.error}</p>}
        {s.status === 'EDITED' && <p className="cz-evn">Bạn đã sửa mục này. Bấm Kiểm lại để đối chiếu từng câu với tài liệu.</p>}
        {notes.map((w, k) => <p key={k} className="cz-evn is-warn">{w}</p>)}
        {!!s.removed?.length && <div className="cz-evn"><b>Đã bỏ vì không có căn cứ:</b>{s.removed.map((x, k) => <p key={k}><s>{x}</s></p>)}</div>}
        {s.status !== 'EDITED' && (s.evidence ? <ol>{s.evidence.map((e, k) => <li key={k} className={`is-${e.kind}`}>
          <button type="button" className="cz-evt" onClick={() => onMark(s.section_id, e.text)} title="Chỉ câu này trên giấy">{e.text.replace(/\*\*/g, '')}</button>
          {e.kind === 'none' && e.chunk_id && <small><XCircle size={14} />Chưa khớp hẳn. Đoạn gần nhất:</small>}
          {(e.kind === 'source' || e.kind === 'none') && e.chunk_id ? <button type="button" className="cz-evq" onClick={() => onOpen(asRef(e))}><q>{e.quote}</q><span><FileIcon name={e.source_name ?? ''} size={15} /><em>{e.source_name}</em>{partLabel(e.chunk_id)}</span></button>
            : <small>{e.kind === 'none' ? <XCircle size={14} /> : e.kind === 'user' ? <MessageSquareText size={14} /> : <MinusCircle size={14} />}{OTHER[e.kind as keyof typeof OTHER]}</small>}
        </li>)}</ol>
          : s.status !== 'FAILED' && !own && <><p className="cz-evn">Bài này lưu từ trước nên chưa có căn cứ theo từng câu. Bấm Kiểm lại để đối chiếu.</p>{s.sources.map(r => <button key={r.chunk_id} type="button" className="cz-evq" onClick={() => onOpen(r)}><q>{r.excerpt}</q><span><FileIcon name={r.source_name} size={15} /><em>{r.source_name}</em>{partLabel(r.chunk_id)}</span></button>)}</>)}
        {!gen && (!own || s.status === 'FAILED') && <div className="cz-eva">{s.status === 'FAILED' ? <button type="button" className="cz-sky" onClick={() => onWrite(s)} disabled={!!busy}>Viết mục này</button>
          : <><button type="button" className="cz-sky" onClick={() => onCheck(s)} disabled={!!busy}>{busy === s.section_id ? 'Đang kiểm' : 'Kiểm lại'}</button>
            {s.status === 'PARTIAL' && notes.length > 0 && <button type="button" className="cz-sky" onClick={() => onFix(s)} disabled={!!busy}>Sửa giúp</button>}</>}</div>}
      </div>}
    </li>;
  })}</ul>;
}

const HAS = { yes: [CheckCircle2, 'Có'], no: [XCircle, 'Chưa đạt'], unknown: [CircleHelp, 'Hồ sơ chưa nhắc'] } as const;
const NOTE: [keyof ComposerNotes, string][] = [['deadline', 'Hạn nộp'], ['submit_to', 'Nộp tới'], ['email_subject', 'Tiêu đề email'], ['contact_person', 'Người liên hệ']];

/** Yêu cầu của nơi nhận so với hồ sơ, và điều cần nhớ khi nộp. */
export function FitPanel({ match, notes, onCopy }: { match: ComposerMatch[]; notes: ComposerNotes; onCopy: (t: string) => void }) {
  const list = NOTE.filter(([k]) => notes[k]);
  return <div className="cz-fit">
    {list.length > 0 && <dl>{list.map(([k, n]) => <div key={k}><dt>{n}</dt><dd><button type="button" onClick={() => onCopy(notes[k]!)} title="Bấm để chép">{notes[k]}</button></dd></div>)}</dl>}
    {match.length > 0 && <><p className="cz-mut">Hồ sơ đáp ứng {match.filter(m => m.has === 'yes').length} trên {match.length} yêu cầu của nơi nhận. Thư chỉ nêu những điểm đã có.</p>
      <ul>{match.map((m, i) => { const [I, n] = HAS[m.has]; return <li key={i} className={`is-${m.has}`}><I size={17} /><div><b>{m.need}</b><small>{m.has === 'unknown' ? n : `${n}: ${m.proof}`}</small></div></li>; })}</ul></>}
  </div>;
}

/** Đoạn gốc với đúng dòng làm căn cứ được tô. Dòng trong PDF hay bị ngắt nên so theo chữ, bỏ qua khoảng trắng. */
export function QuotedText({ text, quote }: { text: string; quote?: string }) {
  const ref = React.useRef<HTMLElement>(null);
  const [hit, setHit] = useState<[number, number] | null>(null);
  useEffect(() => {
    const ws = (quote ?? '').trim().split(/\s+/).filter(Boolean);
    if (ws.length < 2 || (quote ?? '').length > text.length * .9) { setHit(null); return; }
    const m = new RegExp(ws.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')).exec(text);
    setHit(m ? [m.index, m.index + m[0].length] : null);
  }, [text, quote]);
  useEffect(() => { ref.current?.scrollIntoView({ block: 'center' }); }, [hit]);
  return <pre className="cmp-chunk-pre">{hit ? <>{text.slice(0, hit[0])}<mark ref={ref} className="cz-hit">{text.slice(...hit)}</mark>{text.slice(hit[1])}</> : text}</pre>;
}

export const OpenSourceLabel = ({ canPage }: { canPage: boolean }) => <><FileSearch size={16} />{canPage ? 'Mở đúng trang' : 'Mở tài liệu'}</>;

/** Tô một câu trên giấy trong vài giây (không sửa HTML của bài). Trình duyệt cũ không có Highlight API thì chỉ cuộn tới mục. */
export function markOnPaper(sectionId: string, sentence: string) {
  const box = document.getElementById(`cz-${sectionId}`);
  box?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  const H = (window as any).Highlight, reg = (CSS as any).highlights;
  const body = box?.querySelector('.cz-body');
  if (!H || !reg || !body) return;
  const nodes: [Text, number][] = []; let all = '';
  const walk = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode() as Text | null; n; n = walk.nextNode() as Text | null) { nodes.push([n, all.length]); all += n.data; }
  const ws = sentence.replace(/\*\*/g, '').split(/\s+|\s*·\s*/).filter(Boolean).slice(0, 60);
  const m = ws.length ? new RegExp(ws.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[\\s·]*')).exec(all) : null;
  if (!m) return;
  const at = (pos: number): [Text, number] => { let i = nodes.length - 1; while (i > 0 && nodes[i][1] > pos) i--; return [nodes[i][0], pos - nodes[i][1]]; };
  const r = document.createRange(); r.setStart(...at(m.index)); r.setEnd(...at(m.index + m[0].length - 1)); r.setEnd(r.endContainer, Math.min((r.endContainer as Text).length, r.endOffset + 1));
  reg.set('cz-hit', new H(r));
  window.setTimeout(() => reg.delete('cz-hit'), 4000);
}
