// Mẫu #070 (Lucian Labs, MIT License): Thông báo Toast xếp lớp tương tác (xòe khi rê chuột, vuốt ngang để đóng).
// Tiếng Việt 100%, đồng bộ màu #1d66c9 + Be Vietnam Pro, đặt ở góc trên phải để không đè Robot C27 và pill Hoàn tác.
import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import '../../styles/ux-widgets.css';

export type ToastKind = 'ok' | 'err' | 'info' | 'wait';

export interface ToastInput {
  kind: ToastKind;
  title: string;
  detail?: string;
  durationMs?: number;
  actions?: { label: string; onClick: () => void }[];
}

interface ToastItem extends ToastInput {
  id: number;
  leftMs: number;
  totalMs: number;
  leaving?: 'side' | 'fade';
  dir?: number;
}

const DEFAULT_DUR = 4500;
const KIND_COLOR: Record<ToastKind, string> = {
  ok: 'var(--uxw-mint, #15803d)',
  err: 'var(--uxw-danger, #dc2626)',
  info: 'var(--uxw-accent, #1d66c9)',
  wait: 'var(--uxw-warn, #d97706)',
};

let seq = 0;
let list: ToastItem[] = [];
const listeners = new Set<() => void>();
const notify = () => listeners.forEach(fn => fn());

export const studioToast = {
  push(input: ToastInput): number {
    const id = ++seq;
    const totalMs = input.kind === 'wait' ? Infinity : (input.durationMs ?? DEFAULT_DUR);
    list = [{ ...input, id, leftMs: totalMs, totalMs }, ...list].slice(0, 6);
    notify();
    return id;
  },
  success(title: string, detail?: string) {
    return this.push({ kind: 'ok', title, detail });
  },
  error(title: string, detail?: string) {
    return this.push({ kind: 'err', title, detail, durationMs: 6000 });
  },
  info(title: string, detail?: string) {
    return this.push({ kind: 'info', title, detail });
  },
  dismiss(id: number, dir?: number) {
    const idx = list.findIndex(t => t.id === id);
    if (idx < 0 || list[idx].leaving) return;
    list = list.map(t => (t.id === id ? { ...t, leaving: dir ? 'side' : 'fade', dir } : t));
    notify();
    window.setTimeout(() => {
      list = list.filter(t => t.id !== id);
      notify();
    }, 360);
  },
};

function ToastIcon({ kind }: { kind: ToastKind }) {
  if (kind === 'wait') return <i aria-hidden="true" />;
  if (kind === 'ok') {
    return (
      <svg viewBox="0 0 18 18" aria-hidden="true">
        <path d="M4 9.4l3.2 3.2L14 5.6" />
      </svg>
    );
  }
  if (kind === 'err') {
    return (
      <svg viewBox="0 0 18 18" aria-hidden="true">
        <path d="M9 5v5M9 13h.01" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 18 18" aria-hidden="true">
      <path d="M3.5 4.5h11v7h-6l-3 2.5v-2.5h-2z" />
    </svg>
  );
}

export const StudioToastStack: React.FC = () => {
  const [, setTick] = useState(0);
  const [open, setOpen] = useState(false);
  const zoneRef = useRef<HTMLDivElement>(null);
  const itemRefs = useRef<Record<number, HTMLDivElement | null>>({});
  const dragRef = useRef<{ id: number; startX: number; dx: number } | null>(null);
  const openRef = useRef(false);
  openRef.current = open;

  useEffect(() => {
    const sync = () => setTick(n => n + 1);
    listeners.add(sync);
    return () => {
      listeners.delete(sync);
    };
  }, []);

  // Vòng lặp đếm ngược cho toast đứng đầu; tạm dừng khi người dùng rê chuột/mở danh sách
  useEffect(() => {
    let raf = 0;
    let last = performance.now();
    const step = (now: number) => {
      const dt = Math.min(100, now - last);
      last = now;
      if (!openRef.current && list.length > 0) {
        const head = list[0];
        if (head && !head.leaving && Number.isFinite(head.leftMs)) {
          head.leftMs -= dt;
          const el = itemRefs.current[head.id];
          if (el) {
            el.style.setProperty('--left', Math.max(0, head.leftMs / head.totalMs).toFixed(3));
          }
          if (head.leftMs <= 0) {
            studioToast.dismiss(head.id);
          }
        }
      }
      if (list.length > 0) raf = requestAnimationFrame(step);
    };
    if (list.length > 0) raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [list.length]);

  const activeItems = list.filter(t => !t.leaving);
  let accY = 0;

  if (typeof document === 'undefined') return null;

  return createPortal(
    <div
      ref={zoneRef}
      className={`ux-toast-zone${list.length ? ' is-has' : ''}`}
      role="region"
      aria-label="Thông báo hệ thống"
      onPointerEnter={e => {
        if (e.pointerType === 'mouse' && activeItems.length > 0) setOpen(true);
      }}
      onPointerLeave={e => {
        if (e.pointerType === 'mouse' && !zoneRef.current?.contains(document.activeElement)) setOpen(false);
      }}
      onFocus={() => activeItems.length > 0 && setOpen(true)}
      onBlur={e => {
        if (!zoneRef.current?.contains(e.relatedTarget as Node | null)) setOpen(false);
      }}
    >
      {list.map((t, idx) => {
        const el = itemRefs.current[t.id];
        const h = el?.offsetHeight || 64;
        const y = open ? accY : idx * 11;
        if (open && !t.leaving) accY += h + 8;
        const scale = open ? 1 : Number(Math.max(0.84, 1 - idx * 0.06).toFixed(2));
        const opacity = t.leaving ? 0 : open ? 1 : idx > 2 ? 0 : 1;

        return (
          <div
            key={t.id}
            ref={node => {
              itemRefs.current[t.id] = node;
            }}
            className={`ux-toast-item${!open && idx > 0 ? ' back' : ''}${t.leaving ? ' leave' : ''}${t.leaving === 'side' ? ' side' : ''}`}
            role={t.kind === 'err' ? 'alert' : 'status'}
            style={
              {
                '--c': KIND_COLOR[t.kind],
                '--y': `${y}px`,
                '--s': scale,
                '--o': opacity,
                '--dir': t.dir ?? 1,
                zIndex: 50 - idx,
              } as React.CSSProperties
            }
            onPointerDown={e => {
              if ((e.target as HTMLElement).closest('button')) return;
              dragRef.current = { id: t.id, startX: e.clientX, dx: 0 };
              (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
              e.currentTarget.classList.add('drag');
            }}
            onPointerMove={e => {
              const d = dragRef.current;
              if (!d || d.id !== t.id) return;
              d.dx = e.clientX - d.startX;
              e.currentTarget.style.setProperty('--dx', `${d.dx}px`);
              e.currentTarget.style.setProperty('--o', String(Math.max(0.2, 1 - Math.abs(d.dx) / 240)));
            }}
            onPointerUp={e => {
              const d = dragRef.current;
              if (!d || d.id !== t.id) return;
              dragRef.current = null;
              e.currentTarget.classList.remove('drag');
              if (Math.abs(d.dx) > 85) {
                studioToast.dismiss(t.id, d.dx > 0 ? 1 : -1);
              } else {
                e.currentTarget.style.setProperty('--dx', '0px');
                e.currentTarget.style.setProperty('--o', String(opacity));
              }
            }}
            onPointerCancel={e => {
              dragRef.current = null;
              e.currentTarget.classList.remove('drag');
              e.currentTarget.style.setProperty('--dx', '0px');
            }}
          >
            <span className="ux-toast-ic" aria-hidden="true">
              <ToastIcon kind={t.kind} />
            </span>
            <span className="ux-toast-tx">
              <b>{t.title}</b>
              {t.detail && <small title={t.detail}>{t.detail}</small>}
              {t.actions && <span className="ux-toast-acts">{t.actions.map(a => <button key={a.label} type="button" onClick={() => { studioToast.dismiss(t.id); a.onClick(); }}>{a.label}</button>)}</span>}
            </span>
            <button
              type="button"
              className="ux-toast-x"
              aria-label="Đóng thông báo"
              onClick={() => studioToast.dismiss(t.id)}
            >
              <svg viewBox="0 0 14 14" aria-hidden="true">
                <path d="M3.5 3.5l7 7M10.5 3.5l-7 7" />
              </svg>
            </button>
            {Number.isFinite(t.totalMs) && <span className="ux-toast-bar" aria-hidden="true" />}
          </div>
        );
      })}
    </div>,
    document.body,
  );
};
