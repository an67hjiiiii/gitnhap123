// Trang chữ lớn và trang 11 Agent. Trang chữ: ba câu, mỗi câu một chuyển động nói đúng nghĩa của nó.
// Trang Agent: C27 đóng kín, cuộn thì tách ra, 11 Agent hiện; rê vào ai thì người đó sáng và tự giới thiệu. Hình dựng bằng Blender (xray.py).
import { useEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { FrameStrip } from './frames';
import { sfx } from './sound';

/** x, y: tâm mặt từng Agent trên khung cuối (tỉ lệ theo ảnh 1760×1100). */
export const TEAM = [
  { id: 'orchestrator', name: 'Điều phối', say: 'Nghe câu hỏi, chia việc, kiểm lại kế hoạch.', c: '#d97706', x: 0.532, y: 0.222, core: true },
  { id: 'rag', name: 'Tìm tài liệu', say: 'Lục kho, rút đúng đoạn cần đọc.', c: '#0891b2', x: 0.494, y: 0.425, core: true },
  { id: 'analyst', name: 'Phân tích số liệu', say: 'Đọc bảng, tính và so các con số.', c: '#2563eb', x: 0.645, y: 0.425, core: true },
  { id: 'reviewer', name: 'Soát lỗi', say: 'Đọc lại từng câu, chỉ ra câu thiếu căn cứ.', c: '#dc2626', x: 0.455, y: 0.222, core: true },
  { id: 'integrator', name: 'Tổng hợp', say: 'Ghép phần của mọi người thành một câu trả lời.', c: '#7c3aed', x: 0.609, y: 0.222, core: true },
  { id: 'software', name: 'Phần mềm', say: 'Đọc yêu cầu, thiết kế, nhật ký sự cố.', c: '#3730a3', x: 0.418, y: 0.63, core: false },
  { id: 'business', name: 'Kinh doanh & Pháp chế', say: 'Soi điều khoản, tìm chỗ bất lợi cho bạn.', c: '#9a3412', x: 0.494, y: 0.63, core: false },
  { id: 'marketing', name: 'Marketing', say: 'Xem chiến dịch, kênh nào đáng tiền.', c: '#ea580c', x: 0.418, y: 0.425, core: false },
  { id: 'hr', name: 'Nhân sự', say: 'Thuộc nội quy, chế độ, quy trình duyệt.', c: '#db2777', x: 0.645, y: 0.63, core: false },
  { id: 'finance', name: 'Tài chính', say: 'Tính tiền, dò thẩm quyền duyệt chi.', c: '#15803d', x: 0.569, y: 0.63, core: false },
  { id: 'education', name: 'Giáo dục & Nghiên cứu', say: 'Soạn đề cương, câu hỏi ôn tập.', c: '#a21caf', x: 0.569, y: 0.425, core: false },
];
const ORDER = [5, 7, 6, 3, 1, 0, 10, 4, 9, 2, 8];

/* ---------- Trang chữ lớn ---------- */
export function NightWords() {
  return <section className="lnn" aria-label="Bạn hỏi một câu. Cả đội cùng đọc. Trả lời kèm nguồn." data-dark=""><div className="lnn-pin" aria-hidden="true">
    <i className="lnn-glow"/>
    <p className="lnn-a">{[...'Bạn hỏi một câu'].map((c, i) => <span key={i}>{c}</span>)}<i/></p>
    <p className="lnn-b"><span className="lnn-t">Cả đội cùng đọc</span></p>
    <p className="lnn-c"><span>Trả lời <b>kèm nguồn</b></span></p>
  </div></section>;
}
export function setupNight(root: HTMLElement, wide: boolean) {
    gsap.timeline({ defaults: { ease: 'none' }, scrollTrigger: wide ? { trigger: '.lnn', start: 'top top', end: () => `+=${Math.round(innerHeight * 1.5)}`, pin: '.lnn-pin', scrub: 0.6, anticipatePin: 1, invalidateOnRefresh: true, onEnter: () => sfx.swell() } : { trigger: '.lnn', start: 'top 70%', end: 'bottom 85%', scrub: 0.6 } })
    .fromTo('.lnn-a span', { opacity: 0.08 }, { opacity: 1, stagger: 0.02, duration: 0.02 }, 0).to('.lnn-a i', { autoAlpha: 0, duration: 0.02 }, 0.34)
    .fromTo('.lnn-t', { opacity: 0.08 }, { opacity: 1, duration: 0.12 }, 0.34)
    .fromTo('.lnn-c>span', { opacity: 0.08 }, { opacity: 1, duration: 0.1 }, 0.66)
    .fromTo('.lnn-c b', { '--m': 0 }, { '--m': 1, duration: 0.18, ease: 'power2.inOut' }, 0.72)
    .fromTo('.lnn-glow', { scale: 0.6, opacity: 0.2 }, { scale: 1.25, opacity: 1, duration: 1 }, 0).to({}, { duration: 0.06 });
}

/* ---------- Trang 11 Agent ---------- */
const NF = 64, FW = 1760, FH = 1100, reveal = { t: 0, draw: () => {} };
const fsrc = (i: number) => `/media/hero/f${String(i).padStart(2, '0')}.webp`;
export function AgentsReveal({ pinned }: { pinned: boolean }) {
  const stage = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), hov = useRef(-1), [on, setOn] = useState(-1), [seen, setSeen] = useState(false);
  useEffect(() => {
    const c = cv.current!, x = c.getContext('2d')!, strip = new FrameStrip(fsrc, NF, 6), lit = TEAM.map(() => 0); let raf = 0, dead = false;
    const paint = () => {
      raf = 0; const b = strip.get(Math.round(reveal.t * (NF - 1))); if (!b) return; const W = c.width, H = c.height; x.globalAlpha = 1; x.clearRect(0, 0, W, H); let busy = false, max = 0;
      TEAM.forEach((_, i) => { const want = reveal.t > 0.97 && hov.current === i ? 1 : 0; lit[i] += (want - lit[i]) * 0.2; if (Math.abs(want - lit[i]) > 0.01) busy = true; else lit[i] = want; max = Math.max(max, lit[i]); });
      x.globalAlpha = 1 - max * 0.38; x.drawImage(b, 0, 0, W, H); x.globalAlpha = 1;
      TEAM.forEach((a, i) => { if (lit[i] < 0.02) return; const s = 1 + lit[i] * 0.34, cx = a.x * W, cy = (a.y + 0.046) * H, rx = W * 0.0345, ry = H * 0.107; x.save(); x.globalAlpha = lit[i]; x.translate(cx, cy + ry); x.scale(s, s); x.translate(-cx, -cy - ry); x.beginPath(); x.ellipse(cx, cy, rx, ry, 0, 0, 7); x.clip(); x.drawImage(b, 0, 0, W, H); x.restore(); });
      if (busy) reveal.draw();
    };
    reveal.draw = () => { stage.current?.classList.toggle('is-open', reveal.t > 0.97); if (!raf) raf = requestAnimationFrame(paint); };
    const io = new IntersectionObserver(([e]) => { if (!e.isIntersecting) return; io.disconnect(); if (!pinned) reveal.t = 1; void (async () => { await strip.load(pinned ? 0 : NF - 1); if (dead) return; reveal.draw(); setTimeout(reveal.draw, 80); if (pinned) await strip.loadAll(); if (!dead) { reveal.draw(); setTimeout(reveal.draw, 140); } })().catch(() => {}); }, { rootMargin: '1800px 0px' }); io.observe(c);
    const io2 = new IntersectionObserver(([e]) => setSeen(e.isIntersecting), { threshold: 0.3 }); io2.observe(stage.current!);
    return () => { dead = true; reveal.draw = () => {}; cancelAnimationFrame(raf); io.disconnect(); io2.disconnect(); strip.destroy(); };
  }, [pinned]);
  useEffect(() => { hov.current = on; reveal.draw(); }, [on]);
  // Tự giới thiệu lần lượt khi người xem chưa rê vào ai.
  const auto = useRef(true);
  useEffect(() => { if (!seen || matchMedia('(prefers-reduced-motion: reduce)').matches) return; let i = 0; const t = setInterval(() => { if (auto.current && reveal.t > 0.97) setOn(ORDER[i++ % ORDER.length]); else if (auto.current) setOn(-1); }, 1700); return () => clearInterval(t); }, [seen]);
  const enter = (i: number) => { auto.current = false; setOn(i); sfx.hover(); }, a = TEAM[on];
  return <section className="lna" id="chuyen-gia"><div className="lna-pin">
    <div className="lna-h"><h2>Bạn chỉ trò chuyện với <b>C27.</b></h2><h2 aria-hidden={pinned || undefined}>Phía sau là <b>mười một chuyên gia.</b></h2></div>
    <div className="lna-stage" ref={stage}><canvas ref={cv} width={FW} height={FH} role="img" aria-label="Robot C27 tách ra, bên trong là 11 Agent"/>
      {TEAM.map((t, i) => <button key={t.id} type="button" className="lna-dot" style={{ left: `${t.x * 100}%`, top: `${(t.y + 0.046) * 100}%` }} aria-label={`${t.name}: ${t.say}`} onPointerEnter={() => enter(i)} onFocus={() => enter(i)} onClick={() => enter(i)}/>)}
      {a && <p className={`lna-tip${a.y < 0.3 ? ' is-low' : ''}`} key={a.id} style={{ left: `${a.x * 100}%`, top: `${(a.y + (a.y < 0.3 ? 0.15 : -0.12)) * 100}%`, '--c': a.c } as CSSProperties} aria-hidden="true"><b>{a.name}</b>{a.say}</p>}
    </div>
    <div className="lna-list" onPointerLeave={() => { auto.current = true; }}>{[true, false].map(core => <div key={String(core)}><strong>{core ? '5 Agent điều phối' : '6 chuyên gia ngành'}</strong><p>{TEAM.map((t, i) => t.core === core && <button key={t.id} type="button" className={on === i ? 'is-on' : ''} style={{ '--c': t.c } as CSSProperties} onPointerEnter={() => enter(i)} onClick={() => enter(i)}><i/>{t.name}</button>)}</p></div>)}</div>
  </div></section>;
}
export function setupAgents(wide: boolean) {
  if (!wide) return;
  reveal.t = 0;
  gsap.timeline({ defaults: { ease: 'none' }, onUpdate: () => reveal.draw(), scrollTrigger: { trigger: '.lna', start: 'top top', end: () => `+=${Math.round(innerHeight * 2.1)}`, pin: '.lna-pin', scrub: 0.6, anticipatePin: 1, invalidateOnRefresh: true, onEnter: () => sfx.whoosh() } })
    .fromTo('.lna-stage', { scale: 1, xPercent: -9 }, { scale: 1, xPercent: 0, duration: 0.55, ease: 'power1.inOut' }, 0.04).fromTo(reveal, { t: 0 }, { t: 1, duration: 0.6 }, 0.06)
    .to('.lna-h h2:first-child', { yPercent: -70, opacity: 0, duration: 0.14 }, 0.16).fromTo('.lna-h h2:last-child', { yPercent: 70, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.16 }, 0.28)
    .fromTo('.lna-list', { y: 40, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 0.1 }, 0.62).to({}, { duration: 0.26 });
}
void ScrollTrigger;
