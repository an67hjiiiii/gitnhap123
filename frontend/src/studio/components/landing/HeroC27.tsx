// Trang mở đầu: nâng từ hero gốc (chữ trái, C27 phải). Vào trang thấy 11 Agent trong vỏ kính rồi vỏ xanh khép lại; rê chuột thì vỏ hóa kính
// bên trong, cuộn xuống thì tách ra. Hình dựng sẵn bằng Blender (script ở docs/research); mặt LED vẽ trực tiếp để mắt nhìn theo chuột.
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { ArrowUpRight, Play } from 'lucide-react';
import { armIntro } from '../StudioIntro';
import { drawLEDMatrix, RobotController } from '../robot/robotEngine';
import { sfx } from './sound';
import { FrameStrip, quadMatrix } from './frames';
import Q from './c27.json';

const N = 64, FW = 1760, FH = 1100;
const src = (i: number) => `/media/hero/f${String(i).padStart(2, '0')}.webp`;
/** Điều khiển từ phần cuộn: 0 là ráp kín, 1 là tách rời. */
export const heroFx = { t: 0 };

export function HeroC27({ live, onVideo, notice }: { live: boolean; onVideo: () => void; notice?: React.ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const view = useRef<HTMLCanvasElement>(null);
  const face = useRef<HTMLCanvasElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = root.current!, cv = view.current!, ctx = cv.getContext('2d')!, fc = face.current!, fx = fc.getContext('2d')!;
    const mask = document.createElement('canvas'), mx = mask.getContext('2d')!, led = new RobotController('idle');
    const strip = new FrameStrip(src, N); let xray: ImageBitmap | undefined, dead = false, raf = 0, W = 0, H = 0, d = 1, on = true, last = performance.now();
    const st = { glass: live ? 1 : 0, amt: 0, x: 0, y: 0, px: 0, py: 0, ready: false, auto: 0, drawn: -1, happy: 0 };
    const trail = Array.from({ length: 9 }, () => ({ x: 0, y: 0 }));
    const ac = new AbortController();
    const get = async (u: string) => createImageBitmap(await (await fetch(u, { signal: ac.signal })).blob());
    const size = () => { W = el.clientWidth; H = el.clientHeight; d = Math.min(1.6, Math.max(1, Math.min(devicePixelRatio || 1, (FH / H) * 1.02))); cv.width = Math.round(W * d); cv.height = Math.round(H * d); mask.width = Math.ceil(W / 4); mask.height = Math.ceil(H / 4); st.drawn = -1; };
    // khổ rộng: khung hình cao bằng trang, C27 nằm nửa phải; khổ hẹp: C27 nằm giữa, nửa dưới
    const place = (t: number) => {
      const wide = W / H > 1.05, h = wide ? H * 0.985 : Math.min(H * 0.8, W * 1.06), w = h * (FW / FH), k = t * t * (3 - 2 * t);
      const x0 = wide ? Math.max(W * 0.5 - w * 0.4, Math.min(W - w * 0.9, W * 0.725 - w * 0.635)) : W / 2 - w * 0.635, x1 = W / 2 - w * 0.48;
      return { x: x0 + (x1 - x0) * k, y: wide ? H - h * 1.0 : H - h * 1.0, w, h };
    };
    const draw = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      const t = heroFx.t, r = place(t), b = strip.get(Math.round(t * (N - 1)));
      if (!b) return;
      ctx.setTransform(d, 0, 0, d, 0, 0); ctx.clearRect(0, 0, W, H);
      const par = 1 - t, ox = st.px * -10 * par, oy = st.py * -6 * par;
      // vùng soi: khi người xem chưa rê chuột thì tự lướt qua một lượt
      const cx = r.x + r.w * 0.635, cy = r.y + r.h * 0.64;
      if (st.auto > 0) { const a = st.auto; st.x = cx - r.w * 0.22 * Math.cos(a * Math.PI); st.y = cy + Math.sin(a * Math.PI * 2) * r.h * 0.1; }
      const dist = Math.hypot((st.x - cx) / (r.w * 0.26), (st.y - cy) / (r.h * 0.44)), want = t < 0.02 && (st.auto > 0 ? Math.sin(st.auto * Math.PI) > 0.12 : dist < 1.02 && st.ready) ? 1 : 0;
      st.amt += (want - st.amt) * Math.min(1, dt * 5);
      trail.forEach((p, i) => { const q = i ? trail[i - 1] : st; p.x += (q.x - p.x) * Math.min(1, dt * (i ? 26 : 30)); p.y += (q.y - p.y) * Math.min(1, dt * (i ? 26 : 30)); });
      // vào trang: cả vỏ là kính, lớp vỏ xanh khép dần từ dưới lên như được đổ đầy
      if (st.glass > 0.001 && xray) {
        ctx.drawImage(xray, r.x + ox, r.y + oy, r.w, r.h);
        const yy = r.y + r.h * (0.02 + 0.98 * st.glass), A = r.h * 0.022 * Math.sin(Math.min(1, st.glass) * Math.PI);
        ctx.save(); ctx.beginPath(); ctx.moveTo(0, H); for (let x = 0; x <= W; x += 18) ctx.lineTo(x, yy + Math.sin(x / 95 + now / 260) * A + Math.sin(x / 41 - now / 340) * A * 0.5); ctx.lineTo(W, H); ctx.clip();
        ctx.clearRect(0, 0, W, H); ctx.drawImage(b, r.x + ox, r.y + oy, r.w, r.h); ctx.restore();
      } else ctx.drawImage(b, r.x + ox, r.y + oy, r.w, r.h);
      if (st.amt > 0.01 && xray) {
        const m = 0.25, R = Math.min(r.w * 0.135, 230) * st.amt;
        mx.setTransform(1, 0, 0, 1, 0, 0); mx.globalCompositeOperation = 'source-over'; mx.clearRect(0, 0, mask.width, mask.height);
        mx.filter = `blur(${Math.max(1.5, R * 0.03)}px)`; mx.fillStyle = '#000';
        mx.beginPath(); trail.forEach((p, i) => { const q = R * (1 - i * 0.085) * (1 + Math.sin(now / 420 + i * 1.7) * 0.05) * m; mx.moveTo(p.x * m + q, p.y * m); mx.arc(p.x * m, p.y * m, Math.max(0, q), 0, 7); }); mx.fill(); mx.filter = 'none';
        // xóa phần vỏ trong vùng soi rồi đặt bản trong suốt vào đúng chỗ đó
        ctx.globalCompositeOperation = 'destination-out'; ctx.drawImage(mask, 0, 0, W, H);
        ctx.globalCompositeOperation = 'source-over';
        mx.globalCompositeOperation = 'source-in'; mx.imageSmoothingQuality = 'high';
        tmp.width = Math.ceil(R * 3.4 * d) || 1; tmp.height = tmp.width; // chỉ ghép quanh con trỏ
        const tx = tmp.getContext('2d')!, bx = trail[4].x - R * 1.7, by = trail[4].y - R * 1.7;
        tx.setTransform(d, 0, 0, d, -bx * d, -by * d); tx.drawImage(mask, 0, 0, W, H); tx.globalCompositeOperation = 'source-in'; tx.drawImage(xray, r.x + ox, r.y + oy, r.w, r.h);
        ctx.drawImage(tmp, bx, by, R * 3.4, R * 3.4);
      }
      // mặt LED sống: chỉ khi ráp kín; mờ đi trong vùng soi
      const fit = t < 0.012 && st.ready;
      fc.style.visibility = fit ? 'visible' : 'hidden';
      if (fit) {
        const f = led.update(dt);
        if (f) { led.setState(st.happy ? 'completed' : 'idle'); drawLEDMatrix(fx, { ...f.face, lookX: Math.max(-2, Math.min(2, f.face.lookX)) }, st.happy ? 'completed' : 'idle', '#8fd8ff', fc.width, fc.height); }
        fc.style.transform = quadMatrix(352, 224, Q.face.map(([u, v]) => [r.x + ox + u * r.w, r.y + oy + v * r.h] as [number, number]));
        fc.style.opacity = String(1 - Math.min(1, st.amt * 1.3));
      }
    };
    const tmp = document.createElement('canvas');
    const loop = (now: number) => { if (on) draw(now); else last = now; raf = requestAnimationFrame(loop); };
    const start = async () => {
      await strip.load(0); if (dead) return;
      if (!live) { size(); st.ready = true; draw(performance.now()); el.classList.add('is-in', 'is-on'); return; }
      xray = await get('/media/hero/xray.webp').catch(() => undefined); if (dead) return;
      void strip.loadAll();
      if (!xray) st.glass = 0;
      el.classList.add('is-in'); raf = requestAnimationFrame(loop);
      gsap.to(st, { glass: 0, duration: 1.9, delay: 0.75, ease: 'power2.inOut', onComplete: () => { st.ready = true; sfx.tick(); el.classList.add('is-on'); if (matchMedia('(hover: none)').matches) gsap.fromTo(st, { auto: 0.001 }, { auto: 1, duration: 3.2, repeat: -1, repeatDelay: 2.4, ease: 'sine.inOut' }); } });
    };
    const move = (e: PointerEvent) => { if (e.pointerType !== 'mouse') return; const b = cv.getBoundingClientRect(); st.x = e.clientX - b.left; st.y = e.clientY - b.top; st.px = st.x / W - 0.5; st.py = st.y / H - 0.5; if (st.auto) { gsap.killTweensOf(st, 'auto'); st.auto = 0; }
      const r = place(0); led.pointer = { x: st.x - r.x - r.w * 0.57, y: st.y - r.y - r.h * 0.66 }; if (st.ready && st.amt > 0.5) setSeen(true); };
    const over = (e: Event) => { st.happy = (e.target as HTMLElement).closest?.('.hx-copy a, .hx-copy button') && e.type === 'pointerover' ? 1 : 0; };
    fc.width = 352; fc.height = 224; size(); st.x = st.y = -9999; void start().catch(() => {});
    const ro = new ResizeObserver(size); ro.observe(el);
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting; }); io.observe(el);
    el.addEventListener('pointermove', move, { passive: true }); el.addEventListener('pointerover', over); el.addEventListener('pointerout', over);
    return () => { dead = true; ac.abort(); cancelAnimationFrame(raf); gsap.killTweensOf(st); ro.disconnect(); io.disconnect(); el.removeEventListener('pointermove', move); el.removeEventListener('pointerover', over); el.removeEventListener('pointerout', over); strip.destroy(); xray?.close(); };
  }, [live]);
  return <section className="hx-sec"><div className="hx-root" ref={root} data-live={live ? 1 : 0}>
    <div className="hx-light" aria-hidden="true"/>
    <div className="hx-copy">
      <h1><span className="lp-line"><span>Đúng nhiệm vụ.</span></span><span className="lp-line"><span>Đúng tri thức.</span></span></h1>
      <p className="lp-hero-script">cho từng tác tử AI.<svg className="lp-brush" viewBox="0 0 600 40" preserveAspectRatio="none" aria-hidden="true"><path d="M6 28 C 120 12, 260 10, 360 18 S 540 30, 594 14"/></svg></p>
      <div className="lp-hero-actions"><Link to="/studio" onClick={armIntro} className="lp-btn lp-btn-lg">Mở Studio <ArrowUpRight size={18}/></Link><button type="button" className="lp-link lp-play-link" onClick={onVideo}><span><Play size={14} fill="currentColor"/></span>Xem video 1 phút</button></div>
      {notice}
    </div>
    <canvas className="hx-view" ref={view} role="img" aria-label="Robot C27; bên trong vỏ là 11 Agent chuyên môn"/>
    <canvas className="hx-face" ref={face} aria-hidden="true"/>
    <p className={`hx-hint${seen ? ' is-off' : ''}`} aria-hidden="true">Rê chuột để nhìn xuyên vỏ</p>
    <p className="hx-line">Sau mỗi câu trả lời là cả một đội ngũ.</p>
  </div></section>;
}
