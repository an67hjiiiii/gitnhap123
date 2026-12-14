// Công cụ dưới mỗi câu trả lời: đánh giá hữu ích (👍/👎 kèm góp ý) và đèn báo độ tin cậy theo từng câu.
import { partLabel } from '../utils/pages';
import React, { useState } from 'react';
import { CheckCircleIcon, ShieldCheckIcon, ThumbsDownIcon, ThumbsUpIcon, WarningCircleIcon, XCircleIcon } from '@phosphor-icons/react';
import { FileIcon } from './FileIcon';
import { GroundingResult, GroundSource, groundRun, Rating, sendFeedback } from '../services/api';

const LEVEL: Record<string, { label: string; hint: string }> = {
  supported: { label: 'Có căn cứ', hint: 'Câu trùng khớp rõ với một đoạn tài liệu, kể cả các con số.' },
  weak: { label: 'Cần kiểm tra', hint: 'Câu chỉ khớp một phần; có thể do diễn đạt lại. Nên mở đoạn nguồn để xem.' },
  unsupported: { label: 'Chưa thấy căn cứ', hint: 'Không tìm thấy đoạn tài liệu nào nói điều này. Không có nghĩa là sai, nhưng chưa có bằng chứng.' },
};

export function AnswerFeedback({ runId, initial, onSaved }: { runId: string; initial?: Rating; onSaved?: (r: Rating) => void }) {
  const [rating, setRating] = useState<Rating>(initial ?? 0);
  React.useEffect(() => { if (initial !== undefined) setRating(initial); }, [initial]);
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const save = async (next: Rating, text = '') => {
    const prev = rating; setRating(next); setError(null);
    try { await sendFeedback(runId, next, text); onSaved?.(next); } catch (e: any) { setRating(prev); setError(e.message); }
  };
  const vote = (r: 1 | -1) => {
    if (rating === r) { void save(0); setAsking(false); return; }
    void save(r); setAsking(r === -1);
  };
  return <>
    <span className="af" role="group" aria-label="Câu trả lời có hữu ích không">
      <button type="button" className={rating === 1 ? 'is-up' : ''} aria-pressed={rating === 1} onClick={() => vote(1)} aria-label="Hữu ích (gửi quản trị viên)"><ThumbsUpIcon size={21} weight={rating === 1 ? 'fill' : 'duotone'} /></button>
      <button type="button" className={rating === -1 ? 'is-down' : ''} aria-pressed={rating === -1} onClick={() => vote(-1)} aria-label="Chưa đúng hoặc chưa đủ (gửi quản trị viên)"><ThumbsDownIcon size={21} weight={rating === -1 ? 'fill' : 'duotone'} /></button>
    </span>
    {asking && <form className="af-note" onSubmit={e => { e.preventDefault(); void save(-1, note.trim()); setAsking(false); }}>
      <input value={note} onChange={e => setNote(e.target.value)} maxLength={500} placeholder="Chưa đúng ở đâu? (không bắt buộc)" aria-label="Góp ý cho câu trả lời" autoFocus />
      <button type="submit">Gửi góp ý</button>
      <button type="button" onClick={() => setAsking(false)}>Bỏ qua</button>
    </form>}
    {error && <span className="af-err" role="alert">{error}</span>}
  </>;
}

export function GroundingButton({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return <button type="button" aria-expanded={open} onClick={onToggle} aria-label="Kiểm chứng từng câu"><ShieldCheckIcon size={21} weight="duotone" /></button>;
}

export function GroundingPanel({ runId, cache, setCache, onShowChunk }: {
  runId: string; cache: Record<string, GroundingResult | string>; setCache: React.Dispatch<React.SetStateAction<Record<string, GroundingResult | string>>>;
  onShowChunk: (id: string) => void;
}) {
  const cached = cache[runId];
  const data = typeof cached === 'string' ? undefined : cached;
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [only, setOnly] = useState<Row['level'] | null>(null);
  React.useEffect(() => {
    if (data !== undefined) return;
    const controller = new AbortController();
    setError(null);
    groundRun(runId, controller.signal).then(r => {
      if (!controller.signal.aborted) setCache(c => ({ ...c, [runId]: r }));
    }).catch((e: Error) => {
      if (!controller.signal.aborted) setError(e.message);
    });
    return () => controller.abort();
  }, [runId, data, setCache, attempt]);
  if (data === undefined && error) return <div className="gr"><p className="note is-error" role="alert">Chưa kiểm chứng được. {error}</p><button type="button" className="gr-retry" onClick={() => { setError(null); setAttempt(n => n + 1); }}>Thử lại</button></div>;
  if (data === undefined) return <div className="gr"><p className="muted-line"><span className="spin is-dark" />Đang đối chiếu với tài liệu…</p></div>;
  const total = data.sentences.length;
  if (!total) return <div className="gr"><p className="gr-intro">Câu trả lời không có ý nào cần đối chiếu.</p></div>;
  const calc = data.sentences.filter(s => s.kind === 'calc');
  const claims = data.sentences.filter(s => s.kind !== 'calc');
  const show = (rows: Row[]) => (only ? rows.filter(s => s.level === only) : rows);
  return (
    <section className="gr" aria-label="Kiểm chứng từng câu">
      <div className="gr-head">
        <span className={`gr-badge is-${data.counts.supported === total ? 'supported' : 'weak'}`} aria-hidden="true"><ShieldCheckIcon size={24} weight="duotone" /></span>
        <div><h4>{data.counts.supported === total ? `Cả ${total} ý đều có căn cứ` : `${data.counts.supported}/${total} ý có căn cứ trong tài liệu`}</h4>
          <p className="gr-intro">Bấm vào tài liệu dưới mỗi ý để mở đúng đoạn. {data.model_status === 'timeout' || data.model_status === 'unavailable' ? 'Mô hình chưa phản hồi nên phần này chỉ so theo từ ngữ.' : ''}</p></div>
        <div className="gr-filter" role="group" aria-label="Lọc theo mức căn cứ">{LEVELS.filter(l => data.counts[l] > 0).map(l => (
          <button key={l} type="button" className={`is-${l}`} aria-pressed={only === l} title={LEVEL[l].hint} onClick={() => setOnly(only === l ? null : l)}><i aria-hidden="true" />{LEVEL[l].label} <b>{data.counts[l]}</b></button>))}</div>
      </div>
      {show(calc).length > 0 && <div className="gr-group"><h5>Phép tính <small>máy tính lại từng dòng</small></h5>
        <ul className="gr-calc">{show(calc).map((s, i) => <CalcRow key={i} row={s} onShowChunk={onShowChunk} />)}</ul></div>}
      {show(claims).length > 0 && <div className="gr-group"><h5>Nội dung <small>so với đoạn tài liệu đã đọc</small></h5>
        <ul className="gr-claims">{show(claims).map((s, i) => <ClaimRow key={i} row={s} onShowChunk={onShowChunk} />)}</ul></div>}
      <p className="gr-foot">Kết quả giúp bạn đọc nhanh hơn, chưa phải kết luận đúng sai. Ý quan trọng vẫn nên mở nguồn xem lại.</p>
    </section>
  );
}

type Row = GroundingResult['sentences'][number];
const LEVELS = ['supported', 'weak', 'unsupported'] as const;
const LEVEL_ICON = { supported: CheckCircleIcon, weak: WarningCircleIcon, unsupported: XCircleIcon };
const tidy = (t: string) => t.replace(/\*\*|^\*(?!\*)|\*$|\*(?=[:.,])|^>\s*/g, '').replace(/\[ \]/g, '').replace(/ ([.,])/g, '$1').trim();
const docTitle = (name: string) => name.replace(/\.[^.]+$/, '').replace(/_/g, ' ');

function LevelIcon({ level }: { level: Row['level'] }) {
  const Icon = LEVEL_ICON[level];
  return <span className={`gr-ico is-${level}`} title={LEVEL[level].hint}><Icon size={20} weight="fill" aria-hidden="true" /><span className="sr">{LEVEL[level].label}</span></span>;
}

/** Nguồn của một ý: đoạn cùng tài liệu gộp một dòng, câu trích hiện ngay để khỏi phải mở từng đoạn. */
function Sources({ items, onShowChunk, brief }: { items: GroundSource[]; onShowChunk: (id: string) => void; brief?: boolean }) {
  // dòng phép tính: nhiều đoạn của cùng một bảng giá gộp một ô, mở đoạn đầu
  const shown = brief ? items.filter((x, i) => items.findIndex(y => y.source_name === x.source_name && y.role === x.role) === i) : items;
  const parts = (x: GroundSource) => { const same = brief ? items.filter(y => y.source_name === x.source_name && y.role === x.role) : [x]; return [...new Set(same.map(y => partLabel(y.chunk_id)))].map((t, i) => (i ? t.replace(/^\D+/, '') : t)).join(', '); };
  return <>{shown.map(x => <button key={x.role + x.chunk_id} type="button" className="gr-doc" title={docTitle(x.source_name)} onClick={() => onShowChunk(x.chunk_id)} aria-label={`Mở ${docTitle(x.source_name)}, ${partLabel(x.chunk_id)}`}>
    <FileIcon name={x.source_name} size={brief ? 18 : 24} />
    <span><b>{docTitle(x.source_name)}</b><small>{x.role} · {parts(x)}</small>{!brief && x.quote && <q>{x.quote}</q>}</span></button>)}</>;
}

function CalcRow({ row, onShowChunk }: { row: Row; onShowChunk: (id: string) => void }) {
  const [name] = tidy(row.text).split(' · ');
  const [left, right] = (row.calc ?? '').split(' = ');
  const total = left.includes(' + ');
  return <li className={`is-${row.level}${total ? ' is-total' : ''}`}>
    <LevelIcon level={row.level} />
    <div className="gr-sum"><b>{name}</b>{row.calc && <span>{left} = <strong>{right} đ</strong></span>}{row.level !== 'supported' && row.note && <em>{row.note}</em>}</div>
    <div className="gr-docs"><Sources items={row.sources ?? []} onShowChunk={onShowChunk} brief /></div>
  </li>;
}

function ClaimRow({ row, onShowChunk }: { row: Row; onShowChunk: (id: string) => void }) {
  const items = row.level === 'unsupported' && !row.calc ? [] : row.sources ?? [];
  return <li className={`is-${row.level}`}>
    <LevelIcon level={row.level} />
    <div className="gr-body"><p>{tidy(row.text)}</p>
      {row.calc && <div className="gr-check">{row.calc.split('; ').map(c => <span key={c}>{c}</span>)}</div>}
      {row.note ? <em>{row.note}. Nên mở nguồn xem lại.</em> : row.level !== 'supported' && <em>{row.level === 'weak' ? 'Chỉ khớp một phần với đoạn gần nhất.' : 'Không đoạn nào nói điều này.'}</em>}
      {items.length > 0 && <div className="gr-docs"><Sources items={items} onShowChunk={onShowChunk} /></div>}</div>
  </li>;
}
