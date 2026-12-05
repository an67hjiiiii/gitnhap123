import { useEffect, useRef } from 'react';

/** Vùng được thắp sáng: tâm, bán trục (tỉ lệ theo ảnh). */
export type Mask = { x: number; y: number; rx: number; ry: number };
/** Độ sáng từng vùng: s do cuộn hoặc vai trò điều khiển, h do người xem rê vào; lấy giá trị lớn hơn. */
export type LitApi = { s: Record<string, number>; h: Record<string, number>; draw: () => void };
export const litApi = (n: number): LitApi => ({ s: Object.fromEntries(Array.from({ length: n }, (_, i) => [`a${i}`, 0])), h: Object.fromEntries(Array.from({ length: n }, (_, i) => [`a${i}`, 0])), draw: () => {} });

const N = 14;
const FRAG = `precision mediump float; varying vec2 u; uniform sampler2D A, B; uniform vec4 m[${N}]; uniform float v[${N}]; uniform float p, k, g;
void main(){ float o = 1.0; for (int i = 0; i < ${N}; i++) { vec2 d = (u - m[i].xy); d.y -= k * d.x; d = abs(d / m[i].zw); float q = pow(pow(d.x, p) + pow(d.y, p), 1.0 / p); o *= 1.0 - v[i] * smoothstep(1.0, p > 3.0 ? 0.92 : 0.42, q); } vec4 a = texture2D(A, u), b = texture2D(B, u); a.rgb = min(a.rgb * g, a.a); gl_FragColor = mix(a, b, 1.0 - o); }`;

/** Hai ảnh cùng góc máy (tắt đèn, bật đèn); chỉ lộ ảnh bật đèn ở những vùng được thắp. Vẽ lại khi có thay đổi. */
export function Lit({ base, lit, masks, api, shape = 2, skew = 0, gain = 1, w, h, alt }: { base: string; lit: string; masks: Mask[]; api: LitApi; shape?: number; skew?: number; gain?: number; w: number; h: number; alt: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current!, box = cv.parentElement!;
    let gl: WebGLRenderingContext | null = null, dead = false, raf = 0, uv: WebGLUniformLocation | null = null;
    const load = async (src: string) => createImageBitmap(await (await fetch(src)).blob(), { premultiplyAlpha: 'premultiply', resizeWidth: Math.min(w, Math.round(box.clientWidth * Math.min(devicePixelRatio || 1, 2))), resizeQuality: 'high' });
    const paint = () => { raf = 0; if (!gl) return; gl.uniform1fv(uv, Float32Array.from({ length: N }, (_, i) => Math.min(1, Math.max(api.s[`a${i}`] ?? 0, api.h[`a${i}`] ?? 0)))); gl.drawArrays(gl.TRIANGLES, 0, 3); };
    api.draw = () => { if (!raf) raf = requestAnimationFrame(paint); };
    const size = () => { const d = Math.min(devicePixelRatio || 1, 2), W = Math.min(Math.round(box.clientWidth * d), w); if (!W || cv.width === W) return; cv.width = W; cv.height = Math.round(W * h / w); gl?.viewport(0, 0, cv.width, cv.height); api.draw(); };
    const start = async () => {
      const [a, b] = await Promise.all([load(base), load(lit)]).catch(() => []); if (dead || !a || !b) return;
      const g = cv.getContext('webgl', { premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' }); if (!g) return;
      const sh = (t: number, s: string) => { const o = g.createShader(t)!; g.shaderSource(o, s); g.compileShader(o); return o; };
      const pr = g.createProgram()!; g.attachShader(pr, sh(g.VERTEX_SHADER, 'attribute vec2 a; varying vec2 u; void main(){ u = vec2(a.x * .5 + .5, .5 - a.y * .5); gl_Position = vec4(a, 0., 1.); }')); g.attachShader(pr, sh(g.FRAGMENT_SHADER, FRAG)); g.linkProgram(pr);
      if (!g.getProgramParameter(pr, g.LINK_STATUS)) return;
      g.useProgram(pr); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
      const l = g.getAttribLocation(pr, 'a'); g.enableVertexAttribArray(l); g.vertexAttribPointer(l, 2, g.FLOAT, false, 0, 0);
      [a, b].forEach((im, i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, g.createTexture()); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, im); for (const [k, x] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, x); g.uniform1i(g.getUniformLocation(pr, 'AB'[i]), i); });
      a.close(); b.close();
      const mk = new Float32Array(N * 4).fill(1); masks.forEach((q, i) => mk.set([q.x, q.y, q.rx, q.ry], i * 4)); g.uniform4fv(g.getUniformLocation(pr, 'm'), mk); g.uniform1f(g.getUniformLocation(pr, 'p'), shape); g.uniform1f(g.getUniformLocation(pr, 'k'), skew); g.uniform1f(g.getUniformLocation(pr, 'g'), gain);
      uv = g.getUniformLocation(pr, 'v'); gl = g; cv.width = 0; size(); cv.classList.add('is-on');
    };
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); void start(); } }, { rootMargin: '1400px 0px' }); io.observe(box);
    const ro = new ResizeObserver(size); ro.observe(box);
    return () => { dead = true; api.draw = () => {}; cancelAnimationFrame(raf); io.disconnect(); ro.disconnect(); gl?.getExtension('WEBGL_lose_context')?.loseContext(); gl = null; };
  }, [base, lit, masks, api, shape, skew, gain, w, h]);
  return <><img className="nx-lit-base" src={base} alt={alt} width={w} height={h} loading="lazy"/><canvas className="nx-lit" ref={ref} aria-hidden="true"/></>;
}
