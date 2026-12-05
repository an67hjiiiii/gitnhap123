// Cảnh văn phòng 3D cho landing: tách file để three.js chỉ tải khi người xem cuộn gần tới.
import { useEffect, useRef, useState } from 'react';
import { Office3DEngine, type ProjectedAgentAnchor } from '../../office3d/scene/Office3DEngine';
import type { AgentId, Studio3DController } from '../../office3d/types';

interface Props {
  onReady: (engine: Studio3DController) => void;
  onFailed: () => void;
  onSelect: (id: AgentId | null) => void;
  speaker: AgentId | null;
  bubble: string;
}

export default function OfficeStage({ onReady, onFailed, onSelect, speaker, bubble }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const bubbleEl = useRef<HTMLDivElement>(null);
  const pos = useRef<ProjectedAgentAnchor[]>([]);
  const who = useRef(speaker);
  const ready = useRef(onReady);
  const [shown, setShown] = useState(false);
  who.current = speaker;
  ready.current = onReady;

  const place = () => {
    const a = pos.current.find(p => p.id === who.current);
    const el = bubbleEl.current;
    if (!el) return;
    el.style.opacity = a && a.visible ? '1' : '0';
    if (!a) return;
    const w = el.parentElement?.clientWidth ?? 0, half = el.offsetWidth / 2 + 12;
    const x = Math.min(Math.max(a.x, half), Math.max(half, w - half));  // bóng thoại không tràn khỏi khung cảnh
    el.style.transform = `translate3d(${Math.round(x)}px, ${Math.round(Math.max(a.y, el.offsetHeight + 60))}px, 0) translate(-50%, -100%) translateY(-46px)`;
  };
  useEffect(place, [speaker, bubble]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    // Lăn chuột trên cảnh phải cuộn trang, không phóng to camera.
    const wheel = (e: WheelEvent) => e.stopPropagation();
    el.addEventListener('wheel', wheel, { capture: true });
    let engine: Office3DEngine | null = null;
    // Nhường toàn bộ nhịp cuộn + đuôi ScrollSmoother trước khi dựng cảnh.
    // Nghe wheel ở capture vì vùng canvas chặn propagation để không zoom camera.
    let timer = 0, id = 0;
    const detach = () => {
      window.removeEventListener('scroll', defer, true);
      window.removeEventListener('wheel', defer, true);
      window.removeEventListener('touchmove', defer, true);
      document.removeEventListener('visibilitychange', defer);
    };
    const start = () => {
      if (document.hidden) return;
      detach();
      try {
        engine = new Office3DEngine(el, {
          noCampus: true,
          onTelemetry: () => {},
          onSelectAgent: onSelect,
          onAnchorsUpdated: next => { pos.current = next; place(); },
          onAnchorsMoved: next => { pos.current = next; place(); },
          onFirstFrame: () => setShown(true),
        });
      } catch { onFailed(); return; }
      engine.setQualityMode('auto');
      ready.current(engine);
    };
    const defer = () => {
      clearTimeout(timer);
      cancelAnimationFrame(id);
      timer = window.setTimeout(() => { id = requestAnimationFrame(start); }, 1300);
    };
    window.addEventListener('scroll', defer, { passive: true, capture: true });
    window.addEventListener('wheel', defer, { passive: true, capture: true });
    window.addEventListener('touchmove', defer, { passive: true, capture: true });
    document.addEventListener('visibilitychange', defer);
    defer();
    return () => { detach(); clearTimeout(timer); cancelAnimationFrame(id); el.removeEventListener('wheel', wheel, { capture: true }); engine?.dispose(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <div className={`od-3d${shown ? ' is-shown' : ''}`}>
    <div ref={box} className="od-3d-canvas"/>
    {bubble && <div ref={bubbleEl} className="od-bubble" role="status">{bubble}</div>}
  </div>;
}
