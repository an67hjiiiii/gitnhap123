import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { Check, CheckCircle2, History, Layers } from 'lucide-react';
import { HERO_AGENTS } from './heroAgents';
import { Contract, Q, Sheet } from './storyParts';
import '../../styles/thu-chuong.css';
import '../../styles/story-v5.css';

gsap.registerPlugin(useGSAP, ScrollTrigger);

// Câu chuyện 4 mục, ghim một cảnh và đổi theo cuộn. Máy tính bảng chỉ ở mục 1–2.
// Câu hỏi, tài liệu và câu trả lời là ví dụ minh họa (không phải số đo).
const CHAPTERS: { tag: string; title: ReactNode; body: string }[] = [
  { tag: 'Thói quen', title: <>Ta tin câu trả lời của AI vì nó <mark>trôi chảy</mark>.</>,
    body: 'Dồn cả kho tài liệu vào một lần hỏi, AI vẫn viết ra một đoạn mạch lạc, nghe rất chuyên nghiệp.' },
  { tag: 'Rủi ro', title: <>Nhưng trôi chảy chưa chắc <mark>có căn cứ</mark>.</>,
    body: 'Tài liệu quá nhiều thì phần quan trọng bị cắt bớt. Câu trả lời sai mà vẫn tự tin, và không câu nào chỉ ra được nguồn.' },
  { tag: 'Cách khác', title: <>OrchestrIQ giao việc cho <mark>đúng chuyên gia</mark>.</>,
    body: 'Orchestrator lập kế hoạch và kiểm tra trước khi giao. Chỉ chuyên gia liên quan được gọi, mỗi người đọc đúng phần tài liệu của mình; Reviewer soát lại trước khi trả lời.' },
  { tag: 'Dấu vết', title: <>Mỗi câu trả lời giữ <mark>sợi dây</mark> về nguồn.</>,
    body: 'Từng ý ghi rõ điều khoản và trang. Bấm vào trích dẫn là mở đúng trang gốc, đoạn liên quan được tô sáng; mọi bước đều được lưu để kiểm tra lại.' },
];
const CALLED: Record<string, string> = { business: 'Đọc Điều 5–6 · hop-dong.pdf', finance: 'Đọc trang tính Q4 · ngan-sach.xlsx', integrator: 'Ghép câu trả lời' };

// Tách tiêu đề thành từng từ (giữ <mark> nguyên khối) để từng từ trồi lên sau mặt nạ.
function words(node: ReactNode): ReactNode[] {
  const out: ReactNode[] = [];
  const walk = (x: ReactNode) => {
    if (typeof x === 'string') {
      // Dấu câu ngay sau từ khóa được gắn vào từ khóa để không rớt xuống dòng riêng.
      let str = x;
      const m = str.match(/^[.,!?…]+/);
      if (m && out.length && typeof out[out.length - 1] === 'object') {
        const last = out.pop();
        out.push(<span className="sv-w-pair" key={out.length}>{last}<span className="sv-w"><span>{m[0]}</span></span></span>);
        str = str.slice(m[0].length);
      }
      str.split(/(\s+)/).forEach((t) => out.push(t.trim() ? <span className="sv-w" key={out.length}><span>{t}</span></span> : ' '));
    }
    else if (Array.isArray(x)) x.forEach(walk);
    else if (x && typeof x === 'object' && 'props' in x) {
      const el = x as { type: unknown; props: { children?: ReactNode } };
      if (el.type === 'mark') out.push(<span className="sv-w" key={out.length}><span><mark>{el.props.children}</mark></span></span>);
      else walk(el.props.children);
    }
  };
  walk(node);
  return out;
}

// Phim mục 1–2 dựng bằng Blender Cycles (docs/research/landing-2026-11-30/blender/story5.py), 100 khung nền trong suốt.
const FILM_N = 100;
const filmSrc = (i: number) => `/media/story5/f${String(i).padStart(3, '0')}.webp`;

export function StoryV5() {
  const root = useRef<HTMLElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frames = useRef<HTMLImageElement[]>([]);
  const last = useRef(-1);

  const drawFilm = (f: number) => {
    const i = Math.max(0, Math.min(FILM_N - 1, Math.round(f)));
    const cv = canvasRef.current, im = frames.current[i];
    if (!cv || !im?.complete || !im.naturalWidth || (i === last.current && cv.width)) return;
    const ctx = cv.getContext('2d'); if (!ctx) return;
    if (cv.width !== im.naturalWidth) { cv.width = im.naturalWidth; cv.height = im.naturalHeight; }
    ctx.clearRect(0, 0, cv.width, cv.height); ctx.drawImage(im, 0, 0); last.current = i;
  };

  useEffect(() => {
    frames.current = Array.from({ length: FILM_N }, (_, i) => { const im = new Image(); im.decoding = 'async'; im.src = filmSrc(i); return im; });
    frames.current[0].addEventListener('load', () => drawFilm(0), { once: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useGSAP(() => {
    gsap.set('.sv-ch', { autoAlpha: 0 });
    const tl = gsap.timeline({
      defaults: { ease: 'power3.out' },
      scrollTrigger: {
        trigger: root.current, start: 'top top', end: () => `+=${Math.round(window.innerHeight * 5.2)}`,
        pin: '.sv-pin', scrub: 0.8, anticipatePin: 1, invalidateOnRefresh: true,
        onUpdate: (st) => root.current?.style.setProperty('--p', st.progress.toFixed(3)),
      },
    });

    // Hiệu ứng chữ của một mục: số mục đếm lên, từng từ trồi lên, vệt nhấn quét, đoạn mô tả hiện ra.
    const textIn = (i: number, at: number) => {
      const ch = `.sv-ch:nth-child(${i + 1})`;
      tl.set(ch, { autoAlpha: 1 }, at)
        .fromTo(`${ch} .sv-num`, { yPercent: 100, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.5 }, at)
        .fromTo(`${ch} .sv-tag`, { x: -16, opacity: 0 }, { x: 0, opacity: 1, duration: 0.4 }, at + 0.1)
        .fromTo(`${ch} .sv-w > span`, { yPercent: 115, rotate: 4, filter: 'blur(6px)' }, { yPercent: 0, rotate: 0, filter: 'blur(0px)', stagger: 0.045, duration: 0.7 }, at + 0.12)
        .fromTo(`${ch} mark`, { '--sweep': '0%' }, { '--sweep': '100%', duration: 0.6, ease: 'power2.inOut' }, at + 0.65)
        .fromTo(`${ch} .sv-body`, { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6 }, at + 0.7);
    };
    const textOut = (i: number, at: number) => {
      const ch = `.sv-ch:nth-child(${i + 1})`;
      tl.to(`${ch} .sv-w > span`, { yPercent: -110, stagger: 0.02, duration: 0.45, ease: 'power2.in' }, at)
        .to(`${ch} .sv-num, ${ch} .sv-tag, ${ch} .sv-body`, { opacity: 0, y: -14, duration: 0.4, ease: 'power2.in' }, at)
        .set(ch, { autoAlpha: 0 }, at + 0.5);
    };

    // ---------- Mục 1: tài liệu bay vào máy, thanh nạp đầy, câu trả lời hiện ra ----------
    textIn(0, 0);
    const film = { f: 0 };
    tl.fromTo('.sv-film', { autoAlpha: 0, y: 60 }, { autoAlpha: 1, y: 0, duration: 0.8 }, 0)
      .to(film, { f: 55, duration: 2.6, ease: 'none', onUpdate: () => drawFilm(film.f) }, 0);

    // ---------- Mục 2: câu sai bị gạch đỏ, trang Điều 6 rơi khỏi máy ----------
    textOut(0, 2.6);
    textIn(1, 3.1);
    tl.to(film, { f: 99, duration: 2.0, ease: 'none', onUpdate: () => drawFilm(film.f) }, 3.1)
      .fromTo('.sv-fall-note', { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, duration: 0.4 }, 4.7);

    // ---------- Chuyển sang đêm: máy tính bảng rời đi ----------
    textOut(1, 5.3);
    tl.to('.sv-film', { autoAlpha: 0, y: -50, scale: 0.94, duration: 0.8, ease: 'power2.in' }, 5.3)
      .to('.sv-fall-note', { autoAlpha: 0, duration: 0.4 }, 5.3)
      .to('.sv-night', { opacity: 1, duration: 0.8, ease: 'none' }, 5.5);

    // ---------- Mục 3: bảng Quá trình xử lý, 3 chuyên gia sáng lên ----------
    textIn(2, 5.9);
    tl.fromTo('.sv-proc', { autoAlpha: 0, y: 70, rotateX: 18, scale: 0.94 }, { autoAlpha: 1, y: 0, rotateX: 0, scale: 1, duration: 0.9 }, 5.9)
      .fromTo('.sv-step', { autoAlpha: 0, x: -14 }, { autoAlpha: 1, x: 0, stagger: 0.3, duration: 0.4 }, 6.5)
      .fromTo('.sv-team span', { autoAlpha: 0, y: 10 }, { autoAlpha: 1, y: 0, stagger: 0.04, duration: 0.3 }, 6.9)
      .to('.sv-team span.is-on', { '--lit': 1, stagger: 0.25, duration: 0.4 }, 7.4)
      .fromTo('.sv-lane', { autoAlpha: 0, x: 80 }, { autoAlpha: 1, x: 0, stagger: 0.2, duration: 0.6 }, 7.6)
      .fromTo('.sv-review', { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.3 }, 8.2);

    // ---------- Mục 4: câu trả lời đúng, sợi dây nối sang trang gốc ----------
    textOut(2, 9);
    tl.to('.sv-proc, .sv-lane', { autoAlpha: 0, y: -40, duration: 0.6, ease: 'power2.in' }, 9);
    textIn(3, 9.5);
    tl.fromTo('.sv-answer', { autoAlpha: 0, x: -60, rotateY: 12 }, { autoAlpha: 1, x: 0, rotateY: 0, duration: 0.8 }, 9.5)
      .fromTo('.sv-page', { autoAlpha: 0, x: 90, rotate: 9 }, { autoAlpha: 1, x: 0, rotate: 3, duration: 0.9 }, 9.7)
      .fromTo('.sv-answer .ui-cite', { scale: 0.5, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, stagger: 0.2, duration: 0.4, ease: 'back.out(2)' }, 10.2)
      .fromTo('.sv-thread path', { strokeDashoffset: 1 }, { strokeDashoffset: 0, duration: 0.8, ease: 'power1.inOut' }, 10.5)
      .fromTo('.sv-page .pp-hl', { backgroundSize: '0% 100%' }, { backgroundSize: '100% 100%', duration: 0.5 }, 11.1)
      .fromTo('.sv-log', { autoAlpha: 0, y: 30 }, { autoAlpha: 1, y: 0, duration: 0.5 }, 11.3)
      .fromTo('.sv-log span', { autoAlpha: 0, x: -10 }, { autoAlpha: 1, x: 0, stagger: 0.15, duration: 0.3 }, 11.5)
      .to({}, { duration: 1 }, 12);
  }, { scope: root });

  return (
    <section className="sv" ref={root} aria-label="Câu chuyện: từ trả lời trôi chảy đến trả lời có nguồn">
      <div className="sv-pin">
        <div className="sv-night" aria-hidden="true" />
        <div className="sv-grid">
          <div className="sv-copy">
            {CHAPTERS.map((c, i) => (
              <article key={c.tag} className={`sv-ch${i >= 2 ? ' is-dark' : ''}`}>
                <p className="sv-kicker"><span className="sv-num-wrap"><b className="sv-num">{String(i + 1).padStart(2, '0')}</b></span><span className="sv-tag">{c.tag}</span></p>
                <h2 aria-label={`${c.tag}`}>{words(c.title)}</h2>
                <p className="sv-body">{c.body}</p>
              </article>
            ))}
          </div>

          <div className="sv-stage" aria-hidden="true">
            {/* Mục 1–2 */}
            <div className="sv-film">
              <i className="sv-film-shadow" />
              <canvas ref={canvasRef} />
            </div>
            <span className="sv-fall-note">Điều 6 bị cắt khỏi ngữ cảnh</span>

            {/* Mục 3 */}
            <div className="sv-proc">
              <p className="ui-proc-h"><Layers size={16} />Quá trình xử lý <em>Ví dụ minh họa</em></p>
              <p className="sv-step"><Check size={14} />Orchestrator lập kế hoạch: 2 nhiệm vụ</p>
              <p className="sv-step"><Check size={14} />Kế hoạch đã kiểm tra, đủ nghĩa vụ</p>
              <div className="sv-team">
                {HERO_AGENTS.map((a) => (
                  <span key={a.id} className={CALLED[a.id] ? 'is-on' : undefined} style={{ '--ac': a.accent } as CSSProperties}>
                    <img src={`/media/v3/ag_${a.id}.webp`} alt="" />
                    <em>{a.shortName}</em>
                  </span>
                ))}
              </div>
              <p className="sv-step sv-review"><i className="ui-spin" />Reviewer đang soát câu trả lời với tài liệu</p>
            </div>
            <div className="sv-lanes">
              {(['business', 'finance'] as const).map((id) => {
                const a = HERO_AGENTS.find((x) => x.id === id)!;
                return (
                  <div key={id} className="sv-lane" style={{ '--ac': a.accent } as CSSProperties}>
                    <img src={`/media/v3/ag_${id}.webp`} alt="" />
                    <div><strong>{id === 'business' ? 'Kinh doanh & Pháp chế' : 'Tài chính'}</strong><small>{CALLED[id]}</small></div>
                    {id === 'business' ? <Contract /> : <Sheet />}
                  </div>
                );
              })}
            </div>

            {/* Mục 4 */}
            <div className="sv-answer">
              <p className="ui-q">{Q}</p>
              <div className="ui-a ui-cited">
                <b>AI</b>
                <p>Bên B được đơn phương chấm dứt hợp đồng khi báo trước 05 ngày làm việc.<span className="ui-cite is-hot">Điều 6 · tr.1</span></p>
                <p>Khoản dự phòng Quý IV chưa dùng tới; đào tạo nội bộ mới chi 40 trên 90.<span className="ui-cite">Trang tính Q4</span></p>
                <span className="ui-ok"><CheckCircle2 size={12} />Đã đối chiếu 2 nguồn · Reviewer đã soát</span>
              </div>
            </div>
            <svg className="sv-thread" viewBox="0 0 200 100" preserveAspectRatio="none"><path pathLength={1} d="M2 20 C 80 20, 110 80, 198 78" /></svg>
            <div className="sv-page"><Contract hl /></div>
            <div className="sv-log">
              <p><History size={15} />Nhật ký lượt chạy</p>
              <span><Check size={13} />Kế hoạch và kết quả kiểm tra</span>
              <span><Check size={13} />Đoạn tài liệu đã cấp cho từng chuyên gia</span>
              <span><Check size={13} />Mọi lượt gọi mô hình, kể cả lượt lỗi</span>
            </div>
          </div>
        </div>

        <nav className="sv-steps" aria-hidden="true">
          {CHAPTERS.map((c, i) => <span key={c.tag} style={{ '--i': i } as CSSProperties}><i />{String(i + 1).padStart(2, '0')} {c.tag}</span>)}
        </nav>
      </div>
    </section>
  );
}
