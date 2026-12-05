import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ArrowUp, ArrowUpRight, Check, Link2, Lock, LockOpen, Menu, Paperclip, Sparkles, WandSparkles, X, Zap } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';
import { AssistantRobot } from '../components/robot/AssistantRobot';
import { armIntro } from '../components/StudioIntro';
import { StudioScreen } from '../components/landing/StoryNow';
import { ASKS, AskBox, KEY_MASKS, LEVELS, OfficeRoom, ROLES, SKILLS, office } from '../components/landing/PagesNow';
import { Lit, litApi } from '../components/landing/Lit';
import { quadMatrix } from '../components/landing/frames';
import '@fontsource-variable/inter-tight';
import '../styles/landing-story.css';
import '../styles/landing-pages.css';
import '../styles/landing-calm.css';
gsap.registerPlugin(useGSAP, ScrollTrigger);

// Landing bản "một bầu trời": một thế giới từ sáng tới đêm, cuộn tự nhiên, không ghim cảnh. Cách hiện chữ từng từ theo ý của các thành phần
// mã mở giấy phép MIT (Magic UI: blur-fade, text-reveal), viết lại bằng GSAP của dự án. Trời và mây: Poly Haven, CC0.
const C = '/media/calm';
/** Tách câu thành từng từ; chữ hiện theo từ khi tới tầm mắt. */
const Words = ({ children }: { children: string }) => <>{children.split(' ').map((w, i) => <span key={i}><span className="lc-w">{w}</span>{' '}</span>)}</>;
const Bot = () => <AssistantRobot size={180} interactive state="idle" colorConfig={{ shell: '#14263a', trim: '#c9d7ee', screen: '#7fd3ff' }}/>;

/** C27 ngồi trên mép cửa sổ: ảnh dựng theo đúng ánh sáng bầu trời, mặt LED vẽ thật, mắt nhìn theo con trỏ và chớp. */
const FACE = [[0.0656, 0.4231], [0.6304, 0.4325], [0.6294, 0.8751], [0.0684, 0.8449]];
function SkyBot() {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const b = box.current!, c = cv.current!, x = c.getContext('2d')!; let px = 0, py = 0, gx = 0, gy = 0, raf = 0, on = false, t0 = performance.now();
    const fit = () => { c.style.transform = quadMatrix(352, 224, FACE.map(([u, v]) => [u * b.clientWidth, v * b.clientHeight])); };
    const draw = (t: number) => {
      raf = 0; gx += (px - gx) * 0.09; gy += (py - gy) * 0.09; const blink = (t - t0) % 4300 < 130; x.clearRect(0, 0, 352, 224); x.fillStyle = '#8fd6ff'; x.shadowColor = '#3aa4ff'; x.shadowBlur = 12;
      const ox = Math.round(gx * 2), oy = Math.round(gy * 1.4);
      for (const [c0, r0, w, h] of blink ? [[6, 7, 3, 1], [13, 7, 3, 1]] : [[6, 5, 3, 4], [13, 5, 3, 4]]) for (let i = 0; i < w; i++) for (let j = 0; j < h; j++) x.fillRect((c0 + i + ox) * 16 + 2, (r0 + j + oy) * 16 + 2, 12, 12);
      if (on) raf = requestAnimationFrame(draw);
    };
    const move = (e: PointerEvent) => { const r = b.getBoundingClientRect(); px = Math.max(-1, Math.min(1, (e.clientX - r.left - r.width / 2) / 500)); py = Math.max(-1, Math.min(1, (e.clientY - r.top - r.height / 2) / 380)); };
    const ro = new ResizeObserver(fit); ro.observe(b); fit();
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting; if (on && !raf) raf = requestAnimationFrame(draw); }); io.observe(b); addEventListener('pointermove', move, { passive: true });
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); removeEventListener('pointermove', move); };
  }, []);
  return <div className="lc-bot" ref={box} aria-hidden="true"><img src={`${C}/c27.webp`} alt="" width={507} height={593}/><canvas ref={cv} width={352} height={224}/></div>;
}

/** Cửa sổ Studio ở hero: tự gõ câu hỏi, trả lời rồi gắn nguồn, theo thời gian chứ không theo cuộn. */
function playScreen(el: HTMLElement) {
  const $ = (s: string) => el.querySelectorAll(s), h = () => el.querySelector<HTMLElement>('.sv-main')!.clientHeight, ask = el.querySelector<HTMLElement>('.sv-ask')!;
  gsap.set($('.sv-tog>i'), { xPercent: 100 }); gsap.set($('.sv-tog em:nth-of-type(1)'), { color: '#6b7a8a' }); gsap.set($('.sv-tog em:nth-of-type(2)'), { color: '#1d66c9' }); gsap.set($('.sv-pan.is-src'), { opacity: 0 });
  return gsap.timeline({ paused: true, delay: 0.3, defaults: { ease: 'power3.inOut' } })
    .fromTo($('.sv-ph'), { opacity: 1 }, { opacity: 0, duration: 0.1 }, 0.5).fromTo($('.sv-type i'), { opacity: 0 }, { opacity: 1, duration: 0.02, stagger: 0.03 }, 0.6)
    .to($('.sv-send'), { scale: 0.85, duration: 0.12, yoyo: true, repeat: 1 }, '+=0.25').to($('.sv-type'), { opacity: 0, duration: 0.2 }).to($('.sv-ph'), { opacity: 1, duration: 0.3 }, '<')
    .to(ask, { y: () => h() * 0.975 - ask.offsetTop - ask.offsetHeight, duration: 1 }, '<').fromTo($('.sv-bot'), { left: '50%', top: '25%', scale: 1 }, { left: '8.5%', top: '7%', scale: 0.36, duration: 1 }, '<').to($('.sv-hello'), { opacity: 0, y: -20, duration: 0.4 }, '<')
    .fromTo($('.sv-user'), { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.7, ease: 'power3.out' }, '-=0.35').fromTo($('.sv-says span:nth-child(3)'), { opacity: 0 }, { opacity: 1, duration: 0.4 }, '<0.2')
    .fromTo($('.sv-ans'), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.6, ease: 'power3.out' }, '<0.1').fromTo($('.sv-wait'), { opacity: 0 }, { opacity: 1, duration: 0.3 }, '<').set($('.sv-line u'), { opacity: 0 }, '<')
    .to($('.sv-wait'), { opacity: 0, duration: 0.3 }, '+=1').to($('.sv-line u'), { opacity: 1, duration: 0.6, stagger: 0.5, ease: 'power1.out' })
    .to($('.sv-says span:nth-child(3)'), { opacity: 0, duration: 0.2 }, '-=0.1').to($('.sv-says span:nth-child(4)'), { opacity: 1, duration: 0.4 })
    .fromTo($('.sv-line cite'), { opacity: 0, scale: 0.7 }, { opacity: 1, scale: 1, duration: 0.5, stagger: 0.18, ease: 'back.out(1.8)' }, '<').to($('.sv-pan.is-files'), { opacity: 0, duration: 0.3 }, '<').to($('.sv-pan.is-src'), { opacity: 1, duration: 0.5 }, '<0.2');
}

const STEPS: [string, string][] = [
  ['Nạp tài liệu', 'Kéo thả PDF, Word, Excel hay ảnh chụp giấy tờ. Studio đọc, chia đoạn và nhớ từng trang.'],
  ['Đặt câu hỏi', 'Hỏi như hỏi đồng nghiệp. Studio chia việc, mỗi phần giao cho đúng Agent chuyên môn.'],
  ['Kiểm lại nguồn', 'Chạm vào câu trả lời, trang gốc mở ra ngay dòng đã dùng. Câu nào thiếu căn cứ sẽ được ghi rõ.'],
];
const FILES: [string, string, string][] = [['Hợp đồng bảo trì.pdf', 'pdf', 's00'], ['Nội quy lao động.docx', 'docx', 's01'], ['Báo cáo thu chi.xlsx', 'xlsx', 's07']];

function StepArt({ i }: { i: number }) {
  if (!i) return <div className="lc-a1">{['s02', 's07', 's00', 's04', 's12'].map((n, k) => <img key={n} src={`/media/story/${n}.webp`} alt="" style={{ '--k': k } as CSSProperties} loading="lazy"/>)}<ul>{FILES.map(([n, e]) => <li key={n}><i className={`is-${e}`}>{e}</i>{n}<Check size={17}/></li>)}</ul></div>;
  if (i === 1) return <div className="lc-a2"><div className="lc-card"><p>Hợp đồng bảo trì có gì bất lợi, ai duyệt khoản chi?</p><div><Paperclip size={18}/><WandSparkles size={18}/><span><em><Zap size={15}/>Hỏi nhanh</em><em className="is-on"><Sparkles size={15}/>Điều phối</em></span><s><ArrowUp size={18}/></s></div></div>
    <ul>{[['business', 'Kinh doanh & Pháp chế', 'Đang đọc hợp đồng'], ['software', 'Phần mềm', 'Đang đọc điều khoản sao lưu'], ['finance', 'Tài chính', 'Đang đọc quy định thanh toán']].map(([a, n, d]) => <li key={a}><i><img src={`/media/story/${a}.webp`} alt="" loading="lazy"/></i><b>{n}</b><span>{d}</span></li>)}</ul></div>;
  return <div className="lc-a3"><img src="/media/story/pg_hd_s.webp" alt="" loading="lazy"/><div className="lc-card"><p>Bên B được đơn phương chấm dứt hợp đồng, chỉ cần báo trước 05 ngày.</p><span><Link2 size={15}/>Hợp đồng, Điều 6, trang 1</span></div></div>;
}

function Keys() {
  const api = useMemo(() => litApi(6), []); const [role, setRole] = useState(1), n = ROLES[role][1];
  useEffect(() => { LEVELS.forEach((_, i) => gsap.to(api.s, { [`a${i}`]: i < n ? 1 : 0, duration: 0.5, delay: i < n ? i * 0.06 : 0, onUpdate: api.draw })); gsap.to(api.s, { a5: 0.9, duration: 0.6, onUpdate: api.draw }); }, [n, api]);
  return <><div className="lc-key"><Lit base="/media/pages/k_0.webp" lit="/media/pages/k_1.webp" masks={KEY_MASKS} api={api} gain={1.25} shape={9} skew={-0.085} w={1800} h={1800} alt="Tháp năm ngăn kính theo mức mật"/></div>
    <div className="lc-key-t"><h3>Cùng một kho, mỗi người một chìa</h3><p>{ROLES[role][2]}</p><div role="group" aria-label="Xem theo vai trò">{ROLES.map(([r], i) => <button key={r} type="button" aria-pressed={i === role} onClick={() => setRole(i)}>{r}</button>)}</div>
      <ul>{LEVELS.map((l, i) => <li key={l} className={i < n ? 'is-on' : ''}>{i < n ? <LockOpen size={16}/> : <Lock size={16}/>}{l}</li>)}</ul></div></>;
}

function Faq() {
  const [on, setOn] = useState<number | null>(0);
  return <div className="lc-faq">{ASKS.map(([q, a], i) => <div key={q} className={on === i ? 'is-on' : ''}><h3><button type="button" aria-expanded={on === i} aria-controls={`lc-a${i}`} onClick={() => setOn(on === i ? null : i)}>{q}<i aria-hidden="true"/></button></h3><div id={`lc-a${i}`} role="region" aria-label={q}><p>{a}</p></div></div>)}</div>;
}

const NAV = [['#cach-lam', 'Cách làm'], ['#doi-ngu', 'Đội Agent'], ['#kha-nang', 'Khả năng'], ['#hoi-dap', 'Hỏi đáp']];

export function LandingCalm() {
  const root = useRef<HTMLDivElement>(null); const [step, setStep] = useState(0), [menu, setMenu] = useState(false);
  useGSAP(() => {
    const el = root.current!, all = (s: string) => gsap.utils.toArray<HTMLElement>(s, el), mm = gsap.matchMedia();
    const screen = playScreen(el.querySelector<HTMLElement>('.lc-dev')!);
    mm.add('(prefers-reduced-motion: reduce)', () => { screen.progress(1); all('.lc-state .lc-w').forEach(w => { w.style.opacity = '1'; }); ['a11', 'a0', 'a1', 'a6', 'a5', 'a9', 'a4', 'a3'].forEach(k => { office.s[k] = 1; }); office.draw(); });
    mm.add('(prefers-reduced-motion: no-preference)', () => {
      // Vào trang
      gsap.timeline({ defaults: { ease: 'power3.out' } }).from('.lc-hero .lc-w', { opacity: 0, y: 26, filter: 'blur(10px)', duration: 1.1, stagger: 0.06 }, 0.1).from('.lc-hero-sub, .lc-hero-act', { opacity: 0, y: 18, duration: 1, stagger: 0.12 }, 0.6).from('.lc-win', { y: 140, opacity: 0, duration: 1.5 }, 0.55).from('.lc-bot', { y: 60, opacity: 0, duration: 1, ease: 'back.out(1.5)' }, 1.25).add(() => { screen.play(); }, 1.7);
      // Chiều sâu: trời trôi chậm, mây trước trôi nhanh hơn
      gsap.to('.lc-sky>img', { yPercent: 10, ease: 'none', scrollTrigger: { trigger: '.lc-hero', start: 'top top', end: 'bottom top', scrub: true } });
      all('.lc-cloud').forEach(c => gsap.to(c, { y: () => innerHeight * -Number(c.dataset.v ?? 0.2), ease: 'none', scrollTrigger: { trigger: c.parentElement!, start: 'top bottom', end: 'bottom top', scrub: true, invalidateOnRefresh: true } }));
      // Chữ và khối hiện một lần, cùng một nhịp cho cả trang
      all('[data-w]').forEach(h => gsap.from(h.querySelectorAll('.lc-w'), { opacity: 0, y: 22, filter: 'blur(8px)', duration: 0.95, ease: 'power3.out', stagger: 0.04, scrollTrigger: { trigger: h, start: 'top 84%', once: true } }));
      ScrollTrigger.batch('[data-u]', { start: 'top 88%', once: true, onEnter: e => gsap.fromTo(e, { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 1.1, ease: 'power3.out', stagger: 0.1, overwrite: true }) }); gsap.set('[data-u]', { opacity: 0 });
      gsap.fromTo('.lc-state .lc-w', { opacity: 0.14 }, { opacity: 1, ease: 'none', stagger: 0.5, scrollTrigger: { trigger: '.lc-state', start: 'top 76%', end: 'bottom 52%', scrub: 0.4 } });
      all('.lc-step').forEach(s => gsap.fromTo(s.querySelector('.lc-step-in'), { y: 46 }, { y: -46, ease: 'none', scrollTrigger: { trigger: s, start: 'top bottom', end: 'bottom top', scrub: true } }));
      // Văn phòng: đèn bật theo thời gian khi phòng vào tầm mắt
      const of = gsap.timeline({ paused: true, onUpdate: () => office.draw() }); of.to(office.s, { a11: 1, duration: 0.4 }).to('.nx-of-wall', { opacity: 1, duration: 0.4 }, '<'); ['a0', 'a1', 'a6', 'a5', 'a9', 'a4', 'a3'].forEach((k, i) => of.to(office.s, { [k]: 1, duration: 0.55, ease: 'power2.out' }, 0.6 + i * 0.38));
      gsap.set('.nx-of-wall', { opacity: 0 }); ScrollTrigger.create({ trigger: '.lc-office', start: 'top 45%', once: true, onEnter: () => of.play() });
      gsap.fromTo('.lc-office .nx-of-room', { yPercent: 5, scale: 1.05 }, { yPercent: -2, scale: 1, ease: 'none', scrollTrigger: { trigger: '.lc-office', start: 'top bottom', end: 'bottom top', scrub: true } });
      gsap.fromTo('.lc-night>img', { yPercent: -10 }, { yPercent: 4, ease: 'none', scrollTrigger: { trigger: '.lc-night', start: 'top bottom', end: 'bottom bottom', scrub: true } });
      return () => { Object.keys(office.s).forEach(k => { office.s[k] = 0; }); };
    });
    all('.lc-step').forEach((s, i) => ScrollTrigger.create({ trigger: s, start: 'top 55%', end: 'bottom 55%', onToggle: t => t.isActive && setStep(i) }));
    ScrollTrigger.create({ start: 60, end: 9e6, onToggle: t => el.classList.toggle('is-off', t.isActive) }); ScrollTrigger.create({ trigger: '.lc-night', start: 'top 40', end: 9e6, onToggle: t => el.classList.toggle('is-night', t.isActive) });
    void document.fonts.ready.then(() => ScrollTrigger.refresh());
  }, { scope: root });
  // Bánh xe chuột: cuộn đầm và êm; bàn di, bàn phím, cảm ứng giữ nguyên của trình duyệt.
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce), (pointer: coarse)').matches) return;
    let to = scrollY, raf = 0, at = scrollY;
    const run = () => { at += (to - at) * 0.13; if (Math.abs(to - at) < 0.6) { at = to; raf = 0; } else raf = requestAnimationFrame(run); scrollTo(0, at); };
    const wheel = (e: WheelEvent) => { if (e.ctrlKey || e.shiftKey || e.defaultPrevented || Math.abs(e.deltaY) < 50 || e.deltaMode) return; e.preventDefault(); if (!raf) { at = scrollY; to = at; } to = Math.max(0, Math.min(document.documentElement.scrollHeight - innerHeight, to + e.deltaY)); if (!raf) raf = requestAnimationFrame(run); };
    const stop = () => { cancelAnimationFrame(raf); raf = 0; }; addEventListener('wheel', wheel, { passive: false }); addEventListener('keydown', stop); addEventListener('pointerdown', stop);
    return () => { stop(); removeEventListener('wheel', wheel); removeEventListener('keydown', stop); removeEventListener('pointerdown', stop); };
  }, []);
  const H = ({ children, sub }: { children: string; sub?: ReactNode }) => <div className="lc-head"><h2 data-w=""><Words>{children}</Words></h2>{sub && <p data-u="">{sub}</p>}</div>;
  return <div className="lc" ref={root}>
    <a className="lc-skip" href="#noi-dung">Đến nội dung chính</a>
    <header className="lc-top"><Link to="/" aria-label="OrchestrIQ Studio, trang chủ"><BrandLogo showSubtitle={false}/></Link><nav aria-label="Điều hướng chính">{NAV.map(([h, t]) => <a key={h} href={h}>{t}</a>)}</nav><div><Link to="/login">Đăng nhập</Link><Link to="/studio" onClick={armIntro} className="lc-btn">Mở Studio</Link><button type="button" aria-label={menu ? 'Đóng menu' : 'Mở menu'} aria-expanded={menu} onClick={() => setMenu(!menu)}>{menu ? <X size={20}/> : <Menu size={20}/>}</button></div></header>
    {menu && <nav className="lc-menu" aria-label="Điều hướng di động">{NAV.map(([h, t]) => <a key={h} href={h} onClick={() => setMenu(false)}>{t}</a>)}<Link to="/login">Đăng nhập</Link></nav>}
    <main id="noi-dung">
      <section className="lc-hero">
        <div className="lc-sky" aria-hidden="true"><img src={`${C}/sky.webp`} alt="" width={2400} height={1500} fetchPriority="high"/></div>
        <img className="lc-cloud is-1" data-v=".1" src={`${C}/cloud1.webp`} alt="" aria-hidden="true"/><img className="lc-cloud is-2" data-v=".16" src={`${C}/cloud2.webp`} alt="" aria-hidden="true"/>
        <h1><Words>Hỏi tài liệu của bạn.</Words><br/><Words>Có câu trả lời, có nguồn.</Words></h1>
        <p className="lc-hero-sub">OrchestrIQ Studio đọc hợp đồng, nội quy, báo cáo của bạn, trả lời bằng tiếng Việt và mở đúng trang, đúng dòng đã dùng.</p>
        <div className="lc-hero-act"><Link to="/studio" onClick={armIntro} className="lc-btn is-big">Mở Studio<ArrowUpRight size={19}/></Link><a href="#cach-lam" className="lc-btn is-big is-glass">Xem cách làm</a></div>
        <div className="lc-win"><SkyBot/><div className="lc-glass"><div className="lc-dev" aria-hidden="true"><div className="sv-screen"><StudioScreen bot={<Bot/>}/></div></div></div></div>
      </section>
      <section className="lc-state lc-wrap"><p><Words>Tài liệu thì dài. Câu trả lời thường chỉ nằm ở một dòng. Studio tìm đúng dòng ấy và đặt nó trước mắt bạn.</Words></p></section>
      <section className="lc-how lc-wrap" id="cach-lam">
        <H sub="Ba việc, làm một lần là quen.">Từ chồng hồ sơ đến một câu trả lời</H>
        <div className="lc-steps"><ol>{STEPS.map(([t, d], i) => <li key={t} className={i === step ? 'is-on' : ''}><b>{t}</b><p>{d}</p></li>)}</ol>
          <div>{STEPS.map(([t, d], i) => <article key={t} className={`lc-step is-${i}`}><div className="lc-step-in"><StepArt i={i}/></div><footer><b>{t}</b><p>{d}</p></footer></article>)}</div></div>
      </section>
      <section className="lc-office" id="doi-ngu"><div className="lc-office-in"><H sub="Mỗi câu hỏi chỉ đánh thức đúng người cần. Rê vào một bàn để gặp Agent ở đó.">Mười một Agent, cùng một văn phòng</H><OfficeRoom/></div></section>
      <section className="lc-can lc-wrap" id="kha-nang">
        <H sub="Những việc giấy tờ lặp lại mỗi tuần, làm ngay trên tài liệu của bạn.">Đọc xong rồi, làm luôn việc</H>
        <div className="lc-grid">
          <article className="lc-cell is-doc" data-u=""><div><img src="/media/pages/paper6/f00.webp" alt="" loading="lazy"/></div><h3>Soạn văn bản đúng thể thức</h3><p>16 loại, từ tờ trình, công văn tới biên bản. Tải Word hoặc in ra PDF.</p></article>
          <article className="lc-cell is-skill" data-u=""><div>{SKILLS.slice(0, 12).map(([I, t, c]) => <span key={t} className={`is-${c}`}><i>{I}</i>{t}</span>)}</div><h3>16 kỹ năng có sẵn</h3><p>Rà hợp đồng, so phiên bản, xét điều kiện. Chọn tài liệu rồi bấm chạy.</p></article>
          <article className="lc-cell is-key" data-u=""><Keys/></article>
          <article className="lc-cell is-home" data-u=""><img src={`${C}/sky.webp`} alt="" loading="lazy"/><SkyBot/><img className="lc-seat" src={`${C}/cloud1.webp`} alt="" loading="lazy"/><div><h3>Ở lại trên máy của bạn</h3><p>Mô hình, kho tài liệu và câu trả lời đều nằm trên máy chủ bạn cài.</p></div></article>
        </div>
      </section>
      <section className="lc-num lc-wrap" id="nghien-cuu"><H sub="Số nào đã chạy thì ghi, kèm giới hạn. Số nào chưa đo thì ghi là chưa đo.">Nói bằng số đã đo</H>
        <dl><div data-u=""><dt>câu giao đúng chuyên gia</dt><dd>71<small>/75</small></dd></div><div data-u=""><dt>câu trả lời đúng</dt><dd>72<small>/82</small></dd></div><div data-u=""><dt>người chấm độc lập</dt><dd className="is-no">Chưa đo</dd></div></dl><p data-u="">Bộ câu hỏi khóa trước khi chạy, mô hình qwen3:4b. Đáp án mẫu do AI soạn và chấm bằng máy, đang chờ người chấm mù.</p></section>
      <section className="lc-ask lc-wrap" id="hoi-dap"><H>Trước khi bắt đầu</H><Faq/></section>
      <section className="lc-night"><img src={`${C}/night.webp`} alt="" aria-hidden="true" loading="lazy"/>
        <div className="lc-end"><h2 data-w=""><Words>Thử với tài liệu của chính bạn</Words></h2><p data-u="">Gõ câu hỏi ở đây, Studio mở ra với câu đó đã nằm sẵn trong ô chat.</p><div data-u=""><AskBox onOpen={armIntro}/></div></div>
        <footer className="lc-foot"><div><BrandLogo theme="dark" showSubtitle={false}/><nav aria-label="Liên kết chân trang">{NAV.map(([h, t]) => <a key={h} href={h}>{t}</a>)}<Link to="/studio">Mở Studio</Link><Link to="/register">Tạo tài khoản</Link></nav></div><p>© 2026 OrchestrIQ Studio. Ảnh bầu trời: Poly Haven, CC0. Hồ sơ trên trang là minh họa.</p></footer>
      </section>
    </main>
  </div>;
}
