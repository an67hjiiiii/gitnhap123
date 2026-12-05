// Landing bản 3: lấy landing gốc làm nền (header, video, nền mực, kịch bản, khả năng, nghiên cứu, hỏi đáp, kết trang) rồi nâng từng phần.
// Lớp riêng mang tiền tố ln*, CSS ở styles/landing-new.css.
import { useCallback, useEffect, useRef, useState } from 'react';
import type { MouseEvent as ME, PointerEvent as PE } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ScrollSmoother } from 'gsap/ScrollSmoother';
import { SplitText } from 'gsap/SplitText';
import { ArrowRight, ArrowUp, ArrowUpRight, Menu, Volume2, VolumeX, X } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';
import { armIntro } from '../components/StudioIntro';
import { HeroSet } from '../components/landing/HeroSet';
import set from '../components/landing/heroset.json';
import { FilmExpand, setupFilm } from '../components/landing/FilmExpand';
import { StoryFilm, setupStoryFilm } from '../components/landing/StoryFilm';
import { NightWords, setupNight } from '../components/landing/AgentsReveal';
import { OfficeDemo } from '../components/landing/OfficeDemo';
import { DocFlip, Scanner, setupFeatures } from '../components/landing/Features';
import { CapsPage2, CasesPage, ResearchPage2, setupClosing } from '../components/landing/Closing';
import { ASKS } from '../components/landing/PagesNow';
import { setSound, sfx, soundPref } from '../components/landing/sound';
import '@fontsource/be-vietnam-pro/800.css';
import '@fontsource-variable/inter-tight';
import '../styles/landing-2026.css';
import '../styles/landing-paper.css';
import '../styles/landing-hero.css';
import '../styles/landing-new.css';
gsap.registerPlugin(useGSAP, ScrollTrigger, ScrollSmoother, SplitText);
ScrollTrigger.config({ ignoreMobileResize: true, limitCallbacks: true });

const NAV = [['#cau-chuyen', 'Câu chuyện'], ['#van-phong', 'Văn phòng'], ['#tinh-nang', 'Tính năng'], ['#kha-nang', 'Khả năng'], ['#nghien-cuu', 'Nghiên cứu']];
const CTA = ['Thử với bài toán', 'của chính bạn.'];
function CtaTitle({ onRipple }: { onRipple: (e: ME<HTMLElement>) => void }) {
  return <h2 className="lp-cta-title" aria-label={CTA.join(' ')} onClick={onRipple}>{CTA.map((line, li) => { const ws = line.normalize('NFC').split(' '); let k = 0;
    return <span key={line} className={`lp-cta-line${li ? ' is-accent' : ''}`} aria-hidden="true">{ws.map((w, wi) => <span key={wi}>{wi > 0 && ' '}<span className="lp-cw">{[...w].map(c => { k++; return <span key={k} className="lp-ch" style={li ? { color: '#8fc2ff' } : undefined}><i>{c}</i></span>; })}</span></span>)}</span>; })}</h2>;
}

export function LandingNew() {
  const root = useRef<HTMLDivElement>(null);
  const [full, setFull] = useState(() => { try { return localStorage.getItem('orchestriq-motion-v2') !== 'auto'; } catch { return true; } });
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [wide, setWide] = useState(() => matchMedia('(min-width: 1024px) and (min-height: 600px)').matches);
  const [menu, setMenu] = useState(false), [sound, setSnd] = useState(soundPref);
  useEffect(() => { const a = matchMedia('(prefers-reduced-motion: reduce)'), b = matchMedia('(min-width: 1024px) and (min-height: 600px)'), f = () => { setReduced(a.matches); setWide(b.matches); }; a.addEventListener('change', f); b.addEventListener('change', f); return () => { a.removeEventListener('change', f); b.removeEventListener('change', f); }; }, []);
  useEffect(() => { try { localStorage.setItem('orchestriq-motion-v2', full ? 'full' : 'auto'); } catch { /* Trình duyệt chặn lưu tùy chọn. */ } }, [full]);
  useEffect(() => { setSound(sound); }, [sound]);
  useEffect(() => { if (!menu) return; const k = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenu(false); }; addEventListener('keydown', k); return () => removeEventListener('keydown', k); }, [menu]);
  const live = full || !reduced, pinned = live && wide;
  const jump = (e: ME<HTMLElement>) => { const href = (e.target as HTMLElement).closest('a')?.getAttribute('href'); if (!href?.startsWith('#') || href.length < 2) return; sfx.whoosh(); const t = document.querySelector(href), sm = ScrollSmoother.get(); if (!t || !sm) return; e.preventDefault(); sm.scrollTo(t, true, href === '#noi-dung' ? 'top top' : 'top 60px'); };
  const toFilm = useCallback(() => { const t = document.querySelector('#video'), sm = ScrollSmoother.get(); if (t && sm) sm.scrollTo(sm.offset(t, 'top top') + innerHeight * 1.2, true); else t?.scrollIntoView({ behavior: 'smooth' }); }, []);
  // Kết trang: đèn theo con trỏ và sóng chữ, giữ nguyên cách làm của landing gốc.
  const chars = useRef<{ el: HTMLElement; x: number; y: number }[]>([]);
  const ctaMove = (e: PE<HTMLElement>) => { if (e.pointerType !== 'mouse' || !live) return; const s = e.currentTarget, r = s.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; s.style.setProperty('--mx', `${x}px`); s.style.setProperty('--my', `${y}px`); if (!chars.current.length) chars.current = [...s.querySelectorAll<HTMLElement>('.lp-ch')].map(el => { const b = el.getBoundingClientRect(); return { el, x: b.left - r.left + b.width / 2, y: b.top - r.top + b.height / 2 }; }); for (const c of chars.current) c.el.style.setProperty('--lift', Math.max(0, 1 - Math.hypot(x - c.x, (y - c.y) * 1.3) / 170).toFixed(3)); };
  const ctaLeave = () => { chars.current.forEach(c => c.el.style.setProperty('--lift', '0')); chars.current = []; };
  const ripple = (e: ME<HTMLElement>) => { if (!live) return; const cs = [...e.currentTarget.querySelectorAll<HTMLElement>('.lp-ch')]; let from = 0, best = 1e9; cs.forEach((el, i) => { const b = el.getBoundingClientRect(), d = Math.hypot(e.clientX - b.left - b.width / 2, e.clientY - b.top - b.height / 2); if (d < best) { best = d; from = i; } }); gsap.fromTo(cs, { y: 0 }, { y: -22, duration: 0.22, ease: 'power2.out', yoyo: true, repeat: 1, stagger: { each: 0.025, from } }); sfx.tick(); };
  const foot = (e: PE<HTMLElement>) => { if (e.pointerType !== 'mouse' || !live) return; const f = e.currentTarget, r = f.getBoundingClientRect(), m = f.querySelector<HTMLElement>('.lp-footer-marks'); f.style.setProperty('--fx', `${e.clientX - r.left}px`); f.style.setProperty('--fy', `${e.clientY - r.top}px`); if (m) { const b = m.getBoundingClientRect(); m.style.setProperty('--lx', `${e.clientX - b.left}px`); m.style.setProperty('--ly', `${e.clientY - b.top}px`); } };

  useGSAP(() => {
    if (!live || !root.current) return;
    const el = root.current, all = (s: string) => gsap.utils.toArray<HTMLElement>(s, el);
    ScrollTrigger.defaults({ fastScrollEnd: true });
    const sm = wide && matchMedia('(pointer: fine)').matches ? ScrollSmoother.create({ wrapper: '.lp-smooth', content: '.lp-smooth-content', smooth: 1.1, smoothTouch: false, normalizeScroll: false }) : null;
    // Vào trang: chữ trồi lên, tờ xanh mở ra, C27 tới sau cùng.
    gsap.timeline({ defaults: { ease: 'power3.out' } }).from('.lnh-k, .lnh h1, .lnh-sub, .lnh-act, .lnh-pills', { y: 26, opacity: 0, duration: 0.9, stagger: 0.08, clearProps: 'transform,opacity' }, 0.1).from('.lnh-panel', { scaleY: 0, transformOrigin: '50% 100%', duration: 1.1, ease: 'power3.inOut', clearProps: 'transform' }, 0).from('.lnh-fig>div', { y: 60, duration: 1.1, clearProps: 'transform' }, 0.5).from('.lnh-ask', { y: 24, opacity: 0, duration: 0.8, clearProps: 'transform,opacity' }, 1.1);
    const endFilm = setupFilm(el, wide);
    let endStory: (() => void) | undefined;
    if (wide) { endStory = setupStoryFilm(el, { paper: () => sfx.paper(3), over: () => sfx.overload(), scan: () => { sfx.scan(); window.setTimeout(() => sfx.paper(4), 420); }, done: () => sfx.done() }); }
    setupNight(el, wide); setupFeatures(wide); setupClosing(el);
    gsap.timeline({ scrollTrigger: { trigger: '.lp-cta', start: 'top 70%', once: true, onEnter: () => { el.querySelector('.lp-cta')?.classList.add('is-in'); sfx.finale(); } } })
      .from('.lp-cta-title .lp-ch', { yPercent: 115, opacity: 0, rotateX: -75, transformOrigin: '50% 100%', stagger: 0.022, duration: 0.95, ease: 'expo.out' }).from('.lnz .lp-cta-inner>p, .lnz-act, .lnz-fig', { y: 26, opacity: 0, duration: 0.7, stagger: 0.08, clearProps: 'transform,opacity' }, '-=0.6');
    gsap.from('.lp-footer-mark span', { yPercent: 105, duration: 1.1, ease: 'expo.out', stagger: 0.045, scrollTrigger: { trigger: '.lp-footer-marks', start: 'top 96%', once: true } });
    // Thanh đầu trang đổi sáng, tối theo phần đang nằm dưới nó; mục đang xem được gạch chân.
    const links = all('.lp-nav a'); let last = 0, cur = '';
    const head = () => { const x = innerWidth / 2, at = (y: number) => document.elementsFromPoint(x, y).find(n => !n.closest('.lp-header') && n.closest('main, footer')); const top = at(36); if (!top) return; el.classList.toggle('lnx-dark', !!top.closest('[data-dark], .v4-paper.is-night, .lp-cta, .lp-footer')); const id = `#${at(innerHeight * 0.4)?.closest('section[id]')?.id ?? ''}`; if (id !== cur) { cur = id; links.forEach(a => { const on = a.getAttribute('href') === id; a.classList.toggle('is-on', on); if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); }); } };
    ScrollTrigger.create({ start: 0, end: 9e6, onUpdate: s => { const t = performance.now(); el.classList.toggle('lnx-past', s.scroll() > 40); if (t - last > 110) { last = t; head(); } } });
    ScrollTrigger.addEventListener('scrollEnd', head); head();
    let ok = true; void Promise.all([document.fonts.ready, new Promise<void>(r => document.readyState === 'complete' ? r() : addEventListener('load', () => r(), { once: true }))]).then(() => { if (ok) { ScrollTrigger.sort(); ScrollTrigger.refresh(); } });
    return () => { ok = false; ScrollTrigger.removeEventListener('scrollEnd', head); el.classList.remove('lnx-dark', 'lnx-past'); endFilm(); endStory?.(); sm?.kill(); };
  }, { scope: root, dependencies: [live, wide], revertOnUpdate: true });

  return <div className="lp ln" ref={root} data-motion={live ? 'on' : 'off'} onClick={jump}>
    <a className="lp-skip" href="#noi-dung">Đến nội dung chính</a>
    <header className="lp-header">
      <Link to="/" aria-label="OrchestrIQ Studio, trang chủ"><BrandLogo showSubtitle={false}/></Link>
      <nav className="lp-nav" aria-label="Điều hướng chính">{NAV.map(([h, l]) => <a key={h} href={h}>{l}</a>)}</nav>
      <div className="lp-header-actions">
        <button type="button" className={`lp-sound${sound ? ' is-on' : ''}`} aria-pressed={sound} aria-label={sound ? 'Tắt hiệu ứng âm thanh' : 'Bật hiệu ứng âm thanh'} onClick={() => { const n = !sound; setSound(n); setSnd(n); if (n) sfx.on(); }}>{sound ? <Volume2 size={18}/> : <VolumeX size={18}/>}</button>
        <Link to="/login" className="lp-login">Đăng nhập</Link>
        <Link to="/studio" onClick={armIntro} className="lp-btn">Mở Studio <ArrowUpRight size={16}/></Link>
        <button className="lp-menu-btn" aria-label={menu ? 'Đóng menu' : 'Mở menu'} aria-expanded={menu} aria-controls="lp-mobile-nav" onClick={() => setMenu(!menu)}>{menu ? <X size={22}/> : <Menu size={22}/>}</button>
      </div>
    </header>
    {menu && <nav id="lp-mobile-nav" className="lp-mobile-nav" aria-label="Điều hướng di động">{NAV.map(([h, l]) => <a key={h} href={h} onClick={() => setMenu(false)}>{l}<ArrowUpRight size={18}/></a>)}<Link to="/login">Đăng nhập<ArrowUpRight size={18}/></Link></nav>}
    <div className="lp-smooth"><div className="lp-smooth-content">
      <main id="noi-dung">
        <HeroSet live={live} onVideo={toFilm} notice={reduced && !full && <p className="lp-motion-notice">Thiết bị đang bật giảm chuyển động. <button type="button" onClick={() => setFull(true)}>Bật hiệu ứng cho trang này</button></p>}/>
        <FilmExpand/>
        <StoryFilm key={`s${pinned}`} pinned={pinned}/>
        <NightWords/>
        <OfficeDemo/>
        <Scanner live={live}/>
        <DocFlip pinned={pinned}/>
        <CasesPage/>
        <CapsPage2/>
        <ResearchPage2/>
        <section className="lnq2 ln-wrap" id="hoi-dap"><h2 className="ln-h1 ln-rise">Trước khi bắt đầu</h2><div>{ASKS.map(([q, a]) => <details key={q} onToggle={e => sfx.tick(e.currentTarget.open)}><summary>{q}<i aria-hidden="true"/></summary><p>{a}</p></details>)}</div></section>
        <section className="lp-cta lnz" onPointerMove={ctaMove} onPointerLeave={ctaLeave}>
          <div className="lp-night-glow is-cta" aria-hidden="true"/><div className="lp-cta-spot" aria-hidden="true"/>
          <div className="ln-wrap lp-cta-inner"><CtaTitle onRipple={ripple}/><p>Nạp tài liệu của bạn, hỏi một câu và tự mở trang gốc để kiểm.</p><div className="lnz-act"><Link to="/studio" onClick={armIntro}>Mở Studio</Link><Link to="/login">Đăng nhập</Link></div></div>
          <div className="lnz-fig" aria-hidden="true"><img src="/media/heroset/back.webp" alt="" loading="lazy"/><img src="/media/heroset/b1_12.webp" alt="" loading="lazy" style={{ left: `${set.box[0] / set.w * 100}%`, top: 'auto', width: `${(set.box[2] - set.box[0]) / set.w * 100}%`, marginTop: `${set.box[1] / set.w * 100}%` }}/><img src="/media/heroset/front.webp" alt="" loading="lazy"/></div>
        </section>
      </main>
      <footer className="lp-footer" onPointerMove={foot}>
        <div className="lp-footer-spot" aria-hidden="true"/>
        <div className="ln-wrap lp-footer-grid">
          <div className="lp-footer-brand"><BrandLogo theme="dark"/><p>Trả lời đúng từ hồ sơ của bạn. Chạy trọn trên máy của bạn.</p></div>
          <nav aria-label="Liên kết chân trang"><strong>Khám phá</strong>{NAV.map(([h, l]) => <a key={h} href={h} className="lp-flink">{l}</a>)}</nav>
          <div><strong>Bắt đầu</strong><Link to="/studio" onClick={armIntro} className="lp-flink">Không gian làm việc</Link><Link to="/login" className="lp-flink">Đăng nhập</Link><button type="button" className="lp-motion-setting" aria-pressed={full} onClick={() => setFull(v => !v)}>{full ? 'Hiệu ứng: đầy đủ' : 'Hiệu ứng: theo thiết bị'}</button></div>
          <div><strong>Hỗ trợ</strong><a href="#hoi-dap" className="lp-flink">Câu hỏi thường gặp</a><Link to="/register" className="lp-flink">Tạo tài khoản</Link></div>
        </div>
        <div className="lp-footer-marks" aria-hidden="true">{['', ' is-lit'].map(k => <div key={k} className={`lp-footer-mark${k}`}>{[...'OrchestrIQ'].map((c, i) => <span key={i}>{c}</span>)}</div>)}</div>
        <div className="ln-wrap lp-footer-bottom"><span>© 2026 OrchestrIQ Studio</span><a href="#noi-dung" className="lp-totop" aria-label="Về đầu trang"><ArrowUp size={18}/></a></div>
      </footer>
    </div></div>
  </div>;
}
