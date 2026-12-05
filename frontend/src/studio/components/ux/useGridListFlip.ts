// Mẫu #308 (Lucian Labs, MIT License): FLIP chuyển đổi mượt giữa chế độ Lưới và Danh sách.
import { useLayoutEffect, useRef } from 'react';

/**
 * Ghi nhớ vị trí + kích thước của các mục `[data-flip-doc]` trước khi đổi chế độ Lưới/Danh sách,
 * sau đó tạo chuyển động dịch chuyển mượt từ vị trí cũ sang vị trí mới.
 */
export function useGridListFlip(grid: boolean) {
  const containerRef = useRef<HTMLDivElement>(null);
  const rectsRef = useRef<Map<string, DOMRect>>(new Map());
  const prevGridRef = useRef(grid);

  // Chạy trước khi state đổi hoàn tất: bắt snapshot trong event/render hiện tại khi prevGridRef !== grid?
  // Để chính xác nhất, caller gọi captureBeforeFlip() trước khi đổi view, và useLayoutEffect tự chạy FLIP khi grid đổi.
  const captureBeforeFlip = () => {
    const root = containerRef.current;
    if (!root) return;
    const map = new Map<string, DOMRect>();
    root.querySelectorAll<HTMLElement>('[data-flip-doc]').forEach(el => {
      const id = el.dataset.flipDoc;
      if (id) map.set(id, el.getBoundingClientRect());
    });
    rectsRef.current = map;
  };

  useLayoutEffect(() => {
    if (prevGridRef.current === grid) return;
    prevGridRef.current = grid;

    const root = containerRef.current;
    const before = rectsRef.current;
    rectsRef.current = new Map();
    if (!root || before.size === 0) return;

    const reduced =
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ||
      root.closest('.st-app')?.getAttribute('data-motion') === 'reduced';
    if (reduced) return;

    const nodes = root.querySelectorAll<HTMLElement>('[data-flip-doc]');
    let index = 0;
    nodes.forEach(el => {
      const id = el.dataset.flipDoc;
      if (!id) return;
      const a = before.get(id);
      if (!a) return;
      const b = el.getBoundingClientRect();
      if (!b.width || !b.height) return;

      const dx = a.left - b.left;
      const dy = a.top - b.top;
      const sx = a.width / b.width;
      const sy = a.height / b.height;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1 && Math.abs(sx - 1) < 0.02 && Math.abs(sy - 1) < 0.02) {
        return;
      }

      const delay = Math.min(index * 22, 220);
      index += 1;
      if (el.animate) {
        el.animate(
          [
            {
              transformOrigin: '0 0',
              transform: `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px) scale(${sx.toFixed(3)}, ${sy.toFixed(3)})`,
            },
            { transformOrigin: '0 0', transform: 'none' },
          ],
          {
            duration: 500,
            delay,
            easing: 'cubic-bezier(0.3, 1.15, 0.4, 1)',
            fill: 'backwards',
          },
        );
      }

      // Khi chuyển sang Danh sách, làm các cột mô tả hiện dần nhẹ nhàng sau khi ô ổn định
      if (!grid) {
        const meta = el.querySelector<HTMLElement>('.lx-type-w, .lx-n');
        meta?.animate?.(
          [
            { opacity: 0, transform: 'translateX(-8px)' },
            { opacity: 1, transform: 'none' },
          ],
          { duration: 280, delay: delay + 180, fill: 'backwards' },
        );
      }
    });
  }, [grid]);

  return { containerRef, captureBeforeFlip };
}
