import { forwardRef } from 'react';
import '../../styles/story-globe.css';

// Mục 4 "Dấu vết": quả cầu lưới xoay, ba quỹ đạo mang thẻ nguồn, vành nhật ký bên dưới; ở giữa là kính lúp soi xấp tệp (vòng lặp Blender, story13.py BARE=1).
// Kính soi tới câu nào thì thẻ nguồn của câu đó sáng lên. Nội dung là ví dụ minh họa; cột ở vành dưới chỉ trang trí, không phải số đo.
const SOURCES = [
  { k: 'PDF', file: 'hop-dong-bao-tri.pdf', at: 'Điều 6 · trang 1' },
  { k: 'DOCX', file: 'bao-cao-thu-chi.docx', at: 'Mục 2 · trang 1' },
  { k: 'DOCX', file: 'quy-che-lam-viec-2026.docx', at: 'Đầu văn bản · trang 1' },
];
// Quỹ đạo: bán kính (theo R), nghiêng quanh trục X và Z (độ), tốc độ (vòng/giây), pha ban đầu.
const ORBITS = [[1.22, 72, -24, 0.045, 0.2], [1.36, 64, 28, 0.036, 2.3], [1.12, 82, 6, 0.052, 4.2]] as const;

export const StoryGlobe = forwardRef<HTMLDivElement>(function StoryGlobe(_, ref) {
  return <div ref={ref} className="sg" aria-hidden="true">
    <canvas className="sg-cv"/>
    {SOURCES.map((s, i) => <div key={s.file} className="sg-chip"><i className={`is-${s.k}`}>{s.k}</i><p><small>Nguồn [{i + 1}]</small><b>{s.file}</b><span>{s.at}</span></p></div>)}
    <div className="sg-toast"><i>✓</i><p><b>Reviewer đã đối chiếu xong</b><span>Mỗi câu đều có trang gốc</span></p><small>vừa xong</small></div>
    <p className="sg-cap">Nhật ký mọi lượt chạy · lưu cả lần lỗi <em>minh họa</em></p>
  </div>;
});

type V3 = [number, number, number];
const rotX = ([x, y, z]: V3, a: number): V3 => [x, y * Math.cos(a) - z * Math.sin(a), y * Math.sin(a) + z * Math.cos(a)];
const rotY = ([x, y, z]: V3, a: number): V3 => [x * Math.cos(a) + z * Math.sin(a), y, -x * Math.sin(a) + z * Math.cos(a)];
const rotZ = ([x, y, z]: V3, a: number): V3 => [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a), z];
const D = Math.PI / 180;
// Tâm và bề rộng xấp tệp trong khung kính lúp (tỉ lệ 0..1 của khung).
const STACK = [0.72, 0.571, 0.26] as const;

/** Gọi mỗi khung hình: (time ms, độ hiện 0..1, hộp khung phim {x,y,w,h} theo px trong phần tử gốc). */
export function globeUpdater(root: HTMLElement) {
  const cv = root.querySelector('canvas')!, ctx = cv.getContext('2d')!;
  const chips = [...root.querySelectorAll<HTMLElement>('.sg-chip')], toast = root.querySelector<HTMLElement>('.sg-toast')!, cap = root.querySelector<HTMLElement>('.sg-cap')!;
  // Lưới cầu: điểm Fibonacci, mỗi điểm nối tới 4 điểm gần nhất.
  const NP = 150, P: V3[] = [];
  for (let i = 0; i < NP; i++) { const y = 1 - (2 * (i + 0.5)) / NP, r = Math.sqrt(1 - y * y), t = i * 2.399963; P.push([Math.cos(t) * r, y, Math.sin(t) * r]); }
  const E: [number, number][] = [];
  P.forEach((a, i) => {
    P.map((b, j) => [j, (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2] as const).filter(([j]) => j !== i).sort((x, y) => x[1] - y[1]).slice(0, 4)
      .forEach(([j]) => { if (!E.some(([u, v]) => (u === j && v === i) || (u === i && v === j))) E.push([i, j]); });
  });
  const BARS = Array.from({ length: 14 }, (_, i) => 0.35 + 0.65 * (((i * 47) % 23) / 22));
  let dpr = 1, last = -1, lastOn = -1;
  // img: khung kính lúp hiện tại (1440×900 gốc, xấp tệp ở toạ độ khung STACK); k: câu đang được soi (0..2).
  return (time: number, a: number, box: { x: number; y: number; w: number; h: number }, img?: ImageBitmap, k = 0) => {
    root.style.opacity = a.toFixed(3);
    if (a <= 0.001) return;
    const W = root.clientWidth, H = root.clientHeight;
    if (W * 1000 + H !== last) { last = W * 1000 + H; dpr = Math.min(window.devicePixelRatio || 1, 2); cv.width = W * dpr; cv.height = H * dpr; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    const t = time / 1000, cx = box.x + box.w * 0.67, cy = box.y + box.h * 0.47, R = box.h * 0.25;
    const proj = (p: V3): [number, number, number] => { const s = 1 / (1 - p[2] * 0.18); return [cx + p[0] * R * s, cy + p[1] * R * s, p[2]]; };
    const spin = (p: V3) => rotX(rotY(p, t * 0.16), -16 * D);
    // Quầng sáng và lõi cầu.
    let g = ctx.createRadialGradient(cx, cy, R * 0.1, cx, cy, R * 1.7);
    g.addColorStop(0, 'rgba(80,180,255,.30)'); g.addColorStop(0.55, 'rgba(60,150,255,.10)'); g.addColorStop(1, 'rgba(60,150,255,0)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R * 1.7, 0, 7); ctx.fill();
    g = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.1, cx, cy, R);
    g.addColorStop(0, 'rgba(140,215,255,.22)'); g.addColorStop(1, 'rgba(30,110,220,.06)');
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill();
    // Vành nhật ký bên dưới: đĩa dẹt có vạch chạy và các cột.
    const ry = cy + R * 1.1, rx = R * 1.45, rr = R * 0.3;
    ctx.lineWidth = 1.2; ctx.strokeStyle = 'rgba(140,215,255,.35)'; ctx.beginPath(); ctx.ellipse(cx, ry, rx, rr, 0, 0, 7); ctx.stroke();
    ctx.strokeStyle = 'rgba(140,215,255,.14)'; ctx.lineWidth = 10; ctx.beginPath(); ctx.ellipse(cx, ry, rx * 0.86, rr * 0.86, 0, 0, 7); ctx.stroke();
    ctx.lineWidth = 3;
    for (let k = 0; k < 36; k++) { const a0 = (k / 36) * Math.PI * 2 + t * 0.12; ctx.strokeStyle = `rgba(150,220,255,${Math.sin(a0) > 0 ? 0.6 : 0.2})`; ctx.beginPath(); ctx.ellipse(cx, ry, rx, rr, 0, a0, a0 + 0.08); ctx.stroke(); }
    const bars = BARS.map((hgt, i) => { const th = (i / BARS.length) * Math.PI * 2 + t * 0.05; return { th, x: cx + Math.cos(th) * rx * 0.93, y: ry + Math.sin(th) * rr * 0.93, hgt: hgt * R * 0.55, z: Math.sin(th) }; });
    const drawBars = (front: boolean) => bars.filter(b => (b.z > 0) === front).sort((p, q) => p.z - q.z).forEach(b => {
      const bw = R * 0.09, al = front ? 0.9 : 0.35;
      const gr = ctx.createLinearGradient(0, b.y - b.hgt, 0, b.y); gr.addColorStop(0, `rgba(200,240,255,${al})`); gr.addColorStop(1, `rgba(110,200,240,${al * 0.55})`);
      ctx.fillStyle = gr; ctx.fillRect(b.x - bw / 2, b.y - b.hgt, bw, b.hgt);
      ctx.fillStyle = `rgba(235,250,255,${al})`; ctx.beginPath(); ctx.ellipse(b.x, b.y - b.hgt, bw / 2, bw * 0.22, 0, 0, 7); ctx.fill();
    });
    drawBars(false);
    // Lưới cầu (cạnh phía sau mờ, phía trước rõ).
    const Q = P.map(p => proj(spin(p)));
    ctx.lineWidth = 0.8;
    for (const [i, j] of E) { const p = Q[i], q = Q[j], z = (p[2] + q[2]) / 2; ctx.strokeStyle = `rgba(150,220,255,${(0.16 + 0.5 * (z + 1) / 2).toFixed(3)})`; ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke(); }
    for (let i = 0; i < Q.length; i += 3) { const p = Q[i], tw = 0.5 + 0.5 * Math.sin(t * 2 + i); ctx.fillStyle = `rgba(210,240,255,${(0.25 + 0.6 * tw * (p[2] + 1) / 2).toFixed(3)})`; ctx.beginPath(); ctx.arc(p[0], p[1], 1.4, 0, 7); ctx.fill(); }
    // Quỹ đạo + nút sáng; thẻ nguồn bám theo nút.
    // Kính lúp + xấp tệp ở giữa quả cầu, trước lưới, sau phần quỹ đạo phía trước.
    if (img) { const iw = (R * 1.55) / STACK[2], ih = iw * 900 / 1440; ctx.drawImage(img, cx - STACK[0] * iw, cy + R * 0.06 - STACK[1] * ih, iw, ih); }
    ORBITS.forEach(([rad, tx, tz, sp, ph], i) => {
      const at = (u: number) => proj(rotZ(rotX([Math.cos(u) * rad, 0, Math.sin(u) * rad], tx * D), tz * D));
      ctx.lineWidth = 1.3;
      for (let k = 0; k < 120; k++) {
        const p = at((k / 120) * Math.PI * 2), q = at(((k + 1) / 120) * Math.PI * 2);
        ctx.strokeStyle = `rgba(120,205,255,${(0.18 + 0.5 * ((p[2] + 1.5) / 3)).toFixed(3)})`; ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]); ctx.stroke();
      }
      const n = at(t * sp * Math.PI * 2 + ph);
      const gl = ctx.createRadialGradient(n[0], n[1], 0, n[0], n[1], 16); gl.addColorStop(0, 'rgba(235,250,255,.95)'); gl.addColorStop(0.3, 'rgba(140,215,255,.6)'); gl.addColorStop(1, 'rgba(140,215,255,0)');
      ctx.fillStyle = gl; ctx.beginPath(); ctx.arc(n[0], n[1], 16, 0, 7); ctx.fill();
      const el = chips[i], d = (n[2] + 1.5) / 3;
      // Nút bên phải tâm thì thẻ mọc sang trái (và ngược lại) để không tràn mép hay đè cột chữ.
      el.style.transform = `translate(${n[0].toFixed(1)}px,${n[1].toFixed(1)}px) translate(${n[0] > cx ? -92 : -8}%,-125%) scale(${(0.82 + 0.2 * d).toFixed(3)})`;
      el.style.zIndex = n[2] > 0 ? '6' : '2'; el.style.opacity = (0.55 + 0.45 * d).toFixed(2);
    });
    drawBars(true);
    if (k !== lastOn) { lastOn = k; chips.forEach((c, i) => c.classList.toggle('is-on', i === k)); }
    const tp = (t % 9) / 9; toast.classList.toggle('is-on', tp > 0.15 && tp < 0.8);
    toast.style.left = `${cx + R * 0.55}px`; toast.style.top = `${cy - R * 1.3}px`;
    cap.style.left = `${cx}px`; cap.style.top = `${ry + rr + 18}px`;
  };
}
