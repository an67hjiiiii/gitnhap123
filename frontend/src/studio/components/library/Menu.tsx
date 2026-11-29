// Menu thả dùng cho trang Tài liệu: vẽ ngoài khung cuộn để không bị cắt; phím mũi tên, Home/End, Esc, trả focus về nút.
import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check } from 'lucide-react';

export type MenuItem = { label: string; icon?: React.ReactNode; hint?: React.ReactNode; checked?: boolean; danger?: boolean; disabled?: boolean; onSelect: () => void } | 'sep';

type Props = { label: string; className?: string; title?: string; disabled?: boolean; items: MenuItem[]; align?: 'start' | 'end'; children: React.ReactNode };

export function Menu({ label, className = '', title, disabled, items, align = 'start', children }: Props) {
  const btn = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<React.CSSProperties>({});
  const close = () => { setOpen(false); btn.current?.focus(); };

  useLayoutEffect(() => {
    if (!open || !btn.current || !box.current) return;
    const b = btn.current.getBoundingClientRect(), m = { width: box.current.offsetWidth, height: box.current.offsetHeight };
    const left = align === 'end' ? b.right - m.width : b.left;
    const below = b.bottom + 6 + m.height <= window.innerHeight - 8;
    setPos({ left: Math.max(8, Math.min(left, window.innerWidth - m.width - 8)), top: below ? b.bottom + 6 : Math.max(8, b.top - m.height - 6) });
    (box.current.querySelector<HTMLElement>('[aria-checked="true"]') ?? box.current.querySelector<HTMLElement>('button:not(:disabled)'))?.focus({ preventScroll: true });
  }, [open, align]);

  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { const t = e.target as Node; if (!box.current?.contains(t) && !btn.current?.contains(t)) setOpen(false); };
    const resize = () => setOpen(false);
    document.addEventListener('pointerdown', away, true);
    document.addEventListener('wheel', away, { capture: true, passive: true });
    window.addEventListener('resize', resize);
    return () => { document.removeEventListener('pointerdown', away, true); document.removeEventListener('wheel', away, true); window.removeEventListener('resize', resize); };
  }, [open]);

  const onKey = (e: React.KeyboardEvent) => {
    e.stopPropagation();
    if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); e.nativeEvent.stopImmediatePropagation(); close(); return; }
    const list = [...(box.current?.querySelectorAll<HTMLElement>('button:not(:disabled)') ?? [])];
    const at = list.indexOf(document.activeElement as HTMLElement);
    const to = e.key === 'ArrowDown' ? (at + 1) % list.length : e.key === 'ArrowUp' ? (at - 1 + list.length) % list.length : e.key === 'Home' ? 0 : e.key === 'End' ? list.length - 1 : -1;
    if (to >= 0) { e.preventDefault(); list[to]?.focus(); }
  };
  const radio = items.some(i => i !== 'sep' && i.checked !== undefined);
  return <>
    <button ref={btn} type="button" className={className} title={title} aria-label={label} aria-haspopup="menu" aria-expanded={open} disabled={disabled}
      onClick={() => setOpen(v => !v)}
      onKeyDown={e => { if (e.key === 'ArrowDown' && !open) { e.preventDefault(); e.stopPropagation(); setOpen(true); } }}>{children}</button>
    {open && createPortal(
      <div ref={box} className="dl-menu" role="menu" aria-label={label} style={pos} onKeyDown={onKey}>
        {items.map((i, n) => i === 'sep' ? <i key={n} role="separator" /> :
          <button key={i.label} type="button" role={radio ? 'menuitemradio' : 'menuitem'} aria-checked={radio ? Boolean(i.checked) : undefined} disabled={i.disabled}
            className={i.danger ? 'is-danger' : ''} onClick={() => { close(); i.onSelect(); }}>
            {i.icon}<span>{i.label}</span>{i.hint !== undefined && <em>{i.hint}</em>}{radio && <Check size={16} style={{ opacity: i.checked ? 1 : 0 }} />}
          </button>)}
      </div>, document.querySelector('.st-app') ?? document.body)}
  </>;
}
