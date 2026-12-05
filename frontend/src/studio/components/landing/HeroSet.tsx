// Trang mở đầu: C27 dựng thật (75 góc, heroset.py) xoay đầu theo con trỏ, mặt LED vẽ trực tiếp bằng chính bộ mặt của Robot; hồ sơ thật quấn quanh, vượt ra khỏi khung.
import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowUp, Play } from 'lucide-react';
import { armIntro } from '../StudioIntro';
import { drawLEDMatrix, RobotController } from '../robot/robotEngine';
import { quadMatrix } from './frames';
import S from './heroset.json';

const COLS = 25, FACES = S.faces as unknown as Record<string, [number, number][]>, ASK = ['Hợp đồng này có gì bất lợi?', 'Nghỉ bốn ngày thì ai duyệt?', 'Khoản nào chi vượt kế hoạch?'];
const url = (j: number, i: number) => `/media/heroset/b${j}_${String(i).padStart(2, '0')}.webp`;
export function HeroSet({ live, onVideo, notice }: { live: boolean; onVideo: () => void; notice?: ReactNode }) {
  const root = useRef<HTMLElement>(null), view = useRef<HTMLCanvasElement>(null), face = useRef<HTMLCanvasElement>(null), go = useNavigate();
  const [q, setQ] = useState(''), [k, setK] = useState(0), [n, setN] = useState(live ? 0 : 99);
  useEffect(() => { if (!live || q) return; const s = ASK[k], t = setTimeout(() => { if (n < s.length) setN(n + 1); else { setK((k + 1) % ASK.length); setN(0); } }, n < s.length ? (n ? 46 : 600) : 2600); return () => clearTimeout(t); }, [live, q, k, n]);
  useEffect(() => {
    const el = root.current!, art = el.querySelector<HTMLElement>('.lnh-art')!, cv = view.current!, x = cv.getContext('2d')!, fc = face.current!, fx = fc.getContext('2d')!, led = new RobotController('idle'), maps = new Map<string, ImageBitmap>(), ac = new AbortController();
    const [x0, y0, x1, y1] = S.box; let raf = 0, dead = false, on = true, last = performance.now(), tx = 0, ty = 0, cx = 0, cy = 0, key = '', idle = 0; cv.width = x1 - x0; cv.height = y1 - y0; fc.width = 352; fc.height = 224;
    const get = async (j: number, i: number) => { const r = await fetch(url(j, i), { signal: ac.signal }); if (r.ok && !dead) maps.set(`${j}_${i}`, await createImageBitmap(await r.blob())); };
    const draw = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now; idle += dt; if (idle > 4 && live) { tx = Math.sin(now / 1900) * 0.45; ty = Math.sin(now / 2700) * 0.3; }
      cx += (tx - cx) * Math.min(1, dt * 6.5); cy += (ty - cy) * Math.min(1, dt * 6.5);
      const i = Math.round((cx + 1) / 2 * (COLS - 1)), j = cy < -0.33 ? 0 : cy > 0.33 ? 2 : 1; let id = `${j}_${i}`; if (!maps.has(id)) id = maps.has(`1_${i}`) ? `1_${i}` : key || '1_12'; const b = maps.get(id); if (!b) return;
      if (id !== key) { key = id; x.clearRect(0, 0, cv.width, cv.height); x.drawImage(b, 0, 0); }
      const f = led.update(dt); if (f) drawLEDMatrix(fx, { ...f.face, lookX: cx * 2, lookY: cy * 1.2 }, 'idle', '#8fd8ff', fc.width, fc.height);
      const W = art.clientWidth, H = W * S.h / S.w; fc.style.transform = quadMatrix(352, 224, FACES[id].map(([u, v]) => [u * W, v * H] as [number, number]));
      art.style.setProperty('--px', cx.toFixed(3)); art.style.setProperty('--py', cy.toFixed(3));
    };
    const loop = (t: number) => { if (on) draw(t); else last = t; raf = requestAnimationFrame(loop); };
    void (async () => { await get(1, 12); if (dead) return; art.classList.add('is-on'); raf = requestAnimationFrame(loop); if (!live) return; const L: [number, number][] = []; for (let d = 1; d <= 12; d++) L.push([1, 12 - d], [1, 12 + d]); for (const j of [0, 2]) for (let i = 0; i < COLS; i++) L.push([j, i]); let p = 0; await Promise.all(Array.from({ length: 6 }, async () => { while (p < L.length && !dead) { const [j, i] = L[p++]; await get(j, i).catch(() => {}); } })); })().catch(() => {});
    const move = (e: PointerEvent) => { if (e.pointerType !== 'mouse' || !live || !on) return; const r = art.getBoundingClientRect(); idle = 0; tx = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / (innerWidth * 0.42))); ty = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height * 0.42) / (innerHeight * 0.5))); };
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting; }); io.observe(el); addEventListener('pointermove', move, { passive: true });
    return () => { dead = true; ac.abort(); cancelAnimationFrame(raf); io.disconnect(); removeEventListener('pointermove', move); maps.forEach(m => m.close()); };
  }, [live]);
  const send = (e: FormEvent) => { e.preventDefault(); const t = (q || ASK[k]).trim().slice(0, 500); try { sessionStorage.setItem('orchestriq-ask', t); } catch { /* Trình duyệt chặn lưu: vẫn mở Studio. */ } armIntro(); go('/studio'); };
  const [x0, y0, x1, y1] = S.box, pc = (a: number, b: number) => `${a / b * 100}%`;
  return <section className="lnh" ref={root}><div className="lnh-in">
    <div className="lnh-copy">
      <p className="lnh-k">Trợ lý hồ sơ nội bộ</p>
      <h1>Trả lời đúng<br/>từ <b>hồ sơ</b><br/>của bạn</h1>
      <p className="lnh-sub">11 Agent chuyên môn cùng đọc hợp đồng, nội quy, báo cáo. Mỗi câu trả lời chỉ đúng trang, đúng dòng.</p>
      <div className="lnh-act"><Link to="/studio" onClick={armIntro} className="lnh-cta">Mở Studio</Link><button type="button" className="lnh-play" onClick={onVideo}><Play size={15} fill="currentColor"/>Xem video 1 phút</button></div>
      <ul className="lnh-pills">{['Hợp đồng', 'Nhân sự', 'Tài chính', 'Học vụ', 'Marketing', 'Phần mềm'].map(t => <li key={t}>{t}</li>)}</ul>
      {notice}
    </div>
    <div className="lnh-art">
      <svg className="lnh-panel" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true"><path fill="#0f3a78" d="M86 0H740L1000 212V914A86 86 0 0 1 914 1000H86A86 86 0 0 1 0 914V86A86 86 0 0 1 86 0Z"/><path fill="#cfe0f6" d="M740 0V142A70 70 0 0 0 810 212H1000Z"/></svg>
      <div className="lnh-fig"><div>
        <img src="/media/heroset/back.webp" alt="" width={S.w} height={S.h}/>
        <canvas ref={view} role="img" aria-label="Robot C27 giữa các trang hồ sơ" style={{ left: pc(x0, S.w), top: pc(y0, S.h), width: pc(x1 - x0, S.w) }}/>
        <canvas className="lnh-led" ref={face} aria-hidden="true"/>
        <img className="lnh-front" src="/media/heroset/front.webp" alt="" width={S.w} height={S.h}/>
      </div></div>
      <form className="lnh-ask" onSubmit={send}><label className="lnh-sr" htmlFor="lnh-q">Câu hỏi của bạn</label><input id="lnh-q" value={q} onChange={e => setQ(e.target.value)} placeholder={ASK[k].slice(0, n)} maxLength={500} autoComplete="off" enterKeyHint="go"/><button type="submit" aria-label="Gửi câu hỏi và mở Studio"><ArrowUp size={19}/></button></form>
    </div>
  </div></section>;
}
