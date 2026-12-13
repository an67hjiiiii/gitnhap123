// Kiểm tra mâu thuẫn giữa các tài liệu: tìm cặp câu nghi vấn (không dùng mô hình) rồi để tác tử xét từng cặp.
import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, AlertTriangle, ArrowLeftRight, ChevronDown, Files, ScanSearch, ListChecks, CheckCircle2, Coins, Download, GitCompareArrows, Save, Search, Sparkles, Square, X } from 'lucide-react';
import { useProfileMotion } from './profile/ProfileParts';
import './profile/profile.css';
import './profile/tools.css';
import '../styles/library-2026.css';
import { FileIcon } from './FileIcon';
import { ConsistencyPair, ConsistencyVerdict, consistencyCandidates, consistencyJudge, getReport, canSaveReports, saveReport } from '../services/api';
import { chunkLabel, csvCell, Doc, DocPicker, docId, download, fmtSeconds, SavedReportsSelect, ToolHeader, useAnalysisData, useChunkViewer } from './analysis/shared';

type Verdict = ConsistencyVerdict['verdict'];
const VERDICT: Record<Verdict | 'ERROR', { label: string; tone: string }> = {
  CONTRADICTION: { label: 'Mâu thuẫn', tone: 'failed' }, CONSISTENT: { label: 'Nhất quán', tone: 'complete' }, UNRELATED: { label: 'Chưa xác nhận', tone: 'partial' },
  ERROR: { label: 'Lỗi khi kiểm tra', tone: 'failed' },
};
const SEVERITY: Record<string, string> = { HIGH: 'Cao', MEDIUM: 'Trung bình', LOW: 'Thấp' };
const REASON: Record<string, string> = { numbers_differ: 'Khác con số', negation_differs: 'Khác phủ định' };
const FLAG: Record<string, string> = {
  unverified_values: 'Mô hình báo mâu thuẫn nhưng không chỉ ra được hai giá trị xung đột có thật trong hai câu, nên chưa xác nhận.',
  non_numeric_unverified: 'Mô hình báo mâu thuẫn không dựa trên con số; hệ thống chưa tự xác nhận được, người duyệt cần xem.',
  different_scope: 'Hai con số áp cho phạm vi khác nhau (ví dụ cho mỗi merchant so với toàn hệ thống) nên chưa xác nhận là mâu thuẫn.',
  different_subject: 'Mô hình nhận định hai câu nói về chủ đề khác nhau.',
  superseded: 'Văn bản mới ghi rõ thay thế văn bản cũ: khác nhau là do thay thế hợp lệ, không phải mâu thuẫn (luật cố định).',
  invalid_model_output: 'Mô hình trả kết quả không hợp lệ.',
};
const plain = (name: string) => name.replace(/\.[^.]+$/, '').replace(/_/g, ' ');
/** Làm sạch nhãn tiếng Anh lọt từ prompt trong phần giải thích của AI. */
const cleanExplanation = (text: string) =>
  text.replace(/\bSTATEMENT\s*A\b/gi, 'Tài liệu A').replace(/\bSTATEMENT\s*B\b/gi, 'Tài liệu B');
/** Lọc các dòng mã JSON (ngoặc thẳng/cong), mã lỗi HTTP, endpoint/header HTTP và định nghĩa cột SQL (kể cả trong báo cáo cũ đã lưu). */
const isNoiseStatement = (text: string) =>
  /^[{}\[\]"`'“”‘’]|["“”'‘’][A-Za-z0-9_.-]+["“”'‘’]\s*:|^\d{3}\s*·\s*[A-Z][A-Z0-9_]{2,}\b|\b[2-5]\d{2}\s+[A-Z][A-Z0-9_]{3,}\b|^(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(?:https?:\/\/|\/|·\s*\/)|^(?:X-[A-Za-z0-9-]+|Content-Type|Authorization|Idempotency-Key)\s*:|\b(?:VARCHAR|NVARCHAR|CHAR|INT|BIGINT|SMALLINT|DECIMAL|NUMERIC|BOOLEAN|TIMESTAMP|UUID|TEXT|JSONB)\s*(?:\(\d+(?:,\s*\d+)?\)|·)|^ví dụ\b|^example\b|\bví dụ\s*:/i.test(text.trim());
const isNoisePair = (p: ConsistencyPair) => isNoiseStatement(p.a.text) || isNoiseStatement(p.b.text);
const NotEqualIcon: React.FC = () => (
  <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden="true">
    <path d="M3 6h10M3 10h10M11.5 2.5 4.5 13.5" />
  </svg>
);
/** Tô giá trị xung đột ngay trong câu (nếu câu có chứa đúng chuỗi đó). */
const hl = (text: string, v?: string | null) => { const i = v ? text.indexOf(v) : -1;
  return i < 0 ? text : <>{text.slice(0, i)}<mark>{v}</mark>{text.slice(i + v!.length)}</>; };
type Result = Omit<Partial<ConsistencyVerdict>, 'verdict'> & { verdict: Verdict | 'ERROR'; error?: string };

export const ConsistencyView: React.FC<{ workspaceId: number | string; docs: Doc[]; initialIds?: string[] }> = ({ workspaceId, docs, initialIds }) => {
  const { allDocs, saved, refreshSaved } = useAnalysisData('consistency');
  const viewer = useChunkViewer();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [pairs, setPairs] = useState<ConsistencyPair[]>([]);
  const [statements, setStatements] = useState(0);
  const [results, setResults] = useState<Record<string, Result>>({});
  const [review, setReview] = useState<Record<string, Verdict>>({});
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [filter, setFilter] = useState<'all' | Verdict>('all');
  const stop = useRef(false);

  useEffect(() => { if (selected.size === 0 && docs.length) setSelected(new Set(initialIds?.length ? initialIds : docs.map(docId))); }, [docs]);
  const pickable = allDocs.length ? allDocs : docs;
  const ids = [...selected].filter(Boolean);
  const finalOf = (id: string) => review[id] ?? results[id]?.verdict;
  const checked = pairs.filter(p => results[p.pair_id]);
  const count = (v: Verdict) => checked.filter(p => finalOf(p.pair_id) === v).length;
  const measured = checked.reduce((a, p) => ({ tok: a.tok + (results[p.pair_id].input_tokens ?? 0) + (results[p.pair_id].output_tokens ?? 0), ms: a.ms + (results[p.pair_id].latency_ms ?? 0) }), { tok: 0, ms: 0 });
  const [docsOpen, setDocsOpen] = useState(false);
  const [showAllDocs, setShowAllDocs] = useState(false);
  const [docPair, setDocPair] = useState('');
  const pairKey = (p: ConsistencyPair) => [p.a.source_id, p.b.source_id].sort().join('|');
  const shown = pairs.filter(p => (filter === 'all' || finalOf(p.pair_id) === filter) && (!docPair || pairKey(p) === docPair.split('|').sort().join('|')));
  const toggleDoc = (id: string) => setSelected(prev => { const n = new Set(prev); n.delete(id); return n; });
  // Ma trận tài liệu × tài liệu: số cặp nghi vấn và số mâu thuẫn giữa từng hai tài liệu.
  const matrix = (() => {
    const seen = new Map<string, string>();
    pairs.forEach(p => { seen.set(p.a.source_id, p.a.source_name); seen.set(p.b.source_id, p.b.source_name); });
    const docsM = [...seen].map(([id, name]) => ({ id, name: name.replace(/\.[^.]+$/, '').replace(/_/g, ' ') })).sort((x, y) => x.name.localeCompare(y.name));
    const cells = new Map<string, { n: number; bad: number }>();
    pairs.forEach(p => { const k = pairKey(p); const c = cells.get(k) ?? { n: 0, bad: 0 }; c.n++; if (finalOf(p.pair_id) === 'CONTRADICTION') c.bad++; cells.set(k, c); });
    return { docs: docsM, max: Math.max(1, ...[...cells.values()].map(c => c.n)), cell: (a: string, b: string) => cells.get([a, b].sort().join('|')) ?? { n: 0, bad: 0 } };
  })();

  const find = async () => {
    if (ids.length < 1) { setError('Chọn ít nhất một tài liệu để kiểm tra mâu thuẫn.'); return; }
    setBusy(true); setError(null); setNote(null);
    try {
      const r = await consistencyCandidates(ids, 20);
      const cleanPairs = r.pairs.filter(p => !isNoisePair(p));
      setPairs(cleanPairs); setStatements(r.statements); setResults({}); setReview({});
      if (!cleanPairs.length) setNote(`Đã quét ${r.statements} câu quy định; không có cặp nào cùng chủ đề mà khác con số hoặc khác phủ định.`);
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  };
  const judge = async (onlyPending: boolean) => {
    stop.current = false; setRunning(true); setError(null); setNote(null);
    for (const p of pairs) {
      if (stop.current) break;
      if (onlyPending && results[p.pair_id] && results[p.pair_id].verdict !== 'ERROR') continue;
      try { const r = await consistencyJudge(p.a, p.b); setResults(prev => ({ ...prev, [p.pair_id]: r })); }
      catch (e: any) { setResults(prev => ({ ...prev, [p.pair_id]: { verdict: 'ERROR', error: e.message } })); }
    }
    setRunning(false);
  };
  const save = async () => {
    try {
      if (canSaveReports()) await saveReport({ kind: 'consistency', title: `Mâu thuẫn tài liệu · ${ids.length} tài liệu · ${new Date().toLocaleString('vi-VN')}`, workspace_id: typeof workspaceId === 'string' && workspaceId ? workspaceId : null,
        payload: { source_ids: ids, statements, pairs, results, review } });
      await refreshSaved(); setNote('Đã lưu báo cáo.');
    } catch (e: any) { setError(e.message); }
  };
  const load = async (id: string) => {
    try {
      const p = (await getReport(id)).payload;
      const rawPairs: ConsistencyPair[] = p.pairs || [];
      const cleanPairs = rawPairs.filter(pr => !isNoisePair(pr));
      const skipped = rawPairs.length - cleanPairs.length;
      setSelected(new Set(p.source_ids)); setStatements(p.statements); setPairs(cleanPairs); setResults(p.results || {}); setReview(p.review || {});
      setNote(skipped > 0 ? `Đã mở báo cáo đã lưu (đã ẩn ${skipped} cặp mã/mã lỗi kỹ thuật cũ).` : 'Đã mở báo cáo đã lưu.');
    }
    catch (e: any) { setError(e.message); }
  };
  const rows = () => pairs.map(p => { const r = results[p.pair_id]; const f = finalOf(p.pair_id);
    return [p.pair_id, REASON[p.reason], p.a.source_name, p.a.text, p.b.source_name, p.b.text, r ? VERDICT[r.verdict].label : 'Chưa kiểm tra', f ? VERDICT[f].label : 'Chưa kiểm tra', review[p.pair_id] ? 'Có' : 'Không', r?.severity ? SEVERITY[r.severity] : '', r?.explanation ?? r?.error ?? '']; });
  const exportCsv = () => download('mau-thuan-tai-lieu.csv', '\uFEFF' + [['Cặp', 'Lý do nghi vấn', 'Tài liệu A', 'Nội dung A', 'Tài liệu B', 'Nội dung B', 'Kết luận mô hình', 'Kết luận cuối', 'Đã duyệt', 'Mức độ', 'Giải thích'], ...rows()].map(r => r.map(csvCell).join(',')).join('\r\n'), 'text/csv;charset=utf-8');
  const exportMd = () => download('mau-thuan-tai-lieu.md', [`# Báo cáo kiểm tra mâu thuẫn tài liệu`, '', `- Tài liệu: ${ids.map(id => pickable.find(d => docId(d) === id)?.source_file ?? id).join(', ')}`,
    `- Câu quy định đã quét: ${statements} · Cặp nghi vấn: ${pairs.length} · Mâu thuẫn: ${count('CONTRADICTION')} · Nhất quán: ${count('CONSISTENT')} · Không liên quan: ${count('UNRELATED')}`, '',
    ...pairs.filter(p => finalOf(p.pair_id) === 'CONTRADICTION').flatMap(p => [`## ${p.pair_id} · ${results[p.pair_id]?.severity ? SEVERITY[results[p.pair_id].severity!] : ''}`, `- **${p.a.source_name}:** ${p.a.text}`, `- **${p.b.source_name}:** ${p.b.text}`, `- ${results[p.pair_id]?.explanation ?? ''}`, ''])].join('\n'), 'text/markdown;charset=utf-8');

  const pfRef = useRef<HTMLDivElement>(null);
  useProfileMotion(pfRef, `${pairs.length}|${checked.length > 0}`, '.wb-in');

  const nameOf = (id: string) => pickable.find(d => docId(d) === id)?.source_file ?? id;
  const docPairs = ids.length * (ids.length - 1) / 2;
  const pct = pairs.length ? Math.round((checked.length / pairs.length) * 100) : 0;
  const visibleIds = showAllDocs ? ids : ids.slice(0, 6);
  const metaText = pairs.length
    ? `${statements} câu đã quét · ${pairs.length} cặp nghi vấn`
    : ids.length >= 2
      ? `${docPairs} cặp tài liệu sẽ so`
      : 'Chọn ít nhất 2 tài liệu để đối chiếu';

  return (
    <main className="pg tl tone-consistency ck">
      <div className="pg-col tv-col">
        <ToolHeader Icon={GitCompareArrows} title="Kiểm tra mâu thuẫn" desc="Đặt các tài liệu cạnh nhau, chỉ ra câu nào nói khác nhau."
          right={<SavedReportsSelect saved={saved} onLoad={load} disabled={running || busy} />} />
        {error && <div className="note is-error" role="alert"><AlertCircle size={16} /><span>{error}</span><button className="note-x" onClick={() => setError(null)} aria-label="Đóng thông báo"><X size={14} /></button></div>}
        {note && <p className="muted-line" role="status"><CheckCircle2 size={14} />{note}</p>}

        <div className="wb" ref={pfRef}>
          <section className="ck-card ck-run wb-in">
            <div className="ck-run-head">
              <div className="ck-run-title">
                <h3>Tài liệu cần so <span className="ck-num">{ids.length}</span></h3>
                <span className="ck-run-meta">{metaText}</span>
              </div>
              <div className="ck-run-acts">
                <button type="button" className={`ck-pick${docsOpen ? ' is-open' : ''}`} onClick={() => setDocsOpen(v => !v)} aria-expanded={docsOpen} disabled={running}>
                  <Files size={15} />Chọn tài liệu<ChevronDown size={15} />
                </button>
                <button type="button" className={`ck-btn${pairs.length ? ' is-ghost' : ''}`} onClick={find} disabled={busy || running || ids.length < 2}>
                  {busy ? <span className="spin" /> : <Search size={15} />}{pairs.length ? 'Tìm lại' : 'Tìm chỗ khác nhau'}
                </button>
                {pairs.length > 0 && (running
                  ? <button type="button" className="ck-btn is-stop" onClick={() => { stop.current = true; }}><Square size={14} />Dừng</button>
                  : <button type="button" className="ck-btn" onClick={() => judge(checked.length > 0 && checked.length < pairs.length)}>
                    <GitCompareArrows size={15} />{checked.length === 0 ? `AI xét ${pairs.length} cặp` : checked.length < pairs.length ? `Xét tiếp ${pairs.length - checked.length}` : 'Xét lại'}
                  </button>)}
              </div>
            </div>

            {docsOpen ? (
              <div className="ck-drop"><DocPicker docs={pickable} selected={selected} onChange={setSelected} disabled={running} legend="Chọn tài liệu cần đối chiếu (ít nhất 2)" /></div>
            ) : ids.length === 0 ? (
              <p className="ck-empty-line">Chưa chọn tài liệu nào — bấm “Chọn tài liệu” để bắt đầu.</p>
            ) : (
              <ul className="ck-chips" aria-label="Danh sách tài liệu đã chọn">
                {visibleIds.map(id => {
                  const n = nameOf(id);
                  const shortName = plain(n);
                  return (
                    <li key={id} className="ck-chip-doc">
                      <FileIcon name={n} size={18} />
                      <span title={n}>{shortName}</span>
                      <button type="button" className="ck-chip-x" onClick={() => toggleDoc(id)} disabled={running} aria-label={`Bỏ chọn ${shortName}`}>
                        <X size={12} />
                      </button>
                    </li>
                  );
                })}
                {ids.length > 6 && (
                  <li>
                    <button type="button" className="ck-chip-more" onClick={() => setShowAllDocs(v => !v)}>
                      {showAllDocs ? 'Thu gọn' : `+${ids.length - 6} tài liệu khác`}
                    </button>
                  </li>
                )}
              </ul>
            )}

            {pairs.length > 0 && (running || checked.length > 0) && (
              <div className="ck-prog" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Tiến độ xét">
                <div className="ck-prog-track"><i style={{ width: `${pct}%` }} /></div>
                <span className="ck-prog-text">{running && <span className="spin is-dark" />}Đã xét {checked.length}/{pairs.length} ({pct}%)</span>
              </div>
            )}
          </section>

          {pairs.length > 0 && (
            <>
              <section className="ck-card ck-stats wb-in" aria-label="Tổng hợp">
                <ul>
                  <li><span className="ck-ic" aria-hidden="true"><ScanSearch size={16} /></span><div><span>Câu đã quét</span><b>{statements}</b></div></li>
                  <li><span className="ck-ic" aria-hidden="true"><GitCompareArrows size={16} /></span><div><span>Cặp nghi vấn</span><b>{pairs.length}</b></div></li>
                  <li className="is-bad"><span className="ck-ic is-bad" aria-hidden="true"><AlertTriangle size={16} /></span><div><span>Mâu thuẫn</span><b>{checked.length ? count('CONTRADICTION') : '–'}</b></div></li>
                  <li><span className="ck-ic" aria-hidden="true"><CheckCircle2 size={16} /></span><div><span>Nhất quán</span><b>{checked.length ? count('CONSISTENT') : '–'}</b></div></li>
                  <li><span className="ck-ic" aria-hidden="true"><Coins size={16} /></span><div><span>Token đã dùng</span><b>{checked.length ? measured.tok.toLocaleString('vi-VN') : '–'}</b></div></li>
                </ul>
              </section>
              {matrix.docs.length > 1 && <section className="ck-card mx wb-in">
                <header className="ck-h">
                  <div><h3>Tài liệu nào nói khác tài liệu nào</h3><span className="ck-sub">Bấm ô để lọc{checked.length > 0 && ' · chấm đỏ là mâu thuẫn'}</span></div>
                  {docPair && <button type="button" className="ck-clear" onClick={() => setDocPair('')}>Bỏ lọc cặp</button>}
                </header>
                <div className="mx-scroll"><table className="mx-t">
                  <thead><tr><th />{matrix.docs.map((d, c) => <th key={d.id} scope="col" title={d.name}><span>{c + 1}</span></th>)}</tr></thead>
                  <tbody>{matrix.docs.map((rd, r) => <tr key={rd.id}>
                    <th scope="row" title={rd.name}><span className="mx-n">{r + 1}</span>{rd.name}</th>
                    {matrix.docs.map((cd, c) => {
                      if (c <= r) return <td key={cd.id} className="mx-off" />;
                      const cell = matrix.cell(rd.id, cd.id);
                      const on = docPair === `${rd.id}|${cd.id}`;
                      return <td key={cd.id}>{cell.n ? <button type="button" className={`mx-c${on ? ' is-on' : ''}`} style={{ ['--k' as string]: String(cell.n / matrix.max) }} onClick={() => setDocPair(on ? '' : `${rd.id}|${cd.id}`)} aria-pressed={on}
                        title={`${rd.name} với ${cd.name}: ${cell.n} cặp nghi vấn${cell.bad ? `, ${cell.bad} mâu thuẫn` : ''}`}><b>{cell.n}</b>{cell.bad > 0 && <i>{cell.bad}</i>}</button> : <span className="mx-0">·</span>}</td>;
                    })}
                  </tr>)}</tbody>
                </table></div>
              </section>}
            </>
          )}
        </div>

        {(checked.length > 0 || docPair) && (
          <div className="ck-toolbar">
            <div className="ck-toolbar-l">
              {checked.length > 0 && (
                <div className="ck-seg" role="group" aria-label="Lọc kết quả">
                  {(['all', 'CONTRADICTION', 'CONSISTENT', 'UNRELATED'] as const).map(k => {
                    const n = k === 'all' ? pairs.length : count(k);
                    return <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>{k === 'all' ? 'Tất cả' : VERDICT[k].label} <span>{n}</span></button>;
                  })}
                </div>
              )}
              {docPair && (
                <span className="ck-pair-tag">
                  <b>{matrix.docs.find(d => d.id === docPair.split('|')[0])?.name}</b>
                  <ArrowLeftRight size={13} aria-hidden="true" />
                  <b>{matrix.docs.find(d => d.id === docPair.split('|')[1])?.name}</b>
                  <button type="button" onClick={() => setDocPair('')} aria-label="Bỏ lọc theo cặp tài liệu"><X size={13} /></button>
                </span>
              )}
            </div>
            {checked.length > 0 && !running && (
              <div className="ck-toolbar-r">
                <button type="button" className="btn btn-ghost is-sm" onClick={exportCsv}><Download size={14} />Xuất CSV</button>
                <button type="button" className="btn btn-ghost is-sm" onClick={exportMd}><Download size={14} />Xuất Markdown</button>
                <button type="button" className="btn btn-dark is-sm" onClick={save}><Save size={14} />Lưu báo cáo</button>
              </div>
            )}
          </div>
        )}

        {pairs.length > 0 && <div className="ck-list">{shown.map(p => { const r = results[p.pair_id]; const f = finalOf(p.pair_id); const bad = f === 'CONTRADICTION'; const ok = f === 'CONSISTENT'; return (
          <article key={p.pair_id} className={`ck-card ck-pair${bad ? ' is-bad' : ok ? ' is-ok' : ''}`}>
            <header className="ck-h">
              <h3><span className="ck-pid">{p.pair_id}</span><span className="ck-chip">{REASON[p.reason]}</span><small>trùng chủ đề {Math.round(p.overlap * 100)}%</small></h3>
              {r ? <span className={`ck-verdict is-${VERDICT[r.verdict].tone}`}><i aria-hidden="true" />{VERDICT[r.verdict].label}{r.severity && r.verdict === 'CONTRADICTION' ? ` · ${SEVERITY[r.severity].toLowerCase()}` : ''}</span> : <span className="ck-verdict is-wait"><i aria-hidden="true" />{running ? 'Đang chờ' : 'Chưa xét'}</span>}
            </header>
            <div className="ck-sides">
              <blockquote className="ck-paper">
                <button type="button" className="ck-src" onClick={() => viewer.show(p.a.chunk_id)} title="Xem đoạn gốc">
                  <span className="ck-side-tag">A</span>
                  <FileIcon name={p.a.source_name} size={16} />
                  <span>{chunkLabel(p.a.chunk_id, p.a.source_name)}</span>
                </button>
                <p>{bad ? hl(p.a.text, r?.value_a) : p.a.text}</p>
              </blockquote>
              <span className="ck-vs" aria-hidden="true">{bad ? <NotEqualIcon /> : <ArrowLeftRight size={13} />}</span>
              <blockquote className="ck-paper">
                <button type="button" className="ck-src" onClick={() => viewer.show(p.b.chunk_id)} title="Xem đoạn gốc">
                  <span className="ck-side-tag">B</span>
                  <FileIcon name={p.b.source_name} size={16} />
                  <span>{chunkLabel(p.b.chunk_id, p.b.source_name)}</span>
                </button>
                <p>{bad ? hl(p.b.text, r?.value_b) : p.b.text}</p>
              </blockquote>
            </div>
            {r?.explanation && (
              <div className="ck-expl">
                <Sparkles size={14} aria-hidden="true" />
                <p>{cleanExplanation(r.explanation)}</p>
              </div>
            )}
            {r?.flags?.map(fl => <p key={fl} className="tv-flag"><AlertCircle size={13} />{FLAG[fl] ?? fl}</p>)}
            {r?.error && <p className="note is-error">{r.error}</p>}
            {r && r.verdict !== 'ERROR' && <footer className="ck-foot">
              {bad && r.value_a ? <span className="ck-vals"><span className="ck-ic is-bad is-sm" aria-hidden="true"><AlertTriangle size={14} /></span>Xung đột<code>{r.value_a}</code><ArrowLeftRight size={13} className="ck-vals-sep" aria-hidden="true" /><code>{r.value_b}</code></span> : <span />}
              <div className="ck-review" role="group" aria-label="Người duyệt đánh giá">
                <span className="ck-review-lbl">{review[p.pair_id] ? 'Bạn đã duyệt' : 'Duyệt nhanh'}</span>
                <div className="ck-review-pills">
                  {([['CONTRADICTION', 'Mâu thuẫn', 'is-bad'], ['CONSISTENT', 'Nhất quán', 'is-ok'], ['UNRELATED', 'Không liên quan', 'is-muted']] as const).map(([v, label, tone]) => {
                    const active = review[p.pair_id] === v;
                    return (
                      <button
                        key={v}
                        type="button"
                        className={`ck-rv-btn ${tone}${active ? ' is-on' : ''}`}
                        aria-pressed={active}
                        onClick={() => setReview(prev => {
                          const n = { ...prev };
                          if (n[p.pair_id] === v) delete n[p.pair_id];
                          else n[p.pair_id] = v;
                          return n;
                        })}
                      >
                        {label}
                      </button>
                    );
                  })}
                </div>
              </div>
            </footer>}
          </article>); })}</div>}

        {pairs.length === 0 && !busy && !note && <ConsistencyIntro />}
      </div>
      {viewer.modal}
    </main>
  );
};

/** Trang trống: thanh 4 bước gọn + một thẻ ví dụ cùng cấu trúc với thẻ kết quả thật. */
const STEPS: [React.ElementType, string, string, string][] = [
  [Files, 'blue', 'Chọn tài liệu', 'Từ 2 tệp trở lên'],
  [ScanSearch, 'teal', 'Máy ghép câu', 'Cùng chủ đề, khác con số'],
  [AlertTriangle, 'pink', 'AI chỉ chỗ lệch', 'Tô ngay trong câu'],
  [ListChecks, 'amber', 'Bạn duyệt', 'Lưu, xuất báo cáo'],
];
function ConsistencyIntro() {
  return <section className="ck-intro" aria-label="Cách hoạt động">
    <ol className="ck-steps">{STEPS.map(([I, h, t, d], idx) => (
      <li key={t}>
        <span className={`ck-ic${h === 'pink' ? ' is-bad' : ''}`} aria-hidden="true"><I size={17} /></span>
        <div><b>{idx + 1}. {t}</b><small>{d}</small></div>
      </li>
    ))}</ol>

    <article className="ck-card ck-demo" aria-label="Ví dụ minh họa cách hiển thị kết quả">
      <header className="ck-h">
        <h3><span className="ck-demo-badge">Ví dụ minh họa</span><span className="ck-chip">Khác con số</span></h3>
        <span className="ck-verdict is-failed"><i aria-hidden="true" />Mâu thuẫn · 12 ngày <ArrowLeftRight size={12} aria-hidden="true" /> 14 ngày</span>
      </header>
      <div className="ck-sides">
        <blockquote className="ck-paper">
          <div className="ck-demo-src"><span className="ck-side-tag">A</span><FileIcon name="a.pdf" size={16} /><span>Quy chế nhân sự · tr. 4</span></div>
          <p>Nhân viên được nghỉ phép <mark>12 ngày</mark> mỗi năm.</p>
        </blockquote>
        <span className="ck-vs" aria-hidden="true"><NotEqualIcon /></span>
        <blockquote className="ck-paper">
          <div className="ck-demo-src"><span className="ck-side-tag">B</span><FileIcon name="a.docx" size={16} /><span>Sổ tay nhân viên · tr. 9</span></div>
          <p>Mỗi năm nhân viên có <mark>14 ngày</mark> nghỉ phép.</p>
        </blockquote>
      </div>
      <p className="ck-demo-note">Dữ liệu minh họa để giải thích cách hiển thị — không phải kết quả từ tài liệu của bạn.</p>
    </article>
  </section>;
}
