import React, { useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

/** Chú thích nhỏ khi di chuột hoặc focus bàn phím (thay title= mặc định, hiện ngay và đọc được bằng trình đọc màn hình). */
export function Hint({ tip, children, side = 'top', className = '' }: {
  tip: React.ReactNode; children: React.ReactNode; side?: 'top' | 'bottom'; className?: string;
}) {
  const id = useId();
  const anchor = useRef<HTMLSpanElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState({ left: 8, top: 8 });
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      if (!anchor.current || !bubble.current) return;
      const a = anchor.current.getBoundingClientRect();
      const b = bubble.current.getBoundingClientRect();
      const above = a.top - b.height - 8;
      const below = a.bottom + 8;
      const top = side === 'top' ? (above >= 8 ? above : below) : (below + b.height <= innerHeight - 8 ? below : above);
      setPosition({ left: Math.max(8, Math.min(a.left + (a.width - b.width) / 2, innerWidth - b.width - 8)), top: Math.max(8, Math.min(top, innerHeight - b.height - 8)) });
    };
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => { window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true); };
  }, [open, side, tip]);
  return (
    <span ref={anchor} className={`hint is-${side} ${className}`} tabIndex={0} aria-describedby={open ? id : undefined}
      onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={e => { if (e.key === 'Escape') setOpen(false); }}>
      {children}
      {open && createPortal(<span ref={bubble} role="tooltip" id={id} className="hint-tip hint-portal" style={position}>{tip}</span>, document.body)}
    </span>
  );
}

export const TOKEN_TIP = 'Token là lượng chữ mô hình đọc và viết cho câu này, gồm cả đoạn tài liệu đưa vào. Ít token hơn thì trả lời nhanh hơn, tốn ít máy hơn.';
