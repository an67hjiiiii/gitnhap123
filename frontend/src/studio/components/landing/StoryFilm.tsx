// Câu chuyện: một cú máy liền dựng bằng Blender (docs/research/landing-2026-11-30/blender/story3.py), phát theo cuộn trên nền mực loang của landing gốc.
// Dòng hồ sơ trôi → vỡ ra → đúng ba Agent nhận phần của mình → ba trang quay lại, mỗi câu nối về đúng dòng. Nội dung hồ sơ là minh họa.
import { Fragment, useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Link2, Sparkles } from 'lucide-react';
import { FrameStrip } from './frames';
import { StorySky, storyFx } from './PaperStory';

const N = 132, FW = 1766, FH = 994;
const src = (i: number) => `/media/story3/f${String(i).padStart(3, '0')}.webp`;
export const STORY: { tag: string; title: ReactNode; body: string }[] = [
  { tag: 'Thói quen', title: <>Câu trả lời của AI nghe rất <i>trôi chảy.</i></>, body: 'Đưa cả chồng hồ sơ vào, vài giây sau đã có một đoạn văn gọn gàng, đâu ra đấy.' },
  { tag: 'Rủi ro', title: <>Nhưng thử hỏi lại: <i>lấy ở đâu ra?</i></>, body: 'Không câu nào chỉ được mình nằm ở trang nào. Muốn chắc, bạn phải tự lật lại từng tờ.' },
  { tag: 'Cách khác', title: <>Vậy hãy giao cho <i>đúng người đọc.</i></>, body: 'C27 lập kế hoạch, kiểm lại kế hoạch rồi mới giao việc. Mỗi chuyên gia chỉ mở phần hồ sơ của mình.' },
  { tag: 'Dấu vết', title: <>Câu nào cũng <i>dắt về đúng dòng.</i></>, body: 'Chạm vào một câu, trang gốc mở ra ngay chỗ đã dùng. Không tìm được, Studio ghi thẳng: Chưa thấy nguồn.' },
];
const LINES = [
  { text: 'Bên B được chấm dứt hợp đồng, chỉ cần báo trước 05 ngày.', at: 'Hợp đồng, Điều 6', c: '#8fc2ff' },
  { text: 'Dữ liệu được sao lưu hằng tuần, vào tối Chủ nhật.', at: 'Điều khoản sao lưu, Mục 1', c: '#8fc2ff' },
  { text: 'Khoản chi 120 triệu do Giám đốc Tài chính duyệt.', at: 'Quy định thanh toán, Mục 4', c: '#8fc2ff' },
];
const CREW: [string, number][] = [['Kinh doanh & Pháp chế', 0.478], ['Phần mềm', 0.688], ['Tài chính', 0.897]];
// Chương bắt đầu ở các mốc tiến độ này; cùng mốc với cảnh dựng.
const AT = [0, 0.245, 0.45, 0.715, 1];
const film = { t: 0, draw: () => {}, map: [] as { a: [number, number]; b: [number, number] }[] };

/** Khung hình vừa bề ngang, neo góc phải dưới: chuyên gia thứ ba không bị cắt, ba trang không trượt đè lên chữ. */
function cover(w: number, h: number) { const k = Math.min(w / FW, (h * 0.935) / FH); return { k, x: w - FW * k, y: h - FH * k, w: FW * k, h: FH * k }; }

const words = (node: ReactNode): ReactNode => {
  let w = 0;
  const sp = (s: string) => s.split(/(\s+)/).map((t, i) => !t.trim() ? t : <span key={i} className="lns-w" style={{ transitionDelay: `${w++ * 45}ms` }}>{t}</span>);
  const el = node as { props: { children: ReactNode[] } };
  return el.props.children.map((c, i) => typeof c === 'string' ? <Fragment key={i}>{sp(c)}</Fragment> : <i key={i}>{sp((c as { props: { children: string } }).props.children)}</i>);
};
const TITLES = STORY.map(c => words(c.title));

export function StoryFilm({ pinned }: { pinned: boolean }) {
  const cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!pinned) return;
    const c = cv.current!, x = c.getContext('2d')!, strip = new FrameStrip(src, N, 8); let raf = 0, dead = false, W = 0, H = 0, d = 1;
    const size = () => { W = c.clientWidth; H = c.clientHeight; d = Math.min(1.25, Math.max(1, devicePixelRatio || 1)); c.width = Math.round(W * d); c.height = Math.round(H * d); film.draw(); };
    const paint = () => { raf = 0; const b = strip.get(Math.round(film.t * (N - 1))); x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, W, H); if (!b) return; const r = cover(W, H); x.drawImage(b, r.x, r.y, r.w, r.h);
      // Màn rất rộng: mép trái khung hình mờ dần, không lộ đường cắt.
      if (r.x > 1) { const g = x.createLinearGradient(r.x, 0, r.x + r.w * 0.12, 0); g.addColorStop(0, '#000'); g.addColorStop(1, 'rgba(0,0,0,0)'); x.globalCompositeOperation = 'destination-out'; x.fillStyle = g; x.fillRect(0, 0, r.x + r.w * 0.12, H); x.globalCompositeOperation = 'source-over'; } };
    film.draw = () => { if (!raf) raf = requestAnimationFrame(paint); };
    const io = new IntersectionObserver(([e]) => { if (!e.isIntersecting) return; io.disconnect(); void (async () => {
      const m = await fetch('/media/story3/map.json').then(r => r.json()).catch(() => []); film.map = m; await strip.load(0); if (dead) return; film.draw(); setTimeout(film.draw, 80); await strip.loadAll(); if (!dead) { film.draw(); setTimeout(film.draw, 140); }
    })().catch(() => {}); }, { rootMargin: '2600px 0px' });
    io.observe(c); const ro = new ResizeObserver(size); ro.observe(c);
    // Khung vừa giải mã xong có thể mịn hơn khung đang vẽ: vẽ lại khi dừng cuộn.
    const settle = () => { film.draw(); setTimeout(film.draw, 90); }; ScrollTrigger.addEventListener('scrollEnd', settle);
    return () => { dead = true; film.draw = () => {}; cancelAnimationFrame(raf); io.disconnect(); ro.disconnect(); ScrollTrigger.removeEventListener('scrollEnd', settle); strip.destroy(); };
  }, [pinned]);
  if (!pinned) return <section className="lns is-flow" id="cau-chuyen">{STORY.map((c, i) => <article key={c.tag} className={i > 1 ? 'is-dark' : ''}><div><h2>{c.title}</h2><p>{c.body}</p></div><img src={`/media/story3/s${i + 1}.webp`} alt="" width={1000} height={860} loading="lazy"/></article>)}</section>;
  return <section className="v4-paper lns" id="cau-chuyen" data-ch={0} data-mode="pin"><div className="v4-paper-inner lns-pin">
    <div className="v4-dark" aria-hidden="true"/><StorySky/><i className="v4-paper-stage lns-ink" aria-hidden="true"/>
    <canvas className="lns-film ln-st" ref={cv} role="img" aria-label="Hồ sơ trôi thành dòng, bung ra, ba Agent nhận đúng phần của mình rồi đưa lại ba trang có dòng được tô"/>
    <div className="lns-copy" aria-live="polite">{STORY.map((c, i) => <div key={c.tag} className={i ? '' : 'is-on'} aria-hidden={i > 0}><h2>{TITLES[i]}</h2><p>{c.body}</p></div>)}
      <ul className="lns-src">{LINES.map(l => <li key={l.at} style={{ '--c': l.c } as React.CSSProperties}><span>{l.text}</span><cite><Link2 size={13}/>{l.at}</cite></li>)}</ul>
    </div>
    <div className="lns-ans" aria-hidden="true"><b><Sparkles size={15}/>Trợ lý AI</b>{LINES.map(l => <p key={l.at}><u>{l.text.split(' ').map((w, j) => <s key={j}>{w} </s>)}</u><em>Nguồn?</em></p>)}</div>
    {CREW.map(([n], i) => <p key={n} className="lns-crew" style={{ '--c': LINES[i].c } as React.CSSProperties} aria-hidden="true">{n}</p>)}
    <svg className="lns-threads" aria-hidden="true">{LINES.map(l => <g key={l.at} stroke={l.c} fill={l.c}><path/><circle r="6"/></g>)}</svg>
    <div className="lns-tabs" aria-hidden="true">{STORY.map((c, i) => <span key={c.tag} className={i ? '' : 'is-on'}>{c.tag}<b/></span>)}</div>
    <small className="lns-note">Hồ sơ và câu trả lời là minh họa</small>
  </div></section>;
}

/** Gắn chuyển động cuộn; gọi sau khi ScrollSmoother đã tạo. */
export function setupStoryFilm(root: HTMLElement, sfx: { paper: () => void; over: () => void; scan: () => void; done: () => void }) {
  const sec = root.querySelector<HTMLElement>('.lns[data-mode=pin]'); if (!sec) return;
  const $ = (s: string) => gsap.utils.toArray<HTMLElement>(s, sec), copies = $('.lns-copy>div'), tabs = $('.lns-tabs span'), bars = $('.lns-tabs b'), gs = [...sec.querySelectorAll('.lns-threads g')], src_ = $('.lns-src li'), crew = $('.lns-crew');
  const pin = sec.querySelector<HTMLElement>('.lns-pin')!, fx = { th: [0, 0, 0], crew: 0 }; let ch = 0;
  const draw = () => {
    film.draw(); const W = pin.clientWidth, H = pin.clientHeight, r = cover(W, H);
    crew.forEach((el, i) => { el.style.transform = `translate(${(r.x + CREW[i][1] * r.w).toFixed(1)}px,${(r.y + 0.945 * r.h).toFixed(1)}px) translate(-50%,-50%)`; el.style.opacity = String(Math.max(0, Math.min(1, fx.crew * 3 - i * 0.7))); });
    const b = pin.getBoundingClientRect();
    gs.forEach((g, i) => {
      const k = fx.th[i], m = film.map[i]; (g as SVGElement).style.opacity = k > 0.01 && m ? '1' : '0'; if (k <= 0.01 || !m) return;
      const li = src_[i].getBoundingClientRect(), x0 = li.right - b.left + 6, y0 = li.top - b.top + li.height / 2, x1 = r.x + m.a[0] * r.w - 8, y1 = r.y + m.a[1] * r.h;
      // Trang 2, 3: sợi chỉ chạy dưới chân các trang trước, vòng lên khe giữa hai trang rồi tới đúng dòng.
      const lane = r.y + r.h * [0, 0.535, 0.56][i], up = x1 - 22, [p, dot] = [...g.children] as [SVGPathElement, SVGCircleElement];
      p.setAttribute('d', i === 0 ? `M${x0} ${y0}C${x0 + 40} ${y0} ${x1 - 46} ${y1} ${x1} ${y1}` : `M${x0} ${y0}C${x0 + 50} ${y0} ${x0 + 30} ${lane} ${x0 + 90} ${lane}L${up - 34} ${lane}Q${up} ${lane} ${up} ${lane - 34}L${up} ${y1 + 22}Q${up} ${y1} ${x1} ${y1}`);
      const L = p.getTotalLength(); p.style.strokeDasharray = `${L}`; p.style.strokeDashoffset = `${L * (1 - k)}`; const e = p.getPointAtLength(L * k); dot.setAttribute('cx', `${e.x}`); dot.setAttribute('cy', `${e.y}`);
    });
  };
  const chapter = (n: number) => { if (n === ch) return; if (n < ch) sfx.paper(); else if (n === 1) sfx.over(); else if (n === 2) sfx.scan(); else sfx.done(); ch = n; sec.dataset.ch = String(n); copies.forEach((c, i) => { c.classList.toggle('is-on', i === n); c.setAttribute('aria-hidden', String(i !== n)); }); tabs.forEach((c, i) => c.classList.toggle('is-on', i === n)); };
  gsap.fromTo('.lns-film', { yPercent: 16, opacity: 0 }, { yPercent: 0, opacity: 1, ease: 'none', scrollTrigger: { trigger: sec, start: 'top 80%', end: 'top 10%', scrub: 0.6, onEnter: sfx.paper } });
  gsap.timeline({ defaults: { ease: 'none' }, onUpdate: draw, scrollTrigger: { trigger: sec, start: 'top top', end: () => `+=${Math.round(innerHeight * 4.6)}`, pin: '.lns-pin', scrub: 0.6, anticipatePin: 1, invalidateOnRefresh: true, fastScrollEnd: false, onRefresh: draw,
    onUpdate: s => { const p = s.progress; chapter(AT.findIndex((a, i) => p < (AT[i + 1] ?? 9) && p >= a) > 3 ? 3 : Math.max(0, AT.findIndex((a, i) => p < (AT[i + 1] ?? 9) && p >= a))); bars.forEach((b, i) => gsap.set(b, { scaleX: gsap.utils.clamp(0, 1, (p - AT[i]) / (AT[i + 1] - AT[i])) })); } } })
    .fromTo(film, { t: 0 }, { t: 1, duration: 0.96 }, 0)
    // Câu trả lời tự viết ra, rồi bị hỏi nguồn từng câu
    .fromTo('.lns-ans', { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.035 }, 0.02)
    .fromTo('.lns-ans s', { opacity: 0 }, { opacity: 1, stagger: 0.005, duration: 0.004 }, 0.05)
    .fromTo('.lns-ans', { left: '63%', top: '61%' }, { left: '50%', top: '36%', duration: 0.11, ease: 'power2.inOut' }, 0.235)
    .fromTo('.lns-ans em', { opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1, stagger: 0.028, duration: 0.025 }, 0.31)
    .to('.lns-ans u', { '--bad': 1, stagger: 0.028, duration: 0.025 }, 0.31)
    .to('.lns-ans', { opacity: 0, scale: 0.9, duration: 0.035 }, 0.43)
    // Mực loang
    .fromTo('.v4-dark', { clipPath: 'inset(0% 0% 100% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', duration: 0.1 }, 0.41)
    .fromTo(storyFx, { dark: 0 }, { dark: 1, duration: 0.135, ease: 'power1.inOut' }, 0.39)
    .fromTo(fx, { crew: 0 }, { crew: 1, duration: 0.06 }, 0.6).to(fx, { crew: 0, duration: 0.03 }, 0.69)
    .fromTo(src_, { opacity: 0, y: 18 }, { opacity: 1, y: 0, stagger: 0.05, duration: 0.03 }, 0.78)
    .to(fx.th, { 0: 1, duration: 0.06 }, 0.84).to(fx.th, { 1: 1, duration: 0.06 }, 0.88).to(fx.th, { 2: 1, duration: 0.06 }, 0.92)
    .to({}, { duration: 0.03 }, 0.985);
  return () => { storyFx.dark = 0; film.t = 0; };
}
