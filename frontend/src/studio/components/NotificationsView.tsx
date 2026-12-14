// Trang Thông báo (dựng lại 01/12): việc cần làm tách riêng, hoạt động lặp liền nhau gộp một dòng, lọc theo loại và theo ngày, phân trang.
// Mở trang thì đánh dấu đã đọc ở máy chủ, nhưng dấu "Mới" vẫn giữ trong lần xem này để người dùng thấy cái mới.
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Bell, Building2, Check, ChevronDown, ChevronLeft, ChevronRight, ClipboardCheck, FileText, FileWarning, Lock, MailPlus, RefreshCw, X } from 'lucide-react';
import { NavigationTab, Workspace } from '../types';
import { ActivityRow, answerInvite, getActivity, getNotifications, markNotificationsRead, myInvites, OrgNotification, orgTerms } from '../services/api';
import { useLive } from '../services/live';
import { noteIcon, orgNoteText } from './Header';
import { FileIcon } from './FileIcon';
import { hue } from './library/LibraryParts';
import { serverDate } from '../utils/time';
import '../styles/library-2026.css';
import '../styles/inbox-2026.css';

const SEEN_KEY = 'orchestriq-notif-seen';
const PAGE = 12, GAP = 45 * 60_000; // 45 phút: cùng thao tác liền nhau trong khoảng này gộp làm một
// mã nội bộ (usr_…, src_…) không có nghĩa với người đọc
const RAW_ID = /^(usr|sp|src|inv|shr|dep|rs|rpt|ws|run|req|conv)_[A-Za-z0-9_-]+$/;
const FILE = /\.(pdf|docx?|xlsx?|csv|md|txt|sql|png|jpe?g|pptx?)$/i;

type Item = { id: string; kind: 'org' | 'activity'; title: string; sub?: string; sourceName?: string; conflictCount?: number; go?: NavigationTab; Icon: React.ComponentType<{ size?: number }>; tone: string; at: Date; unread: boolean; bad?: boolean; invite?: string };
type Row = Item & { more: Item[] };
type Filter = 'all' | 'unread' | 'org' | 'activity' | 'bad';

function orgKind(n: OrgNotification): Pick<Item, 'sub' | 'Icon' | 'go' | 'tone'> {
  if (n.kind === 'invite') return { sub: 'Lời mời', Icon: MailPlus, tone: 'violet' };
  if (n.kind === 'doc_watch') return n.payload?.conflicts ? { sub: 'Tài liệu', Icon: FileWarning, go: 'consistency', tone: 'orange' } : { sub: 'Tài liệu', Icon: FileText, go: 'library', tone: 'teal' };
  if (n.kind === 'source_access_revoked') return { sub: 'Tài liệu', Icon: Lock, tone: 'pink' };
  if (/^source_|^drafts_/.test(n.kind)) return { sub: 'Tài liệu', Icon: FileText, go: 'library', tone: 'teal' };
  if (/^request_/.test(n.kind)) return { sub: 'Đơn từ', Icon: ClipboardCheck, go: 'tasks', tone: 'amber' };
  return { sub: 'Tổ chức', Icon: Building2, go: 'organization', tone: 'violet' };
}
const toneOf = (a: string) => /xóa|gỡ/i.test(a) ? 'pink' : /nạp|tải/i.test(a) ? 'green' : /hỏi|trò chuyện/i.test(a) ? 'blue' : /lưu|báo cáo/i.test(a) ? 'orange' : /so sánh|mâu thuẫn|rà|đánh giá|soạn/i.test(a) ? 'teal' : 'slate';
const hm = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit' });
const key = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
const WD = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
function dayName(d: Date) {
  const t = new Date(), y = new Date(t.getTime() - 864e5);
  return key(d) === key(t) ? 'Hôm nay' : key(d) === key(y) ? 'Hôm qua' : `${d.getDay() ? `Thứ ${d.getDay() + 1}` : 'Chủ nhật'}, ${d.getDate()} tháng ${d.getMonth() + 1}`;
}
/** 1 … 4 5 6 … 20 (0 là dấu ba chấm). */
function pages(cur: number, n: number): number[] {
  const s = [...new Set([1, n, cur - 1, cur, cur + 1])].filter(x => x >= 1 && x <= n).sort((a, b) => a - b);
  return s.flatMap((x, i) => (i && x - s[i - 1] > 1 ? [0, x] : [x]));
}

export const NotificationsView: React.FC<{ workspaces: Workspace[]; onGo: (tab: NavigationTab) => void; onOrgChanged?: () => void }> = ({ workspaces, onGo, onOrgChanged }) => {
  const [org, setOrg] = useState<OrgNotification[]>([]);
  const [acts, setActs] = useState<ActivityRow[]>([]);
  const [openInvites, setOpenInvites] = useState<Set<string>>(new Set());
  const [answered, setAnswered] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const [day, setDay] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const top = useRef<HTMLElement>(null);
  const fresh = useRef(new Set<string>()); // mục mới trong lần xem này: giữ dấu "Mới" dù trang tự cập nhật
  // mốc "đã xem" lúc mở trang: giữ để tô dấu mới trong lần xem này
  const [seenAt] = useState(() => { try { return localStorage.getItem(SEEN_KEY) || ''; } catch { return ''; } });

  const load = async (markRead: boolean) => {
    setLoading(true); setError(null);
    try {
      const [n, a, inv] = await Promise.all([getNotifications(), getActivity(400), myInvites().catch(() => [])]);
      n.items.forEach(x => { if (!x.read) fresh.current.add(x.notification_id); });
      setOrg(n.items.map(x => ({ ...x, read: x.read && !fresh.current.has(x.notification_id) }))); setActs(a); setOpenInvites(new Set(inv.map(i => i.invite_id)));
      if (markRead) {
        if (n.unread) await markNotificationsRead('all').catch(() => undefined);
        try { localStorage.setItem(SEEN_KEY, a[0]?.created_at || new Date().toISOString()); } catch { /* chế độ riêng tư */ }
        window.dispatchEvent(new Event('oq-notif-read')); // chuông trên cụm góc phải về 0
      }
    } catch (e: any) { setError(e.message || 'Không tải được thông báo.'); }
    finally { setLoading(false); }
  };
  useEffect(() => { void load(true); }, []);
  useLive(() => { void load(true); });

  const items = useMemo<Item[]>(() => [
    ...org.map(n => ({ id: n.notification_id, kind: 'org' as const, ...orgKind(n), at: serverDate(n.created_at), unread: !n.read, title: orgNoteText(n, orgTerms(workspaces.find(w => w.id === n.space_id))), sourceName: n.kind === 'doc_watch' ? n.payload.source_name : undefined, conflictCount: n.kind === 'doc_watch' ? n.payload.conflicts : undefined, invite: n.kind === 'invite' ? n.payload.invite_id : undefined })),
    ...acts.map((a, i) => ({ id: `a${i}-${a.created_at}`, kind: 'activity' as const, Icon: a.status >= 400 ? AlertTriangle : noteIcon(a.action), tone: a.status >= 400 ? 'pink' : toneOf(a.action), at: serverDate(a.created_at), unread: !!seenAt && a.created_at > seenAt, bad: a.status >= 400, title: a.action, sub: a.target && a.target.length > 1 && !RAW_ID.test(a.target) ? a.target : undefined })),
  ].sort((x, y) => y.at.getTime() - x.at.getTime()), [org, acts, workspaces, seenAt]);

  const waiting = (i: Item) => !!i.invite && openInvites.has(i.invite) && !answered[i.invite];
  const n: Record<Filter, number> = { all: items.length, unread: items.filter(i => i.unread).length, org: items.filter(i => i.kind === 'org').length, activity: items.filter(i => i.kind === 'activity').length, bad: items.filter(i => i.bad).length };
  const shown = items.filter(i => (filter === 'all' || (filter === 'unread' ? i.unread : filter === 'bad' ? i.bad : i.kind === filter)) && (!day || key(i.at) === day));
  // gộp thao tác giống nhau liền kề (nạp nhiều tệp một lúc) thành một dòng mở ra được
  const rows = shown.reduce<Row[]>((acc, it) => {
    const p = acc[acc.length - 1], last = p && (p.more[p.more.length - 1] ?? p);
    if (p && it.kind === 'activity' && p.kind === 'activity' && p.title === it.title && !!p.bad === !!it.bad && p.unread === it.unread && key(p.at) === key(it.at) && last.at.getTime() - it.at.getTime() < GAP) p.more.push(it);
    else acc.push({ ...it, more: [] });
    return acc;
  }, []);
  const total = Math.max(1, Math.ceil(rows.length / PAGE)), cur = Math.min(page, total), part = rows.slice((cur - 1) * PAGE, cur * PAGE);
  const groups = part.reduce<[Date, Row[]][]>((acc, it) => { const g = acc[acc.length - 1]; if (g && key(g[0]) === key(it.at)) g[1].push(it); else acc.push([it.at, [it]]); return acc; }, []);
  const choose = (f: Filter) => { setFilter(f); setPage(1); };
  const goPage = (x: number) => { setPage(x); top.current?.scrollIntoView({ block: 'start', behavior: 'smooth' }); };
  const todo = items.filter(i => waiting(i) || (i.go === 'consistency' && i.unread));
  const week = Array.from({ length: 7 }, (_, i) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - 6 + i); const k = key(d); return { d, k, n: items.filter(x => key(x.at) === k).length }; });
  const peak = Math.max(1, ...week.map(w => w.n));

  const answer = async (invite: string, decision: 'accept' | 'decline') => {
    setBusy(invite);
    try { await answerInvite(invite, decision); setAnswered(a => ({ ...a, [invite]: decision === 'accept' ? 'Đã tham gia' : 'Đã từ chối' })); onOrgChanged?.(); }
    catch (e: any) { setError(e.message || 'Không trả lời được lời mời.'); } finally { setBusy(''); }
  };
  const inviteBtns = (i: Item) => waiting(i) ? <span className="ib-acts"><button type="button" className="ib-b is-main" disabled={busy === i.invite} onClick={() => void answer(i.invite!, 'accept')}>Tham gia</button><button type="button" className="ib-b" disabled={busy === i.invite} onClick={() => void answer(i.invite!, 'decline')}>Từ chối</button></span> : <em className="ib-done"><Check size={15} />{answered[i.invite!] ?? 'Đã xử lý'}</em>;

  return <main className="pg ib"><div className="ib-w">
    <header className="ib-top"><h1>Thông báo</h1><button type="button" className="ib-ic" onClick={() => void load(false)} disabled={loading} aria-label="Làm mới" title="Làm mới"><RefreshCw size={17} className={loading ? 'ib-spin' : undefined} /></button></header>
    {error && <p className="ib-err" role="alert"><span>{error}</span><button type="button" onClick={() => setError(null)} aria-label="Đóng"><X size={16} /></button></p>}
    <div className="ib-g">
      <section className="ib-c" ref={top}>
        <div className="ib-tabs" role="tablist" aria-label="Lọc thông báo">{([['all', 'Tất cả'], ['unread', 'Mới'], ['org', 'Tổ chức, tài liệu'], ['activity', 'Hoạt động'], ['bad', 'Chưa thành công']] as [Filter, string][]).filter(([k]) => k !== 'bad' || n.bad > 0).map(([k, l]) => <button key={k} type="button" role="tab" aria-selected={filter === k} onClick={() => choose(k)}>{l}<i>{n[k]}</i></button>)}</div>
        {day && <p className="ib-day"><span>{dayName(week.find(w => w.k === day)?.d ?? new Date())}</span><button type="button" onClick={() => { setDay(null); setPage(1); }}>Bỏ lọc ngày<X size={15} /></button></p>}
        {loading && !items.length ? <div className="ib-sk" role="status" aria-label="Đang tải thông báo">{[0, 1, 2, 3, 4].map(i => <i key={i} />)}</div>
          : !rows.length ? <div className="ib-none"><span className="lx-tile" style={hue('blue')} aria-hidden="true"><Bell size={30} strokeWidth={1.5} /></span><b>{filter === 'unread' ? 'Bạn đã xem hết' : day ? 'Ngày này không có thông báo' : 'Chưa có thông báo'}</b><p>{filter === 'unread' ? 'Có gì mới sẽ hiện ở đây.' : day ? 'Chọn ngày khác hoặc bỏ lọc ngày.' : 'Lời mời, tài liệu mới và hoạt động của bạn sẽ hiện ở đây.'}</p></div>
            : groups.map(([d, list]) => <section key={key(d)} className="ib-d"><h2>{dayName(d)}</h2><ul>{list.map(it => { const many = it.more.length > 0, all = [it, ...it.more], files = all.filter(x => x.sub && FILE.test(x.sub)), ex = open.has(it.id);
              return <li key={it.id} className={`${it.unread ? 'is-new' : ''}${it.go === 'consistency' ? ' is-warn' : ''}${ex ? ' is-open' : ''}`}>
                <time dateTime={it.at.toISOString()}>{hm.format(it.at)}</time><span className="lx-tile" style={hue(it.tone)} aria-hidden="true"><it.Icon size={18} /></span>
                <div><b>{it.title}{many && <em>{all.length} lần</em>}</b>
                  {!many && it.sub && <small>{FILE.test(it.sub) && <FileIcon name={it.sub} size={18} />}<span title={it.sub}>{it.sub}</span></small>}
                  {many && !ex && files.length > 0 && <small className="is-f">{files.slice(0, 3).map(x => <span key={x.id} title={x.sub}><FileIcon name={x.sub!} size={18} /><u>{x.sub}</u></span>)}{files.length > 3 && <span>và {files.length - 3} tệp khác</span>}</small>}
                  {many && ex && <ol>{all.map(x => <li key={x.id}>{x.sub && FILE.test(x.sub) ? <FileIcon name={x.sub} size={18} /> : <i />}<span title={x.sub}>{x.sub ?? it.title}</span><time>{hm.format(x.at)}</time></li>)}</ol>}
                  {it.invite && inviteBtns(it)}</div>
                {it.unread && <strong>Mới</strong>}
                {many ? <button type="button" className="ib-ic" aria-expanded={ex} aria-label={ex ? 'Thu gọn' : `Xem ${all.length} mục`} onClick={() => setOpen(s => { const x = new Set(s); if (!x.delete(it.id)) x.add(it.id); return x; })}><ChevronDown size={18} /></button>
                  : it.go && <button type="button" className="ib-b" onClick={() => onGo(it.go!)}>{it.go === 'consistency' ? 'Kiểm tra' : 'Mở'}</button>}
              </li>; })}</ul></section>)}
        {rows.length > PAGE && <nav className="ib-pg" aria-label="Trang thông báo"><span>{(cur - 1) * PAGE + 1} đến {Math.min(cur * PAGE, rows.length)} trong {rows.length}</span><div><button type="button" disabled={cur === 1} onClick={() => goPage(cur - 1)} aria-label="Trang trước"><ChevronLeft size={18} /></button>{pages(cur, total).map((x, i) => x ? <button key={x} type="button" aria-current={x === cur ? 'page' : undefined} onClick={() => goPage(x)}>{x}</button> : <i key={`g${i}`}>…</i>)}<button type="button" disabled={cur === total} onClick={() => goPage(cur + 1)} aria-label="Trang sau"><ChevronRight size={18} /></button></div></nav>}
      </section>

      <aside className="ib-r">
        <section className={`ib-todo${todo.length ? '' : ' is-none'}`}><h2>{todo.length ? 'Cần bạn xử lý' : 'Không có việc nào chờ'}</h2>{todo.length ? <ul>{todo.slice(0, 4).map(i => <li key={i.id}>
          {i.sourceName && i.conflictCount ? <div className="ib-todo-copy"><span className="ib-todo-label">Tài liệu mới</span><p className="ib-todo-name">{i.sourceName}</p><p className="ib-todo-detail">{i.conflictCount} cặp câu có thể mâu thuẫn với tài liệu cũ. Kiểm tra để xác nhận.</p></div> : <p>{i.title}</p>}
          {i.invite ? inviteBtns(i) : <button type="button" className="ib-b is-main" onClick={() => onGo(i.go!)}>Kiểm tra</button>}</li>)}</ul> : <p>Lời mời và tài liệu cần kiểm tra sẽ hiện ở đây.</p>}</section>
        <section className="ib-wk"><h2>Bảy ngày qua</h2><div>{week.map((w, i) => <button key={w.k} type="button" aria-pressed={day === w.k} disabled={!w.n} onClick={() => { setDay(day === w.k ? null : w.k); setPage(1); }} aria-label={`${dayName(w.d)}: ${w.n} thông báo`} style={{ ['--i' as string]: i }}><em>{w.n || ''}</em><span><i style={{ height: w.n ? `${12 + w.n / peak * 88}%` : 0 }} /></span><small>{i === 6 ? 'Nay' : WD[w.d.getDay()]}</small></button>)}</div></section>
        <button type="button" className="ib-log" onClick={() => onGo('overview')}>Nhật ký đầy đủ<ChevronRight size={18} /></button>
      </aside>
    </div></div></main>;
};
