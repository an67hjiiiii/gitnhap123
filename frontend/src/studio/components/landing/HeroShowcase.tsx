import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties, PointerEvent as ReactPointerEvent, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ArrowUpRight, Eye, EyeOff, Play } from 'lucide-react';
import { armIntro } from '../StudioIntro';
import { drawLEDMatrix, RobotController } from '../robot/robotEngine';
import { quadMatrix } from './frames';
import { sfx } from './sound';
import Q from './c27.json';
import { HERO_AGENTS, type HeroAgentSpot } from './heroAgents';
import { HeroChatDemo } from './HeroChatDemo';

// Mỗi cụm là một lợi ích có thật: trích dẫn trang, chạy nội bộ (Ollama), 11 agent, đọc PDF/DOCX/XLSX,
// phân quyền tổ chức, đối chiếu chéo, và báo "không tìm thấy bằng chứng" khi thiếu nguồn (NO_EVIDENCE_COPY).
const TICKER = [
  'Trích dẫn đến từng trang', 'Dữ liệu không rời máy chủ', '11 chuyên gia AI cùng làm việc',
  'Đọc hiểu PDF, Word, Excel', 'Đúng người, đúng quyền xem', 'Đối chiếu chéo trước khi trả lời',
  'Thiếu căn cứ, không kết luận bừa',
];
// Cụm tô xanh: không đứng cạnh nhau, kể cả ở chỗ nối vòng lặp.
const TICKER_HL = new Set([0, 2, 5]);

// Bọt kính trong khung: [vị trí ngang %, cỡ px, thời gian nổi s, độ trễ s]
const BUBBLES: Array<[number, number, number, number]> = [
  [8, 30, 11, 0], [18, 18, 9, 2.5], [30, 44, 14, 5], [44, 22, 10, 1.2], [58, 36, 13, 7],
  [70, 16, 8.5, 3.6], [80, 48, 15, 9], [88, 24, 11, 4.4], [24, 14, 9.5, 8.2], [64, 28, 12, 10.5],
  [92, 20, 10, 0.8], [50, 34, 13.5, 6.2],
];


export interface HeroShowcaseProps {
  live: boolean;
  onVideo: () => void;
  notice?: ReactNode;
}

const FW = 1760;
const FH = 1100;

interface RobotBoxRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Tách từng ký tự thành hai lớp trượt dọc khi hover (kinetic split-text roll). */
function KineticChars({ text }: { text: string }) {
  return (
    <span className="hs-kwrap" aria-label={text}>
      {[...text.normalize('NFC')].map((ch, idx) => (
        <span
          key={`${idx}-${ch}`}
          className="hs-kch"
          style={{ '--i': idx } as CSSProperties}
          aria-hidden="true"
        >
          <span>{ch === ' ' ? '\u00A0' : ch}</span>
          <span>{ch === ' ' ? '\u00A0' : ch}</span>
        </span>
      ))}
    </span>
  );
}

/** Tính khung vẽ Robot cỡ lớn, giữ ăng-ten vươn khỏi viền khung và không cắt sườn trên màn hình hẹp. */
function computeRobotRect(wrapW: number, wrapH: number): RobotBoxRect {
  const narrow = wrapW < 480;
  const h = narrow ? Math.min(wrapH * 0.74, wrapW * 1.4 * (FH / FW)) : Math.min(wrapH * 0.9, wrapW * 0.63);
  const w = h * (FW / FH);
  const x = wrapW * (narrow ? 0.5 : 0.43) - w * 0.635;
  const y = Math.max(0, wrapH * (narrow ? 0.42 : 0.45) - h * 0.5);
  return { x, y, w, h };
}

/**
 * Hero mở đầu + Cảnh 2 chuyển tiếp kiểu landonorris.com của OrchestrIQ Studio:
 * - Cột trái: 3 dòng tiêu đề cân đều, câu mô tả 2 dòng sắc bén, CTA kinetic đồng bộ bảng màu Sapphire-Cyan.
 * - Cột phải: Robot cỡ lớn trước sân khấu 2 lớp + 3 thẻ kính mờ sản phẩm + X-Ray 11 chuyên gia.
 * - Cuộn xuống: Hero thu nhỏ về thẻ trung tâm trên nền tối #07111c, Marquee ngược chiều & nét chữ ký Cyan.
 */
export function HeroShowcase({ live, onVideo, notice }: HeroShowcaseProps) {
  const heroRef = useRef<HTMLElement>(null);
  const stageBoxRef = useRef<HTMLDivElement>(null);
  const robotWrapRef = useRef<HTMLDivElement>(null);
  const robotCanvasRef = useRef<HTMLCanvasElement>(null);
  const faceCanvasRef = useRef<HTMLCanvasElement>(null);

  const [xrayLock, setXrayLock] = useState(false);
  const [xrayLensActive, setXrayLensActive] = useState(false);
  const [hoverAgentId, setHoverAgentId] = useState<string | null>(null);
  const [rect, setRect] = useState<RobotBoxRect | null>(null);

  const xrayLockRef = useRef(false);
  const robotPointerRef = useRef({
    clientX: -9999,
    clientY: -9999,
    insideStage: false,
    happy: false,
  });

  useEffect(() => {
    xrayLockRef.current = xrayLock;
  }, [xrayLock]);

  const activeAgent: HeroAgentSpot | null = useMemo(
    () => (hoverAgentId ? HERO_AGENTS.find((a) => a.id === hoverAgentId) ?? null : null),
    [hoverAgentId],
  );

  // GSAP intro cho cột chữ, sân khấu và thẻ kính.
  useGSAP(
    () => {
      if (!live) return;
      const tl = gsap.timeline({ defaults: { ease: 'expo.out' } });
      tl.from('.hs-eyebrow', { y: 12, opacity: 0, duration: 0.45 })
        .from('.hs-h1 .lp-line > span', { yPercent: 112, duration: 0.72, stagger: 0.07 }, '-=0.35')
        .from('.hs-sub, .hs-actions', { y: 14, opacity: 0, duration: 0.55, stagger: 0.06, clearProps: 'transform,opacity' }, '-=0.52')
        .from('.hs-backdrop', { scale: 0.95, opacity: 0, duration: 0.7, clearProps: 'transform,opacity' }, '-=0.68')
        .from('.hs-float', { y: 22, opacity: 0, duration: 0.8, stagger: 0.12, clearProps: 'transform,opacity' }, '-=0.5');
    },
    { scope: heroRef, dependencies: [live], revertOnUpdate: true },
  );

  // Canvas 2: Robot OrchestrIQ + Mặt nạ lỏng X-Ray 11 chuyên gia + Mắt LED dõi theo con trỏ.
  useEffect(() => {
    const heroEl = heroRef.current;
    const wrapEl = robotWrapRef.current;
    const cv = robotCanvasRef.current;
    const fc = faceCanvasRef.current;
    if (!heroEl || !wrapEl || !cv || !fc) return;

    const ctx = cv.getContext('2d');
    const fx = fc.getContext('2d');
    const mask = document.createElement('canvas');
    const mx = mask.getContext('2d');
    const tmp = document.createElement('canvas');
    const tx = tmp.getContext('2d');
    if (!ctx || !fx || !mx || !tx) return;

    const led = new RobotController('idle');
    const ac = new AbortController();
    let shellImg: ImageBitmap | undefined;
    let xrayImg: ImageBitmap | undefined;
    let dead = false;
    let visible = true;
    let raf = 0;
    let W = 0;
    let H = 0;
    let dpr = 1;
    let last = performance.now();
    let lastHoveredId: string | null = null;
    let lastLensActive = false;

    const st = {
      introGlass: live ? 1 : 0,
      ready: !live,
      amt: 0,
      fullMix: 0,
      x: -9999,
      y: -9999,
      vx: 0,
      vy: 0,
      px: 0,
      py: 0,
    };
    const trail = Array.from({ length: 11 }, () => ({ x: 0, y: 0 }));

    const loadBitmap = async (url: string) => {
      const res = await fetch(url, { signal: ac.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return createImageBitmap(await res.blob());
    };

    const syncSize = () => {
      W = wrapEl.clientWidth;
      H = wrapEl.clientHeight;
      if (W < 10 || H < 10) return;
      dpr = Math.min(1.6, window.devicePixelRatio || 1);
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      mask.width = Math.max(1, Math.ceil(W / 3));
      mask.height = Math.max(1, Math.ceil(H / 3));
      setRect(computeRobotRect(W, H));
    };

    const drawFrame = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (!shellImg || W < 10 || H < 10) return;

      const r = computeRobotRect(W, H);
      const ox = live ? st.px * -10 : 0;
      const oy = live ? st.py * -6 : 0;

      // Chỉ đo khung khi có con trỏ: đọc bố cục mỗi khung hình ép trình duyệt tính lại style/layout.
      const ptr = robotPointerRef.current, wrapBox = ptr.clientX > -1000 || ptr.insideStage ? wrapEl.getBoundingClientRect() : null;
      let wantLens = 0;

      if (wrapBox && robotPointerRef.current.insideStage && st.ready) {
        const lx = robotPointerRef.current.clientX - wrapBox.left;
        const ly = robotPointerRef.current.clientY - wrapBox.top;
        const cx = r.x + r.w * 0.635;
        const cy = r.y + r.h * 0.56;
        const normDist = Math.hypot((lx - cx) / (r.w * 0.34), (ly - cy) / (r.h * 0.48));
        if (normDist < 1.02) {
          wantLens = 1;
          if (st.x < -1000) {
            st.x = lx;
            st.y = ly;
            trail.forEach((p) => {
              p.x = lx;
              p.y = ly;
            });
          }
          const nextX = st.x + (lx - st.x) * Math.min(1, dt * 20);
          const nextY = st.y + (ly - st.y) * Math.min(1, dt * 20);
          st.vx = (nextX - st.x) / Math.max(dt, 0.008);
          st.vy = (nextY - st.y) / Math.max(dt, 0.008);
          st.x = nextX;
          st.y = nextY;
        }
      }

      st.amt += (wantLens - st.amt) * Math.min(1, dt * 7);
      const wantFull = xrayLockRef.current ? 1 : 0;
      st.fullMix += (wantFull - st.fullMix) * Math.min(1, dt * 6.5);

      const lensActive = st.amt > 0.25;
      if (lensActive !== lastLensActive) {
        lastLensActive = lensActive;
        setXrayLensActive(lensActive);
      }

      trail.forEach((p, i) => {
        const prev = i === 0 ? st : trail[i - 1];
        const speed = i === 0 ? 28 : 22;
        p.x += (prev.x - p.x) * Math.min(1, dt * speed);
        p.y += (prev.y - p.y) * Math.min(1, dt * speed);
      });

      let detectedId: string | null = null;
      if (wrapBox && (st.amt > 0.35 || st.fullMix > 0.5) && robotPointerRef.current.insideStage) {
        const lx = robotPointerRef.current.clientX - wrapBox.left;
        const ly = robotPointerRef.current.clientY - wrapBox.top;
        let bestDist = 72;
        for (const a of HERO_AGENTS) {
          const ax = r.x + ox + a.u * r.w;
          const ay = r.y + oy + a.v * r.h;
          const dist = Math.hypot(lx - ax, ly - ay);
          if (dist < bestDist) {
            bestDist = dist;
            detectedId = a.id;
          }
        }
      }
      if (detectedId !== lastHoveredId) {
        lastHoveredId = detectedId;
        setHoverAgentId(detectedId);
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);

      if (st.fullMix > 0.99 && xrayImg) {
        ctx.drawImage(xrayImg, r.x + ox, r.y + oy, r.w, r.h);
      } else if (st.introGlass > 0.002 && xrayImg) {
        ctx.drawImage(xrayImg, r.x + ox, r.y + oy, r.w, r.h);
        const yy = r.y + r.h * (0.04 + 0.96 * st.introGlass);
        const amp = r.h * 0.022 * Math.sin(Math.min(1, st.introGlass) * Math.PI);
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(0, H);
        for (let x = 0; x <= W; x += 16) {
          ctx.lineTo(x, yy + Math.sin(x / 85 + now / 240) * amp + Math.cos(x / 39 - now / 320) * amp * 0.45);
        }
        ctx.lineTo(W, H);
        ctx.clip();
        ctx.clearRect(0, 0, W, H);
        ctx.drawImage(shellImg, r.x + ox, r.y + oy, r.w, r.h);
        ctx.restore();
      } else {
        ctx.drawImage(shellImg, r.x + ox, r.y + oy, r.w, r.h);
        if (st.fullMix > 0.01 && xrayImg) {
          ctx.save();
          ctx.globalAlpha = st.fullMix;
          ctx.drawImage(xrayImg, r.x + ox, r.y + oy, r.w, r.h);
          ctx.restore();
        }
      }

      if (st.amt > 0.01 && st.fullMix < 0.98 && xrayImg) {
        const ms = mask.width / W;
        const R = Math.min(r.w * 0.145, 210) * st.amt;

        mx.setTransform(1, 0, 0, 1, 0, 0);
        mx.globalCompositeOperation = 'source-over';
        mx.clearRect(0, 0, mask.width, mask.height);
        mx.filter = `blur(${Math.max(1.8, R * 0.035)}px)`;
        mx.fillStyle = '#000';

        const speedAngle = Math.atan2(st.vy, st.vx);
        const stretch = Math.min(1.42, 1 + Math.hypot(st.vx, st.vy) / 1800);
        trail.forEach((p, i) => {
          const rad = R * (1 - i * 0.072) * (1 + Math.sin(now / 380 + i * 1.4) * 0.045) * ms;
          if (rad <= 0.5) return;
          mx.save();
          mx.translate(p.x * ms, p.y * ms);
          mx.rotate(speedAngle);
          mx.scale(stretch, 1 / Math.sqrt(stretch));
          mx.beginPath();
          mx.arc(0, 0, rad, 0, Math.PI * 2);
          mx.fill();
          mx.restore();
        });
        mx.filter = 'none';

        ctx.globalCompositeOperation = 'destination-out';
        ctx.drawImage(mask, 0, 0, W, H);
        ctx.globalCompositeOperation = 'source-over';

        tmp.width = Math.max(1, Math.round(W * dpr));
        tmp.height = Math.max(1, Math.round(H * dpr));
        tx.setTransform(dpr, 0, 0, dpr, 0, 0);
        tx.globalCompositeOperation = 'source-over';
        tx.clearRect(0, 0, W, H);
        tx.drawImage(mask, 0, 0, W, H);
        tx.globalCompositeOperation = 'source-in';
        tx.drawImage(xrayImg, r.x + ox, r.y + oy, r.w, r.h);
        ctx.drawImage(tmp, 0, 0, W, H);

        if (st.amt > 0.15) {
          ctx.save();
          ctx.strokeStyle = `rgba(127, 211, 255, ${(0.72 * st.amt).toFixed(2)})`;
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(st.x, st.y, R * 0.92, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        }
      }

      const showFace = st.ready;
      fc.style.visibility = showFace ? 'visible' : 'hidden';
      if (showFace) {
        if (wrapBox && robotPointerRef.current.clientX > -1000) {
          const faceCenterScreenX = wrapBox.left + r.x + r.w * 0.57;
          const faceCenterScreenY = wrapBox.top + r.y + r.h * 0.66;
          led.pointer = {
            x: robotPointerRef.current.clientX - faceCenterScreenX,
            y: robotPointerRef.current.clientY - faceCenterScreenY,
          };
        }
        const targetLedState = robotPointerRef.current.happy ? 'completed' : 'idle';
        led.setState(targetLedState);
        const f = led.update(dt);
        if (f) {
          drawLEDMatrix(
            fx,
            { ...f.face, lookX: Math.max(-2, Math.min(2, f.face.lookX)) },
            targetLedState,
            '#8fd8ff',
            fc.width,
            fc.height,
          );
        }
        fc.style.transform = quadMatrix(
          352,
          224,
          Q.face.map(([u, v]) => [r.x + ox + u * r.w, r.y + oy + v * r.h] as [number, number]),
        );
        const faceFade = Math.max(st.fullMix, st.amt * 0.92);
        fc.style.opacity = String(Math.max(0, 1 - faceFade * 1.15));
      }
    };

    const tick = (now: number) => {
      if (visible) drawFrame(now);
      else last = now;
      if (live) raf = requestAnimationFrame(tick);
    };

    const init = async () => {
      shellImg = await loadBitmap('/media/hero/f00.webp').catch(() => undefined);
      xrayImg = await loadBitmap('/media/hero/xray.webp').catch(() => undefined);
      if (dead || !shellImg) return;
      syncSize();
      if (!xrayImg) st.introGlass = 0;

      if (!live) {
        st.ready = true;
        wrapEl.classList.add('is-in', 'is-on');
        drawFrame(performance.now());
        return;
      }

      wrapEl.classList.add('is-in');
      raf = requestAnimationFrame(tick);
      gsap.to(st, {
        introGlass: 0,
        duration: 1.45,
        delay: 0.5,
        ease: 'power2.inOut',
        onComplete: () => {
          st.ready = true;
          wrapEl.classList.add('is-on');
        },
      });
    };

    fc.width = 352;
    fc.height = 224;
    syncSize();
    void init();

    const ro = new ResizeObserver(syncSize);
    ro.observe(wrapEl);
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
    });
    io.observe(heroEl);

    return () => {
      dead = true;
      ac.abort();
      cancelAnimationFrame(raf);
      gsap.killTweensOf(st);
      ro.disconnect();
      io.disconnect();
      shellImg?.close();
      xrayImg?.close();
    };
  }, [live]);

  // Hỗ trợ khi reduced motion bật và người dùng nhấn Soi 11 chuyên gia.
  useEffect(() => {
    if (live) return;
    const cv = robotCanvasRef.current;
    const wrapEl = robotWrapRef.current;
    if (!cv || !wrapEl) return;
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    let dead = false;
    const src = xrayLock ? '/media/hero/xray.webp' : '/media/hero/f00.webp';
    void fetch(src)
      .then((r) => r.blob())
      .then((b) => createImageBitmap(b))
      .then((img) => {
        if (dead) {
          img.close();
          return;
        }
        const W = wrapEl.clientWidth;
        const H = wrapEl.clientHeight;
        const dpr = Math.min(1.6, window.devicePixelRatio || 1);
        const r = computeRobotRect(W, H);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, W, H);
        ctx.drawImage(img, r.x, r.y, r.w, r.h);
        img.close();
      })
      .catch(() => {});
    return () => {
      dead = true;
    };
  }, [live, xrayLock]);

  const handleHeroMove = (e: ReactPointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse') return;
    robotPointerRef.current.clientX = e.clientX;
    robotPointerRef.current.clientY = e.clientY;
  };

  const handleHeroLeave = () => {
    robotPointerRef.current.insideStage = false;
    setXrayLensActive(false);
    setHoverAgentId(null);
  };

  const handleStageMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== 'mouse') return;
    robotPointerRef.current.clientX = e.clientX;
    robotPointerRef.current.clientY = e.clientY;
    robotPointerRef.current.insideStage = true;
    const box = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--spx', ((e.clientX - box.left) / box.width - 0.5).toFixed(3));
    e.currentTarget.style.setProperty('--spy', ((e.clientY - box.top) / box.height - 0.5).toFixed(3));
  };

  const handleStageLeave = (e: ReactPointerEvent<HTMLDivElement>) => {
    robotPointerRef.current.insideStage = false;
    setXrayLensActive(false);
    setHoverAgentId(null);
    e.currentTarget.style.setProperty('--spx', '0');
    e.currentTarget.style.setProperty('--spy', '0');
  };

  const applyMagnet = (e: ReactPointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' || !live) return;
    const box = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--bx', `${((e.clientX - box.left) / box.width - 0.5) * 14}px`);
    e.currentTarget.style.setProperty('--by', `${((e.clientY - box.top) / box.height - 0.5) * 10}px`);
  };

  const resetMagnet = (e: ReactPointerEvent<HTMLElement>) => {
    e.currentTarget.style.setProperty('--bx', '0px');
    e.currentTarget.style.setProperty('--by', '0px');
  };

  const isXrayActive = xrayLock || xrayLensActive || Boolean(activeAgent);
  const showHotspots = Boolean(rect && (xrayLock || activeAgent));

  return (
    <div className="hs-sequence">
      <div className="hs-stage-pin">

        <div className="hs-hero-plane">
          <section
            className="hs-hero"
            ref={heroRef}
            data-live={live ? '1' : '0'}
            onPointerMove={handleHeroMove}
            onPointerLeave={handleHeroLeave}
          >
            <div className="hs-grid">
              <div className="hs-copy">
                <p className="hs-eyebrow">Nền tảng tri thức đa tác tử</p>

                <h1 className="hs-h1">
                  <span className="lp-line">
                    <span>Đúng nhiệm vụ</span>
                  </span>
                  <span className="lp-line">
                    <span>
                      Đúng <em className="hs-hl">tri thức</em>
                    </span>
                  </span>
                  <span className="lp-line hs-h1-script">
                    <span>
                      cho từng{' '}
                      <span className="hs-swash">
                        chuyên gia
                        <svg viewBox="0 0 300 24" preserveAspectRatio="none" aria-hidden="true">
                          <path d="M3 15 C 90 6, 200 5, 297 10" />
                        </svg>
                      </span>
                    </span>
                  </span>
                </h1>

                <p className="hs-sub">
                  Hỏi trực tiếp kho tài liệu nội bộ của bạn. 11 chuyên gia AI tự phân việc, đối
                  chiếu chéo và trả lời kèm trích dẫn đến từng trang nguồn.
                </p>

                <div className="hs-actions">
                  <Link
                    to="/studio"
                    onClick={armIntro}
                    className="hs-cta-primary"
                    onPointerMove={applyMagnet}
                    onPointerEnter={() => {
                      robotPointerRef.current.happy = true;
                    }}
                    onPointerLeave={(e) => {
                      resetMagnet(e);
                      robotPointerRef.current.happy = false;
                    }}
                  >
                    <KineticChars text="Mở Studio" />
                    <span className="hs-cta-ico" aria-hidden="true">
                      <ArrowUpRight size={16} />
                    </span>
                  </Link>

                  <button type="button" className="hs-cta-secondary" onClick={onVideo}>
                    <span className="hs-play-dot" aria-hidden="true">
                      <Play size={12} fill="currentColor" />
                    </span>
                    <span>Xem video 1 phút</span>
                  </button>
                </div>


                {notice}
              </div>

              <div className="hs-stage">
                <div
                  className={`hs-stage-box${isXrayActive ? ' is-xray' : ''}`}
                  ref={stageBoxRef}
                  onPointerMove={handleStageMove}
                  onPointerLeave={handleStageLeave}
                >
                  {/* Khung sân khấu: nền sáng như phòng chụp sản phẩm, chuyển sang đêm khi soi */}
                  <div className="hs-backdrop" aria-hidden="true">
                    <div className="hs-panel">
                    <div className="hs-liquid"><i /><i /><i /></div>
                    <div className="hs-halo" />
                    <div className="hs-floor" />
                    <div className="hs-spotlight" />
                    <div className="hs-dots" />
                    <div className="hs-grain" />
                    <div className="hs-podium" />
                    </div>
                  </div>

                  <div className="hs-bubbles" aria-hidden="true">
                    {BUBBLES.map(([x, size, dur, delay], i) => (
                      <i key={i} className="hs-bubble" style={{ '--x': `${x}%`, '--s': `${size}px`, '--d': `${dur}s`, '--t': `${delay}s` } as CSSProperties} />
                    ))}
                  </div>

                  {/* Lớp Robot cỡ lớn + Mặt LED dõi theo chuột */}
                  <div className="hs-robot-wrap" ref={robotWrapRef}>
                    <canvas
                      className="hs-robot-cv"
                      ref={robotCanvasRef}
                      role="img"
                      aria-label="Robot OrchestrIQ với lớp kính X-Ray chứa 11 chuyên gia AI bên trong"
                    />
                    <canvas className="hs-face-cv" ref={faceCanvasRef} aria-hidden="true" />

                    {showHotspots && rect && (
                      <div className="hs-hotspots" aria-hidden="true">
                        {HERO_AGENTS.map((agent) => {
                          const isCurrent = activeAgent?.id === agent.id;
                          if (!xrayLock && !isCurrent) return null;
                          const left = rect.x + agent.u * rect.w;
                          const top = rect.y + agent.v * rect.h;
                          return (
                            <span
                              key={agent.id}
                              className={`hs-spot${isCurrent ? ' is-active' : ''}`}
                              style={
                                {
                                  left: `${left}px`,
                                  top: `${top}px`,
                                  '--ac': agent.accent,
                                } as CSSProperties
                              }
                            >
                              <i className="hs-spot-ring" />
                              <b className="hs-spot-core">{agent.code}</b>
                            </span>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <HeroChatDemo live={live} />

                  {/* Nút mảnh mở vỏ kính */}
                  <button
                    type="button"
                    className={`hs-xray-toggle${xrayLock ? ' is-on' : ''}`}
                    aria-pressed={xrayLock}
                    onClick={() => {
                      setXrayLock((v) => !v);
                      sfx.tick(!xrayLock);
                    }}
                  >
                    {xrayLock ? <EyeOff size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
                    <span>{xrayLock ? 'Đóng vỏ kính' : 'Soi 11 chuyên gia'}</span>
                  </button>

                  {activeAgent && (
                    <div
                      className="hs-callout"
                      role="status"
                      aria-live="polite"
                      style={{ '--ac': activeAgent.accent } as CSSProperties}
                    >
                      <span className="hs-callout-glow" />
                      <div className="hs-callout-badge">
                        <small>Agent</small>
                        <b>{activeAgent.code}</b>
                      </div>
                      <div className="hs-callout-body">
                        <em>{activeAgent.group}</em>
                        <strong>{activeAgent.name}</strong>
                        <p>{activeAgent.role}</p>
                        <div className="hs-callout-rail">
                          {HERO_AGENTS.map((a) => <i key={a.id} className={a.id === activeAgent.id ? 'is-on' : ''} />)}
                          <span>{activeAgent.code} / {String(HERO_AGENTS.length).padStart(2, '0')}</span>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Dải chữ chạy ở đáy hero: chỉ ghi năng lực có thật của hệ thống */}
            <div className="hs-ticker" role="region" aria-label="Năng lực chính">
              <ul className="hs-ticker-track">
                {[0, 1].map((copy) =>
                  TICKER.map((t, i) => (
                    <li key={`${copy}-${i}`} aria-hidden={copy === 1 || undefined} className={TICKER_HL.has(i) ? 'is-hl' : undefined}>
                      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0c.6 4.4 3.6 7.4 8 8-4.4.6-7.4 3.6-8 8-.6-4.4-3.6-7.4-8-8 4.4-.6 7.4-3.6 8-8Z" /></svg>
                      {t}
                    </li>
                  )),
                )}
              </ul>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
