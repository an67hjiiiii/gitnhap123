// Trang chữ nối sang video: chữ tô dần theo cuộn, khung video từ dưới dâng lên, nở ra toàn màn hình rồi tự chạy có tiếng;
// cuộn tiếp là thoát ngay (video dừng), cuộn ngược lại thì chạy tiếp. Bấm vào video: dừng/chạy; bấm đúp hoặc nút góc: toàn màn hình.
import { useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ScrollSmoother } from 'gsap/ScrollSmoother';
import { ChevronDown, Maximize2, Minimize2, Volume2, VolumeX } from 'lucide-react';
import { sfx } from './sound';
import { heroFx } from './HeroC27';

const TEXT = 'Từ một câu hỏi đến câu trả lời có thể kiểm chứng';
const GESTURES = ['pointerdown', 'keydown', 'touchend'] as const;

export function FilmExpand() {
  const video = useRef<HTMLVideoElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const paused = useRef(false);      // người xem tự dừng
  const userMuted = useRef(false);   // người xem tự tắt tiếng
  const [muted, setMuted] = useState(false);
  const [full, setFull] = useState(false);
  useEffect(() => {
    const v = video.current!, sec = v.closest('section')!;
    // Trình duyệt chặn tự phát có tiếng khi người xem chưa bấm gì: phát không tiếng, bật tiếng ngay lần bấm/gõ đầu tiên.
    const unmute = () => { GESTURES.forEach(g => window.removeEventListener(g, unmute, true)); if (!userMuted.current) { v.muted = false; setMuted(false); } };
    const start = () => {
      if (paused.current || v.ended) return;
      v.muted = userMuted.current;
      void v.play().catch(() => { v.muted = true; setMuted(true); void v.play().catch(() => {}); GESTURES.forEach(g => window.addEventListener(g, unmute, true)); });
    };
    const stop = () => { if (!document.fullscreenElement) v.pause(); };
    const play = () => sec.classList.add('has-played');
    // 'fx:want' do phần cuộn phát ra: true khi khung đã nở đủ, false khi rời khung
    const want = (e: Event) => { if ((e as CustomEvent<boolean>).detail) start(); else stop(); };
    const fs = () => setFull(document.fullscreenElement === frame.current);
    v.addEventListener('play', play); sec.addEventListener('fx:want', want); document.addEventListener('fullscreenchange', fs);
    const io = new IntersectionObserver(([e]) => { if (!e.isIntersecting) stop(); else if (sec.dataset.mode !== 'pin' && e.intersectionRatio > 0.6) start(); }, { threshold: [0, 0.6] });
    io.observe(v);
    return () => { io.disconnect(); unmute(); v.removeEventListener('play', play); sec.removeEventListener('fx:want', want); document.removeEventListener('fullscreenchange', fs); };
  }, []);
  const toggle = () => { const v = video.current!; if (v.paused) { paused.current = false; if (v.ended) v.currentTime = 0; void v.play().catch(() => {}); } else { paused.current = true; v.pause(); } };
  const sound = (e: React.MouseEvent) => { e.stopPropagation(); const v = video.current!; v.muted = !v.muted; userMuted.current = v.muted; setMuted(v.muted); sfx.tick(!v.muted); };
  const fullscreen = (e?: React.MouseEvent) => { e?.stopPropagation(); if (document.fullscreenElement) void document.exitFullscreen(); else void frame.current?.requestFullscreen().catch(() => {}); };
  // Mũi tên: lướt tới lúc khung video đã nở hết (bản ghim) hoặc tới khung video (bản không ghim).
  const toVideo = () => {
    const sec = frame.current!.closest('section')!, sm = ScrollSmoother.get();
    sfx.whoosh();
    if (sec.dataset.mode !== 'pin') { frame.current!.scrollIntoView({ behavior: 'smooth', block: 'center' }); return; }
    const y = (sm ? sm.offset(sec, 'top top') : sec.getBoundingClientRect().top + window.scrollY) + window.innerHeight * 1.1;
    if (sm) sm.scrollTo(y, true); else window.scrollTo({ top: y, behavior: 'smooth' });
  };
  return <section className="fx" id="video" aria-label="Video giới thiệu OrchestrIQ Studio">
    <div className="fx-pin">
      <div className="fx-copy">
        <p className="lp-eyebrow lp-center">Cách OrchestrIQ làm việc</p>
        <h2 aria-label={TEXT}>{TEXT.split(' ').map((w, i) => <span key={i} aria-hidden="true">{w} </span>)}</h2>
        <button type="button" className="fx-down" onClick={toVideo} aria-label="Xem video"><ChevronDown size={22}/></button>
      </div>
      <div className="fx-frame" ref={frame} onClick={toggle} onDoubleClick={() => fullscreen()}>
        <video ref={video} src="/media/orchestriq-intro.mp4" playsInline preload="metadata" width={1280} height={720}/>
        <img src="/media/hero/film-poster-v13.webp" alt="" width={1280} height={720}/>
        <div className="fx-ui">
          <button type="button" onClick={sound} aria-pressed={!muted} aria-label={muted ? 'Bật tiếng' : 'Tắt tiếng'}>{muted ? <VolumeX size={18}/> : <Volume2 size={18}/>}</button>
          <button type="button" onClick={fullscreen} aria-label={full ? 'Thoát toàn màn hình' : 'Xem toàn màn hình'}>{full ? <Minimize2 size={18}/> : <Maximize2 size={18}/>}</button>
        </div>
      </div>
      <p className="fx-hint" aria-hidden="true">Cuộn tiếp để lướt qua<ChevronDown size={16}/></p>
    </div>
  </section>;
}

/** Gắn chuyển động cuộn; gọi sau khi ScrollSmoother đã tạo. Trả về hàm dọn. */
export function setupFilm(root: HTMLElement, pinned: boolean) {
  const sec = root.querySelector<HTMLElement>('.fx'), hero = root.querySelector<HTMLElement>('.hx-root');
  if (!sec) return () => {};
  const words = sec.querySelectorAll('.fx-copy h2 span');
  heroFx.t = 0;
  // C27 tách rời theo cuộn: chữ lùi đi, 11 Agent bay ra giữa hai nửa vỏ
  if (hero) gsap.timeline({ defaults: { ease: 'none' }, scrollTrigger: { trigger: hero, start: 'top top', end: () => `+=${Math.round(window.innerHeight * 1.25)}`, pin: pinned, scrub: 0.5, anticipatePin: 1, invalidateOnRefresh: true, fastScrollEnd: false, refreshPriority: 1, onUpdate: s => root.classList.toggle('hx-past', s.progress > 0.98) } })
    .to(heroFx, { t: pinned ? 1 : 0, duration: 1 }, 0.04)
    .to('.hx-copy', { xPercent: -14, opacity: 0, duration: 0.34 }, 0.02).to('.hx-hint', { autoAlpha: 0, duration: 0.1 }, 0)
    .fromTo('.hx-line', { opacity: 0, y: 46 }, { opacity: pinned ? 1 : 0, y: 0, duration: 0.3, ease: 'power2.out' }, 0.6)
    .to({}, { duration: 0.22 });
  if (!pinned) {
    gsap.fromTo(words, { color: '#c4ccd6' }, { color: '#0f1d2b', stagger: 0.1, ease: 'none', scrollTrigger: { trigger: words[0], start: 'top 82%', end: 'top 40%', scrub: true } });
    return () => { heroFx.t = 0; };
  }
  sec.dataset.mode = 'pin';
  const want = (v: boolean) => sec.dispatchEvent(new CustomEvent('fx:want', { detail: v }));
  const frame = sec.querySelector<HTMLElement>('.fx-frame')!;
  let on = false;
  const set = (v: boolean) => { if (v !== on) { on = v; want(v); sec.classList.toggle('is-full', v); root.classList.toggle('fx-hide-top', v); if (v) sfx.swell(); } };
  gsap.fromTo(words, { color: '#c9d2dd' }, { color: '#0f1d2b', stagger: 0.1, ease: 'none', scrollTrigger: { trigger: sec, start: 'top 72%', end: 'top top', scrub: true } });
  // Nở ra toàn màn hình, giữ một nhịp, rồi thu lại thành thẻ bo góc trước khi trượt đi: không để khối tối cắt ngang phần sau.
  const tl = gsap.timeline({ defaults: { ease: 'none' }, scrollTrigger: { trigger: sec, start: 'top top', end: () => `+=${Math.round(window.innerHeight * 1.65)}`, pin: '.fx-pin', scrub: 0.5, anticipatePin: 1, invalidateOnRefresh: true, fastScrollEnd: false,
    onUpdate: () => set(tl.time() > 0.83 && tl.time() < 1.17), onLeave: () => set(false), onLeaveBack: () => set(false) } })
    .fromTo(frame, { scale: 0.56, yPercent: 4, '--r': '40px' }, { scale: 1, yPercent: 0, '--r': '0px', duration: 1, ease: 'power1.inOut' }, 0)
    .to('.fx-copy', { yPercent: -46, opacity: 0, duration: 0.5 }, 0.12)
    .to({}, { duration: 0.2 })
    .to(frame, { scale: 0.86, yPercent: -6, '--r': '36px', boxShadow: '0 60px 120px -50px rgba(7,17,28,0)', duration: 0.3, ease: 'power1.in' });  // bóng nhạt dần: không bị cắt thẳng ở đáy phần
  return () => { delete sec.dataset.mode; sec.classList.remove('is-full'); root.classList.remove('fx-hide-top', 'hx-past'); heroFx.t = 0; };
}
void ScrollTrigger;
