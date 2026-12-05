import { useEffect, useRef } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { FrameStrip } from './frames';
import { sfx } from './sound';
import { StoryDevice, deviceUpdater } from './StoryDevice';
import { StoryGlobe, globeUpdater } from './StoryGlobe';
import { HERO_AGENTS } from './heroAgents';
import COORDS from './story-coords.json';

// Câu chuyện 4 mục của landing: phim dựng bằng Blender phát theo cuộn (mục 1–3) và vòng lặp kính lúp (mục 4).
// Tài liệu, câu hỏi và câu trả lời trong phim là ví dụ minh họa, không phải số đo.
export const PAPER_CHAPTERS: { tag: string; title: ReactNode; body: string }[] = [
  { tag: 'Thói quen', title: <>Ta tin câu trả lời của AI vì nó <i>trôi chảy</i></>, body: 'Thả mười mấy tệp vào khung chat, vài giây sau đã có câu trả lời gọn gàng, giọng rất chắc chắn.' },
  { tag: 'Rủi ro', title: <>Nhưng trôi chảy chưa chắc <i>có căn cứ</i></>, body: 'Phần trùng bị lặp, phần thừa chen vào, phần cần thiết rơi ra ngoài giới hạn ngữ cảnh. Không ai biết câu nào lấy từ đâu.' },
  { tag: 'Cách khác', title: <>OrchestrIQ chia tài liệu cho <i>đúng chuyên gia</i></>, body: 'Kế hoạch được kiểm tra trước khi giao việc. Mỗi tác tử chỉ nhận tài liệu của nhiệm vụ mình, với ngân sách token chia theo nhu cầu.' },
  { tag: 'Dấu vết', title: <>Mỗi kết quả giữ lại <i>sợi dây</i> về nguồn</>, body: 'Kế hoạch, đoạn tài liệu đã cấp cho từng tác tử và mọi lần gọi mô hình đều được lưu để bạn tự kiểm tra.' },
];
// Tiến độ chuyển nền sáng → tối, do timeline GSAP của trang điều khiển (0..1).
export const storyFx = { dark: 0 };

// Shader nền: vùng tối loang ra từ tờ kế hoạch như mực trong nước, mép loang phát sáng và gợn theo nhiễu.
const FRAG = `precision highp float;
uniform vec2 uRes; uniform vec2 uC; uniform float uP; uniform float uT;
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p){ float v = 0.0, a = 0.5; for (int i = 0; i < 5; i++){ v += a * n(p); p = p * 2.03 + 7.1; a *= 0.5; } return v; }
void main(){
  vec2 uv = gl_FragCoord.xy / uRes;
  vec2 p = (gl_FragCoord.xy - uC) / uRes.y;
  vec2 w = vec2(fbm(p * 1.6 + uT * 0.04), fbm(p * 1.6 - uT * 0.05 + 3.3));
  float e = length(p) - uP * 2.0 + (fbm(p * 2.4 + w * 1.4) - 0.5) * 0.55 + (n(p * 9.0 + uT * 0.3) - 0.5) * 0.05;
  float inside = smoothstep(0.012, -0.012, e);
  float rim = exp(-abs(e) * 30.0) * (1.0 - smoothstep(0.86, 1.0, uP));
  float spark = step(0.985, h(floor(gl_FragCoord.xy / 3.0) + floor(uT * 6.0))) * exp(-abs(e) * 12.0) * (1.0 - smoothstep(0.86, 1.0, uP));
  vec3 deep = mix(vec3(0.05, 0.30, 0.56), vec3(0.016, 0.055, 0.11), smoothstep(0.0, 1.0, length((uv - vec2(0.68, 0.52)) * vec2(1.5, 1.0))));
  deep += vec3(0.25, 0.6, 1.0) * 0.06 * smoothstep(0.55, 0.85, fbm(p * 3.0 + w + uT * 0.06));
  vec2 g = abs(fract(gl_FragCoord.xy / 56.0) - 0.5);
  deep += vec3(0.5, 0.8, 1.0) * 0.035 * step(0.48, max(g.x, g.y));
  vec3 col = deep + vec3(0.72, 0.92, 1.0) * (rim * 1.25 + spark);
  float a = clamp(max(inside, rim * 0.95 + spark), 0.0, 1.0);
  gl_FragColor = vec4(col * a, a);
}`;

function makeLiquid(gc: HTMLCanvasElement) {
  const gl = gc.getContext('webgl', { premultipliedAlpha: true, alpha: true, antialias: false });
  if (!gl) return null;
  const sh = (type: number, src: string) => { const o = gl.createShader(type)!; gl.shaderSource(o, src); gl.compileShader(o); return gl.getShaderParameter(o, gl.COMPILE_STATUS) ? o : null; };
  const vs = sh(gl.VERTEX_SHADER, 'attribute vec2 a; void main(){ gl_Position = vec4(a, 0.0, 1.0); }'), fs = sh(gl.FRAGMENT_SHADER, FRAG);
  if (!vs || !fs) return null;
  const prog = gl.createProgram()!; gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, 'a'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const u = (k: string) => gl.getUniformLocation(prog, k);
  const uRes = u('uRes'), uC = u('uC'), uP = u('uP'), uT = u('uT');
  let blank = false;
  return (p: number, t: number, cx: number, cy: number) => {
    gl.viewport(0, 0, gc.width, gc.height);
    if (p <= 0.001) { if (!blank) { gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); blank = true; } return; }
    blank = false;
    gl.uniform2f(uRes, gc.width, gc.height); gl.uniform2f(uC, cx, gc.height - cy); gl.uniform1f(uP, p); gl.uniform1f(uT, t / 1000);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}

// Hai lớp canvas nền cho câu chuyện: nền loang (WebGL) và lớp 2D vẽ sao. Chỉ vẽ khi cảnh đang hiện.
export function StorySky() {
  const ref = useRef<HTMLCanvasElement>(null);
  const glRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current, gc = glRef.current, ctx = cv?.getContext('2d'), sec = cv?.closest<HTMLElement>('.v4-paper');
    if (!cv || !gc || !ctx || !sec) return;
    const liquid = makeLiquid(gc), now = !!sec.querySelector('.sv, .ln-st');
    if (liquid) sec.classList.add('has-gl');
    let w = 0, h = 0, dpr = 1, raf = 0, on = false, tick = 0;
    const stars = Array.from({ length: 150 }, (_, i) => ({ x: ((i * 73) % 997) / 997, y: ((i * 151) % 991) / 991, r: 0.4 + ((i * 37) % 10) / 9, s: 0.3 + ((i * 17) % 10) / 12 }));
    const size = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2); w = cv.clientWidth; h = cv.clientHeight;
      cv.width = w * dpr; cv.height = h * dpr;
      // Shader nền là nhiễu mềm: vẽ ở 1x là đủ nét, đỡ ~1,5 lần số điểm ảnh trên màn hình mật độ cao.
      const gd = Math.min(dpr, 1); gc.width = w * gd; gc.height = h * gd;
    };
    const frame = (time: number) => {
      raf = 0;
      const dk = storyFx.dark;
      // Chữ đổi sang màu sáng ngay khi nền loang phủ quá nửa, không đợi sang chương mới.
      sec.classList.toggle('is-night', dk > 0.45);
      const b = cv.getBoundingClientRect();
      // Khi nền đã tối hẳn, phần bên trong chỉ gợn rất chậm: vẽ lại shader cách một khung hình là đủ mượt.
      if (liquid && (dk < 0.999 || tick++ % (now ? 3 : 2) === 0)) {
        const st = sec.querySelector('.v4-paper-stage')?.getBoundingClientRect(), gd = gc.width / Math.max(w, 1);
        liquid(dk, time, st ? (st.left - b.left + st.width * 0.5) * gd : gc.width * 0.7, st ? (st.top - b.top + st.height * 0.24) * gd : gc.height * 0.3);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      if (dk > 0.02) for (const s of stars) {
        ctx.fillStyle = `rgba(190,225,255,${(dk * dk * (0.15 + 0.3 * (0.5 + 0.5 * Math.sin(time / 900 * s.s + s.x * 40)))).toFixed(3)})`;
        ctx.beginPath(); ctx.arc(s.x * w, (s.y * h + time * s.s * 0.006) % h, s.r, 0, 7); ctx.fill();
      }
      if (on) raf = requestAnimationFrame(frame);
    };
    size();
    const ro = new ResizeObserver(size); ro.observe(cv);
    const io = new IntersectionObserver(([e]) => { on = e.isIntersecting; if (on && !raf) raf = requestAnimationFrame(frame); });
    io.observe(sec);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); sec.classList.remove('has-gl'); };
  }, []);
  return <><canvas ref={glRef} className="v4-sky v4-liquid" aria-hidden="true"/><canvas ref={ref} className="v4-sky" aria-hidden="true"/></>;
}

// Câu chuyện: mục 1–2 là máy HTML (StoryDevice), mục 3 là phim Blender (story12.py), mục 4 là quả cầu nguồn (StoryGlobe).
// storyFilm.p là tiến độ cuộn 0..4 do timeline của trang ghi; mốc đổi chương ở STORY_CUTS, dùng chung với trang.
export const storyFilm = { p: 0 };
export const STORY_CUTS = [1, 2, 3.4] as const;
const FILM_N = 150, LOOP_N = 120, FW = 1280, FH = 800;
const pad = (i: number) => String(i).padStart(3, '0');
// Mốc tiến độ → khung phim: mục 1 = khung 0–40, mục 2 = 40–80, mục 3 = 80–149.
// Mục 3 dài hơn: 0,6 đầu là chuyển đêm và Agent hiện lên, phần còn lại giữ cảnh để kịp đọc bóng thoại.
const KEYS: [number, number][] = [[0, 0], [1, 40], [2, 80], [2.95, 146], [3.4, FILM_N - 1]];
function filmFrame(p: number) {
  for (let k = 1; k < KEYS.length; k++) {
    const [p0, f0] = KEYS[k - 1], [p1, f1] = KEYS[k];
    if (p <= p1) return Math.round(f0 + (f1 - f0) * Math.max(0, (p - p0) / (p1 - p0)));
  }
  return FILM_N - 1;
}

// Bóng thoại mục 3: Agent nào được Orchestrator giao việc thì nói việc của mình. Nội dung là ví dụ minh họa.
type Coords = Record<string, Record<string, number[]>>;
const BUBBLES: { id: string; from: number; text: string }[] = [
  { id: 'orchestrator', from: 108, text: 'Kế hoạch đã kiểm tra: 3 việc, giao Business, Finance, Integrator.' },
  { id: 'business', from: 130, text: 'Đọc Điều 5–6 trong hop-dong-bao-tri.pdf.' },
  { id: 'finance', from: 136, text: 'Đối chiếu báo cáo thu chi Quý IV.' },
  { id: 'integrator', from: 142, text: 'Đối chiếu quy chế, ghép kết quả và ghi nguồn.' },
];
const AGENT_OF = Object.fromEntries(HERO_AGENTS.map(a => [a.id, a]));
const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
// Mục 2: thẻ cảnh báo đặt ngoài máy, neo theo toạ độ khung phim (0..1). from = khung phim bắt đầu hiện. Nội dung minh họa.
const CALLOUTS: { cls: string; x: number; y: number; from: number; body: ReactNode }[] = [
  { cls: 'is-alert', x: .70, y: .13, from: 52, body: <><i className="v4-ic is-red">!</i><p><b>Không câu nào chỉ ra được nguồn</b><small>Trợ lý AI · vừa xong</small></p></> },
  { cls: 'is-cut', x: .86, y: .80, from: 58, body: <><i className="v4-ic is-amber">✂</i><p><b>2 tệp bị cắt khỏi ngữ cảnh</b>
    <span><em className="is-pdf">PDF</em>hop-dong-bao-tri.pdf · Điều 6</span><span><em className="is-xlsx">XLSX</em>ngan-sach-q4.xlsx · Quý IV</span><small>Vượt giới hạn ngữ cảnh · vừa xong</small></p></> },
];

export function FilmStage() {
  const ref = useRef<HTMLCanvasElement>(null);
  const bub = useRef<(HTMLDivElement | null)[]>([]);
  const cal = useRef<(HTMLDivElement | null)[]>([]);
  const devRef = useRef<HTMLDivElement>(null), globeRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const cv = ref.current, ctx = cv?.getContext('2d'), sec = cv?.closest<HTMLElement>('.v4-paper');
    if (!cv || !ctx || !sec) return;
    const film = new FrameStrip(i => `/media/story12/f${pad(i)}.webp`, FILM_N, 6), loop = new FrameStrip(i => `/media/story12/l${pad(i)}.webp`, LOOP_N, 6);
    let t0 = 0, lastFi = 0, lastK = -1;
    let raf = 0, on = false, started = false, cur = 0, w = 0, h = 0, dpr = 1, ins = 0;
    const devEl = devRef.current, dev = devEl ? deviceUpdater(devEl) : null, globe = globeRef.current ? globeUpdater(globeRef.current) : null;
    const size = () => { dpr = Math.min(window.devicePixelRatio || 1, 2); w = cv.clientWidth; h = cv.clientHeight; cv.width = w * dpr; cv.height = h * dpr;
      // Lùi cả khung phim khỏi mép phải trên màn rộng để máy không sát mép.
      ins = Math.min(96, Math.max(0, (w - 1440) * 0.2)); };
    const draw = (img: ImageBitmap | undefined, a: number, z = 1) => {
      if (!img || a <= 0.01) return;
      // Khung trong suốt: vừa trọn trong cảnh, dựa mép phải (chủ thể nằm nửa phải, chữ nằm nửa trái). z: phóng quanh tâm nửa phải.
      const s = Math.min(w / FW, h / FH), dw = FW * s, dh = FH * s, cx = w - ins - dw * 0.3, cy = h / 2;
      ctx.globalAlpha = a; ctx.drawImage(img, cx + (w - ins - dw - cx) * z, cy + ((h - dh) / 2 - cy) * z, dw * z, dh * z);
    };
    const frame = (time: number) => {
      raf = 0;
      cur += (storyFilm.p - cur) * 0.18;
      // Sang mục 4 đúng lúc chữ đổi chương: phim mục 3 lùi xa rồi tắt hẳn, sau đó cảnh kính lúp mới tiến vào (không chồng hai cảnh).
      const cut = STORY_CUTS[2], out = clamp01((cur - cut + 0.08) / 0.08), fade = clamp01((cur - cut) / 0.12);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
      const fi = filmFrame(cur);
      // Mục 1–2 là máy HTML (StoryDevice); phim Blender chỉ hiện từ lúc sang mục 3, đúng chỗ máy HTML mờ đi.
      draw(film.get(fi), clamp01((cur - 1.95) / 0.15) * (1 - out), 1 - 0.05 * out);
      const s = Math.min(w / FW, h / FH), dw = FW * s, dh = FH * s, at = (COORDS as Coords)[String(Math.min(fi, FILM_N - 1))];
      BUBBLES.forEach((b, i) => {
        const el = bub.current[i], q = at?.[b.id]; if (!el) return;
        const show = !!q && fi >= b.from && out < 0.5;
        if (show && !el.classList.contains('is-on') && fi > lastFi) sfx.tick();
        el.classList.toggle('is-on', show);
        if (q) el.style.transform = `translate(${(w - ins - dw + q[0] * dw).toFixed(1)}px,${((h - dh) / 2 + q[1] * dh).toFixed(1)}px)`;
      });
      if (fade <= 0) t0 = time;
      const li = Math.floor((time - t0) / 42) % LOOP_N;
      globe?.(time, fade, { x: w - ins - dw, y: (h - dh) / 2, w: dw, h: dh }, fade > 0 ? loop.get(li) : undefined, Math.floor(li / 40));
      CALLOUTS.forEach((c, i) => {
        const el = cal.current[i]; if (!el) return;
        const onC = fi >= c.from && fi < 80 && cur < STORY_CUTS[1];
        if (onC && !el.classList.contains('is-on') && fi > lastFi) sfx.pops(2);
        el.classList.toggle('is-on', onC);
        el.style.transform = `translate(${(w - ins - dw + c.x * dw).toFixed(1)}px,${((h - dh) / 2 + c.y * dh).toFixed(1)}px)`;
      });
      if (devEl && dev) {
        // Khung máy HTML trùng vị trí máy trong phim (toạ độ khung 0..1) để lúc chuyển sang phim không bị nhảy.
        devEl.style.left = `${(w - ins - dw + 0.49 * dw).toFixed(1)}px`; devEl.style.top = `${((h - dh) / 2 + 0.215 * dh).toFixed(1)}px`;
        devEl.style.width = `${(0.44 * dw).toFixed(1)}px`; devEl.style.height = `${(0.55 * dh).toFixed(1)}px`;
        dev(cur, time);
      }
      // Tài liệu tới tay từng Agent (khung phim 120/126/132 trong story12.py).
      if (fi > lastFi && [120, 126, 132].some(k => lastFi < k && fi >= k)) sfx.paper(2);
      // Mục 4: kính chuyển sang câu mới thì một tiếng gõ nhẹ.
      const kk = fade > 0.5 ? Math.floor(li / 40) : -1; if (kk >= 0 && kk !== lastK) sfx.tick(); lastK = kk;
      lastFi = fi;
      ctx.globalAlpha = 1;
      if (on) raf = requestAnimationFrame(frame);
    };
    size();
    const ro = new ResizeObserver(size); ro.observe(cv);
    // Tải khung khi cảnh sắp vào màn hình, không tải lúc mở trang.
    const io = new IntersectionObserver(([e]) => {
      on = e.isIntersecting;
      if (on && !started) { started = true; void film.loadAll().then(() => loop.loadAll()); }
      if (on && !raf) raf = requestAnimationFrame(frame);
    }, { rootMargin: '100% 0px' });
    io.observe(sec);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); film.destroy(); loop.destroy(); };
  }, []);
  return <>
    <canvas ref={ref} className="v4-film" aria-hidden="true"/>
    <StoryDevice ref={devRef}/>
    <StoryGlobe ref={globeRef}/>
    <div className="v4-callouts" aria-hidden="true">{CALLOUTS.map((c, i) => <div key={c.cls} ref={el => { cal.current[i] = el; }} className={`v4-call ${c.cls}`}><div>{c.body}</div></div>)}</div>
    <div className="v4-bubbles" aria-hidden="true">{BUBBLES.map((b, i) => { const a = AGENT_OF[b.id]; return (
      <div key={b.id} ref={el => { bub.current[i] = el; }} className={`v4-bub is-${b.id}`} style={{ '--ac': a?.accent } as CSSProperties}>
        <div><b>{a?.name ?? b.id}</b><span>{b.text}</span></div>
      </div>); })}</div>
  </>;
}

// Ảnh tĩnh từng mục cho màn hẹp hoặc khi tắt chuyển động.
export const FILM_STILLS = ['/media/story12/f036.webp', '/media/story12/f070.webp', '/media/story12/f147.webp'];
