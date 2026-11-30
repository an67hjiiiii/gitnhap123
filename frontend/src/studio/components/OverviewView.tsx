// Tổng quan: số liệu sử dụng thật của tài khoản (tài liệu, lượt chạy, token, độ trễ, phản hồi), tình trạng hệ thống
// và nhật ký hoạt động có phân trang. Mọi con số lấy từ dữ liệu đã lưu; chưa có thì hiện "Chưa có"/"Chưa đo", không ước lượng.
// Biểu đồ vẽ bằng SVG (không thêm thư viện): vòng tỉ lệ, vùng xếp lớp theo ngày, bong bóng, bản đồ nhiệt, ô chủ đề.
// Màu: trạng thái dùng bảng trạng thái cố định (luôn kèm nhãn chữ); cách trả lời dùng màu nhóm thứ tự cố định (đã kiểm CVD);
// bản đồ nhiệt một sắc xanh nhạt -> đậm.
// Hiệu năng: số liệu nhớ trong phiên (quay lại trang hiện ngay, tải mới ở nền); trang chỉ vẽ lại khi trường sức khỏe nó dùng đổi.
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity, BarChart3, CalendarDays, ChevronLeft, ChevronRight, Coins, Cpu, Database, Download, FileText, MessageSquare, Network, RefreshCw, Save, Search, ShieldCheck, Sparkles, ThumbsUp, Timer, Trash2, TrendingDown, TrendingUp, Upload, UserCog, Wand2, Zap,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { ActivityRow, getActivity, getActivityPage, getOverview, Overview } from '../services/api';
import { HealthResponse } from '../types';
import { csvCell, download, EmptyState, fmtSeconds } from './analysis/shared';
import { CountUp } from './StudioMotion';
import { FileIcon } from './FileIcon';
import { hue } from './library/LibraryParts';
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

/** Đường cong mượt đi qua mọi điểm và không vọt quá điểm kề (nội suy đơn điệu Fritsch–Carlson): không tạo đỉnh/đáy giả. */
function smoothPath(pts: [number, number][]): string {
  const n = pts.length;
  if (n < 2) return n ? `M${pts[0][0]} ${pts[0][1]}` : '';
  const m: number[] = [], t: number[] = [];
  for (let i = 0; i < n - 1; i++) m.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]));
  t.push(m[0]);
  for (let i = 1; i < n - 1; i++) t.push(m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2);
  t.push(m[n - 2]);
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], q = a * a + b * b;
    if (q > 9) { const k = 3 / Math.sqrt(q); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  let d = `M${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const dx = (pts[i + 1][0] - pts[i][0]) / 3;
    d += `C${(pts[i][0] + dx).toFixed(1)} ${(pts[i][1] + t[i] * dx).toFixed(1)} ${(pts[i + 1][0] - dx).toFixed(1)} ${(pts[i + 1][1] - t[i + 1] * dx).toFixed(1)} ${pts[i + 1][0].toFixed(1)} ${pts[i + 1][1].toFixed(1)}`;
  }
  return d;
}

// Số liệu nhớ trong phiên: quay lại trang Tổng quan hiện ngay bản gần nhất rồi tải mới ở nền.
let cache: { data: Overview; at: number } | null = null;

const OverviewViewImpl: React.FC<{ health?: HealthResponse | null; userName?: string; actions?: React.ReactNode }> = ({ health, actions }) => {
  const [data, setData] = useState<Overview | null>(cache?.data ?? null);
  const [at, setAt] = useState<number | null>(cache?.at ?? null);
  const [range, setRange] = useState<7 | 14>(14);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const live = useRef(true);

  const refresh = async () => {
    setBusy(true); setError(null);
    try { const d = await getOverview(); cache = { data: d, at: Date.now() }; if (live.current) { setData(d); setAt(cache.at); } }
    catch (e: any) { if (live.current) setError(e.message); } finally { if (live.current) setBusy(false); }
  };
  useEffect(() => { live.current = true; void refresh(); return () => { live.current = false; }; }, []);

  const s = data?.runs_by_status || {};
  const fb = data?.feedback;
  const complete = pctNum(s.COMPLETE || 0, data?.runs || 0);
  const helpful = fb ? pctNum(fb.up, fb.up + fb.down) : null;
  const daily = data?.daily || [];
  const last7 = daily.slice(-7).reduce((n, d) => n + d.runs, 0), prev7 = daily.slice(-14, -7).reduce((n, d) => n + d.runs, 0);
  const delta = prev7 ? Math.round(((last7 - prev7) / prev7) * 100) : null;

  const unused = data?.unused_documents.length ?? 0;
  const savedN = data ? Object.values(data.reports).reduce((a, b) => a + b, 0) : 0;

  return (
    <main className="pg tl ox">
      <div className="ox-wrap">
        <header className="ox-head"><h1>Tổng quan</h1>
          {daily.length > 1 && <span className="ox-range"><CalendarDays size={15} aria-hidden="true" />{dayLabel(daily[0].date)} – {dayLabel(daily[daily.length - 1].date)}</span>}
          <button type="button" className="ox-re" onClick={refresh} disabled={busy} title={at ? `Cập nhật lúc ${tfmt.format(at)}` : 'Làm mới'} aria-label="Làm mới">{busy ? <span className="spin is-dark" /> : <RefreshCw size={16} />}</button>
          {at && <span className="sr" aria-live="polite">Cập nhật lúc {tfmt.format(at)}</span>}</header>
        {actions}
        {error && <p className="note is-error" role="alert">{error}</p>}
        {!data ? (busy ? <div className="ox-skel" role="status" aria-label="Đang tải số liệu"><i /><i /><i /></div> : null) : <>
          <div className="ox-kpis">
            <section className="ox-lead" aria-label="Lượt hỏi và phân tích">
              <span className="ox-lead-l">Lượt hỏi và phân tích</span><b><CountUp value={data.runs} /></b>
              <em>{delta == null ? `${last7.toLocaleString('vi-VN')} lượt trong 7 ngày qua` : <>{delta >= 0 ? <TrendingUp size={15} aria-hidden="true" /> : <TrendingDown size={15} aria-hidden="true" />}{delta > 0 ? '+' : ''}{delta}% so với 7 ngày trước</>}</em>
              <LeadArea days={data.daily} /></section>
            <Kpi I={ShieldCheck} tone="green" label="Đủ bằng chứng" value={complete == null ? 'Chưa có' : `${complete}%`} ctx={`${(s.COMPLETE || 0).toLocaleString('vi-VN')} trên ${data.runs.toLocaleString('vi-VN')} lượt`} viz={<Ring value={complete} tone="green" label="Đủ bằng chứng" />} />
            <Kpi I={Timer} tone="amber" label="Thời gian trả lời" value={data.latency_p50_ms != null ? fmtSeconds(data.latency_p50_ms) : 'Chưa đo'} unit={data.latency_p50_ms != null ? 'giây' : undefined}
              ctx={data.latency_p95_ms != null ? `95% lượt dưới ${fmtSeconds(data.latency_p95_ms)} giây` : 'trung vị mỗi lượt'} viz={data.latency_p50_ms != null && data.latency_p95_ms ? <Range p50={data.latency_p50_ms} p95={data.latency_p95_ms} /> : undefined} />
            <Kpi I={Coins} tone="violet" label="Token mỗi lượt" value={data.tokens_avg != null ? data.tokens_avg.toLocaleString('vi-VN') : 'Chưa đo'} ctx={data.tokens_total != null ? `tổng ${data.tokens_total.toLocaleString('vi-VN')}` : 'chưa có số đo'}
              viz={<MiniBars values={(data.by_mode ?? []).filter(m => m.tokens_avg != null).map(m => ({ k: m.mode === 'quick' ? 'Hỏi nhanh' : 'Điều phối', v: m.tokens_avg! }))} label="Token trung bình theo cách trả lời" />} />
            <Kpi I={FileText} tone="blue" label="Kho tài liệu" value={<CountUp value={data.sources} />} unit="tệp" ctx={data.runs && data.sources ? `${data.sources - unused} tệp đã được trích dẫn` : `${data.chunks.toLocaleString('vi-VN')} đoạn`} viz={data.runs ? <Ring value={pctNum(data.sources - unused, data.sources)} tone="blue" label="Tài liệu đã được trích dẫn" /> : undefined} />
            <Kpi I={ThumbsUp} tone="teal" label="Hữu ích" value={helpful == null ? 'Chưa có' : `${helpful}%`} ctx={fb && fb.up + fb.down ? `${fb.up + fb.down} lượt đánh giá` : 'chưa có đánh giá'} viz={<Ring value={helpful} tone="teal" label="Hữu ích" />} />
            <Kpi I={Save} tone="orange" label="Kết quả đã lưu" value={<CountUp value={savedN} />} ctx={`${Object.keys(data.reports).length} loại kết quả`} viz={<MiniBars values={Object.entries(data.reports).sort((a, b) => b[1] - a[1]).slice(0, 7).map(([k, v]) => ({ k: REPORT[k] ?? k, v }))} label="Kết quả theo loại" tone="orange" />} />
          </div>

          {data.runs > 0 ? <>
            <div className="ox-row is-8-4">
              <section className="ox-card">
                <header><h2>Lượt hỏi mỗi ngày</h2>
                  <span className="ox-seg" role="group" aria-label="Khoảng thời gian">{([7, 14] as const).map(r => <button key={r} type="button" aria-pressed={range === r} onClick={() => setRange(r)}>{r} ngày</button>)}</span></header>
                <TrendChart split={!!data.daily_status} days={(data.daily_status ?? daily.map(d => ({ date: d.date, COMPLETE: 0, PARTIAL: 0, NO_EVIDENCE: 0, FAILED: 0, OTHER: d.runs }))).slice(-range)} />
              </section>
              <section className="ox-card"><header><h2>Chất lượng câu trả lời</h2></header>
                <Donut parts={STATUS.map(x => ({ ...x, value: s[x.key] || 0 }))} total={data.runs} /></section>
            </div>
            {data.by_mode && data.heatmap && <div className="ox-row is-6-6">
              <section className="ox-card"><header><h2>So sánh cách trả lời</h2><small>trung bình mỗi lượt ở ô chat</small></header><Compare rows={data.by_mode} /></section>
              <section className="ox-card"><header><h2>Giờ cao điểm</h2><small>theo giờ máy chủ</small></header><Heatmap grid={data.heatmap} /></section>
            </div>}
            <div className="ox-row is-6-6">
              <section className="ox-card"><header><h2>Tài liệu được trích dẫn nhiều</h2><small>{data.cite_window} lượt gần nhất</small></header>
                {data.top_documents.length === 0 ? <p className="ox-mut">Chưa có trích dẫn.</p> : <TopDocs docs={data.top_documents} />}
                <div className="ox-unused"><b>{unused ? `${unused} tài liệu chưa được dùng` : 'Mọi tài liệu đều đã được trích dẫn'}</b>
                  {unused > 0 && <span>{data.unused_documents.slice(0, 2).map(d => <i key={d.source_id} title={d.source_name}>{docName(d.source_name)}</i>)}{unused > 2 && <i title={data.unused_documents.slice(2).map(d => docName(d.source_name)).join(', ')}>+{unused - 2}</i>}</span>}</div></section>
              <section className="ox-card"><header><h2>Chủ đề được hỏi nhiều</h2><small>so với {data.window_days} ngày trước</small></header>
                {data.topics.length === 0 ? <p className="ox-mut">Chưa có câu hỏi nào trong {data.window_days} ngày qua.</p> : <Topics topics={data.topics} days={data.window_days} />}</section>
            </div>
          </> : <EmptyState Icon={BarChart3} title="Chưa có lượt hỏi nào" text="Đặt câu hỏi ở Không gian làm việc; số liệu sẽ hiện ở đây." />}

          <div className="ox-row is-6-6">
            <section className="ox-card"><header><h2>Kết quả đã lưu theo loại</h2><small>{savedN} kết quả</small></header>
              {savedN === 0 ? <p className="ox-mut">Chưa có kết quả nào. Kết quả của mọi kỹ năng tự lưu khi chạy xong.</p> : <Saved rows={data.reports} />}</section>
            <section className="ox-card"><header><h2>Tình trạng hệ thống</h2></header>
              <ul className="ox-sys">
                {([[Cpu, 'blue', 'Mô hình ngôn ngữ', health?.ollama_model || 'Chưa rõ', health ? health.ollama_status === 'CONNECTED' : null], [Database, 'violet', 'Cơ sở dữ liệu', health?.database_type || 'Chưa rõ', health ? true : null], [Network, 'teal', 'Chỉ mục vector', 'Qdrant, nhúng trong backend', null], [FileText, 'orange', 'Kho của bạn', `${data.sources} tài liệu, ${data.chunks.toLocaleString('vi-VN')} đoạn`, null]] as [LucideIcon, string, string, string, boolean | null][]).map(([I, t, l, v, ok]) =>
                  <li key={l}><span className="lx-tile" style={hue(t)} aria-hidden="true"><I size={17} /></span><span><b>{v}</b><small>{l}</small></span>{ok != null && <em className={ok ? 'is-ok' : 'is-bad'}>{ok ? 'Đang chạy' : 'Mất kết nối'}</em>}</li>)}
              </ul></section>
          </div>
          <ActivityLog />
        </>}
      </div>
    </main>
  );
};

// Trang chỉ vẽ lại khi các trường sức khỏe nó hiển thị thay đổi (App làm mới sức khỏe mỗi 15 giây với object mới).
export const OverviewView = React.memo(OverviewViewImpl, (a, b) =>
  a.userName === b.userName && a.actions === b.actions && a.health?.ollama_status === b.health?.ollama_status && a.health?.ollama_model === b.health?.ollama_model && a.health?.database_type === b.health?.database_type);

/** Thẻ chỉ số: sáu thẻ cùng khuôn — nhãn, số lớn, một dòng ngữ cảnh, hình nhỏ ở góc phải dưới. */
function Kpi({ I, tone, label, value, unit, ctx, viz }: { I: LucideIcon; tone: string; label: string; value: React.ReactNode; unit?: string; ctx: string; viz?: React.ReactNode }) {
  return <section className="ox-card ox-kpi" aria-label={label}>
    <span className="ox-kpi-l"><span className="lx-tile" style={hue(tone)} aria-hidden="true"><I size={16} /></span>{label}</span>
    <div className="ox-kpi-v"><b>{value}{unit && <small>{unit}</small>}</b>{viz && <span className="ox-viz">{viz}</span>}</div><p title={ctx}>{ctx}</p>
  </section>;
}
const TONE: Record<string, [string, string]> = { green: ['#6fdba6', '#1c9a5e'], blue: ['#7db4f7', '#1d66c9'], teal: ['#5fdccb', '#0e869c'], orange: ['#ffc07a', '#e2772a'], violet: ['#b3a9f7', '#5b4bd0'] };
function Ring({ value, tone, label }: { value: number | null; tone: string; label: string }) {
  const id = React.useId().replace(/:/g, ''), r = 20, c = 2 * Math.PI * r;
  return <svg width="52" height="52" viewBox="0 0 52 52" role="img" aria-label={`${label}: ${value == null ? 'chưa có' : `${value}%`}`}>
    <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop stopColor={TONE[tone][0]} /><stop offset="1" stopColor={TONE[tone][1]} /></linearGradient></defs>
    <circle cx="26" cy="26" r={r} fill="none" stroke="var(--x-s2)" strokeWidth="8" />
    {!!value && <circle cx="26" cy="26" r={r} fill="none" stroke={`url(#${id})`} strokeWidth="8" strokeLinecap="round" strokeDasharray={`${value / 100 * c} ${c}`} transform="rotate(-90 26 26)" />}</svg>;
}
function Range({ p50, p95 }: { p50: number; p95: number }) {
  const at = 6 + p50 / p95 * 70;
  return <svg width="84" height="52" viewBox="0 0 84 52" role="img" aria-label={`Trung vị ${fmtSeconds(p50)} giây, phân vị 95 ${fmtSeconds(p95)} giây`}>
    <rect x="2" y="27" width="80" height="9" rx="4.5" fill="var(--x-s2)" /><rect x="2" y="27" width={at} height="9" rx="4.5" fill="#f5bf6a" /><circle cx={at} cy="31.5" r="7.5" fill="var(--x-sf)" stroke="#e08c1c" strokeWidth="4" />
    {at < 46 && <text x={at} y="16" textAnchor="middle">50%</text>}<text x="82" y="16" textAnchor="end">95%</text></svg>;
}
function MiniBars({ values, label, tone = 'violet' }: { values: { k: string; v: number }[]; label: string; tone?: string }) {
  const id = React.useId().replace(/:/g, ''), max = Math.max(1, ...values.map(v => v.v)), w = 8, gap = 5;
  if (!values.length) return null;
  return <svg width={values.length * (w + gap) - gap} height="48" role="img" aria-label={`${label}: ${values.map(v => `${v.k} ${v.v}`).join(', ')}`}>
    <defs><linearGradient id={id} x2="0" y2="1"><stop stopColor={TONE[tone][1]} /><stop offset="1" stopColor={TONE[tone][0]} /></linearGradient></defs>
    {values.map((v, i) => { const h = Math.max(6, v.v / max * 46); return <rect key={v.k} x={i * (w + gap)} y={48 - h} width={w} height={h} rx="4" fill={`url(#${id})`}><title>{`${v.k}: ${v.v.toLocaleString('vi-VN')}`}</title></rect>; })}</svg>;
}
/** Vùng trắng trong thẻ xanh: 14 ngày, chấm ở ngày cao nhất. */
function LeadArea({ days }: { days: { date: string; runs: number }[] }) {
  if (days.length < 2) return null;
  const W = 340, H = 120, max = Math.max(1, ...days.map(d => d.runs)), pts = days.map((d, i): [number, number] => [i / (days.length - 1) * W, H - 4 - d.runs / max * (H - 26)]);
  const line = smoothPath(pts), top = pts[days.reduce((b, d, i) => (d.runs > days[b].runs ? i : b), 0)];
  return <svg className="ox-lead-a" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label="Lượt hỏi 14 ngày gần nhất">
    <defs><linearGradient id="oxl" x2="0" y2="1"><stop stopColor="#fff" stopOpacity=".5" /><stop offset="1" stopColor="#fff" stopOpacity=".02" /></linearGradient></defs>
    {[.33, .66].map(f => <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} stroke="#fff" strokeOpacity=".13" vectorEffect="non-scaling-stroke" />)}
    <path d={`${line}L${W} ${H}L0 ${H}Z`} fill="url(#oxl)" /><path d={line} fill="none" stroke="#fff" strokeWidth="2.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    <line x1={top[0]} x2={top[0]} y1={top[1]} y2={H} stroke="#fff" strokeOpacity=".45" strokeDasharray="3 4" vectorEffect="non-scaling-stroke" /></svg>;
}
/** So sánh cách trả lời: hai chế độ của ô chat, cùng thang đo trong từng chỉ số. */
const MODE = [{ key: 'quick', name: 'Hỏi nhanh', I: Zap, tone: 'teal' }, { key: 'orchestrate', name: 'Điều phối', I: Sparkles, tone: 'blue' }] as const;
function Compare({ rows }: { rows: NonNullable<Overview['by_mode']> }) {
  const m = MODE.map(x => ({ ...x, r: rows.find(r => r.mode === x.key) })), all = m.reduce((n, x) => n + (x.r?.runs ?? 0), 0);
  if (!all) return <p className="ox-mut">Chưa có lượt hỏi nào ở ô chat.</p>;
  const line = (I: LucideIcon, label: string, get: (r: NonNullable<Overview['by_mode']>[number]) => number | null, fmt: (v: number) => string, cap?: number) => {
    const v = m.map(x => (x.r?.runs ? get(x.r) : null)), max = cap ?? Math.max(1, ...v.map(n => n ?? 0));
    return <div className="ox-duo-l"><span><I size={16} aria-hidden="true" />{label}</span><div>{m.map((x, i) => <p key={x.key}><span className="sr">{x.name}</span><i><u className={`is-${x.tone}`} style={{ width: `${(v[i] ?? 0) / max * 100}%` }} /></i><b className={v[i] == null ? 'is-none' : undefined}>{v[i] == null ? 'Chưa đo' : fmt(v[i]!)}</b></p>)}</div></div>;
  };
  return <div className="ox-duo">
    <div className="ox-duo-h">{m.map(x => <div key={x.key}><span className="lx-tile" style={hue(x.tone)} aria-hidden="true"><x.I size={20} /></span><span><b>{x.name}</b><small>{(x.r?.runs ?? 0).toLocaleString('vi-VN')} lượt</small></span><em>{Math.round((x.r?.runs ?? 0) / all * 100)}%</em></div>)}</div>
    {line(ShieldCheck, 'Đủ bằng chứng', r => Math.round(r.complete / r.runs * 100), v => `${v}%`, 100)}
    {line(Timer, 'Thời gian', r => r.latency_avg_ms, v => `${fmtSeconds(v)} giây`)}
    {line(Coins, 'Token', r => r.tokens_avg, v => v.toLocaleString('vi-VN'))}</div>;
}
function Saved({ rows }: { rows: Record<string, number> }) {
  const list = Object.entries(rows).sort((a, b) => b[1] - a[1]), max = list[0][1], rest = list.slice(5);
  return <ul className="ox-saved">{list.slice(0, 5).map(([k, n]) => <li key={k}><span>{REPORT[k] ?? k}</span><i><u style={{ width: `${n / max * 100}%` }} /></i><b>{n}</b></li>)}
    {rest.length > 0 && <li className="is-rest" title={rest.map(([k, n]) => `${REPORT[k] ?? k}: ${n}`).join(', ')}><span>{rest.length} loại khác</span><i><u style={{ width: `${rest.reduce((a, x) => a + x[1], 0) / max * 100}%` }} /></i><b>{rest.reduce((a, x) => a + x[1], 0)}</b></li>}</ul>;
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

// ---------------- Biểu đồ
/** Vành khuyên tỉ lệ trạng thái, có khe hở 2px giữa các phần và chú giải đầy đủ (nhãn + số + %). */
function Donut({ parts, total, foot }: { parts: { key: string; label: string; color: string; value: number }[]; total: number; foot?: React.ReactNode }) {
  const [hover, setHover] = useState<string | null>(null);
  const R = 60, W = 22, C = 2 * Math.PI * R, gap = total ? 2 : 0;
  let acc = 0;
  const shown = parts.filter(p => p.value > 0);
  const active = parts.find(p => p.key === hover);
  return (
    <div className="ov-donut">
      <svg viewBox="0 0 160 160" role="img" aria-label={parts.map(p => `${p.label} ${p.value}`).join(', ')}>
        <circle cx="80" cy="80" r={R} fill="none" stroke="var(--ring-track,#e8edf3)" strokeWidth={W} />
        {shown.map(p => {
          const len = (p.value / total) * C;
          const seg = <circle key={p.key} cx="80" cy="80" r={R} fill="none" stroke={p.color} strokeWidth={hover === p.key ? W + 4 : W}
            strokeDasharray={`${Math.max(0, len - (shown.length > 1 ? gap : 0))} ${C}`} strokeDashoffset={-acc} transform="rotate(-90 80 80)"
            onMouseEnter={() => setHover(p.key)} onMouseLeave={() => setHover(null)} style={{ cursor: 'default', transition: 'stroke-width .15s' }}>
            <title>{`${p.label}: ${p.value} (${Math.round((p.value / total) * 100)}%)`}</title></circle>;
          acc += len;
          return seg;
        })}
        <text x="80" y="76" textAnchor="middle" className="ov-donut-n">{active ? active.value.toLocaleString('vi-VN') : `${Math.round((parts[0].value / Math.max(1, total)) * 100)}%`}</text>
        <text x="80" y="96" textAnchor="middle" className="ov-donut-l">{active ? active.label : 'đủ bằng chứng'}</text>
      </svg>
      <ul className="ov-legend">
        {parts.map(p => <li key={p.key} onMouseEnter={() => setHover(p.key)} onMouseLeave={() => setHover(null)} className={hover === p.key ? 'is-on' : ''}>
          <i style={{ background: p.color }} /><span>{p.label}</span><b>{p.value.toLocaleString('vi-VN')}</b><em>{total ? Math.round((p.value / total) * 100) : 0}%</em></li>)}
        {foot && <li className="ov-legend-foot">{foot}</li>}
      </ul>
    </div>
  );
}

/** Đường cong lượt hỏi theo ngày: vùng tô gradient, làm nổi một ngày (mặc định ngày cao nhất) bằng chấm, bóng số và đường gióng.
 *  Rê chuột hoặc dùng phím mũi tên (khi biểu đồ có tiêu điểm) để xem từng ngày; bảng nổi tách số lượt theo kết quả. */
function TrendChart({ days, split }: { days: NonNullable<Overview['daily_status']>; split: boolean }) {
  const [hover, setHover] = useState<number | null>(null);
  const ref = useRef<SVGSVGElement>(null);
  const gid = React.useId().replace(/:/g, '');
  const W = 700, H = 300, L = 34, B = 28, T = 40, R = 18;
  const totals = days.map(d => STATUS.reduce((n, x) => n + d[x.key], 0) + d.OTHER);
  const peak = totals.reduce((best, v, i) => (v > totals[best] ? i : best), 0);
  const nice = Math.max(4, Math.ceil(Math.max(1, ...totals) / 4) * 4);
  const x = (i: number) => L + (i / Math.max(1, days.length - 1)) * (W - L - R);
  const y = (v: number) => T + (1 - v / nice) * (H - T - B);
  const line = useMemo(() => smoothPath(totals.map((v, i) => [x(i), y(v)])), [days]); // eslint-disable-line react-hooks/exhaustive-deps
  const hi = hover ?? peak;
  const onMove = (e: React.PointerEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const px = ((e.clientX - r.left) / r.width) * W;
    setHover(Math.max(0, Math.min(days.length - 1, Math.round(((px - L) / (W - L - R)) * (days.length - 1)))));
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    setHover(h => { const cur = h ?? peak; return e.key === 'Home' ? 0 : e.key === 'End' ? days.length - 1 : Math.max(0, Math.min(days.length - 1, cur + (e.key === 'ArrowRight' ? 1 : -1))); });
  };
  const px = x(hi), py = y(totals[hi]), label = `${totals[hi].toLocaleString('vi-VN')} lượt`;
  const pillW = label.length * 6.6 + 18;
  const d = days[hi];
  const step = days.length > 8 ? 2 : 1;
  return (
    <div className="ov-trend">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} tabIndex={0} role="img" className="ov-trend-svg"
        aria-label={`Lượt hỏi ${days.length} ngày: ${days.map((dd, i) => `${dayLabel(dd.date)} ${totals[i]}`).join(', ')}. Cao nhất ${dayLabel(days[peak].date)}: ${totals[peak]} lượt.`}
        onPointerMove={onMove} onPointerLeave={() => setHover(null)} onKeyDown={onKey} onBlur={() => setHover(null)}>
        <defs>
          <linearGradient id={`g${gid}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity=".28" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 0.5, 1].map(f => <g key={f}><line x1={L} x2={W - R} y1={y(nice * f)} y2={y(nice * f)} className="ov-grid-line" strokeDasharray={f ? '3 4' : undefined} />
          <text x={L - 8} y={y(nice * f) + 4} textAnchor="end" className="ov-axis">{Math.round(nice * f)}</text></g>)}
        <path d={`${line}L${x(days.length - 1)} ${y(0)}L${x(0)} ${y(0)}Z`} fill={`url(#g${gid})`} />
        <path d={line} fill="none" className="ov-trend-line" />
        {days.map((dd, i) => i % step === (days.length - 1) % step && <text key={dd.date} x={x(i)} y={H - 6} textAnchor="middle" className={`ov-axis${i === hi ? ' is-on' : ''}`}>{dayLabel(dd.date)}</text>)}
        <line x1={px} x2={px} y1={py + 6} y2={y(0)} className="ov-guide" />
        <circle cx={px} cy={py} r="5.5" className="ov-trend-dot" />
        <g transform={`translate(${Math.min(Math.max(px - pillW / 2, L), W - R - pillW)} ${Math.max(py - 32, 2)})`}>
          <rect width={pillW} height="22" rx="11" className="ov-pill" />
          <text x={pillW / 2} y="15" textAnchor="middle" className="ov-pill-t">{label}</text>
        </g>
      </svg>
      {hover != null && split && <div className={`ov-tip${hover > days.length / 2 ? ' is-left' : ''}`} style={{ left: `${(px / W) * 100}%` }}>
        <b>{dayLabel(d.date)} · {totals[hi]} lượt</b>
        {STATUS.map(st => <span key={st.key}><i style={{ background: st.color }} />{st.label}<em>{d[st.key]}</em></span>)}
      </div>}
      <p className="ov-trend-foot is-muted">{hover == null ? <>Cao nhất <b>{dayLabel(days[peak].date)}</b> với {totals[peak].toLocaleString('vi-VN')} lượt · tổng {totals.reduce((a2, b2) => a2 + b2, 0).toLocaleString('vi-VN')} lượt trong {days.length} ngày</> : <>Đang xem <b>{dayLabel(d.date)}</b>{split ? ' · rê chuột ra ngoài để về ngày cao nhất' : ''}</>}</p>
    </div>
  );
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

/** Tài liệu trích dẫn nhiều nhất: thanh ngang có thứ hạng (giữ một biểu đồ thanh vì so sánh độ lớn theo tên). */
function TopDocs({ docs }: { docs: Overview['top_documents'] }) {
  const max = Math.max(1, ...docs.map(d => d.citations));
  return <ol className="ov-rank">{docs.map((d, i) => <li key={d.source_id} title={d.source_name}>
    <FileIcon name={d.source_name} size={22} /><span>{docName(d.source_name)}</span><i><u style={{ width: `${(d.citations / max) * 100}%` }} /></i><b>{d.citations}</b></li>)}</ol>;
}

/** Ô chủ đề: diện tích theo số lượt hỏi, đậm nhạt theo số lượt, kèm xu hướng so với kỳ trước. */
function Topics({ topics, days }: { topics: Overview['topics']; days: number }) {
  const max = Math.max(1, ...topics.map(t => t.count));
  return <div className={`ox-topics${topics.length <= 4 ? ' is-few' : ''}`}>{topics.map(t => {
    const up = t.count > t.previous, down = t.count < t.previous, f = t.count / max;
    return <div key={t.term} className={`ox-topic is-${f > .9 ? 3 : f > .75 ? 2 : 1}`} title={`${t.term}: ${t.count} lượt (${t.previous} lượt ở ${days} ngày trước)`}>
      <span>{t.term}</span><b>{t.count}</b><em>{up ? <TrendingUp size={13} /> : down ? <TrendingDown size={13} /> : null}{t.previous === 0 ? 'mới' : `${t.count - t.previous > 0 ? '+' : ''}${t.count - t.previous}`}</em>
    </div>;
  })}</div>;
}

