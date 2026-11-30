// Kết quả & công việc: trạm làm việc hợp nhất 3 tab — Đã lưu, Cần xem xét, Đơn từ.
// Thông báo vẫn đi qua đầu mối tập trung tại trang Thông báo.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Archive, ArrowUpRight, CheckCircle2, ClipboardList, FilePlus2, FileWarning, GitCompareArrows, ListChecks, RefreshCw, Send, ShieldCheck } from 'lucide-react';
import { getNotifications, libraryQuality, realIssues, listRequests, OrgNotification, OrgRequest } from '../services/api';
import type { NavigationTab } from '../types';
import { hue } from './library/LibraryParts';
import '../styles/results-hub.css';
import '../styles/library-2026.css';
import '../styles/skills-2026.css';
import '../styles/results-2026.css';

export type HubTab = 'saved' | 'review' | 'requests';
type ReviewKind = 'approval' | 'quality' | 'watch';
type Review = {
  id: string;
  kind: ReviewKind;
  title: string;
  detail: string;
  go: NavigationTab;
  action: string;
};

const REVIEW_META: Record<ReviewKind, { label: string; hue: string; Icon: typeof ClipboardList }> = {
  approval: { label: 'Chờ duyệt', hue: 'violet', Icon: ClipboardList },
  quality: { label: 'Tài liệu cần xem', hue: 'orange', Icon: FileWarning },
  watch: { label: 'Tài liệu mới', hue: 'teal', Icon: GitCompareArrows },
};

// thẻ đã có tên tệp và nút hành động, chỉ giữ phần nội dung của thông báo
const tidy = (v: string) => { const t = v.replace(/^Tài liệu mới "[^"]+": /, '').replace(/, mở Kiểm tra mâu thuẫn để xác nhận/, '').trim(); return t.charAt(0).toUpperCase() + t.slice(1); };

export const ResultsHub: React.FC<{
  tab: HubTab;
  onTab: (t: HubTab) => void;
  spaceId?: string;
  onGo: (t: NavigationTab) => void;
  noteText: (n: OrgNotification) => string;
  saved: React.ReactNode;
  requests?: React.ReactNode;
}> = ({ tab, onTab, spaceId, onGo, noteText, saved, requests }) => {
  const [review, setReview] = useState<Review[] | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const noteTextRef = useRef(noteText);
  noteTextRef.current = noteText;
  const reqSeqRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // "Cần xem xét": đơn chờ tôi duyệt, tài liệu có vấn đề chất lượng, thông báo tài liệu mới thay thế/mâu thuẫn chưa đọc
  const loadReview = useCallback(
    (showSpin = false) => {
      const seq = ++reqSeqRef.current;
      setError('');
      if (showSpin) setRefreshing(true);
      Promise.all([
        spaceId ? listRequests(spaceId).catch(() => null) : Promise.resolve(null),
        libraryQuality().catch(() => null),
        getNotifications().catch(() => null),
      ])
        .then(([reqs, q, notes]) => {
          if (!mountedRef.current || seq !== reqSeqRef.current) return;
          const out: Review[] = [];
          (reqs?.to_me ?? [])
            .filter((r: OrgRequest) => r.status === 'PENDING' && r.can_decide)
            .forEach((r) =>
              out.push({
                id: r.request_id,
                kind: 'approval',
                title: `Đơn chờ bạn duyệt: ${r.title}`,
                detail: `${r.requester}${r.days != null ? ` · ${r.days} ngày` : ''}`,
                go: 'results',
                action: 'Mở Đơn từ',
              }),
            );
          (notes?.items ?? [])
            .filter((n) => n.kind === 'doc_watch' && !n.read)
            .forEach((n) =>
              out.push({
                id: n.notification_id,
                kind: 'watch',
                title: `Tài liệu mới "${n.payload.source_name}"`,
                detail: noteTextRef.current(n),
                go: n.payload.conflicts ? 'consistency' : 'compare',
                action: n.payload.conflicts ? 'Kiểm tra mâu thuẫn' : 'So sánh phiên bản',
              }),
            );
          (q?.docs ?? []).forEach((d) =>
            realIssues(q!, d)
              .forEach((i, k) =>
                out.push({
                  id: `${d.source_id}-${k}`,
                  kind: 'quality',
                  title: d.source_name,
                  detail: i.message,
                  go: 'library',
                  action: 'Mở Tài liệu',
                }),
              ),
          );
          (q?.duplicates ?? []).filter((dup) => !dup.numbers_differ).forEach((dup) =>
            out.push({
              id: `dup-${dup.a_id}-${dup.b_id}`,
              kind: 'quality',
              title: `Có thể trùng: ${dup.a} và ${dup.b}`,
              detail: `Độ tương đồng ${Math.round(dup.score * 100)}%`,
              go: 'library',
              action: 'Mở Tài liệu',
            }),
          );
          setReview(out);
        })
        .catch((e) => {
          if (mountedRef.current && seq === reqSeqRef.current) setError(e.message);
        })
        .finally(() => {
          if (mountedRef.current && seq === reqSeqRef.current) setRefreshing(false);
        });
    },
    [spaceId],
  );

  useEffect(() => {
    loadReview(false);
  }, [loadReview]);

  const reviewCounts = useMemo(() => {
    const map: Record<ReviewKind, number> = { approval: 0, quality: 0, watch: 0 };
    (review ?? []).forEach((r) => {
      map[r.kind] += 1;
    });
    return map;
  }, [review]);

  const TABS: { id: HubTab; label: string; hint: string; hue: string; Icon: typeof Archive; count?: number }[] = [
    { id: 'saved', label: 'Đã lưu', hint: 'Kết quả AI của bạn', hue: 'green', Icon: Archive },
    { id: 'review', label: 'Cần xem xét', hint: 'Việc đang chờ bạn', hue: 'orange', Icon: ListChecks, count: review?.length },
    { id: 'requests', label: 'Đơn từ', hint: 'Gửi và duyệt đơn', hue: 'violet', Icon: ClipboardList, count: reviewCounts.approval },
  ];
  const lanes = (['approval', 'watch', 'quality'] as ReviewKind[]).filter((k) => reviewCounts[k] > 0);
  const open = (r: Review) => (r.kind === 'approval' ? onTab('requests') : onGo(r.go));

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
          {error && <p className="note is-error" role="alert">{error}</p>}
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
                <h2>{review === null ? 'Đang kiểm tra kho và đơn từ…' : review.length ? `${review.length} mục cần bạn xem` : 'Không còn việc nào chờ bạn'}</h2>
                <button type="button" className="rz-open" onClick={() => loadReview(true)} disabled={refreshing}><RefreshCw size={16} className={refreshing ? 'is-spinning' : ''} aria-hidden="true" />Tải lại</button>
              </header>
              {review === null ? <div className="rz-skel" aria-hidden="true"><i /><i /><i /></div>
                : review.length === 0 ? (
                  <div className="rz-empty"><span className="rz-ok" aria-hidden="true"><CheckCircle2 size={30} /></span><b>Mọi thứ đã ổn</b>
                    <p>Đơn chờ duyệt, tài liệu trùng hoặc có vấn đề sẽ hiện ở đây.</p>
                    <button type="button" className="rz-open" onClick={() => onGo('library')}>Mở Tài liệu</button></div>
                ) : (
                  <div className="rz-lanes">{lanes.map((k) => {
                    const { label, hue: h, Icon } = REVIEW_META[k];
                    return (
                      <section key={k} aria-label={label}>
                        <header><span className="lx-tile" style={hue(h)} aria-hidden="true"><Icon size={16} /></span><h3>{label}</h3><em>{reviewCounts[k]}</em></header>
                        <ul>{review.filter((r) => r.kind === k).map((r) => (
                          <li key={r.id}><b title={r.title}>{r.title.replace(/^Đơn chờ bạn duyệt: /, '').replace(/^Tài liệu mới "(.+)"$/, '$1')}</b><small>{r.kind === 'watch' ? tidy(r.detail) : r.detail}</small>
                            <button type="button" className="rz-open" onClick={() => open(r)}>{r.action}</button></li>
                        ))}</ul>
                      </section>
                    );
                  })}</div>
                )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
};
