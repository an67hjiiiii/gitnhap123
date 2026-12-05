// Mẫu #127 (Lucian Labs, MIT License): Thẻ rà soát thay đổi (Chấp nhận / Giữ bản cũ) thu gọn mượt phần bị loại.
// Tiếng Việt 100%, đồng bộ màu #1d66c9 + #15803d + #dc2626 + Be Vietnam Pro.
import React, { useState } from 'react';
import { Check, RotateCcw, X } from 'lucide-react';
import '../../styles/ux-widgets.css';

export type DiffDecision = 'pending' | 'accepted' | 'rejected';

interface DiffHunkReviewProps {
  title: string;
  subtitle?: string;
  oldText: string;
  newText: string;
  acceptLabel?: string;
  rejectLabel?: string;
  decision?: DiffDecision;
  onDecisionChange?: (next: DiffDecision) => void;
  onAccept?: () => void;
  onReject?: () => void;
}

export const DiffHunkReview: React.FC<DiffHunkReviewProps> = ({
  title,
  subtitle,
  oldText,
  newText,
  acceptLabel = 'Chấp nhận bản mới',
  rejectLabel = 'Giữ bản cũ',
  decision,
  onDecisionChange,
  onAccept,
  onReject,
}) => {
  const [innerDecision, setInnerDecision] = useState<DiffDecision>('pending');
  const current = decision ?? innerDecision;

  const setChoice = (next: DiffDecision) => {
    if (decision === undefined) setInnerDecision(next);
    onDecisionChange?.(next);
  };

  const badgeText =
    current === 'accepted' ? 'Đã chọn bản mới' : current === 'rejected' ? 'Đã giữ bản cũ' : 'Chờ rà soát';

  return (
    <article className={`ux-diff${current !== 'pending' ? ` is-${current}` : ''}`}>
      <header className="ux-diff-head">
        <span>
          {title}
          {subtitle ? ` · ${subtitle}` : ''}
        </span>
        <span className="ux-diff-badge">{badgeText}</span>
      </header>

      <div className={`ux-diff-line${current === 'accepted' ? ' is-hidden' : ''}`}>
        <div>
          <div className="ux-diff-box ux-diff-minus">− {oldText || '(Không có nội dung ở bản cũ)'}</div>
        </div>
      </div>

      <div className={`ux-diff-line${current === 'rejected' ? ' is-hidden' : ''}`}>
        <div>
          <div className="ux-diff-box ux-diff-plus">+ {newText || '(Không có nội dung ở bản mới)'}</div>
        </div>
      </div>

      <div className="ux-diff-acts">
        {current === 'pending' ? (
          <>
            <button
              type="button"
              className="ux-diff-btn is-primary"
              aria-pressed="false"
              onClick={() => {
                setChoice('accepted');
                onAccept?.();
              }}
            >
              <Check size={14} aria-hidden="true" />
              {acceptLabel}
            </button>
            <button
              type="button"
              className="ux-diff-btn"
              aria-pressed="false"
              onClick={() => {
                setChoice('rejected');
                onReject?.();
              }}
            >
              <X size={14} aria-hidden="true" />
              {rejectLabel}
            </button>
          </>
        ) : (
          <button
            type="button"
            className="ux-diff-btn"
            onClick={() => setChoice('pending')}
          >
            <RotateCcw size={13} aria-hidden="true" />
            Xem lại
          </button>
        )}
      </div>
    </article>
  );
};
