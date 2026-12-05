import { forwardRef } from 'react';
import '../../styles/story-device.css';
import { sfx } from './sound';

// Máy tính bảng mục 1–2: khung thiết bị dựng bằng CSS 3D, màn hình là HTML thật nên chữ luôn nét và đổi trạng thái theo cuộn.
// Đây là một "trợ lý AI" chung chung (không logo, không giao diện OrchestrIQ). Câu hỏi, câu trả lời, tên tệp là ví dụ minh họa.
export const DEV_Q = 'Hợp đồng bảo trì phần mềm có điều gì bất lợi cho công ty? Ngân sách Quý IV còn đủ chi không?';
const A1 = 'Hợp đồng khá cân bằng: hai bên đều được chấm dứt khi báo trước 30 ngày.';
const A2 = 'Ngân sách Quý IV vẫn còn dư, có thể chi tiếp theo kế hoạch.';
const DOCS: [string, string][] = [
  ['PDF', 'hop-dong-bao-tri.pdf'], ['XLSX', 'ngan-sach-q4.xlsx'], ['DOCX', 'quy-che-chi-tieu.docx'], ['PDF', 'phu-luc-thanh-toan.pdf'],
  ['DOCX', 'bien-ban-hop.docx'], ['DOCX', 'bao-cao-thu-chi.docx'], ['PDF', 'ke-hoach-marketing.pdf'], ['XLSX', 'hoa-don-thang-11.xlsx'],
  ['PDF', 'noi-quy-lao-dong.pdf'], ['DOCX', 'de-xuat-ngan-sach.docx'], ['PDF', 'hop-dong-thue-van-phong.pdf'], ['DOCX', 'quy-trinh-mua-sam.docx'],
];
const N = DOCS.length;
const c01 = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => t * t * (3 - 2 * t);
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
// Hằng số giả ngẫu nhiên cố định cho từng tờ (không đổi giữa các lần tải trang).
const J = (i: number, k: number) => (((i * 73 + k * 37) % 41) / 40) * 2 - 1;

export const StoryDevice = forwardRef<HTMLDivElement>(function StoryDevice(_, ref) {
  return <div ref={ref} className="sd" aria-hidden="true">
    <div className="sd-floor"/>
    <div className="sd-dev">
      <div className="sd-screen">
        <div className="sd-top"><b>Trợ lý AI</b><span>Trò chuyện mới</span></div>
        <div className="sd-files">{DOCS.slice(0, 3).map(([k, n]) => <span key={n} className="sd-chip"><i className={`is-${k}`}>{k}</i>{n}</span>)}<span className="sd-more">+0 tệp</span></div>
        <p className="sd-q">{DEV_Q}</p>
        <div className="sd-a">
          <p className="sd-reading">Đang đọc <b>0</b> tệp…</p>
          <p className="sd-l1"><span className="sd-t"/><em className="sd-pen">Nguồn?</em></p>
          <p className="sd-l2"><span className="sd-t"/><em className="sd-pen">Trang nào?</em></p>
        </div>
        <div className="sd-meter"><span>Ngữ cảnh đã dùng</span><b><i/></b><em>Vượt giới hạn</em></div>
        <div className="sd-input">Hỏi bất cứ điều gì…</div>
        <div className="sd-noise"/>
      </div>
      <div className="sd-glare"/>
    </div>
    {DOCS.map(([k, n], i) => <div key={n} className="sd-doc" style={{ zIndex: 5 + (i % 4) }}>
      <img src={`/media/story12/docs/${n.replace(/\.\w+$/, '')}.webp`} alt="" loading="lazy" decoding="async"/><i className={`is-${k}`}>{k}</i>
    </div>)}
  </div>;
});

/** Gắn vào phần tử gốc của StoryDevice; gọi mỗi khung hình với tiến độ cuộn p (0..4). */
export function deviceUpdater(root: HTMLElement) {
  const q = <T extends HTMLElement>(s: string) => root.querySelector<T>(s)!;
  const dev = q('.sd-dev'), more = q('.sd-more'), reading = q('.sd-reading'), readN = reading.querySelector('b')!;
  const t1 = root.querySelector<HTMLElement>('.sd-l1 .sd-t')!, t2 = root.querySelector<HTMLElement>('.sd-l2 .sd-t')!;
  const fill = q('.sd-meter b i'), docs = [...root.querySelectorAll<HTMLElement>('.sd-doc')], files = q('.sd-files');
  // Âm thanh gắn đúng lúc hình xảy ra, chỉ khi cuộn tới (cuộn ngược không phát lại).
  let lastN = -1, lastC = -1, lastP = 0, wasOver = false, ejected = false, keyAt = 0;
  return (p: number, time: number) => {
    const fwd = p > lastP + 1e-4; lastP = p;
    // Cả cụm mờ đi khi sang mục 3 (phim Blender hiện lên đúng chỗ máy).
    const gone = c01((p - 1.95) / 0.15);
    root.style.opacity = String(1 - gone);
    if (gone >= 1) return;
    const w = root.clientWidth, h = root.clientHeight;
    // Máy: xoay dần về phía người xem ở mục 1; mục 2 rung nhẹ khi quá tải.
    const k = ease(c01(p / 1)), over = c01((p - 1.06) / 0.08), shake = p > 1.06 && p < 1.4 ? Math.sin(time / 38) * 0.6 * (1 - c01((p - 1.25) / 0.15)) : 0;
    dev.style.transform = `translateY(${(Math.sin(time / 900) * 6).toFixed(1)}px) rotateX(${lerp(12, 6, k).toFixed(2)}deg) rotateY(${lerp(-32, -17, k).toFixed(2)}deg) rotateZ(${(lerp(2, 0.5, k) + shake).toFixed(2)}deg)`;
    root.classList.toggle('is-over', over > 0.5);
    if (over > 0.5 && !wasOver && fwd) sfx.overload();
    wasOver = over > 0.5;
    const ej = p > 1.12; if (ej && !ejected && fwd) sfx.whoosh(); ejected = ej;
    root.classList.toggle('is-m1', p > 1.3);
    root.classList.toggle('is-m2', p > 1.45);
    // Tài liệu: mục 1 rơi vào màn hình; mục 2 văng ngược ra quanh máy.
    let landed = 0;
    docs.forEach((d, i) => {
      const a = 0.04 + i * 0.055, t = ease(c01((p - a) / 0.2));
      const e = ease(c01((p - 1.1 - i * 0.018) / 0.22));
      const sx = w * 0.5, sy = h * 0.42;
      let x: number, y: number, s: number, r: number, o: number;
      if (e > 0) {
        // Văng ra thành một vòng quanh máy (không đè giữa màn hình).
        const th = (i / N) * Math.PI * 2 + 0.35 * J(i, 1), rad = 0.9 + 0.18 * J(i, 2);
        x = lerp(sx, w * Math.max(0.02, 0.5 + 0.62 * rad * Math.cos(th)), e);  // không lấn sang cột chữ
        y = lerp(sy, h * (0.46 + 0.62 * rad * Math.sin(th)), e);
        s = lerp(0.2, 0.85 + 0.15 * J(i, 3), e); r = lerp(0, 38 * J(i, 4), e); o = 1;
      } else {
        x = lerp(w * (0.55 + 0.45 * J(i, 5)), sx, t); y = lerp(-h * (0.35 + 0.2 * Math.abs(J(i, 6))), sy, t) - Math.sin(t * Math.PI) * h * 0.08;
        s = lerp(1, 0.18, ease(c01((t - 0.55) / 0.45))); r = lerp(30 * J(i, 7), 0, t); o = t <= 0 ? 0 : 1 - c01((t - 0.86) / 0.14);
        if (t >= 1) landed++;
      }
      d.style.opacity = o.toFixed(3);
      d.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%) rotate(${r.toFixed(1)}deg) scale(${s.toFixed(3)})`;
    });
    if (landed !== lastN) { if (landed > lastN && lastN >= 0 && fwd) sfx.paper(1); lastN = landed; readN.textContent = String(landed); more.textContent = `+${Math.max(0, landed - 3)} tệp`; files.classList.toggle('is-on', landed > 0); }
    // Câu trả lời gõ theo cuộn, sau khi đã đọc xong tài liệu.
    const chars = Math.round(c01((p - 0.6) / 0.36) * (A1.length + A2.length));
    if (chars !== lastC) {
      if (chars > lastC && fwd && time - keyAt > 1500) { keyAt = time; sfx.keys(5); }
      lastC = chars;
      t1.textContent = A1.slice(0, chars); t2.textContent = A2.slice(0, Math.max(0, chars - A1.length));
      reading.style.display = chars > 0 ? 'none' : '';
      root.classList.toggle('is-typing', chars > 0 && chars < A1.length + A2.length);
    }
    fill.style.transform = `scaleX(${(over > 0.5 ? 1 : 0.1 + 0.75 * c01(p / 0.95)).toFixed(3)})`;
  };
}
