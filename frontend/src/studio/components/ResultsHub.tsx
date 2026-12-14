// Kết quả & công việc: ba thẻ bìa — Đã lưu, Cần xem xét, Đơn từ.
// "Cần xem xét" tính từ tình trạng thật của kho và đơn đang chờ (máy chủ), không phụ thuộc thông báo đã đọc hay chưa.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Archive, ArrowUpRight, Check, CheckCircle2, ClipboardList, Copy, EyeOff, FilePlus2, FileWarning, GitCompareArrows, ListChecks, RefreshCw, RotateCcw, Scale, Send, ShieldCheck } from 'lucide-react';
import { listRequests, listWorkItems, OrgRequest, setWorkItemState, WorkItem, WorkKind } from '../services/api';
import { useLive } from '../services/live';
import type { NavigationTab } from '../types';
import { hue } from './library/LibraryParts';
import '../styles/results-hub.css';
import '../styles/library-2026.css';
import '../styles/skills-2026.css';
import '../styles/results-2026.css';

export type HubTab = 'saved' | 'review' | 'requests';
type Kind = WorkKind | 'approval';
type Review = { key: string; kind: Kind; title: string; detail: string; item?: WorkItem };

const LANE: Record<Kind, { label: string; hue: string; Icon: typeof ClipboardList; action: string }> = {
  approval: { label: 'Chờ bạn duyệt', hue: 'violet', Icon: ClipboardList, action: 'Mở đơn' },
  replace: { label: 'Bản mới thay bản cũ', hue: 'teal', Icon: GitCompareArrows, action: 'So sánh hai bản' },
  conflict: { label: 'Nghi mâu thuẫn', hue: 'pink', Icon: Scale, action: 'Kiểm tra hai tệp' },
  duplicate: { label: 'Nghi trùng nhau', hue: 'blue', Icon: Copy, action: 'So sánh hai tệp' },
  quality: { label: 'Tài liệu cần xem', hue: 'orange', Icon: FileWarning, action: 'Mở tài liệu' },
};
const ORDER: Kind[] = ['approval', 'replace', 'conflict', 'duplicate', 'quality'];
const FIRST = 6; // số thẻ hiện trước trong một làn
const bare = (v: string) => v.replace(/\.(md|txt|pdf|docx?|xlsx?|csv)\b/gi, '');

export const ResultsHub: React.FC<{
  tab: HubTab;
  onTab: (t: HubTab) => void;
  spaceId?: string;
  onGo: (t: NavigationTab) => void;
  onOpenItem: (item: WorkItem) => void;
  saved: React.ReactNode;
  requests?: React.ReactNode;
}> = ({ tab, onTab, spaceId, onGo, onOpenItem, saved, requests }) => {
  const [review, setReview] = useState<Review[] | null>(null);
  const [handled, setHandled] = useState<(WorkItem & { state: 'done' | 'ignored' })[]>([]);
  const [showHandled, setShowHandled] = useState(false);
  const [more, setMore] = useState<Set<Kind>>(new Set());
  const [busy, setBusy] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const seq = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const load = useCallback((spin = false) => {
    const me = ++seq.current;
    setError('');
    if (spin) setRefreshing(true);
    Promise.all([spaceId ? listRequests(spaceId) : Promise.resolve(null), listWorkItems()]).then(([reqs, work]) => {
      if (!alive.current || me !== seq.current) return;
      const out: Review[] = (reqs?.to_me ?? []).filter((r: OrgRequest) => r.status === 'PENDING' && r.can_decide)
        .map((r) => ({ key: r.request_id, kind: 'approval' as Kind, title: r.title, detail: `${r.requester}${r.days != null ? `, ${r.days} ngày` : ''}` }));
      work.open.forEach((i) => out.push({ key: i.key, kind: i.kind, title: i.title, detail: i.detail, item: i }));
      setReview(out); setHandled(work.handled);
    }).catch((e) => { if (alive.current && me === seq.current) { setError(e.message); setReview((v) => v ?? []); } })
      .finally(() => { if (alive.current && me === seq.current) setRefreshing(false); });
  }, [spaceId]);
  useEffect(() => { load(); }, [load]);
  useLive(load);

  const mark = async (key: string, state: 'done' | 'ignored' | 'open') => {
    setBusy(key); setError('');
    try { await setWorkItemState(key, state); load(); } catch (e: any) { setError(e.message); } finally { setBusy(''); }
  };
  const count = (k: Kind) => (review ?? []).filter((r) => r.kind === k).length;
  const TABS: { id: HubTab; label: string; hint: string; hue: string; Icon: typeof Archive; count?: number }[] = [
    { id: 'saved', label: 'Đã lưu', hint: 'Kết quả AI của bạn', hue: 'green', Icon: Archive },
    { id: 'review', label: 'Cần xem xét', hint: 'Việc đang chờ bạn', hue: 'orange', Icon: ListChecks, count: review?.length },
    { id: 'requests', label: 'Đơn từ', hint: 'Gửi và duyệt đơn', hue: 'violet', Icon: ClipboardList, count: count('approval') },
  ];

  return (
    <div className="rz">
      <div className="rz-wrap">
        <h1 className="rz-h">Kết quả &amp; công việc</h1>
        <nav className="rz-tabs" role="tablist" aria-label="Kết quả và công việc">
          {TABS.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} aria-controls="rz-body" onClick={() => onTab(t.id)}>
              <span className="lx-tile" style={hue(t.hue)} aria-hidden="true"><t.Icon size={18} /></span>
              <span className="rz-tab-t"><b>{t.label}</b><small>{t.hint}</small></span>
              {t.count ? <em aria-label={`${t.count} mục`}>{t.count}</em> : null}
            </button>
          ))}
        </nav>
        <div id="rz-body" className={`rz-folder is-${tab}`} role="tabpanel">
          {error && <p className="note is-error" role="alert">{error} <button type="button" className="rz-link" onClick={() => load(true)}>Thử lại</button></p>}
          {tab === 'saved' && saved}

          {tab === 'requests' && (requests ?? (
            <section className="rz-org" aria-label="Đơn từ tổ chức">
              <h2>Đơn từ dùng trong không gian tổ chức</h2>
              <p>Chọn một tổ chức ở góc trên bên phải, hoặc tạo và tham gia tổ chức để gửi, duyệt đơn.</p>
              <ol>
                {([['Tạo đơn', 'Nghỉ phép, mua sắm, tạm ứng', FilePlus2], ['Đối chiếu nội quy', 'AI gợi ý cấp duyệt và điều kiện', ShieldCheck], ['Duyệt theo cấp', 'Người duyệt nhận thông báo, có lịch sử', Send]] as const).map(([a, b, I], i) => (
                  <li key={a}><span className="lx-tile" style={hue(['blue', 'teal', 'violet'][i])} aria-hidden="true"><I size={18} /></span><b>{a}</b><small>{b}</small></li>
                ))}
              </ol>
              <button type="button" className="rz-cta" onClick={() => onGo('organization')}>Mở trang Tổ chức<ArrowUpRight size={17} /></button>
            </section>
          ))}

          {tab === 'review' && (
            <section className="rz-review" aria-label="Cần xem xét">
              <header>
                <h2>{review === null ? 'Đang kiểm tra kho và đơn từ…' : review.length ? `${review.length} việc cần bạn xem` : 'Không còn việc nào chờ bạn'}</h2>
                <button type="button" className="rz-open" onClick={() => load(true)} disabled={refreshing}><RefreshCw size={16} className={refreshing ? 'is-spinning' : ''} aria-hidden="true" />Tải lại</button>
              </header>
              {review === null ? <div className="rz-skel" aria-hidden="true"><i /><i /><i /></div>
                : review.length === 0 && !error ? (
                  <div className="rz-empty"><span className="rz-ok" aria-hidden="true"><CheckCircle2 size={30} /></span><b>Mọi thứ đã ổn</b>
                    <p>Đơn chờ duyệt, văn bản thay thế, tài liệu trùng hoặc nghi mâu thuẫn sẽ hiện ở đây.</p>
                    <button type="button" className="rz-open" onClick={() => onGo('library')}>Mở Tài liệu</button></div>
                ) : (
                  <div className="rz-lanes">{ORDER.filter((k) => count(k) > 0).map((k) => {
                    const { label, hue: h, Icon, action } = LANE[k];
                    const list = review.filter((r) => r.kind === k), shown = more.has(k) ? list : list.slice(0, FIRST);
                    return (
                      <section key={k} aria-label={label}>
                        <header><span className="lx-tile" style={hue(h)} aria-hidden="true"><Icon size={16} /></span><h3>{label}</h3><em>{list.length}</em></header>
                        <ul>{shown.map((r) => (
                          <li key={r.key}><b title={r.title}>{bare(r.title)}</b><small>{bare(r.detail)}</small>
                            <span className="rz-item-acts"><button type="button" className="rz-open" onClick={() => (r.item ? onOpenItem(r.item) : onTab('requests'))}>{action}</button>
                              {r.item && <><button type="button" className="rz-ic" disabled={busy === r.key} title="Đã xử lý" aria-label={`Đã xử lý: ${r.title}`} onClick={() => mark(r.key, 'done')}><Check size={18} /></button>
                                <button type="button" className="rz-ic" disabled={busy === r.key} title="Bỏ qua" aria-label={`Bỏ qua: ${r.title}`} onClick={() => mark(r.key, 'ignored')}><EyeOff size={17} /></button></>}</span></li>
                        ))}</ul>
                        {list.length > FIRST && !more.has(k) && <button type="button" className="rz-link rz-more" onClick={() => setMore((m) => new Set(m).add(k))}>Hiện thêm {list.length - FIRST} việc</button>}
                      </section>
                    );
                  })}</div>
                )}
              {handled.length > 0 && <div className="rz-done">
                <button type="button" className="rz-link" aria-expanded={showHandled} onClick={() => setShowHandled((v) => !v)}>{showHandled ? 'Ẩn' : 'Xem'} {handled.length} việc đã xử lý hoặc bỏ qua</button>
                {showHandled && <ul>{handled.map((i) => <li key={i.key}><span><b>{bare(i.title)}</b><small>{i.state === 'done' ? 'Đã xử lý' : 'Đã bỏ qua'}, {bare(i.detail).charAt(0).toLowerCase() + bare(i.detail).slice(1)}</small></span>
                  <button type="button" className="rz-open" disabled={busy === i.key} onClick={() => mark(i.key, 'open')}><RotateCcw size={15} />Đưa lại</button></li>)}</ul>}
              </div>}
            </section>
          )}
        </div>
      </div>
    </div>
  );
};
