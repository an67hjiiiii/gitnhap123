// Ba cảnh tính năng. Cách tương tác tham khảo các mẫu miễn phí của MotionSites (máy quét, vòng sách, vật đổi theo mục), viết lại cho nội dung và nhận diện của Studio.
import { useEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import gsap from 'gsap';
import { Link } from 'react-router-dom';
import { FileDown, FileSpreadsheet, FileText, Printer } from 'lucide-react';
import { FrameStrip } from './frames';
import { sfx } from './sound';

/* ---------- 1. Máy quét: hồ sơ đi qua vệt sáng, bên kia là những dòng Studio nhớ kèm vị trí ---------- */
// Chữ chép đúng nội dung in trên trang trong ảnh (tài liệu mẫu, số liệu giả định).
const SCANS: { id: string; name: string; kind: string; at: string; lines: [string, string, boolean?][] }[] = [
  { id: 'hd', name: 'Hop-dong-Song-Han.pdf', kind: 'PDF', at: 'Điều 6', lines: [['Điều 4', 'Bên B tiếp nhận yêu cầu trong giờ hành chính.'], ['Điều 5', 'Bên B không bồi thường khi mất dữ liệu.', true], ['Điều 6', 'Bên B được chấm dứt, báo trước 05 ngày.', true], ['Điều 7', 'Tranh chấp giải quyết tại Tòa nơi Bên B đặt trụ sở.']] },
  { id: 'thuchi', name: 'Bao-cao-thu-chi-2026.xlsx', kind: 'Excel', at: 'Dòng Tổng chi', lines: [['Doanh thu', 'Kế hoạch 12.000, thực hiện 12.600.'], ['Giá vốn', 'Kế hoạch 7.200, thực hiện 7.700.', true], ['Bán hàng', 'Kế hoạch 1.500, thực hiện 1.650.', true], ['Tổng chi', 'Kế hoạch 9.900, thực hiện 10.500.', true]] },
  { id: 'noiquy', name: 'Noi-quy-lao-dong.docx', kind: 'Word', at: 'Điều 2', lines: [['Điều 1', 'Làm việc 8 giờ một ngày, 5 ngày một tuần.'], ['Điều 2', 'Nghỉ dưới 3 ngày: Trưởng phòng duyệt.', true], ['Điều 2', 'Nghỉ từ 3 ngày trở lên: Giám đốc duyệt.', true], ['Điều 3', 'Làm thêm không quá 40 giờ một tháng.']] },
  { id: 'saoluu', name: 'anh-chup-dieu-khoan.jpg', kind: 'Ảnh chụp', at: 'Mục 1', lines: [['Mục 1', 'Sao lưu hằng tuần, vào tối Chủ nhật.', true], ['Mục 2', 'Bản sao giữ ở máy chủ Bên B trong 30 ngày.', true], ['Mục 3', 'Khôi phục khi Bên A yêu cầu bằng văn bản.']] },
];
const PAL = ['#174a8c', '#1d66c9', '#2f74cf', '#6f9fd8', '#a9c5e8', '#d3e1f2', '#f2f6fb'];
const hash = (a: number, b: number, c: number) => { let h = (Math.imul(a, 374761393) + Math.imul(b, 668265263) + Math.imul(c, 2147483647)) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177) | 0; return ((h ^ (h >>> 16)) >>> 0) / 4294967296; };
export function Scanner({ live }: { live: boolean }) {
  const root = useRef<HTMLElement>(null), cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = root.current!, belt = el.querySelector<HTMLElement>('.lnq-belt')!, cards = [...el.querySelectorAll<HTMLElement>('.lnq-card')], codes = [...el.querySelectorAll<HTMLElement>('.lnq-code')], badge = el.querySelector<HTMLElement>('.lnq-badge')!, c = cv.current!, x = c.getContext('2d')!;
    const n = cards.length; let cw = 1, chh = 1, gap = 0, Lx = 0, W = 1, H = 1, top = 0, off = 0, vel = 0, hover = 0, over = false, drag = false, px = 0, pt = 0, on = false, raf = 0, last = 0, t = 0, cur = -1, init = false;
    const parts: { x: number; y: number; vx: number; vy: number; s: number; l: number; c: string }[] = [], mod = (a: number, b: number) => ((a % b) + b) % b;
    const size = () => { const b = belt.getBoundingClientRect(), r = cards[0]; W = b.width; H = b.height; cw = r.offsetWidth; chh = r.offsetHeight; top = r.offsetTop; gap = cw * 0.1; Lx = W / 2; const d = Math.min(devicePixelRatio || 1, 1.5); c.width = W * d; c.height = H * d; x.setTransform(d, 0, 0, d, 0, 0); if (!init) { off = W / 2 - 0.56 * cw; init = true; } frame(0); };
    const frame = (dt: number) => {
      t += dt; hover += ((over ? 1 : 0) - hover) * Math.min(1, dt * 4); const auto = live ? -0.052 * W * (1 - 0.7 * hover) : 0;
      if (!drag) { vel += (auto - vel) * (1 - Math.exp(-2.2 * dt)); off += vel * dt; }
      const span = cw + gap, period = span * n; x.clearRect(0, 0, W, H); let cross = -1, near = 1e9;
      cards.forEach((card, i) => {
        const X = mod(off + i * span + span, period) - span, cut = Math.max(0, Math.min(cw, Lx - X)); card.style.transform = codes[i].style.transform = `translate3d(${X.toFixed(1)}px,0,0)`;
        card.style.visibility = X < W && cut < cw ? 'visible' : 'hidden'; card.style.clipPath = cut > 0 ? `inset(0 0 0 ${cut.toFixed(1)}px)` : 'none';
        codes[i].style.visibility = cut > 0 && X > -cw ? 'visible' : 'hidden'; codes[i].style.clipPath = `inset(-20px ${(cw - cut).toFixed(1)}px -20px 0)`;
        const mid = Math.abs(X + cw / 2 - Lx); if (cut > 0 && cut < cw) cross = i; else if (cross < 0 && mid < near) near = mid;
        if (cut <= 0 || X + cw <= Lx) return;
        const g = x.createLinearGradient(Lx, 0, Lx + 150, 0); g.addColorStop(0, 'rgba(29,102,201,.18)'); g.addColorStop(1, 'rgba(43,125,233,0)'); x.fillStyle = g; x.fillRect(Lx, top, Math.min(150, X + cw - Lx), chh);
        const R = 0.17 * cw, cell = 4, rows = Math.floor(chh / cell), g0 = Math.floor(cut / cell), g1 = Math.min(cw, cut + R) / cell;
        for (let gx = g0; gx < g1; gx++) { const sx = X + gx * cell, d = sx - Lx, p = Math.pow(Math.max(0, 1 - d / R), 1.7); if (d < -cell) continue; for (let ry = -4; ry < rows + 4; ry++) { const inn = ry >= 0 && ry < rows, h = hash(gx, ry, i); if (h > p * (inn ? 0.6 : 0)) continue; if (live && hash(gx, ry, Math.floor(t * 8) + 97) < 0.2) continue; const k = hash(ry, gx, i + 31); x.fillStyle = PAL[d < 10 ? 4 + Math.floor(k * 3) : Math.floor(k * k * 7)]; const s = 1.3 + k * 2.2; x.fillRect(sx + (h - 0.5) * 2, top + ry * cell + (k - 0.5) * 2, s, s); } }
        if (live && dt) for (let q = 0; q < 1; q++) if (Math.random() < 0.25 && parts.length < 160) parts.push({ x: Lx + Math.random() * 30, y: top - 10 + Math.random() * (chh + 20), vx: -30 + Math.random() * 70 + vel * 0.6, vy: (Math.random() - 0.5) * 50, s: 0.8 + Math.random() * 1.9, l: 0.3 + Math.random() * 0.8, c: PAL[Math.floor(Math.random() * 7)] });
      });
      for (let i = parts.length - 1; i >= 0; i--) { const p = parts[i]; p.l -= dt; if (p.l <= 0) { parts.splice(i, 1); continue; } p.x += p.vx * dt; p.y += p.vy * dt; x.globalAlpha = Math.min(1, p.l * 2.2); x.fillStyle = p.c; x.fillRect(p.x, p.y, p.s, p.s); } x.globalAlpha = 1;
      if (cross >= 0 && cross !== cur) { cur = cross; badge.innerHTML = ''; const a = document.createElement('b'), b = document.createElement('span'); a.textContent = SCANS[cross % SCANS.length].name; b.textContent = SCANS[cross % SCANS.length].at; badge.append(a, b); }
    };
    const loop = (now: number) => { raf = 0; frame(Math.min(0.05, (now - last) / 1000 || 0)); last = now; if (on) raf = requestAnimationFrame(loop); };
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting; if (on && !raf) { last = performance.now(); raf = requestAnimationFrame(loop); } }, { rootMargin: '80px' }); io.observe(belt);
    const ro = new ResizeObserver(size); ro.observe(belt); size();
    const down = (e: PointerEvent) => { drag = true; px = e.clientX; pt = performance.now(); vel = 0; belt.setPointerCapture(e.pointerId); belt.classList.add('is-drag'); }, up = () => { drag = false; belt.classList.remove('is-drag'); };
    const move = (e: PointerEvent) => { if (!drag) return; const now = performance.now(), dx = e.clientX - px; off += dx; vel = dx / Math.max(8, now - pt) * 800 + vel * 0.2; px = e.clientX; pt = now; }, ent = () => { over = true; }, lea = () => { over = false; };
    belt.addEventListener('pointerdown', down); belt.addEventListener('pointermove', move); belt.addEventListener('pointerup', up); belt.addEventListener('pointercancel', up); belt.addEventListener('pointerenter', ent); belt.addEventListener('pointerleave', lea);
    return () => { on = false; cancelAnimationFrame(raf); io.disconnect(); ro.disconnect(); belt.removeEventListener('pointerdown', down); belt.removeEventListener('pointermove', move); belt.removeEventListener('pointerup', up); belt.removeEventListener('pointercancel', up); belt.removeEventListener('pointerenter', ent); belt.removeEventListener('pointerleave', lea); };
  }, [live]);
  // Lặp hai lượt để băng không hở ở màn hình rất rộng.
  const L = [...SCANS, ...SCANS];
  return <section className="lnq" id="tinh-nang" ref={root}>
    <div className="ln-wrap lnq-h"><h2 className="ln-h1 ln-rise">Người thấy trang giấy. Studio <b>nhớ từng dòng.</b></h2><p className="ln-rise">PDF, Word, Excel hay ảnh chụp giấy tờ. Thả vào kho, Studio đọc hết và nhớ chính xác mỗi ý nằm ở đâu.</p></div>
    <div className="lnq-belt" aria-label="Băng hồ sơ chạy qua vệt quét, kéo để xem lại">
      <div className="lnq-codes" aria-hidden="true">{L.map((s, i) => <div key={i} className="lnq-code"><p>{s.name}</p>{s.lines.map(([a, b, hi], j) => <div key={j} className={hi ? 'is-hi' : ''}><b>{a}</b><span>{b}</span></div>)}</div>)}</div>
      <div className="lnq-cards">{L.map((s, i) => <figure key={i} className="lnq-card" aria-hidden={i >= SCANS.length}><img src={`/media/v3/d_${s.id}.webp`} alt={`${s.kind}: ${s.name}`} width={1400} height={930} loading="lazy" draggable={false}/><figcaption>{s.kind === 'Excel' ? <FileSpreadsheet size={16}/> : <FileText size={16}/>}{s.kind}</figcaption></figure>)}</div>
      <canvas ref={cv} aria-hidden="true"/>
      <i className="lnq-scan" aria-hidden="true"><i/><b/></i><p className="lnq-badge" aria-hidden="true"/>
    </div>
  </section>;
}

/* ---------- 3. Soạn thảo: nền đổi màu, tờ A4 lật theo từng loại văn bản ---------- */
// Thứ tự khớp xấp giấy dựng sẵn (docs/research/landing-2026-11-30/blender/paper6.py): 6 tờ, 18 khung mỗi lần lật.
const KINDS = [['Tờ trình', '#f5f7fa', '#1d66c9', 'Nêu vấn đề, đề xuất cách xử lý.'], ['Quyết định', '#f5f7fa', '#1d66c9', 'Căn cứ, điều khoản và ngày hiệu lực.'],
  ['Công văn', '#f5f7fa', '#1d66c9', 'Gửi đối tác: đề nghị gì, hạn trả lời khi nào.'], ['Kế hoạch', '#f5f7fa', '#1d66c9', 'Việc gì, ai làm, xong khi nào.'],
  ['Biên bản họp', '#f5f7fa', '#1d66c9', 'Ai nói gì, chốt điều gì, ai làm tiếp.'], ['Báo cáo', '#f5f7fa', '#1d66c9', 'Kết quả, căn cứ và chỗ còn thiếu.']];
const LAST = KINDS.length - 1, FLIPS = LAST * 18 + 1, flip = { t: 0, draw: () => {} };
export function DocFlip({ pinned }: { pinned: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null), kr = useRef(0), [k, setK] = useState(0);
  useEffect(() => {
    const cv = ref.current!, c = cv.getContext('2d')!, strip = new FrameStrip(i => `/media/pages/paper6/f${String(i).padStart(2, '0')}.webp`, FLIPS, 5); let raf = 0, dead = false;
    const paint = () => { raf = 0; const b = strip.get(Math.round(flip.t * (FLIPS - 1))); if (!b) return; c.clearRect(0, 0, cv.width, cv.height); c.drawImage(b, 0, 0, cv.width, cv.height); const n = Math.min(LAST, Math.floor(flip.t * LAST + 0.5)); if (n !== kr.current) { kr.current = n; setK(n); sfx.paper(1); } };
    flip.draw = () => { if (!raf) raf = requestAnimationFrame(paint); };
    const io = new IntersectionObserver(([e]) => { if (!e.isIntersecting) return; io.disconnect(); void (async () => { await strip.load(0); if (dead) return; flip.draw(); setTimeout(flip.draw, 70); await strip.loadAll(); if (!dead) { flip.draw(); setTimeout(flip.draw, 120); } })().catch(() => {}); }, { rootMargin: '1400px 0px' }); io.observe(cv);
    return () => { dead = true; io.disconnect(); cancelAnimationFrame(raf); flip.draw = () => {}; strip.destroy(); };
  }, []);
  const jump = (i: number) => { const o = { v: flip.t }; if (!pinned) gsap.to(o, { v: i / LAST, duration: 0.9, ease: 'power2.inOut', onUpdate: () => { flip.t = o.v; flip.draw(); } }); };
  return <section className="lnd" id="soan-thao" style={{ '--bg': KINDS[k][1], '--c': KINDS[k][2] } as CSSProperties}><div className="lnd-pin">
    <div className="lnd-copy">
      <p className="lnd-num"><span className="lnd-tag">Soạn thảo</span><span aria-hidden="true"><b>0{k + 1}</b> / 0{KINDS.length}</span></p>
      <h2 className="ln-h1">Soạn văn bản<br/><b>từ tài liệu của bạn</b></h2>
      <p className="lnd-desc" aria-live="polite">{KINDS[k][3]}</p>
      <div className="lnd-out">
        <Link to="/studio" className="lnd-btn is-primary"><FileDown size={18}/>Tải Word</Link>
        <Link to="/studio" className="lnd-btn"><Printer size={18}/>In hoặc lưu PDF</Link>
      </div>
    </div>
    <div className="lnd-art"><canvas ref={ref} width={1500} height={1300} role="img" aria-label="Tờ A4 do Studio soạn, lật qua tờ trình, quyết định, công văn, kế hoạch, biên bản họp và báo cáo"/></div>
    <ul className="lnd-list">{KINDS.map(([n], i) => <li key={n} className={i === k ? 'is-on' : ''}>{pinned ? n : <button type="button" onClick={() => jump(i)}>{n}</button>}</li>)}<li>và 10 loại khác</li></ul>
  </div></section>;
}
export function setupFeatures(wide: boolean) {
  if (!wide) return; flip.t = 0;
  // Vào cảnh: tờ giấy nâng lên khi phần trước trượt đi; chữ, nút, danh sách hiện lần lượt.
  gsap.fromTo('.lnd-art canvas', { y: 140, scale: 0.9, opacity: 0 }, { y: 0, scale: 1, opacity: 1, ease: 'power2.out', scrollTrigger: { trigger: '.lnd', start: 'top bottom', end: 'top top', scrub: 0.6 } });
  gsap.from('.lnd-copy > *', { y: 40, opacity: 0, duration: 0.9, ease: 'power3.out', stagger: 0.08, scrollTrigger: { trigger: '.lnd', start: 'top 62%', toggleActions: 'play none none reverse' } });
  gsap.from('.lnd-list li', { opacity: 0, duration: 0.6, stagger: 0.05, scrollTrigger: { trigger: '.lnd', start: 'top 55%', toggleActions: 'play none none reverse' } });
  // Tờ giấy (kể cả bóng đổ) nằm gọn trong khung ghim (CSS .lnd-art), nên lật xong là trượt đi liền với phần Hỏi đáp, không bị cắt.
  gsap.timeline({ defaults: { ease: 'none' }, onUpdate: () => flip.draw(), scrollTrigger: { trigger: '.lnd', start: 'top top', end: () => `+=${Math.round(innerHeight * 2.6)}`, pin: '.lnd-pin', scrub: 0.5, anticipatePin: 1, invalidateOnRefresh: true } })
    .fromTo(flip, { t: 0 }, { t: 1, duration: 0.9 }, 0.03).fromTo('.lnd-art', { rotation: 2.5 }, { rotation: -2.5, duration: 1 }, 0);
}
