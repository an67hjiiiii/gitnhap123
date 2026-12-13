// Tổng quan: số liệu sử dụng thật của tài khoản. Mọi con số lấy từ dữ liệu đã lưu; chưa có thì hiện "Chưa có"/"Chưa đo".
// Lối bento: cột chính nhiều cỡ ô, cột phải nằm thẳng trên nền. Tài khoản chưa có lượt hỏi nào có màn hình riêng (First, Steps).
import { Hint, TOKEN_TIP } from './ui/Hint';
import React, { useEffect, useRef, useState } from 'react';
import {
  Activity, ArrowRight, Check, ChevronLeft, ChevronRight, ClipboardCheck, Coins, Download, FileText, GitCompareArrows, GraduationCap, MessageSquare, MessageSquareText, Network, Plus, RefreshCw, Save, Scale, Search, ShieldCheck, Sparkles, ThumbsUp, Trash2, TrendingDown, TrendingUp, Upload, UserCog, Wand2, Zap,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { ActivityRow, getActivity, getActivityPage, getOverview, listRequests, listWorkItems, Overview, WorkItem } from '../services/api';
import type { DocumentInfo, HealthResponse, NavigationTab } from '../types';
import { serverDate } from '../utils/time';
import { csvCell, download, fmtSeconds } from './analysis/shared';
import { FileIcon } from './FileIcon';
import { Cover, hue } from './library/LibraryParts';
import { AssistantRobot } from './robot/AssistantRobot';
import '../styles/library-2026.css';
import '../styles/skills-2026.css';
import '../styles/overview-2026.css';

const STATUS = [
  { key: 'COMPLETE', label: 'Đủ bằng chứng', color: '#2bb37a' },
  { key: 'PARTIAL', label: 'Một phần', color: '#f4b547' },
  { key: 'NO_EVIDENCE', label: 'Không có bằng chứng', color: '#a9b7c8' },
  { key: 'FAILED', label: 'Thất bại', color: '#e2626c' },
] as const;
const HEAT = ['#eef4fc', '#cde2fb', '#9ec5f4', '#6da7ec', '#3987e5', '#256abf', '#184f95'];
const WEEKDAY = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const REPORT: Record<string, string> = {
  traceability: 'Truy vết yêu cầu', design: 'Gói thiết kế', security_review: 'Rà soát bảo mật', consistency: 'Kiểm tra mâu thuẫn',
  evaluation: 'Phòng đánh giá', eval_set: 'Bộ câu hỏi đánh giá', doc_profile: 'Hồ sơ tài liệu', doc_compare: 'So sánh phiên bản', mindmap: 'Sơ đồ tư duy',
  req_quality: 'Chất lượng yêu cầu', composer: 'Soạn thảo AI', answer: 'Câu trả lời', compare: 'So sánh phiên bản', criteria: 'Rà theo tiêu chí', skill: 'Kỹ năng khác',
};
const dayLabel = (iso: string) => { const [, m, d] = iso.split('-'); return `${Number(d)}/${Number(m)}`; };
const pctNum = (a: number, b: number) => (b ? Math.round((a / b) * 100) : null);
const docName = (n: string) => n.replace(/\.[^.]+$/, '').replace(/_/g, ' ');
const PAGE = 15;
const tfmt = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
const dfmt = new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });

/** Biểu tượng theo loại thao tác trong nhật ký (đoán theo tên thao tác). */
function actionIcon(action: string): LucideIcon {
  const a = action.toLowerCase();
  if (/xóa/.test(a)) return Trash2;
  if (/nạp|tải lên/.test(a)) return Upload;
  if (/hỏi|trò chuyện/.test(a)) return MessageSquare;
  if (/sơ đồ/.test(a)) return Network;
  if (/báo cáo|lưu/.test(a)) return Save;
  if (/tài khoản|mật khẩu|vai trò|phiên/.test(a)) return UserCog;
  if (/hồ sơ|tài liệu|truy vết|yêu cầu/.test(a)) return FileText;
  if (/thiết kế|rà soát|mâu thuẫn|đánh giá|so sánh/.test(a)) return Wand2;
  return Activity;
}

type Conv = { conversation_id: string; title: string; updated_at: string };
type Props = { health?: HealthResponse | null; userName?: string; recent: Conv[]; docs: DocumentInfo[]; spaceId?: string; onOpenConversation: (id: string) => void; onGo: (t: NavigationTab) => void; onAsk: (q: string) => void };
const num = (v: number) => v.toLocaleString('vi-VN');
// Số liệu nhớ trong phiên: quay lại trang Tổng quan hiện ngay bản gần nhất rồi tải mới ở nền.
let cache: { data: Overview; at: number } | null = null;

const OverviewViewImpl: React.FC<Props> = ({ health, userName, recent, docs, spaceId, onOpenConversation, onGo, onAsk }) => {
  const [data, setData] = useState<Overview | null>(cache?.data ?? null);
  const [at, setAt] = useState<number | null>(cache?.at ?? null);
  const [range, setRange] = useState<7 | 14>(7);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [work, setWork] = useState<WorkItem[]>([]);
  const [approve, setApprove] = useState(0);
  const [log, setLog] = useState(false);
  const live = useRef(true);
  const rows = useRef<HTMLDivElement>(null);
  const refresh = async () => {
    setBusy(true); setError(null);
    try { const d = await getOverview(); cache = { data: d, at: Date.now() }; if (live.current) { setData(d); setAt(cache.at); } }
    catch (e: any) { if (live.current) setError(e.message); } finally { if (live.current) setBusy(false); }
  };
  useEffect(() => { live.current = true; void refresh(); return () => { live.current = false; }; }, []);
  useEffect(() => {
    let alive = true;
    listWorkItems().then(w => alive && setWork(w.open)).catch(() => alive && setWork([]));
    if (spaceId) listRequests(spaceId).then(r => alive && setApprove(r.to_me.filter(x => x.status === 'PENDING' && x.can_decide).length)).catch(() => alive && setApprove(0));
    else setApprove(0);
    return () => { alive = false; };
  }, [spaceId]);

  const name = userName?.trim().split(/\s+/).slice(-1)[0], first = name && /^\p{L}{1,14}$/u.test(name) ? name : undefined;
  const daily = data?.daily ?? [], last7 = daily.slice(-7).reduce((n, d) => n + d.runs, 0), prev7 = daily.slice(-14, -7).reduce((n, d) => n + d.runs, 0);
  const delta = prev7 ? Math.round((last7 - prev7) / prev7 * 100) : null;
  const status = data?.runs_by_status ?? {}, complete = pctNum(status.COMPLETE || 0, data?.runs || 0);
  const fb = data?.feedback, helpful = fb ? pctNum(fb.up, fb.up + fb.down) : null;
  const saved = data ? Object.values(data.reports).reduce((a, b) => a + b, 0) : 0;
  const empty = !!data && data.runs === 0, has = !!data && data.sources > 0, todo = work.length;
  const last = recent[0];
  const days = (data?.daily_status ?? daily.map(d => ({ date: d.date, COMPLETE: 0, PARTIAL: 0, NO_EVIDENCE: 0, FAILED: 0, OTHER: d.runs })));
  // hàng nằm dưới màn hình chờ cuộn tới mới diễn chuyển động
  useEffect(() => {
    // đo vị trí định kỳ thay IntersectionObserver: đã gặp lần máy bận không báo, hàng thẻ bị ẩn mãi
    const check = () => {
      const left = [...(rows.current?.querySelectorAll('.on-r:not(.is-in)') ?? [])];
      left.forEach(r => { if (r.getBoundingClientRect().top < window.innerHeight - 40) r.classList.add('is-in'); });
      if (rows.current && !left.length) window.clearInterval(timer);
    };
    const timer = window.setInterval(check, 150);
    check();
    return () => window.clearInterval(timer);
  }, [!!data, empty]); // eslint-disable-line react-hooks/exhaustive-deps
  const shown = days.slice(-range), shownRuns = daily.slice(-range).reduce((n, d) => n + d.runs, 0);

  return (
    <main className="pg tl ox">
      <div className="ox-wrap">
        <header className="ox-head"><h1>Tổng quan</h1>
          <button type="button" className="ox-re" onClick={refresh} disabled={busy} title={at ? `Cập nhật lúc ${tfmt.format(at)}` : 'Làm mới'} aria-label="Làm mới">{busy ? <span className="spin is-dark" /> : <RefreshCw size={16} />}</button>
          {at && <span className="sr" aria-live="polite">Cập nhật lúc {tfmt.format(at)}</span>}</header>
        {error && <p className="note is-error" role="alert">{error}</p>}
        {!data ? (busy ? <div className="on-skel" role="status" aria-label="Đang tải số liệu"><i /><i /><i /><i /></div> : null) : <div className="on" onPointerMove={tilt} onPointerOut={untilt}>
          <div className="on-main" ref={rows}>
            <section className={`on-ban${empty ? ' is-first' : ''}`}>
              <div><h2>{empty ? <>{first ? `Chào ${first}, ` : 'Chào bạn, '}<i>{has ? 'hỏi câu đầu tiên' : 'bắt đầu từ một tài\u00a0liệu'}</i></> : last7 ? <>Tuần này bạn đã hỏi <i style={{ whiteSpace: 'nowrap' }}>{num(last7)} câu</i></> : <>{first ? `Chào ${first}, ` : 'Chào bạn, '}<i>hôm nay hỏi gì?</i></>}</h2>
                <p>{empty ? (has ? `Kho có ${data.sources} tài liệu. Hỏi một câu, số liệu sẽ hiện dần ở đây.` : 'C27 chỉ trả lời từ tài liệu của bạn và luôn chỉ rõ nguồn, đúng trang.')
                  : <>{delta != null && (delta >= 0 ? `Nhiều hơn tuần trước ${delta}%. ` : `Ít hơn tuần trước ${-delta}%. `)}{todo ? `${todo} việc đang chờ bạn xem.` : 'Không có việc nào chờ bạn.'}</>}</p>
                <div className="on-acts"><button type="button" className="on-cta" onClick={() => onGo(empty && !has ? 'library' : 'orchestration')}>{empty && !has ? <Upload size={17} /> : <Plus size={17} />}{empty && !has ? 'Thêm tài liệu' : 'Đặt câu hỏi'}</button>
                  {empty ? <button type="button" className="on-gh" onClick={() => onGo('guide')}>Xem hướng dẫn</button> : <>{todo > 0 && <button type="button" className="on-gh" onClick={() => onGo('results')}>Xem {todo} việc</button>}{approve > 0 && <button type="button" className="on-gh" onClick={() => onGo('tasks')}>{approve} đơn chờ duyệt</button>}</>}</div></div>
              <Bot big={empty} say={empty ? [has ? 'Hỏi mình một câu đi!' : 'Cho mình một tài liệu nhé!', 'Mình chỉ trả lời từ tài liệu của bạn', 'Câu nào cũng có nguồn, đúng trang'] : [complete != null ? `${complete}% câu có đủ bằng chứng` : 'Chào bạn!', data.latency_p50_ms ? `Thường mất ${fmtSeconds(data.latency_p50_ms)} giây một câu` : 'Hỏi mình đi!', data.top_documents[0] ? `Hay dùng nhất: ${docName(data.top_documents[0].source_name)}` : 'Thêm tài liệu cho mình nhé', todo ? `Còn ${todo} việc chờ bạn xem` : 'Bạn xử lý hết việc rồi!']} />
            </section>

            {empty ? <First docs={docs} has={has} sources={data.sources} saved={saved} onGo={onGo} onAsk={onAsk} /> : <>
              <div className="on-r is-3">
                <section className="on-t on-q"><header><h2>Chất lượng câu trả lời</h2></header><div className="on-q-n"><b className="on-n">{complete == null ? '–' : <Roll v={String(complete)} />}<small>%</small></b><span>đủ bằng chứng<br />trên {num(data.runs)} lượt</span></div><Segments status={status} total={data.runs} /></section>
                <Duel rows={data.by_mode ?? []} />
                <section className="on-t on-time"><header><h2>Thời gian trả lời</h2></header><Gauge p50={data.latency_p50_ms ?? null} p95={data.latency_p95_ms ?? null} /></section>
              </div>
              <div className="on-r is-2">
                <section className="on-t on-day"><header><h2>Lượt hỏi</h2><span className="on-seg" style={{ ['--i' as string]: range === 7 ? 0 : 1, ['--n' as string]: 2 }} role="group" aria-label="Khoảng thời gian">{([7, 14] as const).map(r => <button key={r} type="button" aria-pressed={range === r} onClick={() => setRange(r)}>{r} ngày</button>)}</span></header>
                  <div className="on-day-n"><b className="on-n"><Roll v={num(shownRuns)} /></b><span>lượt<br />trong {range} ngày</span>{range === 7 && delta != null && <em className={delta < 0 ? 'is-down' : undefined}>{delta >= 0 ? <TrendingUp size={14} /> : <TrendingDown size={14} />}{delta > 0 ? '+' : ''}{delta}%</em>}</div>
                  <Pills key={range} days={shown} />
                  <div className="on-in2"><div><span><Coins size={16} />Token mỗi lượt</span><b>{data.tokens_avg != null ? <Roll v={num(data.tokens_avg)} /> : 'Chưa đo'}</b></div><div><span><ThumbsUp size={16} />Hữu ích</span><b>{helpful == null ? 'Chưa có' : <Roll v={`${helpful}%`} />}<small>{fb && fb.up + fb.down > 0 ? ` ${fb.up + fb.down} đánh giá` : ''}</small></b></div></div></section>
                <div className="on-col">
                  <section className="on-dark"><header><h2>Đang dở</h2><MessageSquareText size={17} aria-hidden="true" /></header>
                    <button type="button" className="on-stack" onClick={() => last ? onOpenConversation(last.conversation_id) : onGo('orchestration')}><span><b>{last ? last.title || 'Chưa đặt tên' : 'Chưa có cuộc trò chuyện'}</b><small>{last ? ago(last.updated_at) : 'Bắt đầu một câu hỏi'}</small></span><em aria-hidden="true"><ArrowRight size={17} /></em></button></section>
                  <section className="on-t on-save"><div aria-hidden="true"><i /><i /><i><Check size={17} /></i></div><span><b className="on-n"><Roll v={String(saved)} /></b><h2>Kết quả đã lưu</h2><small>{Object.entries(data.reports).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([k, n]) => `${REPORT[k] ?? k} ${n}`).join(', ') || 'Kỹ năng chạy xong tự lưu'}</small><button type="button" className="on-sky" onClick={() => onGo('results')}>Mở kết quả</button></span></section>
                </div>
              </div>
              <div className="on-r is-2b">
                <section className="on-t"><header><h2>Chủ đề được hỏi</h2></header>{data.topics.length ? <Bubbles topics={data.topics} days={data.window_days} /> : <p className="ox-mut">Chưa có câu hỏi nào trong {data.window_days} ngày qua.</p>}</section>
                {data.heatmap && <section className="on-t on-heat"><header><h2>Giờ cao điểm</h2></header><Heatmap grid={data.heatmap} /></section>}
              </div></>}
          </div>

          <aside className="on-rail">
            <Week days={days} />
            {empty ? <Steps has={has} saved={saved > 0} onGo={onGo} />
              : <section><header><h2>Tài liệu hay được trích</h2><button type="button" onClick={() => onGo('library')} aria-label="Mở Tài liệu"><ArrowRight size={16} /></button></header>
                {data.top_documents.length ? <div className="on-docs">{data.top_documents.map((d, i) => { const doc = docs.find(x => String(x.id) === d.source_id);
                  return <button key={d.source_id} type="button" onClick={() => onGo('library')} title={d.source_name}><span className={`on-cv is-${i % 4}`}>{doc ? <Cover doc={doc} type={doc.doc_type ?? ''} /> : <FileIcon name={d.source_name} size={50} />}<em>{d.citations} lượt</em></span><b>{docName(d.source_name)}</b></button>; })}</div> : <p className="ox-mut">Chưa có trích dẫn.</p>}
                {data.unused_documents.length > 0 && <button type="button" className="on-un" onClick={() => onGo('library')}><span>{data.unused_documents.length} tài liệu chưa được dùng</span><i><u style={{ width: `${(data.sources - data.unused_documents.length) / Math.max(1, data.sources) * 100}%` }} /></i></button>}</section>}
            <section><header><h2>Hoạt động</h2><button type="button" className="is-t" aria-expanded={log} onClick={() => setLog(v => !v)}>{log ? 'Thu gọn' : 'Tất cả'}</button></header><Recent n={empty ? 4 : 9} /></section>
            <section><header><h2>Hệ thống</h2></header><div className="on-sys"><span><i className={health?.ollama_status === 'CONNECTED' ? 'is-ok' : ''} /><b>{health?.ollama_model || 'Chưa rõ'}</b>{health?.ollama_status === 'CONNECTED' ? 'Đang chạy' : 'Mất kết nối'}</span><span><i className={health?.database_type ? 'is-ok' : ''} /><b>{health?.database_type || 'Chưa rõ'}</b>{num(data.sources)} tài liệu, {num(data.chunks)} đoạn</span></div></section>
          </aside>
          {log && <div className="on-log"><ActivityLog /></div>}
        </div>}
      </div>
    </main>
  );
};
// Trang chỉ vẽ lại khi các trường nó hiển thị thay đổi (App làm mới sức khỏe mỗi 15 giây với object mới).
export const OverviewView = React.memo(OverviewViewImpl, (a, b) =>
  a.userName === b.userName && a.recent === b.recent && a.docs === b.docs && a.spaceId === b.spaceId && a.health?.ollama_status === b.health?.ollama_status && a.health?.ollama_model === b.health?.ollama_model && a.health?.database_type === b.health?.database_type);

const ago = (iso: string) => {
  const m = Math.round((Date.now() - serverDate(iso).getTime()) / 60000);
  return m < 1 ? 'vừa xong' : m < 60 ? `${m} phút trước` : m < 1440 ? `${Math.round(m / 60)} giờ trước` : `${Math.round(m / 1440)} ngày trước`;
};
/** Số lăn từng chữ số như đồng hồ; trình đọc màn hình đọc số thật. */
function Roll({ v }: { v: string }) {
  const [on, setOn] = useState(false);
  useEffect(() => { const t = window.setTimeout(() => setOn(true), 60); return () => window.clearTimeout(t); }, []);
  return <span className="on-roll"><span className="sr">{v}</span>{[...v].map((c, i) => /\d/.test(c) ? <span key={v.length - i} aria-hidden="true" className="on-dg" style={{ ['--d' as string]: on ? Number(c) : 0, ['--i' as string]: i }} /> : <span key={`${c}${v.length - i}`} aria-hidden="true">{c}</span>)}</span>;
}
/** Thẻ nghiêng nhẹ theo chuột, quầng sáng đi theo con trỏ; chỉ chuột, không áp cho cảm ứng hay khi tắt chuyển động. */
const CARD = '.on-t,.on-dark,.on-drop,.on-ban';
function tilt(e: React.PointerEvent) {
  if (e.pointerType !== 'mouse') return;
  const c = (e.target as Element).closest<HTMLElement>(CARD);
  if (!c) return;
  const r = c.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
  c.style.setProperty('--mx', `${x * 100}%`); c.style.setProperty('--my', `${y * 100}%`);
  c.style.setProperty('--rx', ((.5 - y) * 4).toFixed(2)); c.style.setProperty('--ry', ((x - .5) * 4).toFixed(2));
}
function untilt(e: React.PointerEvent) {
  const c = (e.target as Element).closest<HTMLElement>(CARD);
  if (c && !c.contains(e.relatedTarget as Node | null)) { c.style.setProperty('--rx', '0'); c.style.setProperty('--ry', '0'); }
}
/** Robot C27 thật (canvas) nhô khỏi dải xanh đậm; sau lưng là vòng và trang giấy. */
function Bot({ big, say }: { big: boolean; say: string[] }) {
  // bấm Robot: nhún một cái và nói một câu lấy từ số liệu thật của trang; câu tự tắt
  const [n, setN] = useState(0), [on, setOn] = useState(false);
  useEffect(() => { if (!n) return; setOn(true); const t = window.setTimeout(() => setOn(false), 3400); return () => window.clearTimeout(t); }, [n]);
  const size = big ? 176 : 128;
  return <div className="on-bot"><i /><i /><i /><span className="on-pg" /><span className="on-pg is-2" /><p className={on ? 'is-on' : undefined} role="status">{on ? say[(n - 1) % say.length] : ''}</p><div onClick={() => setN(v => v + 1)} onKeyUp={e => { if (e.key === 'Enter' || e.key === ' ') setN(v => v + 1); }} style={{ width: size, height: size }}><span key={n} className={n ? 'is-hop' : undefined}><AssistantRobot size={size} interactive state="happy" colorConfig={{ shell: '#23446b', trim: '#e6edf5', screen: '#8fdcff' }} /></span></div></div>;
}
/** Thanh nhiều đoạn, nhãn treo so le phía trên. */
function Segments({ status, total }: { status: Record<string, number>; total: number }) {
  const list = STATUS.map(x => ({ ...x, n: status[x.key] || 0 }));
  return <div className="on-sg"><div>{list.filter(x => x.n).map(x => <i key={x.key} style={{ flexGrow: Math.max(x.n, total * .04), background: x.color }} title={`${x.label}: ${x.n} lượt`} />)}</div>
    <ul>{list.map(x => <li key={x.key}><i style={{ background: x.color }} />{x.label}<b>{num(x.n)}</b></li>)}</ul></div>;
}
const METRIC = [['runs', 'Lượt'], ['ok', 'Đạt %'], ['lat', 'Giây'], ['tok', 'Token']] as const;
// 10/12: một dòng giải thích chỉ số đang xem (trước đây nút "Đủ" khó hiểu)
const METRIC_NOTE: Record<string, string> = { runs: 'Số lượt hỏi theo từng cách', ok: 'Tỷ lệ câu trả lời đủ bằng chứng, có nguồn', lat: 'Thời gian trung bình mỗi lượt', tok: 'Token trung bình mỗi lượt' };
/** Hai chế độ của ô chat: hai cột bo tròn, đổi chỉ số bằng nút. */
function Duel({ rows }: { rows: NonNullable<Overview['by_mode']> }) {
  const [k, setK] = useState<(typeof METRIC)[number][0]>('runs');
  const get = (m: string) => { const r = rows.find(x => x.mode === m); return !r?.runs ? (k === 'runs' ? 0 : null) : k === 'runs' ? r.runs : k === 'ok' ? Math.round(r.complete / r.runs * 100) : k === 'lat' ? r.latency_avg_ms : r.tokens_avg; };
  const v = [get('quick'), get('orchestrate')], max = k === 'ok' ? 100 : Math.max(1, ...v.map(x => x ?? 0));
  const f = (x: number | null) => x == null ? 'Chưa đo' : k === 'ok' ? `${x}%` : k === 'lat' ? `${fmtSeconds(x)} s` : num(x);
  return <section className="on-t on-duel"><header><h2>Hai cách hỏi</h2></header><div className="on-duel-b">{['Hỏi nhanh', 'Điều phối'].map((n, i) => <span key={n}><em key={k}>{k === 'tok' ? <Hint tip={TOKEN_TIP}>{f(v[i])}</Hint> : f(v[i])}</em><i className={i ? 'is-b' : 'is-a'} style={{ height: 44 + (v[i] ?? 0) / max * 62 }}>{i ? <Sparkles size={17} /> : <Zap size={17} />}</i><small>{n}</small></span>)}</div>
    <div className="on-mini" style={{ ['--i' as string]: METRIC.findIndex(m => m[0] === k), ['--n' as string]: 4 }} role="group" aria-label="Chỉ số so sánh">{METRIC.map(([id, n]) => <button key={id} type="button" aria-pressed={k === id} onClick={() => setK(id)}>{n}</button>)}</div><p className="on-duel-note">{METRIC_NOTE[k]}</p></section>;
}
/** Cung vạch: phần tô là trung vị so với mốc 95%. */
function Gauge({ p50, p95 }: { p50: number | null; p95: number | null }) {
  const N = 27, f = p50 && p95 ? p50 / p95 : 0;
  return <><svg className="on-g" viewBox="0 0 200 118" aria-hidden="true">{Array.from({ length: N }, (_, i) => { const a = Math.PI * (1 + i / (N - 1)); return <line key={i} x1={100 + 66 * Math.cos(a)} y1={104 + 66 * Math.sin(a)} x2={100 + 92 * Math.cos(a)} y2={104 + 92 * Math.sin(a)} className={f && i / (N - 1) <= f ? 'is-on' : undefined} style={{ ['--i' as string]: i }} />; })}
    <text x="100" y="100" textAnchor="middle">{p50 ? fmtSeconds(p50) : '–'}</text></svg><p className="on-g-t">{p50 ? <><b>giây</b>, trung vị</> : <b>Chưa đo</b>}</p>{p95 ? <p className="on-g-f"><span>95% dưới</span><b>{fmtSeconds(p95)} s</b></p> : null}</>;
}
/** Cột bo tròn trong rãnh; ngày cao nhất được làm nổi, rê chuột xem đủ bốn kết quả. */
function Pills({ days }: { days: NonNullable<Overview['daily_status']> }) {
  const sum = (d: typeof days[number]) => d.COMPLETE + d.PARTIAL + d.NO_EVIDENCE + d.FAILED + d.OTHER, max = Math.max(1, ...days.map(sum)), peak = days.findIndex(d => sum(d) === max);
  const [hi, setHi] = useState<number | null>(null), at = hi ?? peak;
  return <div className={`on-pl${days.length > 7 ? ' is-14' : ''}`} onPointerLeave={() => setHi(null)}>{days.map((d, i) => <button key={d.date} type="button" style={{ ['--i' as string]: i }} className={i === at ? 'is-on' : undefined} onPointerEnter={() => setHi(i)} onFocus={() => setHi(i)} onBlur={() => setHi(null)} aria-label={`${dayLabel(d.date)}: ${sum(d)} lượt, ${d.COMPLETE} đủ bằng chứng`}>
    <span><i style={{ height: sum(d) ? `${12 + sum(d) / max * 88}%` : '0%' }} />{i === at && sum(d) > 0 && <em>{sum(d)} lượt</em>}</span><small>{days.length > 7 ? Number(d.date.slice(8)) : wd(d.date)}</small></button>)}</div>;
}
const wd = (iso: string) => WEEKDAY[(new Date(`${iso}T00:00:00`).getDay() + 6) % 7];
/** Dải bảy ngày ở cột phải: chấm theo số lượt, bấm xem một ngày. */
function Week({ days }: { days: NonNullable<Overview['daily_status']> }) {
  const w = days.slice(-7), [sel, setSel] = useState(6), d = w[sel];
  const sum = d ? d.COMPLETE + d.PARTIAL + d.NO_EVIDENCE + d.FAILED + d.OTHER : 0, t = d?.date.split('-');
  if (!d) return null;
  return <section className="on-wk"><header><h2>Tháng {Number(t[1])}, {t[0]}</h2></header><div style={{ ['--i' as string]: sel }}>{w.map((x, i) => { const n = x.COMPLETE + x.PARTIAL + x.NO_EVIDENCE + x.FAILED + x.OTHER;
    return <button key={x.date} type="button" aria-pressed={i === sel} onClick={() => setSel(i)} aria-label={`${dayLabel(x.date)}: ${n} lượt`}><small>{wd(x.date)}</small><b>{Number(x.date.slice(8))}</b><span>{Array.from({ length: n === 0 ? 0 : n < 5 ? 1 : n < 15 ? 2 : 3 }, (_, k) => <i key={k} />)}</span></button>; })}</div>
    <p>{sum ? <><b>{num(sum)} lượt hỏi</b>, {d.COMPLETE} câu đủ bằng chứng</> : sel === 6 ? 'Hôm nay chưa có lượt hỏi' : 'Không có lượt hỏi'}</p></section>;
}
/** Chủ đề: cỡ bong bóng theo số lượt. */
function Bubbles({ topics, days }: { topics: Overview['topics']; days: number }) {
  const max = Math.max(...topics.map(t => t.count));
  return <div className="on-bb">{topics.map((t, i) => <span key={t.term} className={t.count > max * .95 ? 'is-d' : t.count > max * .72 ? 'is-m' : undefined} style={{ ['--s' as string]: .72 + t.count / max * .28, ['--i' as string]: i }} title={`${t.term}: ${t.count} lượt (${t.previous} lượt ở ${days} ngày trước)`}><b>{t.term}</b><em>{t.count}</em></span>)}</div>;
}
const TL_HUE = (a: string) => /xóa/i.test(a) ? 'pink' : /nạp|tải/i.test(a) ? 'green' : /hỏi/i.test(a) ? 'blue' : /lưu|báo cáo/i.test(a) ? 'orange' : /so sánh|mâu thuẫn|rà|đánh giá/i.test(a) ? 'teal' : 'violet';
function Recent({ n }: { n: number }) {
  const [rows, setRows] = useState<ActivityRow[] | null>(null);
  useEffect(() => { let on = true; getActivityPage(1, PAGE, '').then(r => on && setRows(r.rows)).catch(() => getActivity(PAGE).then(r => on && setRows(r)).catch(() => on && setRows([]))); return () => { on = false; }; }, []);
  if (rows && !rows.length) return <p className="ox-mut">Chưa có thao tác nào.</p>;
  return <ul className="on-rc">{(rows ?? []).slice(0, n).map((r, i) => { const I = actionIcon(r.action);
    return <li key={i} style={{ ['--i' as string]: i }}><span className="lx-tile" style={hue(TL_HUE(r.action))} aria-hidden="true"><I size={17} /></span><span><b>{r.action}</b><small>{r.target && !/^[a-z]{2,4}_[0-9a-f]/.test(r.target) && r.target.length > 1 ? r.target : ago(r.created_at)}</small></span>{r.status >= 400 ? <em className="is-bad">Lỗi</em> : <em>{tfmt.format(serverDate(r.created_at)).slice(0, 5)}</em>}</li>; })}</ul>;
}

// ---------------- Tài khoản mới: chưa có lượt hỏi nào
const STARTERS: Record<string, string> = { contract: 'Hợp đồng này có điều khoản nào bất lợi?', regulation: 'Tóm tắt những điểm chính của quy chế', internal_rules: 'Nghỉ phép phải báo trước mấy ngày?', lecture: 'Giải thích các khái niệm chính trong bài giảng', software_spec: 'Liệt kê các yêu cầu chức năng', report: 'Số liệu nổi bật trong báo cáo là gì?' };
const SHOW = [['Xét điều kiện hồ sơ', ClipboardCheck, 'a'], ['Soát hợp đồng', Scale, 'b'], ['So sánh phiên bản', GitCompareArrows, 'c'], ['Tạo câu hỏi ôn tập', GraduationCap, 'd']] as const;
const GENERIC = ['Tóm tắt những điểm chính trong tài liệu', 'Có những mốc thời gian nào cần nhớ?', 'Ai chịu trách nhiệm việc gì?'];
function First({ docs, has, sources, saved, onGo, onAsk }: { docs: DocumentInfo[]; has: boolean; sources: number; saved: number; onGo: (t: NavigationTab) => void; onAsk: (q: string) => void }) {
  const qs = [...new Set(docs.map(d => STARTERS[d.doc_type ?? '']).filter(Boolean)), ...(docs.length ? GENERIC : [])].slice(0, 3);
  return <>
    <div className="on-r is-2c">
      {has ? <section className="on-t on-have"><header><h2>Kho đã sẵn sàng</h2><button type="button" className="on-sky" onClick={() => onGo('library')}>{sources} tài liệu</button></header><div className={`on-docs is-fan${docs.length < 3 ? ' is-few' : ''}`}>{docs.slice(0, 3).map((d, i) => <button key={String(d.id)} type="button" onClick={() => onGo('library')} title={d.source_file}><span className={`on-cv is-${i % 4}`}><Cover doc={d} type={d.doc_type ?? ''} /></span><b>{docName(d.source_file)}</b></button>)}</div></section>
        : <button type="button" className="on-drop" onClick={() => onGo('library')}><span className="on-fan" aria-hidden="true"><FileIcon name="a.docx" size={66} /><FileIcon name="a.pdf" size={86} /><FileIcon name="a.xlsx" size={66} /></span><b>Thêm tài liệu đầu tiên</b><small>PDF, Word, Excel, ảnh chụp hoặc từ Google Drive</small></button>}
      <section className="on-t on-talk"><header><h2>{qs.length ? 'Thử hỏi' : 'Hỏi là có nguồn'}</h2></header>
        {qs.length ? <div className="on-qs">{qs.map((q, i) => <button key={q} type="button" className={i ? undefined : 'is-1'} onClick={() => onAsk(q)}>{q}<ArrowRight size={16} /></button>)}</div>
          : <div className="on-chat" aria-hidden="true"><em>Nghỉ phép báo trước mấy ngày?</em><span><p>Báo trước ít nhất <b>3 ngày</b> làm việc.</p><i><FileText size={14} />Nội quy, Điều 8, trang 4</i></span><small>Ví dụ minh họa</small></div>}</section>
    </div>
    <div className="on-r is-2"><section className="on-t"><header><h2>Làm được gì với tài liệu</h2><button type="button" className="on-sky" onClick={() => onGo('toolkit')}>Tất cả kỹ năng</button></header><div className="on-sk">{SHOW.map(([n, I, c]) => <button key={n} type="button" onClick={() => onGo('toolkit')}><span className={`is-${c}`}><I size={26} strokeWidth={1.6} /></span><b>{n}</b></button>)}</div></section>
      <div className="on-col"><section className="on-dark"><header><h2>{saved ? 'Đã lưu' : 'Riêng của bạn'}</h2><ShieldCheck size={17} aria-hidden="true" /></header><div className="on-stack"><span><b>{saved ? `${saved} kết quả` : 'Chạy ngay trên máy chủ này'}</b><small>{saved ? 'Từ các kỹ năng đã chạy' : 'Mô hình chạy cục bộ'}</small></span><em><Check size={17} /></em></div></section>
        <section className="on-t on-ghost"><h2>Biểu đồ đầu tiên</h2><small>Hiện sau câu hỏi đầu tiên của bạn</small><div aria-hidden="true">{[38, 56, 44, 72, 60, 92, 78].map((h, i) => <i key={i} style={{ height: `${h}%`, ['--i' as string]: i }} />)}</div></section></div></div></>;
}
/** Ba bước bắt đầu, tick theo dữ liệu thật. */
function Steps({ has, saved, onGo }: { has: boolean; saved: boolean; onGo: (t: NavigationTab) => void }) {
  const list = [['Thêm tài liệu', 'library', has], ['Đặt câu hỏi đầu tiên', 'orchestration', false], ['Chạy một kỹ năng', 'toolkit', saved]] as const, n = list.filter(x => x[2]).length, now = list.findIndex(x => !x[2]);
  return <section className="on-st"><header><h2>Bắt đầu</h2><span>{n} trên 3</span></header><div className="on-tk" aria-hidden="true">{Array.from({ length: 30 }, (_, i) => <i key={i} className={i < n * 10 ? 'is-on' : undefined} style={{ ['--i' as string]: i }} />)}</div>
    <ol>{list.map(([t, tab, ok], i) => <li key={t}><button type="button" className={ok ? 'is-ok' : i === now ? 'is-now' : undefined} onClick={() => onGo(tab)}><em>{ok ? <Check size={16} /> : i + 1}</em><b>{t}</b><ArrowRight size={16} /></button></li>)}</ol></section>;
}

// ---------------- Nhật ký hoạt động có phân trang và lọc
function ActivityLog() {
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const [res, setRes] = useState<{ rows: ActivityRow[]; total: number; pages: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    setBusy(true);
    const t = window.setTimeout(() => {
      getActivityPage(page, PAGE, q)
        // backend cũ chưa có /activity/page: lấy danh sách cũ rồi lọc, chia trang ngay trên trình duyệt
        .catch(async () => {
          const needle = q.trim().toLowerCase();
          const all = (await getActivity(500)).filter(r => !needle || `${r.action} ${r.target}`.toLowerCase().includes(needle));
          return { rows: all.slice((page - 1) * PAGE, page * PAGE), total: all.length, page, size: PAGE, pages: Math.max(1, Math.ceil(all.length / PAGE)) };
        })
        .then(r => { if (live) { setRes(r); setError(''); } }).catch(e => live && setError(e.message)).finally(() => live && setBusy(false));
    }, q ? 250 : 0);
    return () => { live = false; window.clearTimeout(t); };
  }, [page, q]);
  const exportAll = async () => {
    const all = await getActivity(5000);
    download('nhat-ky-hoat-dong.csv', '﻿' + ['Thời điểm,Thao tác,Đối tượng,Kết quả', ...all.map(r => [new Date(r.created_at).toLocaleString('vi-VN'), r.action, r.target, r.status < 400 ? 'Thành công' : `Lỗi ${r.status}`].map(csvCell).join(','))].join('\n'), 'text/csv;charset=utf-8');
  };
  const pages = res?.pages ?? 1;
  return (
    <section className="ox-card ox-logcard">
      <header><h2>Nhật ký hoạt động</h2>
        <span className="ov-logtools">
          <label className="ua-search"><Search size={14} aria-hidden="true" /><input value={q} onChange={e => { setQ(e.target.value); setPage(1); }} placeholder="Lọc theo thao tác, đối tượng" aria-label="Lọc nhật ký" /></label>
          {!!res?.total && <button className="btn btn-ghost is-sm" onClick={exportAll}><Download size={14} />Tải (.csv)</button>}
        </span>
      </header>
      {error && <p className="note is-error">{error}</p>}
      {res && res.total === 0 ? <p className="is-muted">{q ? 'Không có thao tác nào khớp.' : 'Chưa có thao tác nào được ghi. Nhật ký ghi việc nạp/xóa tài liệu, đặt câu hỏi, chạy công cụ phân tích và lưu báo cáo (không ghi nội dung câu hỏi).'}</p> :
        <div className={`tbl tv-table ov-log${busy ? ' is-busy' : ''}`}><table><thead><tr><th>Thời điểm</th><th>Thao tác</th><th>Đối tượng</th><th>Kết quả</th></tr></thead><tbody>
          {(res?.rows ?? []).map((r, i) => { const A = actionIcon(r.action), when = new Date(r.created_at);
            return <tr key={`${r.created_at}-${i}`}><td className="ov-when"><b>{tfmt.format(when)}</b><small>{dfmt.format(when)}</small></td>
              <td><span className="ov-act"><span className="ov-ico is-sm" aria-hidden="true"><A size={13} /></span>{r.action}</span></td><td className="ov-target">{r.target || '—'}</td>
              <td><span className={`ov-dot ${r.status < 400 ? 'is-ok' : 'is-bad'}`}>{r.status < 400 ? 'Thành công' : `Lỗi ${r.status}`}</span></td></tr>; })}
        </tbody></table></div>}
      {res && res.total > 0 && <nav className="ov-pager" aria-label="Phân trang nhật ký">
        <span className="is-muted">{((page - 1) * PAGE + 1).toLocaleString('vi-VN')}–{Math.min(page * PAGE, res.total).toLocaleString('vi-VN')} / {res.total.toLocaleString('vi-VN')} thao tác</span>
        <span className="ov-pages">
          <button className="icon-btn is-sm" disabled={page <= 1 || busy} onClick={() => setPage(page - 1)} aria-label="Trang trước"><ChevronLeft size={15} /></button>
          {pageList(page, pages).map((p, i) => p === 0 ? <span key={`g${i}`} className="ov-gap">…</span> :
            <button key={p} className={`ov-pg${p === page ? ' is-on' : ''}`} aria-current={p === page ? 'page' : undefined} onClick={() => setPage(p)} disabled={busy}>{p}</button>)}
          <button className="icon-btn is-sm" disabled={page >= pages || busy} onClick={() => setPage(page + 1)} aria-label="Trang sau"><ChevronRight size={15} /></button>
        </span>
      </nav>}
    </section>
  );
}

/** Dãy số trang gọn: 1 … 4 5 6 … 20 (0 = dấu ba chấm). */
function pageList(cur: number, total: number): number[] {
  const want = new Set([1, total, cur - 1, cur, cur + 1].filter(p => p >= 1 && p <= total));
  const sorted = [...want].sort((a, b) => a - b);
  return sorted.flatMap((p, i) => (i && p - sorted[i - 1] > 1 ? [0, p] : [p]));
}

/** Bản đồ nhiệt thứ x giờ (một sắc xanh, nhạt = ít, đậm = nhiều); ô 0 để màu nền nhạt nhất. */
function Heatmap({ grid }: { grid: number[][] }) {
  const max = Math.max(1, ...grid.flat());
  const level = (v: number) => (v ? Math.min(HEAT.length - 1, 1 + Math.floor(Math.sqrt(v / max) * (HEAT.length - 1.01))) : 0);
  const peak = grid.flatMap((row, d) => row.map((v, h) => ({ v, d, h }))).sort((a, b) => b.v - a.v)[0];
  return (
    <div className="ov-heat">
      <div className="ov-heat-grid" role="img" aria-label={peak?.v ? `Cao điểm: ${WEEKDAY[peak.d]} lúc ${peak.h} giờ, ${peak.v} lượt` : 'Chưa có lượt nào'}>
        <span />
        {Array.from({ length: 24 }, (_, h) => <span key={h} className="ov-heat-h">{h % 3 === 0 ? h : ''}</span>)}
        {grid.map((row, d) => <React.Fragment key={d}>
          <span className="ov-heat-d">{WEEKDAY[d]}</span>
          {row.map((v, h) => <i key={h} className={`is-l${level(v)}`} title={`${WEEKDAY[d]}, ${h}:00–${h + 1}:00: ${v} lượt`} />)}
        </React.Fragment>)}
      </div>
      <div className="ov-heat-foot">
        <span className="is-muted">{peak?.v ? <>Cao điểm: <b>{WEEKDAY[peak.d]}, {peak.h}–{peak.h + 1} giờ</b> ({peak.v} lượt)</> : 'Chưa có lượt nào.'}</span>
        <span className="ov-heat-scale" aria-hidden="true">ít{HEAT.map((c, k) => <i key={c} className={`is-l${k}`} />)}nhiều</span>
      </div>
    </div>
  );
}
