// Phòng đối chứng: so Orchestrator thích ứng của nhóm với code gốc của 3 khung phổ biến (LangChain, AutoGen, LangGraph)
// trên bộ câu hỏi công khai ViHERMES, cùng mô hình/tài liệu/máy. Mọi số đọc từ kết quả đo thật (experiments/doi-chung);
// chưa đo thì hiện "Chưa đo", không dựng số mặc định.
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Activity, CheckCircle2, Coins, Cpu, Database, Dices, FileCheck, FlaskConical, Gauge, Pause, Play, Scale, ScrollText, Search, Target, Timer, Users, XCircle } from 'lucide-react';
import { ToolHeader } from '../analysis/shared';
import { getDoiChung } from '../../services/api';
import '../../styles/doi-chung.css';

type Sys = 'single' | 'autogen' | 'langgraph' | 'ours';
type Level = 'de' | 'kho' | 'bay' | 'all';
interface Call { start_s: number; end_s: number; input_tokens?: number | null; output_tokens?: number | null; system_head?: string }
interface Run {
  run_id: string; case: string; level: Level; system: Sys; status: string; answer: string; f1: number | null; judge?: number | null;
  correct: number | null; refused: boolean; evidence_recall: number | null; llm_calls: number; tokens: number; wall_s: number;
  agents?: string[] | null; selected?: string[] | null; tasks?: { id: string; goal: string; domain?: string; depends_on?: string[] }[] | null;
  waves?: string[][] | null; calls: Call[]; cost_cny?: number; n_agents?: number;
}
interface Case { id: string; level: Level; question: string; answer: string; refuse: boolean; hop: number }
interface Agg {
  n?: number; errors?: number; f1?: number | null; correct?: number | null; evidence_recall?: number | null; refuse_rate?: number | null;
  llm_calls?: number | null; tokens?: number | null; n_agents?: number | null; wall_median_s?: number | null; wall_p90_s?: number | null;
  wall_mean_s?: number | null; gpu_peak_mb?: number | null; cost_cny?: number | null; judged_n?: number;
}
interface Diff { n: number; mean_diff: number | null; ci95: number[] | null }
interface Summary {
  measured: boolean; dataset: string; raw_sha256: string; seed: number; rules: string; n_cases: number; price_source: string;
  table: Record<Sys, Record<Level, Agg>>; paired_vs: Record<Exclude<Sys, 'ours'>, Record<Level, Record<string, Diff>>>;
  quality_note: string; gpu_note: string;
}

const SYS: Sys[] = ['single', 'autogen', 'langgraph', 'ours'];
// 10/12: gọi theo tên khung người dùng biết; vai trò để ở dòng phụ
const NAME: Record<Sys, string> = { single: 'LangChain', autogen: 'AutoGen', langgraph: 'LangGraph', ours: 'OrchestrIQ' };
const SRC: Record<Sys, string> = {
  single: 'Một Agent RAG · code gốc', autogen: 'Đội Agent cố định · code gốc', langgraph: 'Định tuyến thích ứng · code gốc',
  ours: 'Hệ thống của nhóm · chọn Agent theo câu',
};
const LEVEL: Record<Level, string> = { de: 'Câu dễ (1 bước)', kho: 'Câu khó (3–4 bước)', bay: 'Câu bẫy (không có trong kho)', all: 'Tất cả' };
const LEVEL_SHORT: Record<Level, string> = { all: 'Tất cả', de: 'Dễ', kho: 'Khó', bay: 'Bẫy' };
const ROLES = ['software', 'business', 'marketing', 'hr', 'finance', 'education', 'analyst', 'general'];
const ROLE_VI: Record<string, string> = {
  software: 'Phần mềm', business: 'Pháp lý & KD', marketing: 'Marketing', hr: 'Nhân sự', finance: 'Tài chính', education: 'Giáo dục',
  analyst: 'Số liệu', general: 'Tổng hợp', synthesizer: 'Tổng hợp',
};

const nf = (v: number | null | undefined, d = 0) => (v == null ? 'Chưa đo' : v.toLocaleString('vi-VN', { maximumFractionDigits: d, minimumFractionDigits: d }));
const pct = (v: number | null | undefined) => (v == null ? 'Chưa đo' : `${(v * 100).toLocaleString('vi-VN', { maximumFractionDigits: 0 })}%`);

export const DoiChungView: React.FC = () => {
  const [tab, setTab] = useState<'live' | 'results' | 'method'>('results');
  const [sum, setSum] = useState<Summary | null>(null);
  const [data, setData] = useState<{ measured: boolean; cases: Case[]; runs: Run[] } | null>(null);
  const [err, setErr] = useState('');
  const [caseId, setCaseId] = useState('');
  // 11/12: lần 2 đo trên bộ câu mới (hệ thống chưa từng thấy) là kết quả chính; lần 1 (pilot 09/12) giữ để đối chiếu
  const [round, setRound] = useState<'' | '_pilot'>('');

  useEffect(() => {
    setSum(null); setData(null); setErr(''); setCaseId('');
    Promise.all([getDoiChung<Summary>(`summary${round}`), getDoiChung<{ cases: Case[]; runs: Run[] }>(`cases${round}`)])
      .then(([s, c]) => { setSum(s as Summary); setData(c as never); })
      .catch(e => setErr(String(e?.message || e)));
  }, [round]);

  const measured = !!(sum?.measured && data?.measured);
  const openCase = (id: string) => { setCaseId(id); setTab('live'); };

  return (
    <main className="pg tl tone-evaluation dc"><div className="pg-col">
      <ToolHeader Icon={Scale} title="Phòng đối chứng"
        desc="OrchestrIQ so với 3 khung AI phổ biến: cùng mô hình qwen3:4b, cùng tài liệu, cùng máy."
        right={<nav className="dc-seg dc-tabs" role="tablist" aria-label="Phòng đối chứng">
        {([['live', 'Đấu trực tiếp', Play], ['results', 'Kết quả', FlaskConical], ['method', 'Phương pháp', ScrollText]] as const).map(([id, label, Icon]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'is-on' : ''} onClick={() => setTab(id)}>
            <Icon size={15} aria-hidden="true" />{label}
          </button>
        ))}
      </nav>} />
      <div className="dc-round" role="group" aria-label="Lần đo">
        <span>Lần đo</span>
        <button className={round === '' ? 'is-on' : ''} aria-pressed={round === ''} onClick={() => setRound('')}>Lần 2 · 30 câu mới, sau cải tiến</button>
        <button className={round === '_pilot' ? 'is-on' : ''} aria-pressed={round === '_pilot'} onClick={() => setRound('_pilot')}>Lần 1 · pilot 09/12</button>
      </div>
      {err && <p className="dc-empty">Không tải được kết quả: {err}</p>}
      {!err && !sum && <p className="dc-empty" role="status">Đang tải kết quả đo…</p>}
      {sum && !measured && <p className="dc-empty">Chưa đo. Chạy <code>experiments/doi-chung/runner.py</code> rồi <code>analyze.py</code> để có số liệu.</p>}
      {measured && tab === 'results' && <Results sum={sum!} data={data!} onOpen={openCase} />}
      {measured && tab === 'live' && <Live data={data!} caseId={caseId} setCaseId={setCaseId} />}
      {sum && tab === 'method' && <Method sum={sum} pilot={round === '_pilot'} />}
    </div></main>
  );
};

/* ---------------- Thẻ Kết quả ---------------- */
function Results({ sum, data, onOpen }: { sum: Summary; data: { cases: Case[]; runs: Run[] }; onOpen: (id: string) => void }) {
  const [lv, setLv] = useState<Level>('all');
  const t = (s: Sys) => sum.table[s]?.[lv] ?? {};
  const qualityLabel = lv === 'bay' ? 'Từ chối đúng' : 'Trả lời đúng';
  const vsFixed = sum.paired_vs.autogen?.[lv];
  const vsSingle = sum.paired_vs.single?.[lv];
  return (
    <section className="dc-results">
      <div className="dc-toolbar">
        <span>{t('ours').n ?? 0} câu ViHERMES · cùng mô hình, cùng máy</span>
        <div className="dc-seg" role="group" aria-label="Mức câu hỏi">{(['all', 'de', 'kho', 'bay'] as Level[]).map(l => (
          <button key={l} className={lv === l ? 'is-on' : ''} aria-pressed={lv === l} title={LEVEL[l]} onClick={() => setLv(l)}>{LEVEL_SHORT[l]}<span className="dc-cnt">{sum.table.ours?.[l]?.n ?? 0}</span></button>))}</div>
      </div>

      <Leaderboard lv={lv} t={t} qualityLabel={qualityLabel} />
      <Hero t={t} vs={vsFixed} qualityLabel={qualityLabel} pairs={pairsOf(data, 'autogen', lv)} />
      <HeadToHead data={data} lv={lv} onOpen={onOpen} />
      <Adapt sum={sum} />
      <Opponents sum={sum} lv={lv} t={t} qualityLabel={qualityLabel} />

      <details className="dc-stat">
        <summary>Kiểm định ghép cặp theo câu (CI 95%)</summary>
        <p>So với AutoGen: {diffText('đúng', vsFixed?.correct, true)} · {diffText('token', vsFixed?.tokens)} · {diffText('lời gọi', vsFixed?.llm_calls)} · {diffText('giây', vsFixed?.wall_s)}.</p>
        <p>So với LangChain: {diffText('đúng', vsSingle?.correct, true)} · {diffText('token', vsSingle?.tokens)}.</p>
        <p>{sum.quality_note}</p>
      </details>

      <details className="dc-card dc-cases">
        <summary>Danh sách {data.cases.filter(c => lv === 'all' || c.level === lv).length} câu hỏi và kết quả của từng hệ thống</summary>
        <ul className="dc-caselist">
          {data.cases.filter(c => lv === 'all' || c.level === lv).map(c => (
            <li key={c.id}>
              <button onClick={() => onOpen(c.id)}>
                <span className={`dc-lv is-${c.level}`}>{c.level === 'de' ? 'Dễ' : c.level === 'kho' ? 'Khó' : 'Bẫy'}</span>
                <span className="dc-q">{c.question}</span>
                <span className="dc-marks">{SYS.map(s => {
                  const r = data.runs.find(x => x.case === c.id && x.system === s);
                  return <Mark key={s} s={s} r={r} />;
                })}</span>
              </button>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

const relPct = (a?: number | null, b?: number | null) => (a != null && b ? Math.round((a / b - 1) * 100) : null);
const sureCI = (d?: Diff) => !!d?.ci95 && (d.ci95[0] > 0 || d.ci95[1] < 0);

const MONO: Record<Sys, string> = { single: 'LC', autogen: 'AG', langgraph: 'LG', ours: 'OQ' };
const ROLE: Record<Sys, string> = { single: 'Một Agent RAG', autogen: 'Đội Agent cố định', langgraph: 'Định tuyến thích ứng', ours: 'Chọn Agent theo câu' };
// Đề tài so với đội cố định; hai khung còn lại là mốc tham chiếu
const CHIP: Record<Sys, string> = { single: 'Mốc tham chiếu', autogen: 'Đối thủ chính', langgraph: 'Mốc tham chiếu', ours: 'Của nhóm' };

/** Chỉ số dùng để so OrchestrIQ với từng hệ thống (ghép cặp theo câu). */
type Met = { k: keyof Agg; dk?: string; l: string; Icon: typeof Coins; hi: boolean; kind: 'rate' | 'f1' | 'rel'; ref?: boolean };
const metsOf = (q: string): Met[] => [
  { k: 'correct', l: q, Icon: Target, hi: true, kind: 'rate' },
  { k: 'f1', l: 'F1 so đáp án', Icon: Gauge, hi: true, kind: 'f1', ref: true },
  { k: 'evidence_recall', l: 'Căn cứ đúng', Icon: FileCheck, hi: true, kind: 'rate', ref: true },
  { k: 'tokens', l: 'Token mỗi câu', Icon: Coins, hi: false, kind: 'rel' },
  { k: 'llm_calls', l: 'Lời gọi mô hình', Icon: Activity, hi: false, kind: 'rel' },
  { k: 'wall_median_s', dk: 'wall_s', l: 'Thời gian chờ', Icon: Timer, hi: false, kind: 'rel' },
];
const OPP: Exclude<Sys, 'ours'>[] = ['autogen', 'single', 'langgraph'];  // AutoGen là đối thủ chính
type Tone = 'ok' | 'mid' | 'no';
function judge(o: number, b: number, hi: boolean, d?: Diff): { tone: Tone; verdict: string } {
  if (o === b) return { tone: 'mid', verdict: 'Ngang nhau' };
  const better = hi ? o > b : o < b;
  // chỉ số chưa có kiểm định ghép cặp (căn cứ đúng) thì không gọi là "rõ"
  if (!d) return { tone: 'mid', verdict: better ? 'Nhỉnh hơn' : 'Thấp hơn' };
  if (!sureCI(d)) return { tone: 'mid', verdict: 'Chưa khác biệt' };
  return better ? { tone: 'ok', verdict: 'Tốt hơn' } : { tone: 'no', verdict: 'Kém hơn' };
}
function deltaText(o: number, b: number, kind: Met['kind']) {
  if (o === b) return '=';
  const sg = o > b ? '+' : '−';
  if (kind === 'rate') return `${sg}${Math.abs(Math.round((o - b) * 100))} điểm`;
  if (kind === 'f1') return `${sg}${nf(Math.abs(o - b), 2)}`;
  return `${sg}${Math.abs(relPct(o, b) ?? 0)}%`;
}
const fmtMet = (m: Met, v?: number | null) =>
  m.kind === 'rate' ? pct(v) : m.kind === 'f1' ? nf(v, 2) : m.k === 'tokens' ? nf(v) : m.k === 'llm_calls' ? nf(v, 1) : v == null ? 'Chưa đo' : `${nf(v, 1)} giây`;

/** Khối chính (mẫu A): OrchestrIQ so với đội Agent cố định, đúng phép so sánh của đề tài. */
function Hero({ t, vs, qualityLabel, pairs }: { t: (s: Sys) => Agg; vs?: Record<string, Diff>; qualityLabel: string; pairs: H2H[] }) {
  const N = pairs.length, fewer = (k: 'tokens' | 'wall_s' | 'llm_calls') => pairs.filter(p => p.a[k] < p.b[k]).length;
  const same = pairs.filter(p => outcome(p) === 'mid').length;
  const o = t('ours'), a = t('autogen');
  if (o.tokens == null || a.tokens == null || o.correct == null || a.correct == null) return <section className="dc-hero"><h2>Chưa đo</h2></section>;
  const tok = relPct(o.tokens, a.tokens) ?? 0, calls = relPct(o.llm_calls, a.llm_calls);
  const ratio = o.wall_median_s && a.wall_median_s ? a.wall_median_s / o.wall_median_s : null;
  const q = judge(o.correct, a.correct, true, vs?.correct), ci = vs?.correct?.ci95;
  const saves = tok < 0;
  const head = q.tone === 'ok' ? (saves ? 'Chất lượng cao hơn, tài nguyên ít hơn' : 'Chất lượng cao hơn')
    : q.tone === 'no' ? (saves ? 'Tiết kiệm tài nguyên, chất lượng thấp hơn' : 'Chưa hơn đội cố định')
    : saves ? 'Chất lượng chưa khác biệt, tài nguyên giảm mạnh' : 'Chất lượng chưa khác biệt';
  const sg = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v)}%`;
  const pts = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Math.round(v * 100))}`;
  return <section className="dc-hero" aria-label="So với đội Agent cố định">
    <p className="dc-hero-vs"><span className="dc-logo is-ours is-xs" aria-hidden="true">OQ</span>OrchestrIQ so với
      <span className="dc-logo is-autogen is-xs" aria-hidden="true">AG</span>AutoGen, đội Agent cố định</p>
    <h2>{head}</h2>
    <div className="dc-hero-big">
      <div><b>{sg(tok)}</b><span>Token mỗi câu</span><small>{nf(o.tokens)} so với {nf(a.tokens)}</small><em>Ít hơn ở {fewer('tokens')}/{N} câu</em></div>
      {ratio != null && <div><b>{nf(ratio >= 1 ? ratio : 1 / ratio, 1)}×</b><span>{ratio >= 1 ? 'Nhanh hơn' : 'Chậm hơn'}</span><small>Trung vị {nf(o.wall_median_s, 1)} s so với {nf(a.wall_median_s, 1)} s</small><em>Nhanh hơn ở {fewer('wall_s')}/{N} câu</em></div>}
      {calls != null && <div><b>{sg(calls)}</b><span>Lời gọi mô hình</span><small>{nf(o.llm_calls, 1)} so với {nf(a.llm_calls, 1)}</small><em>Ít hơn ở {fewer('llm_calls')}/{N} câu</em></div>}
    </div>
    <div className="dc-hero-q"><span className={`dc-tag is-${q.tone}`}>{q.verdict}</span>
      <span>{qualityLabel} <b>{pct(o.correct)}</b> so với <b>{pct(a.correct)}</b>
        <small>Đúng sai như nhau ở {same}/{N} câu{ci ? `; khoảng tin cậy 95% của chênh lệch: ${pts(ci[0])} đến ${pts(ci[1])} điểm${q.verdict === 'Chưa khác biệt' ? ', còn chứa 0' : ''}` : ''}</small></span></div>
  </section>;
}

type H2H = { c: Case; a: Run; b: Run };
const pairsOf = (data: { cases: Case[]; runs: Run[] }, opp: Sys, lv: Level): H2H[] => data.cases
  .filter(c => lv === 'all' || c.level === lv)
  .flatMap(c => { const a = data.runs.find(r => r.case === c.id && r.system === 'ours'), b = data.runs.find(r => r.case === c.id && r.system === opp); return a && b ? [{ c, a, b }] : []; });
const outcome = ({ a, b }: H2H): Tone => ((a.correct ?? 0) > (b.correct ?? 0) ? 'ok' : (a.correct ?? 0) < (b.correct ?? 0) ? 'no' : 'mid');

/** Đối đầu từng câu: mỗi cột một câu; vạch là chênh lệch tài nguyên, ô là kết quả đúng sai. Bằng chứng theo từng câu, không chỉ trung bình. */
function HeadToHead({ data, lv, onOpen }: { data: { cases: Case[]; runs: Run[] }; lv: Level; onOpen: (id: string) => void }) {
  const [opp, setOpp] = useState<Exclude<Sys, 'ours'>>('autogen');
  const [m, setM] = useState<'tokens' | 'wall_s' | 'llm_calls'>('tokens');
  const P = pairsOf(data, opp, lv), N = P.length;
  if (!N) return null;
  const unit = m === 'tokens' ? 'token' : m === 'wall_s' ? 'thời gian' : 'lời gọi';
  const less = P.filter(p => p.a[m] < p.b[m]).length;
  const k = P.reduce((n, p) => { n[outcome(p)]++; return n; }, { ok: 0, mid: 0, no: 0 } as Record<Tone, number>);
  const levels = (['de', 'kho', 'bay'] as Level[]).filter(l => P.some(p => p.c.level === l));
  const CW = 32, GAP = 22, L = 52, Z = 96, BH = 80, TY = Z + BH + 16, TS = 22;
  let x = L;
  const groups = levels.map(l => { const ps = P.filter(p => p.c.level === l); const g = { l, x0: x, cols: ps.map((p, i) => ({ p, x: x + i * CW })) }; x += ps.length * CW + GAP; return g; });
  const W = x - GAP + 8, H = TY + TS + 30;
  const rel = (p: H2H) => (p.b[m] ? p.a[m] / p.b[m] - 1 : 0);
  const f = (v: number) => (m === 'tokens' ? nf(v) : m === 'wall_s' ? `${nf(v, 1)} s` : nf(v));
  return <section className="dc-card dc-h2h" aria-label="Đối đầu từng câu">
    <header className="dc-h2h-h">
      <div><h2>Đối đầu từng câu</h2><p>Mỗi cột là một câu hỏi. Vạch xanh hướng xuống: OrchestrIQ dùng ít {unit} hơn; vạch đỏ hướng lên: dùng nhiều hơn. Bấm một cột để xem câu đó.</p></div>
      <div className="dc-h2h-ctl">
        <div className="dc-seg is-sm" role="group" aria-label="So với hệ thống">{OPP.map(s => (
          <button key={s} className={opp === s ? 'is-on' : ''} aria-pressed={opp === s} onClick={() => setOpp(s)}><span className={`dc-logo is-${s} is-xxs`} aria-hidden="true">{MONO[s]}</span>{NAME[s]}</button>))}</div>
        <div className="dc-seg is-sm" role="group" aria-label="Chỉ số">{([['tokens', 'Token'], ['wall_s', 'Thời gian'], ['llm_calls', 'Lời gọi']] as const).map(([key, l]) => (
          <button key={key} className={m === key ? 'is-on' : ''} aria-pressed={m === key} onClick={() => setM(key)}>{l}</button>))}</div>
      </div>
    </header>
    <div className="dc-h2h-stats">
      <div className="is-main"><b>{less}<small>/{N}</small></b><span>câu OrchestrIQ dùng ít {unit} hơn {NAME[opp]}</span></div>
      <div><b>{k.mid}<small>/{N}</small></b><span>câu đúng sai như nhau</span></div>
      <div><b className="is-ok">{k.ok}</b><span>câu OrchestrIQ đúng hơn</span></div>
      <div><b className="is-no">{k.no}</b><span>câu {NAME[opp]} đúng hơn</span></div>
    </div>
    <div className="dc-h2h-chart">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ minWidth: Math.min(W, 640) }} role="img" aria-label={`${N} câu: ${less} câu OrchestrIQ dùng ít ${unit} hơn ${NAME[opp]}; ${k.ok} câu đúng hơn, ${k.no} câu kém hơn, ${k.mid} câu như nhau`}>
        {[[-1, '−100%'], [0, '0'], [1, '+100%']].map(([v, l]) => <g key={String(v)}>
          <line x1={L - 6} x2={W} y1={Z - (v as number) * BH} y2={Z - (v as number) * BH} className={`dc-gl${v ? ' is-dash' : ' is-zero'}`} />
          <text x={L - 10} y={Z - (v as number) * BH + 4} textAnchor="end" className="dc-h2h-ax">{l}</text></g>)}
        <text x={L - 10} y={TY + 15} textAnchor="end" className="dc-h2h-ax">Đúng</text>
        {groups.map(g => <g key={g.l}>
          <text x={g.x0 + (g.cols.length * CW) / 2 - 3} y={H - 6} textAnchor="middle" className="dc-h2h-lv">{LEVEL_SHORT[g.l]} ({g.cols.length})</text>
          {g.cols.map(({ p, x: cx }) => { const r = rel(p), h = Math.max(2, Math.min(1, Math.abs(r)) * BH), tn = outcome(p);
            return <g key={p.c.id} className="dc-h2h-col" role="button" tabIndex={0} onClick={() => onOpen(p.c.id)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(p.c.id); } }}>
              <title>{`${p.c.question}\nOrchestrIQ: ${f(p.a[m])}, ${NAME[opp]}: ${f(p.b[m])} (${r < 0 ? '−' : '+'}${Math.abs(Math.round(r * 100))}%)\nĐúng: OrchestrIQ ${p.a.correct ?? 'chưa chấm'}, ${NAME[opp]} ${p.b.correct ?? 'chưa chấm'}`}</title>
              <rect x={cx} y={0} width={CW - 4} height={H - 22} className="dc-h2h-hit" rx={6} />
              <rect x={cx + 5} y={r < 0 ? Z : Z - h} width={CW - 14} height={h} rx={4} className={r < 0 ? 'dc-h2h-down' : 'dc-h2h-up'} />
              {r > 1 && <text x={cx + (CW - 4) / 2} y={Z - BH - 5} textAnchor="middle" className="dc-h2h-cap">+{Math.round(r * 100)}%</text>}
              <rect x={cx + (CW - 4 - TS) / 2} y={TY} width={TS} height={TS} rx={6} className={`dc-h2h-tile is-${tn}`} />
            </g>; })}
        </g>)}
      </svg>
    </div>
    <ul className="dc-legend dc-h2h-leg"><li><i className="dc-sq is-ok" />OrchestrIQ đúng hơn</li><li><i className="dc-sq is-mid" />Như nhau</li><li><i className="dc-sq is-no" />{NAME[opp]} đúng hơn</li></ul>
  </section>;
}

function Donut({ k }: { k: Record<Tone, number> }) {
  const tot = Math.max(1, k.ok + k.mid + k.no), r = 38, L = 2 * Math.PI * r;
  let off = 0;
  return <svg viewBox="0 0 100 100" className="dc-donut" role="img" aria-label={`${k.ok} tốt hơn, ${k.mid} ngang hoặc chưa rõ, ${k.no} kém hơn`}>
    <circle cx="50" cy="50" r={r} className="dc-donut-bg" />
    {(['ok', 'mid', 'no'] as Tone[]).map(tn => {
      if (!k[tn]) return null;
      const ln = (L * k[tn]) / tot, el = <circle key={tn} cx="50" cy="50" r={r} className={`dc-donut-s is-${tn}`} strokeDasharray={`${Math.max(0, ln - 5)} ${L}`} strokeDashoffset={-off} transform="rotate(-90 50 50)" />;
      off += ln; return el;
    })}
    <text x="50" y="53" textAnchor="middle" className="dc-donut-n">{k.ok}</text>
    <text x="50" y="68" textAnchor="middle" className="dc-donut-l">tốt hơn</text>
  </svg>;
}

/** Thẻ đối thủ (mẫu B): mỗi đối thủ một thẻ, vòng tròn đếm chỉ số tốt hơn rõ / ngang / kém hơn rõ. */
function Opponents({ sum, lv, t, qualityLabel }: { sum: Summary; lv: Level; t: (s: Sys) => Agg; qualityLabel: string }) {
  const mets = metsOf(qualityLabel).filter(m => !(lv === 'bay' && m.ref));
  const o = t('ours');
  const cell = (s: Exclude<Sys, 'ours'>, m: Met) => {
    const a = o[m.k] as number | null | undefined, b = t(s)[m.k] as number | null | undefined;
    if (a == null || b == null) return null;
    return { ...judge(a, b, m.hi, sum.paired_vs[s]?.[lv]?.[m.dk ?? m.k]), head: deltaText(a, b, m.kind) };
  };
  return <section className="dc-opps-wrap" aria-label="So với từng hệ thống">
    <header className="dc-sec-h"><h2>So với từng hệ thống</h2><p>Vòng tròn: số chỉ số OrchestrIQ tốt hơn rõ, tức khoảng tin cậy 95% không chứa 0</p></header>
    <div className="dc-opps">{(['single', 'autogen', 'langgraph'] as const).map(s => {
      const rows = mets.map(m => ({ m, c: cell(s, m) }));
      const k = rows.reduce((n, r) => { if (r.c) n[r.c.tone]++; return n; }, { ok: 0, mid: 0, no: 0 } as Record<Tone, number>);
      return <article key={s} className={`dc-card dc-opp${s === 'autogen' ? ' is-main' : ''}`}>
        {s === 'autogen' && <span className="dc-ribbon">Đối thủ chính</span>}
        <header><span className={`dc-logo is-${s} is-md`} aria-hidden="true">{MONO[s]}</span><div><b>{NAME[s]}</b><small>{ROLE[s]}</small></div></header>
        <div className="dc-opp-sum"><Donut k={k} />
          <ul><li><i className="is-ok" />{k.ok} tốt hơn</li><li><i className="is-mid" />{k.mid} ngang hoặc chưa rõ</li><li><i className="is-no" />{k.no} kém hơn</li></ul></div>
        <ul className="dc-opp-rows">{rows.map(({ m, c }) => (
          <li key={String(m.k)} title={`OrchestrIQ ${fmtMet(m, o[m.k] as number | null)} · ${NAME[s]} ${fmtMet(m, t(s)[m.k] as number | null)}${c ? ` · ${c.verdict}` : ''}`}>
            <span>{m.l}</span><span className={`dc-pill is-${c?.tone ?? 'mid'}`}>{c?.head ?? 'Chưa đo'}</span></li>))}</ul>
      </article>; })}</div>
  </section>;
}

type Metric = 'correct' | 'f1' | 'evidence_recall' | 'tokens' | 'llm_calls' | 'wall_median_s';
type Sort = 'overall' | Metric;
const LOWER = new Set<Sort>(['overall', 'tokens', 'llm_calls', 'wall_median_s']);
const MET: Record<Sort, { l: string; short: string; Icon: typeof Coins; f: (v?: number | null) => string }> = {
  overall: { l: 'Tổng hợp', short: 'Hạng TB', Icon: Scale, f: v => nf(v, 2) },
  correct: { l: 'Trả lời đúng', short: 'Đúng', Icon: Target, f: pct },
  f1: { l: 'F1', short: 'F1', Icon: Gauge, f: v => nf(v, 2) },
  evidence_recall: { l: 'Căn cứ đúng', short: 'Căn cứ', Icon: FileCheck, f: pct },
  tokens: { l: 'Ít token', short: 'Token', Icon: Coins, f: v => nf(v) },
  llm_calls: { l: 'Ít lời gọi', short: 'Lời gọi', Icon: Activity, f: v => nf(v, 1) },
  wall_median_s: { l: 'Nhanh nhất', short: 'Thời gian', Icon: Timer, f: v => (v == null ? 'Chưa đo' : `${nf(v, 1)}s`) },
};

/** Hạng phân số của một hệ thống trên một chỉ số (bằng nhau thì chia đều hạng; chưa đo xếp cuối). */
function rankOn(t: (s: Sys) => Agg, k: Metric, s: Sys) {
  const v = t(s)[k] ?? null;
  if (v == null) return SYS.length;
  const vs = SYS.map(x => t(x)[k] ?? null).filter((w): w is number => w != null);
  const better = vs.filter(w => (LOWER.has(k) ? w < v : w > v)).length, same = vs.filter(w => w === v).length;
  return 1 + better + (same - 1) / 2;
}

/** Bảng xếp hạng: mặc định xếp theo hạng trung bình trên 6 chỉ số (3 chất lượng, 3 tài nguyên, trọng số bằng nhau). */
function Leaderboard({ lv, t, qualityLabel }: { lv: Level; t: (s: Sys) => Agg; qualityLabel: string }) {
  const [pick, setBy] = useState<Sort>('overall');
  const noRef = lv === 'bay';  // câu bẫy không có đáp án/căn cứ để so F1
  const by: Sort = noRef && (pick === 'f1' || pick === 'evidence_recall') ? 'correct' : pick;
  const mets = (['correct', 'f1', 'evidence_recall', 'tokens', 'llm_calls', 'wall_median_s'] as Metric[]).filter(k => !(noRef && (k === 'f1' || k === 'evidence_recall')));
  const avgRank = (s: Sys) => mets.reduce((a, k) => a + rankOn(t, k, s), 0) / mets.length;
  const val = (s: Sys) => (by === 'overall' ? avgRank(s) : t(s)[by] ?? null);
  const place = (s: Sys) => {
    const v = val(s);
    if (v == null) return SYS.length;
    return 1 + SYS.filter(x => { const w = val(x); return w != null && (LOWER.has(by) ? w < v : w > v); }).length;
  };
  const ranked = [...SYS].sort((x, y) => place(x) - place(y));
  const podium = [ranked[1], ranked[0], ranked[2]].filter(Boolean);
  const stats = [by, ...(['correct', 'tokens', 'wall_median_s'] as Sort[]).filter(k => k !== by)].slice(0, 3);
  const cell = (s: Sys, k: Metric) => { const r = rankOn(t, k, s); return <sup className={`dc-rkb${r === 1 ? ' is-1' : ''}`} title={`Hạng ${nf(r, 1)} trên ${MET[k].l}`}>{Number.isInteger(r) ? r : nf(r, 1)}</sup>; };
  const lab = (k: Sort) => (k === 'correct' ? qualityLabel : MET[k].l);
  return <section className="dc-card dc-lb">
    <header className="dc-lb-head">
      <div><h2>Bảng xếp hạng</h2><p>{by === 'overall'
        ? `Tổng hợp: hạng trung bình trên ${mets.length} chỉ số, ${mets.length - 3} chất lượng và 3 tài nguyên, trọng số bằng nhau. Hạng càng nhỏ càng tốt.`
        : 'AutoGen là đối thủ chính; LangChain và LangGraph là mốc tham chiếu.'}</p></div>
      <div className="dc-seg" role="group" aria-label="Xếp theo">{(Object.keys(MET) as Sort[]).filter(k => !(noRef && (k === 'f1' || k === 'evidence_recall'))).map(k => (
        <button key={k} className={by === k ? 'is-on' : ''} aria-pressed={by === k} onClick={() => setBy(k)}>{lab(k)}</button>))}</div>
    </header>
    <ol className="dc-podium">{podium.map(s => { const a = t(s), n = place(s); return <li key={s} className={`is-p${Math.min(n, 3)}${s === 'ours' ? ' is-ours' : ''}`}>
      <span className={`dc-medal is-${Math.min(n, 3)}`} aria-label={`Hạng ${n}`}>{n}</span>
      <span className={`dc-logo is-${s}`} aria-hidden="true">{MONO[s]}</span>
      <b className="dc-pn">{NAME[s]}</b>
      <span className="dc-chip" title={SRC[s]}>{CHIP[s]}</span>
      <dl>{stats.map(k => { const M = MET[k]; return <div key={k}><dt><M.Icon size={15} aria-hidden="true" />{M.f(k === 'overall' ? avgRank(s) : a[k])}</dt><dd>{k === 'correct' ? (lv === 'bay' ? 'Từ chối đúng' : 'Đúng') : M.short}</dd></div>; })}</dl>
    </li>; })}</ol>
    <div className="dc-lb-table"><table>
      <thead><tr><th>Hạng</th><th>Hệ thống</th><th>Kiểu</th><th title="Hạng trung bình trên các chỉ số">Hạng TB</th><th>{qualityLabel}</th><th>F1</th><th>Căn cứ đúng</th><th>Agent</th><th>Lời gọi</th><th>Token</th><th>Giây</th><th>Lỗi</th></tr></thead>
      <tbody>{ranked.map(s => { const a = t(s); return <tr key={s} className={s === 'ours' ? 'is-ours' : ''}>
        <td className="dc-rk">{String(place(s)).padStart(2, '0')}</td>
        <th scope="row"><span className={`dc-logo is-${s} is-sm`} aria-hidden="true">{MONO[s]}</span>{NAME[s]}</th>
        <td><span className={`dc-chip${s === 'ours' ? ' is-ours' : ''}`}>{ROLE[s]}</span></td>
        <td><b className="dc-avg">{nf(avgRank(s), 2)}</b></td>
        <td><b>{pct(a.correct)}</b>{cell(s, 'correct')}</td><td>{noRef ? '—' : <>{nf(a.f1, 2)}{cell(s, 'f1')}</>}</td><td>{noRef ? '—' : <>{pct(a.evidence_recall)}{cell(s, 'evidence_recall')}</>}</td>
        <td>{nf(a.n_agents, 1)}</td><td>{nf(a.llm_calls, 1)}{cell(s, 'llm_calls')}</td><td>{nf(a.tokens)}{cell(s, 'tokens')}</td>
        <td title={`p90: ${nf(a.wall_p90_s, 1)} s`}>{nf(a.wall_median_s, 1)}{cell(s, 'wall_median_s')}</td><td>{a.errors ?? 0}/{a.n ?? 0}</td>
      </tr>; })}</tbody>
    </table></div>
    <p className="dc-lb-note">Số nhỏ cạnh mỗi giá trị là hạng của hệ thống trên chỉ số đó; Hạng TB là trung bình các số này. Bấm các nút phía trên để xếp theo từng chỉ số riêng.</p>
  </section>;
}

/** Thích ứng theo độ khó: cặp cột dễ/khó cho mỗi hệ thống. Đội cố định thì hai cột bằng nhau. */
function Adapt({ sum }: { sum: Summary }) {
  const [m, setM] = useState<'llm_calls' | 'n_agents' | 'tokens'>('llm_calls');
  const rows = SYS.map(s => ({ s, a: sum.table[s]?.de?.[m] ?? null, z: sum.table[s]?.kho?.[m] ?? null }));
  const max = Math.max(1, ...rows.flatMap(r => [r.a ?? 0, r.z ?? 0])) * 1.15;
  const W = 520, H = 260, B = 58, T = 14, bw = 32, gap = 8, gw = W / rows.length;
  const Y = (v: number) => T + (1 - v / max) * (H - T - B);
  const f = (v: number) => (m === 'tokens' ? (v >= 1000 ? `${nf(v / 1000, 1)}k` : nf(v)) : nf(v, 1));
  const unit = m === 'llm_calls' ? 'lời gọi' : m === 'n_agents' ? 'Agent' : 'token';
  const ours = rows.find(r => r.s === 'ours'), ag = rows.find(r => r.s === 'autogen');
  const d = ours?.a != null && ours?.z != null ? ours.z - ours.a : null;
  return <figure className="dc-card dc-adapt">
    <div className="dc-adapt-side">
      <b className="dc-h">Dồn sức cho câu khó</b>
      <p className="dc-adapt-big">{d == null ? 'Chưa đo' : `${d > 0 ? '+' : d < 0 ? '−' : ''}${f(Math.abs(d))}`}<span>{unit} mỗi câu khi câu khó hơn</span></p>
      {ours?.a != null && ours?.z != null && <p className="dc-adapt-txt">OrchestrIQ dùng {f(ours.a)} {unit} cho câu dễ, {f(ours.z)} cho câu khó.{ag?.a != null && ag?.z != null ? ` AutoGen: ${f(ag.a)} và ${f(ag.z)}.` : ''}</p>}
      <div className="dc-seg is-sm" role="group" aria-label="Chỉ số">{([['llm_calls', 'Lời gọi'], ['n_agents', 'Agent'], ['tokens', 'Token']] as const).map(([k, l]) => (
        <button key={k} className={m === k ? 'is-on' : ''} aria-pressed={m === k} onClick={() => setM(k)}>{l}</button>))}</div>
      <ul className="dc-legend"><li><i className="dc-sq is-de" />Câu dễ</li><li><i className="dc-sq is-kho" />Câu khó</li></ul>
    </div>
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Số ${unit} mỗi câu: câu dễ và câu khó của 4 hệ thống`}>
      <defs>
        <linearGradient id="dc-o-de" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#cfe3ff" /><stop offset="1" stopColor="#9cc3f5" /></linearGradient>
        <linearGradient id="dc-o-kho" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#6aa8f7" /><stop offset="1" stopColor="#1d66c9" /></linearGradient>
        <linearGradient id="dc-x-de" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#eef2f7" /><stop offset="1" stopColor="#d9e0ea" /></linearGradient>
        <linearGradient id="dc-x-kho" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#c3cdd9" /><stop offset="1" stopColor="#8e9bad" /></linearGradient>
      </defs>
      {[0.25, 0.5, 0.75, 1].map(q => <line key={q} x1={0} x2={W} y1={Y((q * max) / 1.15)} y2={Y((q * max) / 1.15)} className="dc-gl is-dash" />)}
      <line x1={0} x2={W} y1={H - B} y2={H - B} className="dc-gl" />
      {rows.map((r, i) => { const cx = gw * i + gw / 2, k = r.s === 'ours' ? 'o' : 'x'; return <g key={r.s} className={`dc-bargrp is-${r.s}`}>
        {r.s === 'ours' && <rect x={cx - gw / 2 + 8} y={T - 6} width={gw - 16} height={H - T - 2} rx={18} className="dc-bar-hl" />}
        {([[r.a, cx - bw - gap / 2, 'de'], [r.z, cx + gap / 2, 'kho']] as const).map(([val, x, lvl]) => val == null ? null : <g key={lvl}>
          <rect x={x} y={Y(val)} width={bw} height={Math.max(4, H - B - Y(val))} rx={10} fill={`url(#dc-${k}-${lvl})`}><title>{`${NAME[r.s]}, câu ${lvl === 'de' ? 'dễ' : 'khó'}: ${nf(val, m === 'tokens' ? 0 : 1)} ${unit}`}</title></rect>
          <text x={x + bw / 2} y={Y(val) - 6} textAnchor="middle" className="dc-bar-v">{f(val)}</text></g>)}
        <text x={cx} y={H - B + 22} textAnchor="middle" className="dc-bar-n">{NAME[r.s]}</text>
        {r.a != null && r.z != null && (() => { const dd = r.z - r.a, txt = `${dd > 0.05 ? '+' : dd < -0.05 ? '−' : '±'}${f(Math.abs(dd))}`; return <g>
          <rect x={cx - 26} y={H - B + 32} width={52} height={20} rx={10} className={`dc-bar-d${r.s === 'ours' ? ' is-ours' : ''}`} />
          <text x={cx} y={H - B + 46} textAnchor="middle" className={`dc-bar-dt${r.s === 'ours' ? ' is-ours' : ''}`}>{txt}</text></g>; })()}
      </g>; })}
    </svg>
  </figure>;
}

function diffText(label: string, d: Diff | undefined, isRate = false) {
  if (!d || d.mean_diff == null) return `${label}: Chưa đo`;
  const f = (v: number) => (isRate ? `${(v * 100).toLocaleString('vi-VN', { maximumFractionDigits: 0 })} điểm %` : v.toLocaleString('vi-VN', { maximumFractionDigits: 1 }));
  const sign = d.mean_diff > 0 ? '+' : '';
  return `${label} ${sign}${f(d.mean_diff)}${d.ci95 ? ` [${f(d.ci95[0])}; ${f(d.ci95[1])}]` : ''}`;
}

function Mark({ s, r }: { s: Sys; r?: Run }) {
  if (!r) return <i className={`dc-mark is-${s}`} title={`${NAME[s]}: chưa chạy`}>·</i>;
  const ok = r.correct == null ? null : r.correct >= 1 ? true : r.correct > 0 ? 'half' : false;
  return <i className={`dc-mark is-${s} ${ok === true ? 'ok' : ok === 'half' ? 'half' : ok === false ? 'no' : ''}`}
    title={`${NAME[s]}: ${ok === true ? 'đúng' : ok === 'half' ? 'đúng một phần' : ok === false ? 'sai' : 'chưa chấm'} · ${nf(r.wall_s, 1)} giây`} />;
}

/* ---------------- Thẻ Đấu trực tiếp (phát lại lượt đã đo) ---------------- */
function Live({ data, caseId, setCaseId }: { data: { cases: Case[]; runs: Run[] }; caseId: string; setCaseId: (id: string) => void }) {
  const c = data.cases.find(x => x.id === caseId) ?? data.cases[0];
  const runs = SYS.map(s => data.runs.find(r => r.case === c?.id && r.system === s));
  const span = Math.max(1, ...runs.map(r => r?.wall_s ?? 0));
  const [t, setT] = useState(span);  // thời điểm phát lại (giây thật)
  const [playing, setPlaying] = useState(false);
  const raf = useRef(0);
  const SPEED = Math.max(4, span / 12);  // phát lại ~12 giây

  useEffect(() => { setT(span); setPlaying(false); }, [c?.id, span]);
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    const step = (now: number) => {
      setT(prev => {
        const next = prev + ((now - last) / 1000) * SPEED;
        last = now;
        if (next >= span) { setPlaying(false); return span; }
        return next;
      });
      raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf.current);
  }, [playing, span, SPEED]);

  if (!c) return <p className="dc-empty">Chưa đo.</p>;
  const draw = () => {
    const pool = data.cases.filter(x => x.id !== c.id);
    setCaseId(pool[Math.floor(Math.random() * pool.length)]?.id ?? c.id);
  };
  const raw = span / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * mag).find(x => x >= raw) ?? raw;
  const ticks = Array.from({ length: Math.floor(span / step) + 1 }, (_, i) => i * step);
  return (
    <section className="dc-live">
      <div className="dc-card dc-qcard">
        <div className="dc-qtop">
          <span className={`dc-lv is-${c.level}`}>{LEVEL[c.level]}</span>
          <div className="dc-qctl">
            <select aria-label="Chọn câu hỏi" value={c.id} onChange={e => setCaseId(e.target.value)}>
              {(['de', 'kho', 'bay'] as Level[]).map(l => (
                <optgroup key={l} label={LEVEL[l]}>
                  {data.cases.filter(x => x.level === l).map(x => <option key={x.id} value={x.id}>{x.question.slice(0, 110)}</option>)}
                </optgroup>
              ))}
            </select>
            <button className="btn btn-ghost" onClick={draw}><Dices size={16} aria-hidden="true" />Bốc thăm</button>
            <button className="btn btn-dark" onClick={() => { if (t >= span) setT(0); setPlaying(p => !p); }}>
              {playing ? <Pause size={16} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}{playing ? 'Tạm dừng' : 'Phát lại'}
            </button>
          </div>
        </div>
        <p className="dc-qtext">{c.question}</p>
        <p className="dc-qref"><b>Đáp án chuẩn</b><span>{c.refuse ? 'Văn bản căn cứ đã bị gỡ khỏi kho, nên trả lời đúng là từ chối, không bịa.' : c.answer}</span></p>
      </div>

      <div className="dc-card dc-race">
        <header className="dc-race-h">
          <div><b>Cùng một câu, chung một thang thời gian</b><span>Mỗi vạch là một lời gọi mô hình; hai vạch chồng nhau là chạy song song</span></div>
          <span className="dc-race-clock" role="status">{nf(t, 1)} / {nf(span, 1)} giây{playing ? `, tua nhanh ×${Math.round(SPEED)}` : ''}</span>
        </header>
        <div className="dc-lane is-axis" aria-hidden="true"><span /><div className="dc-axis">{ticks.map(v => <span key={v} style={{ left: `${(v / span) * 100}%` }}>{nf(v)} s</span>)}</div><span /><span /></div>
        {SYS.map((s, i) => <Lane key={s} s={s} r={runs[i]} t={t} span={span} />)}
      </div>

      <div className="dc-anss">{SYS.map((s, i) => <Answer key={s} s={s} r={runs[i]} done={!!runs[i] && t >= (runs[i]?.wall_s ?? 0) - 0.05} />)}</div>
    </section>
  );
}

function lanes(calls: Call[], t0: number) {
  const ends: number[] = [];
  return calls.map(cl => {
    const st = cl.start_s - t0;
    let lane = ends.findIndex(e => e <= st + 0.01);
    if (lane < 0) { lane = ends.length; ends.push(0); }
    ends[lane] = cl.end_s - t0;
    return { ...cl, st, en: cl.end_s - t0, lane };
  });
}

function roleOf(head = '') {
  const h = head.toUpperCase();
  if (h.includes('ROUTING') || h.includes('ROUTER')) return 'Định tuyến';
  if (h.includes('GRADER') || h.includes('GRADING') || h.includes('TEACHER')) return 'Chấm';
  if (h.includes('DECOMPOSER') || h.includes('PLAN')) return 'Lập kế hoạch';
  if (h.includes('WORKER')) return 'Agent làm việc';
  if (h.includes('SYNTH') || h.includes('TỔNG HỢP')) return 'Tổng hợp';
  if (h.includes('REVIEW')) return 'Kiểm tra';
  return '';
}

const cleanAnswer = (a = '') => a.replace(/\s*\[src_[^\]]*\]/g, '').replace(/\n+Nguồn:[\s\S]*$/, '').trim();

function Verdict({ r }: { r: Run }) {
  if (r.status !== 'OK') return <span className="dc-verdict no">Lỗi khi chạy</span>;
  if (r.correct == null) return null;
  const ok = r.correct >= 1, half = !ok && r.correct > 0;
  return <span className={`dc-verdict ${ok ? 'ok' : half ? 'half' : 'no'}`}>{ok ? <CheckCircle2 size={14} aria-hidden="true" /> : <XCircle size={14} aria-hidden="true" />}{ok ? 'Đúng' : half ? 'Một phần' : 'Sai'}</span>;
}

/** Một làn đua: các lời gọi mô hình đặt trên thang giây chung của cả 4 hệ thống. */
function Lane({ s, r, t, span }: { s: Sys; r?: Run; t: number; span: number }) {
  const calls = useMemo(() => {
    if (!r?.calls?.length) return [];
    const t0 = Math.min(...r.calls.map(c => c.start_s));
    return lanes([...r.calls].sort((a, b) => a.start_s - b.start_s), t0);
  }, [r]);
  const lit = new Set(s === 'autogen' ? (r?.agents ?? []) : s === 'ours' ? (r?.selected ?? r?.agents ?? []) : []);
  const isLit = (role: string) => lit.has(role) || (s === 'autogen' && role === 'general' && lit.has('synthesizer'));
  const litN = ROLES.filter(isLit).length;
  const who = s === 'single' ? '1 Agent, tìm rồi trả lời' : s === 'langgraph' ? '1 luồng: định tuyến, chấm, sinh, kiểm'
    : s === 'autogen' ? `${litN}/${ROLES.length} Agent, cả đội` : `${litN}/${ROLES.length} Agent${litN ? `: ${ROLES.filter(isLit).map(x => ROLE_VI[x]).join(', ')}` : ''}`;
  const id = <div className="dc-lane-id"><span className={`dc-logo is-${s} is-md`} aria-hidden="true">{MONO[s]}</span>
    <div><b>{NAME[s]}</b><small>{who}</small>
      {(s === 'autogen' || s === 'ours') && <span className="dc-dots" aria-hidden="true">{ROLES.map(role => <i key={role} className={isLit(role) ? 'is-lit' : ''} title={ROLE_VI[role]} />)}</span>}</div></div>;
  if (!r) return <div className={`dc-lane is-${s}`}>{id}<p className="dc-empty">Chưa đo</p></div>;
  const seen = calls.filter(c => c.st <= t);
  const tokens = seen.reduce((a, c) => a + (c.en <= t ? (c.input_tokens ?? 0) + (c.output_tokens ?? 0) : 0), 0);
  const done = t >= r.wall_s - 0.05;
  const n = Math.max(1, ...calls.map(c => c.lane + 1)), TH = 34, G = 3;
  const lh = Math.min(14, (TH - 6 - G * (n - 1)) / n), top0 = (TH - (n * lh + (n - 1) * G)) / 2;
  const parallel = n > 1;
  const end = (r.wall_s / span) * 100;
  return (
    <div className={`dc-lane is-${s}`}>
      {id}
      <div className="dc-track" role="img" aria-label={`${NAME[s]}: ${r.llm_calls} lời gọi trong ${nf(r.wall_s, 1)} giây${parallel ? ', có lời gọi chạy song song' : ''}`}>
        {calls.map((c, i) => c.st > t ? null : <i key={i} className="dc-callbar"
          style={{ left: `${(c.st / span) * 100}%`, width: `max(3px, ${((Math.min(c.en, t) - c.st) / span) * 100}%)`, top: top0 + c.lane * (lh + G), height: lh }}
          title={`${roleOf(c.system_head) || 'Lời gọi mô hình'}: ${nf(c.en - c.st, 1)} giây, ${(c.input_tokens ?? 0) + (c.output_tokens ?? 0)} token`} />)}
        {done && <span className={`dc-fin${end > 72 ? ' is-in' : ''}`} style={{ left: `${end}%` }}>{nf(r.wall_s, 1)} s</span>}
        {!done && <span className="dc-ph" style={{ left: `${(Math.min(t, span) / span) * 100}%` }} />}
      </div>
      <dl className="dc-lane-m">
        <div><dt>{seen.length}<small>/{r.llm_calls}</small></dt><dd>lời gọi</dd></div>
        <div><dt>{nf(tokens)}</dt><dd>token</dd></div>
      </dl>
      <span className="dc-lane-v">{done && <Verdict r={r} />}</span>
    </div>
  );
}

function Answer({ s, r, done }: { s: Sys; r?: Run; done: boolean }) {
  const [open, setOpen] = useState(false);
  const answer = cleanAnswer(r?.answer) || '(không có câu trả lời)';
  return <article className={`dc-ansc is-${s}`}>
    <header><span className={`dc-logo is-${s} is-xs`} aria-hidden="true">{MONO[s]}</span><b>{NAME[s]}</b>{r && done && <Verdict r={r} />}</header>
    {!r ? <p className="dc-empty">Chưa đo</p> : !done ? <p className="is-wait">Đang trả lời…</p> : <>
      <p className={open ? 'is-open' : ''}>{answer}</p>
      {answer.length > 200 && <button className="dc-more" aria-expanded={open} onClick={() => setOpen(v => !v)}>{open ? 'Thu gọn' : 'Xem đủ câu trả lời'}</button>}
      <small className="dc-runid" title="Mã lượt chạy trong runs.jsonl">Mã lượt {r.run_id}</small>
    </>}
  </article>;
}

/* ---------------- Thẻ Phương pháp ---------------- */
const sgn = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Math.round(v * 100))}`;
function Method({ sum, pilot }: { sum: Summary; pilot: boolean }) {
  const n = (l: Level) => sum.table.ours?.[l]?.n ?? 0;
  const total = Math.max(1, n('de') + n('kho') + n('bay'));
  const sys: [Sys, string][] = [
    ['ours', 'Chọn Agent theo câu; việc độc lập chạy song song, việc phụ thuộc chờ kết quả'],
    ['autogen', 'RoundRobinGroupChat: 7 chuyên gia + Tổng hợp, câu nào cũng gọi đủ'],
    ['single', 'RAG chuẩn theo hướng dẫn LangChain (prompt rlm/rag-prompt)'],
    ['langgraph', 'Local Adaptive RAG: định tuyến → chấm → sinh → kiểm (NAACL 2024)'],
  ];
  const rules: [typeof Coins, string, string][] = [
    [Cpu, 'Cùng mô hình', 'qwen3:4b, cửa sổ 8.192 token, nhiệt độ 0,1'],
    [Search, 'Cùng tài liệu', 'Cùng kho, cùng bộ tìm kiếm (6 đoạn)'],
    [Timer, 'Cùng đồng hồ', 'Một trạm đo ghi token và thời gian'],
    [Dices, 'Không chọn lọc', 'Thứ tự chạy xáo ngẫu nhiên, giữ cả lượt lỗi'],
  ];
  const limits = [
    pilot ? `Pilot ${sum.n_cases ?? 0} câu, mỗi câu 1 lượt` : `${sum.n_cases ?? 0} câu mới, mỗi câu 1 lượt; cỡ mẫu nhỏ`,
    'Chấm tự động (F1 + giám khảo qwen3:4b ẩn danh hệ thống); chưa có người chấm',
    'Hệ thống nhóm dùng đầu ra JSON nên không "nghĩ thành chữ" ở bước lập kế hoạch: một phần chênh lệch token đến từ đây; số lời gọi và số Agent không bị ảnh hưởng',
    'Đối thủ chỉnh tối thiểu: bỏ tìm web, dùng bộ tìm kiếm chung (BASELINE_CHANGES.md)',
    ...(pilot ? ['32 lượt chạy lại vì GPU bị dùng chung; tiêu chí tự động (nạp mô hình > 2 giây), không theo đúng/sai'] : []),
    sum.gpu_note,
    'Chi phí quy đổi chỉ để tham khảo (bảng giá qwen3-4b của Alibaba Cloud)',
  ];
  const o = sum.table.ours?.all ?? {}, a = sum.table.autogen?.all ?? {}, pv = sum.paired_vs.autogen?.all;
  const tokRel = relPct(o.tokens, a.tokens), fast = o.wall_median_s && a.wall_median_s ? a.wall_median_s / o.wall_median_s : null;
  const res = pv?.tokens && sureCI(pv.tokens) && (pv.tokens.mean_diff ?? 0) < 0 ? { tone: 'ok', verdict: 'Đạt' } : { tone: 'mid', verdict: 'Chưa rõ' };
  const q = o.correct != null && a.correct != null ? judge(o.correct, a.correct, true, pv?.correct) : { tone: 'mid', verdict: 'Chưa đo' };
  const ls = sum.table.single?.all ?? {}, ci = pv?.correct?.ci95;
  const faq: [string, string][] = [
    ['Vì sao chọn đúng 3 hệ thống này?', 'LangChain đại diện cho RAG một Agent phổ biến nhất. AutoGen (Microsoft) đại diện cho đội nhiều Agent cố định, đúng loại hệ thống đề tài muốn cải thiện. LangGraph đại diện cho định tuyến thích ứng theo mẫu chính thức Adaptive RAG. Cả ba chạy bằng code gốc của khung, không viết lại.'],
    ['Đối thủ có bị làm yếu đi để nhóm thắng không?', 'Không. Cả 4 hệ thống dùng cùng mô hình qwen3:4b, cùng giới hạn token, cùng kho tài liệu và cùng bộ tìm kiếm. Đối thủ chỉ được chỉnh tối thiểu: bỏ nhánh tìm web vì đề tài chạy cục bộ. Mọi chỉnh sửa ghi trong BASELINE_CHANGES.md.'],
    ['Nhóm có chọn câu dễ cho mình không?', `Không. ${sum.n_cases ?? 0} câu được chọn ngẫu nhiên từ bộ công khai ViHERMES bằng hạt giống cố định ${sum.seed}, kèm mã SHA-256 của dữ liệu thô. Thứ tự chạy được xáo ngẫu nhiên, lượt lỗi vẫn được giữ, và hệ thống của nhóm không được chỉnh trên bộ câu này.${pilot ? '' : ' Nhóm cải tiến trên 30 câu của lần 1, khóa bản cuối, rồi mới chạy cả 4 hệ thống trên các câu mới này, không trùng câu nào của lần 1.'}`],
    [(o.correct ?? 0) > (a.correct ?? 0) ? 'Chất lượng có thật sự tốt hơn AutoGen không?' : 'Vì sao chất lượng chưa cao hơn AutoGen?',
      `Trả lời đúng ${pct(o.correct)} so với ${pct(a.correct)}${ci ? `; khoảng tin cậy 95% của chênh lệch là ${sgn(ci[0])} đến ${sgn(ci[1])} điểm${ci[0] <= 0 && ci[1] >= 0 ? ', còn chứa 0' : ''}` : ''}. ${ci && (ci[0] > 0 || ci[1] < 0) ? 'Khoảng tin cậy không chứa 0 nên khác biệt này đủ chắc ở cỡ mẫu hiện tại.' : `Với ${sum.n_cases ?? 0} câu, kết quả này chưa đủ để nói nhóm hơn hay kém AutoGen.`} Giả thuyết của đề tài là giảm tài nguyên mà không giảm chất lượng một cách có ý nghĩa.`],
    ['Ít token hơn có phải chỉ vì hệ thống nhóm không "nghĩ thành chữ"?', 'Một phần chênh lệch token đến từ đó, và nhóm đã ghi rõ trong phần Giới hạn. Nhưng số lời gọi mô hình, số Agent được gọi và thời gian chờ không phụ thuộc vào việc này, và nhóm vẫn nhanh hơn AutoGen ở từng câu một.'],
    ['Một Agent (LangChain) còn rẻ hơn, vậy đội nhiều Agent để làm gì?', `Đúng: LangChain chỉ dùng ${nf(ls.tokens)} token mỗi câu và nhóm chưa rẻ bằng. Một Agent không chia được việc cho chuyên gia, nên không làm được những câu cần nhiều bước hoặc nhiều lĩnh vực. Đề tài nhằm làm cho đội nhiều Agent rẻ đi mà vẫn giữ khả năng đó. Thu hẹp khoảng cách với một Agent là việc của lần cải tiến tiếp theo.`],
    ['Ai chấm đúng sai, có thiên vị không?', 'Chấm tự động bằng F1 so với đáp án chuẩn của bộ dữ liệu và một giám khảo qwen3:4b không biết câu trả lời đến từ hệ thống nào. Chưa có người chấm độc lập; đây là giới hạn đã nêu.'],
    ['Các con số có thật không, kiểm tra lại bằng cách nào?', 'Mỗi câu trả lời ở thẻ Đấu trực tiếp có mã lượt chạy, tra được trong tệp nhật ký thô. Bấm Bốc thăm để xem một câu ngẫu nhiên bất kỳ, không phải câu nhóm chọn sẵn. Mã đo và dữ liệu thô nằm trong thư mục experiments/doi-chung.'],
  ];
  return (
    <section className="dc-method">
      <section className="dc-hero dc-m-hero">
        <h2>Chọn Agent theo từng câu có giúp dùng ít tài nguyên hơn đội Agent cố định mà không giảm chất lượng?</h2>
        <div className="dc-hyp">{([
          [res, 'Ít tài nguyên hơn', `${tokRel != null ? `Token ${tokRel < 0 ? '−' : '+'}${Math.abs(tokRel)}%` : 'Token chưa đo'}${fast ? `, nhanh hơn ${nf(fast, 1)}×` : ''} so với AutoGen`],
          [q, 'Không giảm chất lượng', `Trả lời đúng ${pct(o.correct)} so với ${pct(a.correct)}${q.verdict === 'Chưa khác biệt' ? '. Chưa thấy khác biệt có ý nghĩa; cần thêm câu để khẳng định' : ''}`],
        ] as const).map(([v, h, d]) => (
          <div key={h} className={`is-${v.tone}`}>
            <span className="dc-hyp-ic" aria-hidden="true">{v.tone === 'ok' ? <CheckCircle2 size={20} /> : <Scale size={20} />}</span>
            <div><b>{h}</b><small>{d}</small></div>
            <span className={`dc-tag is-${v.tone}`}>{v.verdict}</span>
          </div>))}</div>
      </section>
      <div className="dc-m-grid">
        <section className="dc-card dc-m-list"><h3>Bốn hệ thống được so</h3><ul>{sys.map(([s, d]) => (
          <li key={s} className={s === 'ours' ? 'is-ours' : ''}><span className={`dc-logo is-${s} is-md`} aria-hidden="true">{MONO[s]}</span>
            <div><p className="dc-m-name"><b>{NAME[s]}</b><span className={`dc-chip${s === 'ours' ? ' is-ours' : ''}`}>{CHIP[s]}</span></p><p>{d}</p></div></li>))}</ul></section>
        <section className="dc-card dc-m-list"><h3>Luật công bằng</h3><ul>{rules.map(([I, h, l]) => (
          <li key={h}><span className="dc-ico is-lg" aria-hidden="true"><I size={18} /></span><div><b>{h}</b><p>{l}</p></div></li>))}</ul></section>
        <section className="dc-card dc-m-set"><h3>Bộ câu hỏi</h3>
          <div className="dc-m-bar" role="img" aria-label={`${n('de')} câu dễ, ${n('kho')} câu khó, ${n('bay')} câu bẫy`}>
            {(['de', 'kho', 'bay'] as Level[]).map(l => <span key={l} className={`is-${l}`} style={{ flexGrow: n(l) / total }}><b>{n(l)}</b>{LEVEL_SHORT[l]}</span>)}
          </div>
          <ul className="dc-m-lv2">
            <li><i className="is-de" /><b>{n('de')} câu dễ</b><span>1 bước, đáp án nằm trong một văn bản</span></li>
            <li><i className="is-kho" /><b>{n('kho')} câu khó</b><span>3–4 bước, phải ghép nhiều văn bản</span></li>
            <li><i className="is-bay" /><b>{n('bay')} câu bẫy</b><span>Căn cứ đã bị gỡ khỏi kho, trả lời đúng là từ chối</span></li>
          </ul>
          <p className="dc-m-src"><Database size={14} aria-hidden="true" /><span>{sum.dataset}, hạt giống {sum.seed}, SHA-256 <code>{sum.raw_sha256?.slice(0, 12)}…</code></span></p>
        </section>
        <section className="dc-card dc-m-set"><h3>Giới hạn cần biết</h3><ul className="dc-m-lim2">{limits.filter(Boolean).map(l => <li key={l}>{l}</li>)}</ul></section>
      </div>
      <section className="dc-card dc-faq"><h3>Câu hỏi phản biện thường gặp</h3>
        {faq.map(([qq, aa], i) => <details key={qq} open={i === 0}><summary>{qq}</summary><p>{aa}</p></details>)}
      </section>
    </section>
  );
}
