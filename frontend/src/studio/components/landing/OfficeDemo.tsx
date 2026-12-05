// Mục "Xem từng bước": ba phần không khung chạy cùng một đồng hồ — các Agent nhắn cho nhau (trái), văn phòng 3D đang làm (giữa),
// câu trả lời (phải). Một lượt ngắn lặp lại khi mục nằm trong tầm mắt; là ví dụ minh họa (officeDemoScript.ts), không phải lượt chạy thật.
// Máy tính: văn phòng 3D thật, chỉ tải khi cuộn gần, tự ngừng vẽ khi khuất (Office3DEngine). Điện thoại / máy yếu: ảnh tĩnh của chính văn phòng đó.
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import type { AgentId, Studio3DController } from '../../office3d/types';
import { buildDemo, STEP_NAMES } from './officeDemoScript';
import '../../styles/landing-office.css';

const loadStage = () => import('./OfficeStage');
const OfficeStage = lazy(loadStage);
const QUESTION = 'Hợp đồng thuê ngoài có vượt ngân sách không?';
const WHO: Record<AgentId, string> = {
  orchestrator: 'Điều phối', rag: 'Truy xuất', analyst: 'Phân tích', reviewer: 'Kiểm định', integrator: 'Tổng hợp',
  software: 'Kỹ thuật', business: 'Kinh doanh', marketing: 'Marketing', hr: 'Nhân sự', finance: 'Tài chính', education: 'Giáo dục',
};
const SHORT = ['Tiếp nhận', 'Kế hoạch', 'Tài liệu', 'Chuyên gia', 'Tổng hợp'];
const WAIT = ['Đang tiếp nhận câu hỏi…', 'Đang lập kế hoạch…', 'Đang tìm tài liệu…', 'Chuyên gia đang đọc tài liệu…'];
const LAST = STEP_NAMES.length - 1, STEP_MS = 2600, HOLD_MS = 4200;

export function OfficeDemo() {
  const sec = useRef<HTMLElement>(null), feed = useRef<HTMLDivElement>(null);
  const engine = useRef<Studio3DController | null>(null), ran = useRef(false);
  const [three] = useState(() => matchMedia('(min-width: 1024px)').matches && ((navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 8) > 2);
  const [still] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [failed, setFailed] = useState(false), [near, setNear] = useState(false), [seen, setSeen] = useState(false), [shown, setShown] = useState(false);
  const [step, setStep] = useState(still ? LAST : 0);
  const demo = useMemo(() => buildDemo(QUESTION), []);

  useEffect(() => {
    const el = sec.current!;
    // Chỉ tải/mount sớm khi còn cách 2400px. OfficeStage đợi cuộn thật sự dừng mới
    // dựng WebGL; không ép dựng đồng bộ khi tới sát cảnh (gây khựng lần đầu).
    // Đo offset để không bị khung overflow của ScrollSmoother cắt rootMargin.
    let done = false;
    const check = () => {
      if (done || !three) return;
      let top = 0; for (let x: HTMLElement | null = el; x; x = x.offsetParent as HTMLElement | null) top += x.offsetTop;
      const d = top - scrollY - innerHeight;
      if (d > 2400 && el.getBoundingClientRect().top - innerHeight > 2400) return;
      done = true;
      setNear(true);
      window.removeEventListener('scroll', check, true);
    };
    window.addEventListener('scroll', check, { passive: true, capture: true }); check();
    const v = new IntersectionObserver(([e]) => { setSeen(e.isIntersecting); if (e.isIntersecting) setShown(true); }, { threshold: 0.3 });
    v.observe(el);
    return () => { window.removeEventListener('scroll', check, true); v.disconnect(); };
  }, []);

  // Một lượt ngắn, lặp lại; chỉ chạy khi mục còn trong tầm mắt.
  useEffect(() => {
    if (!seen || still) return;
    const t = setTimeout(() => setStep(s => (s < LAST ? s + 1 : 0)), step < LAST ? STEP_MS : HOLD_MS);
    return () => clearTimeout(t);
  }, [seen, step, still]);
  const sync = (e: Studio3DController, s: number) => {
    if (s === 0 || !ran.current) { e.runScenario(demo.scenario); ran.current = true; }
    if (s > 0) e.jumpToStage(s);
    e.setWallSteps(STEP_NAMES.map((n, i) => ({ label: i === s ? demo.wall[s].join(' · ') : n, state: i < s ? 'done' : i === s ? 'now' : 'todo' })));
  };
  useEffect(() => { if (engine.current) sync(engine.current, step); });  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { const f = feed.current; if (f) f.scrollTo({ top: f.scrollHeight, behavior: still ? 'auto' : 'smooth' }); }, [step, still]);

  const lines = demo.lines.slice(0, step + 1).flat();
  const done = step === LAST;

  return <section ref={sec} className={`od${shown ? ' is-in' : ''}`} id="van-phong" aria-labelledby="od-title">
    <div className="od-head">
      <h2 id="od-title"><span><i>Xem từng bước,</i></span><span><i>biết kết quả đến đâu</i></span></h2>
      <p>Bên trong C27 là cả một đội Agent. Xem họ chia việc, nhắn cho nhau và gửi lại câu trả lời có nguồn.</p>
    </div>

    <div className="od-main">
      <div className="od-side od-chat" aria-label="Các Agent trao đổi">
        <p className="od-cap">Các Agent nhắn cho nhau</p>
        <div className="od-feed" ref={feed} aria-live="polite">
          {lines.map((l, i) => <div key={i} className="od-msg">
            <img src={`/media/v3/ag_${l.who}.webp`} alt="" width={26} height={42}/>
            <div><b>{WHO[l.who]}{l.to && <em> gửi {WHO[l.to]}</em>}</b><p>{l.text}</p></div>
          </div>)}
          {!done && <span className="od-typing" aria-label="Đang soạn"><i/><i/><i/></span>}
        </div>
      </div>

      <div className="od-stage">
        <div className="od-room">
          <img src="/media/office/poster-day.webp" alt="Văn phòng 3D: mười một Agent ở bàn làm việc" width={1600} height={1016} loading="lazy" decoding="async"/>
          {three && !failed && near && <Suspense fallback={null}>
            <OfficeStage onReady={e => { engine.current = e; e.setWeather('sunny'); e.setCameraPreset('overview'); ran.current = false; sync(e, step); }} onFailed={() => setFailed(true)} onSelect={() => {}} speaker={null} bubble=""/>
          </Suspense>}
        </div>
        <ol className="od-steps" aria-label="Các bước">{STEP_NAMES.map((n, i) => <li key={n} title={n} className={i < step || done ? 'is-done' : i === step ? 'is-now' : ''}>{SHORT[i]}</li>)}</ol>
      </div>

      <div className="od-side od-result" aria-label="Câu trả lời">
        <p className="od-cap">Câu trả lời bạn nhận</p>
        <p className="od-q">{QUESTION}</p>
        <ul className="od-plan">{demo.tasks.map(t => <li key={t} className={step < 1 ? 'is-wait' : done ? 'is-done' : step === 3 ? 'is-now' : ''}>{t}</li>)}</ul>
        {done ? <div className="od-out">
          <p>{demo.answer.map((a, i) => <span key={i}>{a}<sup>{i + 1}</sup> </span>)}</p>
          <ol className="od-src">{demo.sources.map(s => <li key={s}>{s}</li>)}</ol>
        </div> : <p className="od-wait">{WAIT[step]}</p>}
      </div>
    </div>
    <p className="od-note">Ví dụ minh họa, một lượt làm việc ngắn lặp lại.</p>
  </section>;
}
