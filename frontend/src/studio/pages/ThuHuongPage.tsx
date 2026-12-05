import { useEffect, useRef, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { CheckCircle2, FileSpreadsheet, FileText, HardDrive, ShieldCheck, Sparkles, Table2, Users } from 'lucide-react';
import '@fontsource/be-vietnam-pro/800.css';
import '@fontsource/be-vietnam-pro/900.css';
import { HERO_AGENTS } from '../components/landing/heroAgents';
import '../styles/thu-huong.css';

gsap.registerPlugin(useGSAP, ScrollTrigger);

// Trang thử so sánh 3 hướng cho phần sau hero. Nội dung là ví dụ minh họa, không phải số đo.
const FRAMES = 64;
const frameSrc = (i: number) => `/media/hero/f${String(i).padStart(2, '0')}.webp`;
const STEPS = [
  ['Đặt câu hỏi', 'Bạn hỏi bằng tiếng Việt tự nhiên, như hỏi một đồng nghiệp.'],
  ['Phân việc cho chuyên gia', 'Bộ điều phối tách câu hỏi và gọi đúng chuyên gia trong 11 người.'],
  ['Đọc đúng trang tài liệu', 'Mỗi chuyên gia chỉ đọc đoạn liên quan trong kho tài liệu nội bộ.'],
  ['Trả lời kèm trích dẫn', 'Câu trả lời ghi rõ đến từ trang nào, của tệp nào.'],
];
const STATEMENT = 'Mỗi câu trả lời đều chỉ ra nó đến từ trang nào, của tài liệu nào.';
const CAPTIONS = [
  ['Một robot', 'Bên ngoài là một trợ lý duy nhất bạn trò chuyện cùng.'],
  ['Mở vỏ ra', 'Bên trong là 11 chuyên gia AI, mỗi người một chuyên môn.'],
  ['Cùng làm việc', 'Họ phân việc, đối chiếu chéo rồi mới gửi câu trả lời.'],
];

export function ThuHuongPage() {
  const root = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const frames = useRef<HTMLImageElement[]>([]);

  // Tải trước chuỗi khung hình cho Hướng C.
  useEffect(() => {
    frames.current = Array.from({ length: FRAMES }, (_, i) => {
      const im = new Image();
      im.src = frameSrc(i);
      return im;
    });
  }, []);

  useGSAP(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    // ===== Hướng A: cảnh ghim, câu hỏi đi qua hệ thống =====
    const a = gsap.timeline({
      defaults: { ease: 'power2.out' },
      scrollTrigger: { trigger: '.th-a-pin', start: 'top top', end: '+=3200', pin: true, scrub: 0.8 },
    });
    const step = (i: number) => {
      a.to('.th-step', { opacity: 0.28, duration: 0.3 }, '<')
        .to(`.th-step:nth-child(${i + 1})`, { opacity: 1, duration: 0.3 }, '<')
        .to('.th-a-bar i', { scaleX: (i + 1) / STEPS.length, duration: 0.3 }, '<');
    };
    a.set('.th-step', { opacity: 0.28 });
    a.fromTo('.th-a-q', { y: -40, opacity: 0 }, { y: 0, opacity: 1, duration: 1 });
    step(0);
    a.to({}, { duration: 0.6 });
    a.to('.th-a-shell', { opacity: 0, duration: 1 }, 'b')
      .to('.th-a-xray', { opacity: 1, duration: 1 }, 'b')
      .fromTo('.th-a-spot', { scale: 0, opacity: 0 }, { scale: 1, opacity: 1, stagger: 0.08, duration: 0.5 }, 'b+=0.3');
    step(1);
    a.to({}, { duration: 0.6 });
    a.to('.th-a-q', { y: -20, opacity: 0.35, duration: 0.6 }, 'c')
      .fromTo('.th-a-doc', { x: 160, rotate: 8, opacity: 0 }, { x: 0, rotate: (i) => (i ? 4 : -3), opacity: 1, stagger: 0.2, duration: 1 }, 'c')
      .fromTo('.th-a-mark', { scaleX: 0 }, { scaleX: 1, stagger: 0.2, duration: 0.6 }, 'c+=0.8');
    step(2);
    a.to({}, { duration: 0.6 });
    a.to('.th-a-doc', { scale: 0.86, y: -30, opacity: 0.5, duration: 0.8 }, 'd')
      .fromTo('.th-a-ans', { y: 60, opacity: 0 }, { y: 0, opacity: 1, duration: 1 }, 'd')
      .fromTo('.th-a-ans sup, .th-a-ans li', { scale: 0.6, opacity: 0 }, { scale: 1, opacity: 1, stagger: 0.12, duration: 0.4 }, 'd+=0.7');
    step(3);
    a.to({}, { duration: 0.8 });

    // ===== Hướng B: câu tuyên ngôn tô dần từng chữ + lưới thẻ hiện dần =====
    gsap.fromTo('.th-word', { opacity: 0.14 }, {
      opacity: 1, stagger: 0.1, ease: 'none',
      scrollTrigger: { trigger: '.th-statement', start: 'top 75%', end: 'bottom 45%', scrub: true },
    });
    gsap.utils.toArray<HTMLElement>('.th-card').forEach((el, i) => {
      gsap.fromTo(el, { y: 50, opacity: 0 }, {
        y: 0, opacity: 1, duration: 0.8, delay: (i % 3) * 0.08, ease: 'expo.out',
        scrollTrigger: { trigger: el, start: 'top 88%' },
      });
    });

    // ===== Hướng C: chuỗi khung hình chạy theo cuộn =====
    const cv = canvasRef.current;
    const ctx = cv?.getContext('2d');
    const draw = (p: number) => {
      if (!cv || !ctx) return;
      const im = frames.current[Math.round(p * (FRAMES - 1))];
      if (!im?.complete || !im.naturalWidth) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = cv.clientWidth, h = cv.clientHeight;
      if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
      const s = Math.min(w / im.naturalWidth, h / im.naturalHeight);
      const dw = im.naturalWidth * s, dh = im.naturalHeight * s;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(im, (w - dw) / 2, (h - dh) / 2, dw, dh);
    };
    frames.current[0]?.addEventListener('load', () => draw(0), { once: true });
    draw(0);
    const c = gsap.timeline({
      scrollTrigger: {
        trigger: '.th-c-pin', start: 'top top', end: '+=2600', pin: true, scrub: 0.5,
        onUpdate: (st) => draw(st.progress),
      },
    });
    CAPTIONS.forEach((_, i) => {
      c.fromTo(`.th-cap:nth-child(${i + 1})`, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5 }, i * 1.2)
        .to(`.th-cap:nth-child(${i + 1})`, { opacity: i === CAPTIONS.length - 1 ? 1 : 0, y: i === CAPTIONS.length - 1 ? 0 : -24, duration: 0.5 }, i * 1.2 + 0.9);
    });
  }, { scope: root });

  return (
    <div className="th" ref={root}>
      <header className="th-top">
        <strong>Bản thử 3 hướng <em>không phải trang chính</em></strong>
        <nav>
          <a href="#huong-a">Hướng A</a>
          <a href="#huong-b">Hướng B</a>
          <a href="#huong-c">Hướng C</a>
          <Link to="/">Về trang chủ</Link>
        </nav>
      </header>

      {/* ================= HƯỚNG A ================= */}
      <section id="huong-a" className="th-intro">
        <span className="th-tag">Hướng A</span>
        <h2>Kể chuyện bằng cuộn trang</h2>
        <p>Cảnh được ghim lại. Mỗi lần cuộn, câu hỏi đi thêm một bước qua hệ thống.</p>
      </section>
      <section className="th-a-pin">
        <div className="th-a-grid">
          <div className="th-a-left">
            <div className="th-a-bar"><i /></div>
            <ol className="th-steps">
              {STEPS.map(([t, d], i) => (
                <li key={t} className="th-step">
                  <b>{String(i + 1).padStart(2, '0')}</b>
                  <div><strong>{t}</strong><p>{d}</p></div>
                </li>
              ))}
            </ol>
          </div>
          <div className="th-a-stage">
            <div className="th-panel" />
            <div className="th-a-robot">
              <img className="th-a-shell" src="/media/hero/f00.webp" alt="" />
              <img className="th-a-xray" src="/media/hero/xray.webp" alt="" />
              {HERO_AGENTS.map((ag) => (
                <span key={ag.id} className="th-a-spot" style={{ left: `${ag.u * 100}%`, top: `${ag.v * 100}%`, '--ac': ag.accent } as CSSProperties}>{ag.code}</span>
              ))}
            </div>
            <div className="th-glass th-a-q">
              <small><Sparkles size={13} />Câu hỏi <em>Ví dụ minh họa</em></small>
              <p>Hợp đồng mua sắm quy định phạt chậm tiến độ thế nào?</p>
            </div>
            {[['hop-dong.pdf', 'tr.12'], ['phu-luc.docx', 'tr.3']].map(([n, p]) => (
              <div key={n} className="th-glass th-a-doc">
                <small><FileText size={13} />{n} · {p}</small>
                <i /><i /><i className="th-a-mark" /><i /><i />
              </div>
            ))}
            <div className="th-glass th-a-ans">
              <small><CheckCircle2 size={13} />Đã đối chiếu 2 nguồn</small>
              <p>Bên bán chịu phạt theo từng ngày chậm giao, tối đa bằng mức trần trong hợp đồng.<sup>1</sup><sup>2</sup></p>
              <ul><li>hop-dong.pdf · tr.12</li><li>phu-luc.docx · tr.3</li></ul>
            </div>
          </div>
        </div>
      </section>

      {/* ================= HƯỚNG B ================= */}
      <section id="huong-b" className="th-intro">
        <span className="th-tag">Hướng B</span>
        <h2>Tuyên ngôn và lưới thẻ tính năng</h2>
        <p>Một câu lớn tô màu dần khi cuộn, sau đó là các thẻ năng lực thật của hệ thống.</p>
      </section>
      <section className="th-b">
        <p className="th-statement">
          {STATEMENT.split(' ').map((w, i) => <span key={i} className="th-word">{w} </span>)}
        </p>
        <div className="th-bento">
          <article className="th-card th-card-cite">
            <h3>Trích dẫn đến từng trang</h3>
            <p>Bấm vào số trích dẫn là mở đúng trang tài liệu gốc.</p>
            <div className="th-page">
              <i /><i /><i className="th-hl" /><i /><i /><i />
              <span className="th-chip"><FileText size={12} />hop-dong.pdf · tr.12</span>
            </div>
          </article>
          <article className="th-card th-card-local">
            <HardDrive size={26} />
            <h3>Chạy cục bộ</h3>
            <p>Mô hình chạy trên máy chủ nội bộ, dữ liệu không gửi ra ngoài.</p>
            <span className="th-live"><i />Đang chạy nội bộ</span>
          </article>
          <article className="th-card th-card-agents">
            <h3>11 chuyên gia</h3>
            <div className="th-dots">
              {HERO_AGENTS.map((ag, i) => <i key={ag.id} style={{ background: ag.accent, animationDelay: `${i * 0.12}s` }} />)}
            </div>
            <p>Mỗi chuyên gia một việc, cùng đối chiếu chéo.</p>
          </article>
          <article className="th-card">
            <h3>Đọc Word, Excel theo trang</h3>
            <div className="th-files">
              <b><FileText size={16} />PDF</b><b><FileText size={16} />DOCX</b><b><FileSpreadsheet size={16} />XLSX</b><b><Table2 size={16} />CSV</b>
            </div>
          </article>
          <article className="th-card">
            <Users size={24} />
            <h3>Phân quyền theo tổ chức</h3>
            <p>Mỗi người chỉ hỏi được tài liệu mình có quyền xem.</p>
          </article>
          <article className="th-card">
            <ShieldCheck size={24} />
            <h3>Kiểm lại trước khi trả lời</h3>
            <ul className="th-checks"><li>Có nguồn cho từng ý</li><li>Không bịa khi thiếu tài liệu</li><li>Báo rõ khi không tìm thấy nguồn</li></ul>
          </article>
        </div>
      </section>

      {/* ================= HƯỚNG C ================= */}
      <section id="huong-c" className="th-intro">
        <span className="th-tag">Hướng C</span>
        <h2>Robot tách lớp theo cuộn</h2>
        <p>Dùng 64 khung hình có sẵn: cuộn xuống, robot mở vỏ và lộ ra 11 chuyên gia.</p>
      </section>
      <section className="th-c-pin">
        <canvas ref={canvasRef} className="th-c-canvas" aria-label="Robot OrchestrIQ tách lớp, lộ ra 11 chuyên gia bên trong" role="img" />
        <div className="th-caps">
          {CAPTIONS.map(([t, d]) => <div key={t} className="th-cap"><strong>{t}</strong><p>{d}</p></div>)}
        </div>
      </section>

      <footer className="th-end">Hết bản thử. <a href="#huong-a">Xem lại từ đầu</a></footer>
    </div>
  );
}
