// Mẫu #470 (Lucian Labs, MIT License) chuyển sang React/TypeScript, tiếng Việt 100%, màu #1d66c9 & Be Vietnam Pro.
// Nối vào API xóa tài liệu thật: chỉ gọi onCommitDelete sau khi hết 5 giây đếm ngược mà người dùng không bấm Hoàn tác.
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import '../styles/document-widgets.css';

const UNDO_LIFE_MS = 5000;
const RING_CIRCUMFERENCE = 2 * Math.PI * 10;

export type UndoTarget = { id: number | string; name: string };

interface DeleteIconButtonProps {
  label: string;
  title?: string;
  disabled?: boolean;
  className?: string;
  onClick: (e: React.MouseEvent<HTMLButtonElement>) => void;
}

export const DeleteIconButton: React.FC<DeleteIconButtonProps> = ({
  label,
  title = 'Xóa tài liệu',
  disabled = false,
  className = '',
  onClick,
}) => (
  <button
    type="button"
    className={`dw-del-btn${className ? ` ${className}` : ''}`}
    disabled={disabled}
    aria-label={label}
    title={title}
    onClick={onClick}
  >
    <svg viewBox="0 0 18 18" aria-hidden="true">
      <path className="dw-lid" d="M2.5 4.5h13M7 4.5V3a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.5" />
      <path d="M4 6.5l.8 8.2a1.5 1.5 0 0 0 1.5 1.3h5.4a1.5 1.5 0 0 0 1.5-1.3L14 6.5M7.5 9v4M10.5 9v4" />
    </svg>
  </button>
);

export function useUndoDelete<T extends number | string = number>(onCommitDelete?: (docId: T) => Promise<void>) {
  const [pending, setPending] = useState<UndoTarget | null>(null);
  const [restoredId, setRestoredId] = useState<number | string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(5);
  const [dashArray, setDashArray] = useState(`${RING_CIRCUMFERENCE.toFixed(2)} ${RING_CIRCUMFERENCE.toFixed(2)}`);
  const [liveText, setLiveText] = useState('');

  const slotRef = useRef<{ doc: UndoTarget; left: number; last: number; paused: boolean } | null>(null);
  const rafRef = useRef<number>(0);
  const restoreTimerRef = useRef<number>(0);
  const undoBtnRef = useRef<HTMLButtonElement>(null);
  const commitFnRef = useRef(onCommitDelete);
  commitFnRef.current = onCommitDelete;

  const stopLoop = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = 0;
    }
  }, []);

  const commitNow = useCallback(() => {
    const cur = slotRef.current;
    if (!cur) return;
    slotRef.current = null;
    stopLoop();
    setPending(null);
    void commitFnRef.current?.(cur.doc.id as T);
  }, [stopLoop]);

  const startLoop = useCallback(() => {
    stopLoop();
    const tick = (now: number) => {
      rafRef.current = 0;
      const cur = slotRef.current;
      if (!cur) return;
      if (!cur.paused) {
        cur.left -= Math.min(100, Math.max(0, now - cur.last));
      }
      cur.last = now;
      const fraction = Math.max(0, cur.left / UNDO_LIFE_MS);
      setDashArray(`${(RING_CIRCUMFERENCE * fraction).toFixed(2)} ${RING_CIRCUMFERENCE.toFixed(2)}`);
      setSecondsLeft(Math.max(1, Math.ceil(cur.left / 1000)));
      if (cur.left <= 0) {
        commitNow();
        return;
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  }, [commitNow, stopLoop]);

  const requestDelete = useCallback(
    (doc: UndoTarget, fromKeyboard = false) => {
      if (!commitFnRef.current) return;
      // Chỉ giữ 1 mục chờ hoàn tác tại một thời điểm: nếu đang xóa mục trước thì chốt xóa ngay.
      if (slotRef.current) {
        if (slotRef.current.doc.id === doc.id) return;
        commitNow();
      }
      window.clearTimeout(restoreTimerRef.current);
      setRestoredId(null);
      slotRef.current = {
        doc,
        left: UNDO_LIFE_MS,
        last: performance.now(),
        paused: false,
      };
      setPending(doc);
      setSecondsLeft(5);
      setDashArray(`${RING_CIRCUMFERENCE.toFixed(2)} ${RING_CIRCUMFERENCE.toFixed(2)}`);
      setLiveText(`Đã xóa "${doc.name}". Bạn có 5 giây để hoàn tác.`);
      startLoop();
      if (fromKeyboard) {
        window.setTimeout(() => undoBtnRef.current?.focus(), 20);
      }
    },
    [commitNow, startLoop],
  );

  const handleUndo = useCallback(() => {
    const cur = slotRef.current;
    if (!cur) return;
    slotRef.current = null;
    stopLoop();
    setPending(null);
    setRestoredId(cur.doc.id);
    setLiveText(`Đã khôi phục "${cur.doc.name}".`);
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    window.clearTimeout(restoreTimerRef.current);
    restoreTimerRef.current = window.setTimeout(() => setRestoredId(null), reduced ? 0 : 800);
  }, [stopLoop]);

  // Nếu người dùng rời trang trước khi hết 5 giây thì thực thi lệnh xóa đang chờ để không mất thao tác.
  useEffect(() => {
    return () => {
      stopLoop();
      window.clearTimeout(restoreTimerRef.current);
      if (slotRef.current) {
        const id = slotRef.current.doc.id as T;
        slotRef.current = null;
        void commitFnRef.current?.(id);
      }
    };
  }, [stopLoop]);

  const setPaused = (paused: boolean) => {
    if (slotRef.current) {
      slotRef.current.paused = paused;
      if (!paused) slotRef.current.last = performance.now();
    }
  };

  const undoPill = (
    <>
      <p className="dw-sr" role="status" aria-live="polite">
        {liveText}
      </p>
      {typeof document !== 'undefined' &&
        createPortal(
          <button
            ref={undoBtnRef}
            type="button"
            className={`dw-undo-pill${pending ? ' is-on' : ''}`}
            tabIndex={pending ? 0 : -1}
            aria-hidden={!pending}
            onClick={handleUndo}
            onPointerEnter={() => setPaused(true)}
            onPointerLeave={() => setPaused(false)}
            onFocus={() => setPaused(true)}
            onBlur={() => setPaused(false)}
          >
            <span className="dw-undo-rg" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <circle className="bg" cx="12" cy="12" r="10" />
                <circle className="fg" cx="12" cy="12" r="10" style={{ strokeDasharray: dashArray }} />
              </svg>
              <b>{secondsLeft}</b>
            </span>
            <span>Hoàn tác</span>
            {pending && <span className="dw-undo-name">{pending.name}</span>}
            <svg className="dw-undo-ar" viewBox="0 0 16 16" aria-hidden="true">
              <path d="M4.5 3.5 2 6l2.5 2.5" />
              <path d="M2.5 6h7a4 4 0 0 1 0 8H7" />
            </svg>
          </button>,
          document.body,
        )}
    </>
  );

  return {
    pendingId: pending?.id ?? null,
    restoredId,
    isPending: (docId?: number | string) => docId != null && pending?.id === docId,
    requestDelete,
    undoPill,
  };
}
