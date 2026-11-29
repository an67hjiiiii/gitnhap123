// Kết quả & công việc: trạm làm việc hợp nhất 3 tab — Đã lưu, Cần xem xét, Đơn từ.
// Thông báo vẫn đi qua đầu mối tập trung tại trang Thông báo.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Archive,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  ClipboardList,
  FilePlus2,
  FileWarning,
  GitCompareArrows,
  Inbox,
  ListChecks,
  RefreshCw,
  Send,
  ShieldCheck,
} from 'lucide-react';
import { getNotifications, libraryQuality, realIssues, listRequests, OrgNotification, OrgRequest } from '../services/api';
import type { NavigationTab } from '../types';
import '../styles/results-hub.css';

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
  quality: { label: 'Chất lượng tài liệu', hue: 'amber', Icon: FileWarning },
  watch: { label: 'Tài liệu mới', hue: 'green', Icon: GitCompareArrows },
};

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
  const [reviewFilter, setReviewFilter] = useState<'' | ReviewKind>('');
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

  const visibleReview = useMemo(() => {
    if (!review) return [];
    return reviewFilter ? review.filter((r) => r.kind === reviewFilter) : review;
  }, [review, reviewFilter]);

  const TABS: { id: HubTab; label: string; Icon: typeof Archive; count?: number }[] = [
    { id: 'saved', label: 'Đã lưu', Icon: Archive },
    { id: 'review', label: 'Cần xem xét', Icon: ListChecks, count: review?.length },
    { id: 'requests', label: 'Đơn từ', Icon: ClipboardList },
  ];

  const reviewKindsPresent = (['approval', 'quality', 'watch'] as ReviewKind[]).filter(
    (k) => reviewCounts[k] > 0,
  );

  return (
    <div className="rh">
      <div className="rh-wrap">
        <header className="rh-hero">
          <div className="rh-hero-copy">
            <h1>Kết quả &amp; công việc</h1>
            <p>
              Mở lại báo cáo AI đã lưu, rà soát cảnh báo tài liệu và xử lý đơn từ trong một nơi duy nhất.
            </p>
          </div>
          <div className="rh-nav-bar">
            <nav className="rh-tabs" role="tablist" aria-label="Kết quả và công việc">
              {TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={tab === t.id}
                  className={tab === t.id ? 'is-on' : ''}
                  onClick={() => onTab(t.id)}
                >
                  <t.Icon size={15} aria-hidden="true" />
                  <span>{t.label}</span>
                  {t.count ? <em>{t.count}</em> : null}
                </button>
              ))}
            </nav>
            <button
              type="button"
              className="rh-notif-link"
              onClick={() => onGo('notifications')}
              title="Mở trung tâm Thông báo tập trung"
            >
              <Bell size={15} aria-hidden="true" />
              <span>Thông báo</span>
            </button>
          </div>
        </header>

        {error && (
          <p className="note is-error rh-alert" role="alert">
            {error}
          </p>
        )}

        {tab === 'saved' && <div className="rh-panel-body">{saved}</div>}

        {tab === 'requests' && (
          <div className="rh-panel-body">
            {requests ?? (
              <section className="rh-sheet rh-org-empty" aria-label="Đơn từ tổ chức">
                <div className="rh-org-empty-top">
                  <span className="rh-empty-badge" aria-hidden="true">
                    <Inbox size={22} />
                  </span>
                  <div>
                    <h2>Đơn từ hoạt động trong không gian tổ chức</h2>
                    <p>
                      Chuyển sang một không gian tổ chức ở góc trên bên phải, hoặc tạo/tham gia tổ chức để gửi và duyệt đơn theo cấp.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn rh-btn-primary"
                    onClick={() => onGo('organization')}
                  >
                    Mở trang Tổ chức
                    <ArrowUpRight size={15} aria-hidden="true" />
                  </button>
                </div>
                <ol className="rh-org-steps">
                  <li>
                    <span className="rh-step-ico" aria-hidden="true">
                      <FilePlus2 size={16} />
                    </span>
                    <div>
                      <b>Tạo đơn nhanh</b>
                      <small>Nghỉ phép, mua sắm, tạm ứng hoặc đề xuất nội bộ.</small>
                    </div>
                  </li>
                  <li>
                    <span className="rh-step-ico" aria-hidden="true">
                      <ShieldCheck size={16} />
                    </span>
                    <div>
                      <b>Đối chiếu nội quy bằng AI</b>
                      <small>Tự gợi ý cấp duyệt và kiểm tra điều kiện từ tài liệu tổ chức.</small>
                    </div>
                  </li>
                  <li>
                    <span className="rh-step-ico" aria-hidden="true">
                      <Send size={16} />
                    </span>
                    <div>
                      <b>Phê duyệt minh bạch</b>
                      <small>Gửi thông báo trực tiếp tới cấp quản lý và lưu lịch sử duyệt.</small>
                    </div>
                  </li>
                </ol>
              </section>
            )}
          </div>
        )}

        {tab === 'review' && (
          <section className="rh-panel-body rh-sheet" aria-label="Cần xem xét">
            <div className="rh-sheet-bar">
              <div className="rh-sheet-summary">
                <h2>Cần xem xét</h2>
                <p>
                  {review === null
                    ? 'Đang kiểm tra đơn chờ duyệt và tình trạng kho tài liệu…'
                    : review.length === 0
                      ? 'Mọi tài liệu và đơn từ đều đang ở trạng thái ổn định.'
                      : `${review.length} mục cần bạn kiểm tra hoặc xử lý.`}
                </p>
              </div>
              <button
                type="button"
                className="rh-subtle-btn"
                onClick={() => loadReview(true)}
                disabled={refreshing}
                aria-label="Tải lại danh sách cần xem xét"
              >
                <RefreshCw size={14} className={refreshing ? 'is-spinning' : ''} aria-hidden="true" />
                <span>Tải lại</span>
              </button>
            </div>

            {review && reviewKindsPresent.length > 1 && (
              <nav className="sav-kinds rh-review-filters" aria-label="Lọc mục cần xem xét">
                <button
                  type="button"
                  className={!reviewFilter ? 'is-on' : ''}
                  aria-pressed={!reviewFilter}
                  onClick={() => setReviewFilter('')}
                >
                  Tất cả <em>{review.length}</em>
                </button>
                {reviewKindsPresent.map((k) => (
                  <button
                    key={k}
                    type="button"
                    className={reviewFilter === k ? 'is-on' : ''}
                    aria-pressed={reviewFilter === k}
                    onClick={() => setReviewFilter(reviewFilter === k ? '' : k)}
                  >
                    {REVIEW_META[k].label} <em>{reviewCounts[k]}</em>
                  </button>
                ))}
              </nav>
            )}

            {review === null ? (
              <ul className="sav-skel rh-skel-pad" aria-hidden="true">
                <li />
                <li />
                <li />
              </ul>
            ) : visibleReview.length === 0 ? (
              <div className="rh-empty-inline">
                <span className="rh-empty-badge is-ok" aria-hidden="true">
                  <CheckCircle2 size={22} />
                </span>
                <h3>Không có mục nào cần xem xét</h3>
                <p>
                  Đơn chờ duyệt, tài liệu nghi trùng lặp hoặc có vấn đề trích xuất sẽ tự động xuất hiện tại đây.
                </p>
                <div className="rh-empty-acts">
                  <button type="button" className="rh-subtle-btn" onClick={() => onTab('saved')}>
                    Xem kết quả đã lưu
                  </button>
                  <button type="button" className="rh-subtle-btn" onClick={() => onGo('library')}>
                    Mở kho Tài liệu
                  </button>
                </div>
              </div>
            ) : (
              <ul className="rh-rows">
                {visibleReview.map((r) => {
                  const meta = REVIEW_META[r.kind];
                  const Icon = meta.Icon;
                  return (
                    <li key={r.id} className={`rh-row is-${r.kind}`} data-hue={meta.hue}>
                      <span className="rh-row-ico" aria-hidden="true">
                        <Icon size={17} />
                      </span>
                      <div className="rh-row-main">
                        <div className="rh-row-head">
                          <b title={r.title}>{r.title}</b>
                          <span className="sav-tag">{meta.label}</span>
                        </div>
                        <small className="rh-row-detail">{r.detail}</small>
                      </div>
                      <button
                        type="button"
                        className="sav-open-btn"
                        onClick={() => (r.kind === 'approval' ? onTab('requests') : onGo(r.go))}
                      >
                        <span>{r.action}</span>
                        <ArrowUpRight size={14} aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        )}
      </div>
    </div>
  );
};
