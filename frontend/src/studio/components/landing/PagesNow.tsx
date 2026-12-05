import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties, FormEvent, ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ArrowUp, Award, BookOpen, CalendarCheck, Calculator, Check, FileDown, FilePenLine, FileText, FolderCheck, GitCompareArrows, GraduationCap, ListChecks, ListOrdered, Lock, LockOpen, MessageCircleQuestion, PencilRuler, Printer, Scale, SpellCheck, Users, Waypoints } from 'lucide-react';
import { AssistantRobot } from '../robot/AssistantRobot';
import { FrameStrip, quadMatrix } from './frames';
import { Lit, litApi } from './Lit';
import type { Mask } from './Lit';
import { sfx } from './sound';

// Các trang sau Câu chuyện của bản landing mới. Hình dựng bằng Blender (docs/research/landing-2026-11-30/blender: office, paper, keys, more).
// Hồ sơ, câu hỏi mẫu là minh họa; số đo ở PHIẾU ĐO lấy từ docs/ai-context/KE_HOACH_VAN_PHONG_3D_2026-11-23.md.
const M = '/media/pages';

/* ---------- Văn phòng: 11 Agent ngủ, có việc thì đúng người thức ---------- */
// Tâm và chỗ đứng của từng Agent đo từ chính cảnh dựng (office.py → pos_1.json); thứ tự cũng là thứ tự mặt nạ sáng.
const CREW: { name: string; say: string; x: number; y: number; top: number; m: Mask }[] = [
  { name: 'Điều phối', say: 'Nghe câu hỏi, chia việc, soát kế hoạch.', x: 0.5, y: 0.4378, top: 0.394, m: { x: 0.5, y: 0.455, rx: 0.105, ry: 0.13 } },
  { name: 'Tìm tài liệu', say: 'Lục kho, rút đúng đoạn cần đọc.', x: 0.29, y: 0.4258, top: 0.382, m: { x: 0.262, y: 0.425, rx: 0.1, ry: 0.15 } },
  { name: 'Phân tích số liệu', say: 'Đọc bảng, tính và so các con số.', x: 0.2474, y: 0.5245, top: 0.473, m: { x: 0.262, y: 0.54, rx: 0.125, ry: 0.11 } },
  { name: 'Soát lỗi', say: 'Đọc lại từng câu, chỉ ra câu thiếu căn cứ.', x: 0.7525, y: 0.5242, top: 0.473, m: { x: 0.735, y: 0.54, rx: 0.125, ry: 0.11 } },
  { name: 'Tổng hợp', say: 'Ghép phần của mọi người thành một câu trả lời.', x: 0.7243, y: 0.4152, top: 0.368, m: { x: 0.737, y: 0.415, rx: 0.11, ry: 0.14 } },
  { name: 'Phần mềm', say: 'Đọc yêu cầu, thiết kế, nhật ký sự cố.', x: 0.1092, y: 0.6733, top: 0.612, m: { x: 0.112, y: 0.72, rx: 0.115, ry: 0.19 } },
  { name: 'Kinh doanh & Pháp chế', say: 'Soi điều khoản, tìm chỗ bất lợi.', x: 0.2655, y: 0.6734, top: 0.612, m: { x: 0.266, y: 0.72, rx: 0.115, ry: 0.19 } },
  { name: 'Marketing', say: 'Xem chiến dịch, kênh nào đáng tiền.', x: 0.4218, y: 0.6733, top: 0.612, m: { x: 0.421, y: 0.72, rx: 0.115, ry: 0.19 } },
  { name: 'Nhân sự', say: 'Thuộc nội quy, chế độ, quy trình duyệt.', x: 0.5782, y: 0.6733, top: 0.612, m: { x: 0.579, y: 0.72, rx: 0.115, ry: 0.19 } },
  { name: 'Tài chính', say: 'Tính tiền, dò thẩm quyền duyệt chi.', x: 0.7345, y: 0.6733, top: 0.612, m: { x: 0.735, y: 0.72, rx: 0.115, ry: 0.19 } },
  { name: 'Giáo dục & Nghiên cứu', say: 'Soạn đề cương, câu hỏi ôn tập.', x: 0.8908, y: 0.6733, top: 0.612, m: { x: 0.888, y: 0.72, rx: 0.115, ry: 0.19 } },
];
const ROOM_MASKS: Mask[] = [...CREW.map(c => c.m), { x: 0.5, y: 0.325, rx: 0.19, ry: 0.135 }];
const WALL = [[0.3797, 0.2585], [0.6203, 0.2585], [0.6155, 0.3903], [0.3845, 0.3903]];
export const office = litApi(12);
const ASK = 'Hợp đồng bảo trì có gì bất lợi, dữ liệu có được sao lưu, ai duyệt khoản chi?';

/** Căn phòng dựng sẵn: chữ trên màn hình tường, chỗ chạm vào từng Agent. */
export function OfficeRoom() {
  const room = useRef<HTMLDivElement>(null), wall = useRef<HTMLDivElement>(null);
  const [on, setOn] = useState<number | null>(null);
  useEffect(() => { // màn hình lớn trên tường: chữ thật, nắn theo phối cảnh của cảnh dựng
    const fit = () => { const r = room.current!, W = r.clientWidth, H = r.clientHeight; wall.current!.style.transform = quadMatrix(680, 236, WALL.map(([x, y]) => [x * W, y * H])); };
    fit(); const ro = new ResizeObserver(fit); ro.observe(room.current!); return () => ro.disconnect();
  }, []);
  const wake = (i: number | null) => { if (on !== null && on !== i) gsap.to(office.h, { [`a${on}`]: 0, duration: 0.5, onUpdate: office.draw }); if (i !== null) gsap.to(office.h, { [`a${i}`]: 1, duration: 0.28, ease: 'steps(4)', onUpdate: office.draw }); setOn(i); };
  return <div className="nx-of-room" ref={room} onPointerLeave={() => wake(null)}>
    <Lit base={`${M}/room_0.webp`} lit={`${M}/room_1.webp`} masks={ROOM_MASKS} api={office} gain={1.3} w={2560} h={1600} alt="Văn phòng ban đêm của 11 Agent trong OrchestrIQ Studio"/>
    <div className="nx-of-wall" ref={wall} aria-hidden="true"><p>{[...ASK].map((c, i) => <i key={i}>{c}</i>)}</p><div>{['Chia việc', 'Tìm tài liệu', 'Chuyên gia', 'Tổng hợp', 'Soát lại'].map(t => <span key={t}>{t}</span>)}</div></div>
    {CREW.map((c, i) => <button key={c.name} type="button" className="nx-of-dot" style={{ left: `${c.x * 100}%`, top: `${c.y * 100}%` }} aria-label={`${c.name}: ${c.say}`} onPointerEnter={() => wake(i)} onFocus={() => wake(i)} onBlur={() => wake(null)} onClick={() => wake(i)}/>)}
    {on !== null && <p className="nx-of-tip" key={on} style={{ left: `${Math.min(88, Math.max(12, CREW[on].x * 100))}%`, top: `${CREW[on].top * 100}%` }} aria-hidden="true"><b>{CREW[on].name}</b>{CREW[on].say}</p>}
  </div>;
}

export function OfficePage({ live }: { live: boolean }) {
  useEffect(() => { if (!live) { [11, 0, 1, 6, 5, 9, 4, 3].forEach(i => { office.s[`a${i}`] = 1; }); office.draw(); } }, [live]);
  return <section className="nx-of" id="van-phong" data-dark="">
    <div className="nx-of-pin">
      <div className="nx-of-h"><h2>Cả văn phòng im lặng, đến khi bạn hỏi.</h2><h2 aria-hidden="true">Cần ai, người đó thức.</h2></div>
      <OfficeRoom/>
      <p className="nx-of-hint">Rê hoặc chạm vào một bàn để gọi Agent ở đó dậy</p>
    </div>
  </section>;
}

/* ---------- Khả năng ---------- */
export const SKILLS: [ReactNode, string, string][] = [
  [<BookOpen/>, 'Tra cứu theo Điều', 'b'], [<ListOrdered/>, 'Quy trình từng bước', 'b'], [<FolderCheck/>, 'Hồ sơ thủ tục', 'b'], [<FilePenLine/>, 'Duyệt đơn từ', 'b'],
  [<Scale/>, 'Kiểm tra điều kiện', 'g'], [<Users/>, 'Xét cả danh sách', 'g'], [<ListChecks/>, 'Rà theo tiêu chí', 'g'], [<Calculator/>, 'Tính phép, làm thêm', 'g'],
  [<FileText/>, 'Rà soát hợp đồng', 'r'], [<GitCompareArrows/>, 'So sánh phiên bản', 'r'], [<CalendarCheck/>, 'Hiệu lực văn bản', 'r'], [<Waypoints/>, 'Truy vết yêu cầu', 'r'],
  [<MessageCircleQuestion/>, 'Hỏi đáp chính sách', 'o'], [<GraduationCap/>, 'Câu hỏi ôn tập', 'o'], [<PencilRuler/>, 'Gói thiết kế', 'o'], [<SpellCheck/>, 'Chất lượng yêu cầu', 'o'],
];
// Các chặng của một lượt chạy thật trên máy này (docs/verification/landing-2026-12-01/chay-that): tổng 62,3 giây.
const STEPS: [string, string, number][] = [['Điều phối', '11 giây', 11], ['Tìm tài liệu', 'dưới 0,1 giây', 0.1], ['Kinh doanh & Pháp chế', '10 giây', 10], ['Phần mềm', '3,9 giây', 3.9], ['Tổng hợp', '13 giây', 13], ['Soát lại', '5 giây', 5]];
export function CapsPage() {
  return <section className="nx-cap lp-wrap" id="kha-nang">
    <div className="nx-head"><h2 className="lp-big lp-split">Đọc kỹ. <span>Làm gọn.</span> Giữ kín.</h2><p>Năm việc Studio làm mỗi ngày, trên chính tài liệu của bạn.</p></div>
    <div className="nx-grid">
      <article className="nx-cell is-page"><div className="nx-art"><img src="/media/story/pg_hd.webp" alt="" loading="lazy" width={700} height={978}/><i className="nx-mark"/><span className="nx-chip is-a"><Check size={14}/>Hợp đồng, Điều 6, trang 1</span></div><h3>Mở đúng trang, tô đúng dòng</h3><p>Chạm vào một câu trả lời, trang gốc hiện ra với đúng đoạn đã dùng.</p></article>
      <article className="nx-cell is-files"><div className="nx-art">{[0, 2, 7, 4, 12].map((n, i) => <img key={n} src={`/media/story/p${String(n).padStart(2, '0')}.webp`} alt="" loading="lazy" style={{ '--i': i } as CSSProperties}/>)}</div><h3>Nạp gì cũng đọc được</h3><p>PDF, Word, Excel, CSV, Markdown và cả ảnh chụp giấy tờ.</p></article>
      <article className="nx-cell is-skill"><div className="nx-art"><div>{SKILLS.map(([I, t, c], i) => <span key={t} className={`is-${c}`} style={{ '--i': i } as CSSProperties}><i>{I}</i>{t}</span>)}</div></div><h3>16 kỹ năng có sẵn</h3><p>Những việc lặp lại mỗi tuần, chỉ cần chọn tài liệu rồi bấm chạy.</p></article>
      <article className="nx-cell is-run"><div className="nx-art"><ol>{STEPS.map(([a, b, n], i) => <li key={a} style={{ '--i': i, '--t': n / 13 * 100 } as CSSProperties}><i/><b>{a}</b><span>{b}</span></li>)}</ol></div><h3>Bước nào cũng lưu lại</h3><p>Một lượt chạy thật: 62,3 giây, xem lại được từng bước, kể cả bước lỗi.</p></article>
      <article className="nx-cell is-home"><div className="nx-art"><img src="/media/hero/xray.webp" alt="" loading="lazy"/></div><h3>Ở lại trên máy của bạn</h3><p>Mô hình, kho tài liệu và câu trả lời đều nằm trên máy bạn cài.</p></article>
    </div>
  </section>;
}

/* ---------- Phòng ban: dải cuộn ngang ---------- */
const ROOMS = [
  ['business', 'Kinh doanh & Pháp chế', 'Hợp đồng này có điều khoản nào bất lợi cho mình?', 'Bảng điều khoản rủi ro, kèm nguyên văn'],
  ['hr', 'Nhân sự', 'Nghỉ bốn ngày thì ai duyệt, cần giấy tờ gì?', 'Người duyệt và căn cứ trong nội quy'],
  ['finance', 'Tài chính', 'Khoản 120 triệu này cần chữ ký của ai?', 'Cấp duyệt, theo đúng mục quy định'],
  ['marketing', 'Marketing', 'Kênh nào chi nhiều mà ra ít đơn nhất?', 'Bảng so chi phí trên mỗi đơn'],
  ['software', 'Phần mềm', 'Yêu cầu nào chưa có phần kiểm thử?', 'Danh sách còn thiếu, kèm vị trí'],
  ['education', 'Giáo dục & Nghiên cứu', 'Soạn mười câu hỏi ôn tập từ giáo trình này.', 'Bộ câu hỏi, đáp án và trang dẫn'],
];
export function RoomsPage() {
  return <section className="nx-rm" id="phong-ban"><div className="nx-rm-pin">
    <div className="nx-rm-track">
      <h2 className="lp-big">Phòng nào cũng có<br/>người hiểu việc.</h2>
      {ROOMS.map(([id, name, q, a]) => <article key={id} className={`nx-rm-card is-${id}`}><img src={`/media/story/pod_${id}.webp`} alt="" width={440} height={432} loading="lazy"/><div><p className="nx-rm-name">{name}</p><h3>{q}</h3><p className="nx-rm-out"><FileText size={17}/>{a}</p></div></article>)}
    </div><i className="nx-rm-bar" aria-hidden="true"><b/></i>
  </div></section>;
}

/* ---------- Tờ giấy ---------- */
const KINDS = ['Tờ trình', 'Công văn', 'Biên bản họp', 'Báo cáo'];
const FLIPS = 67;
const paper = { t: 0, w: 1, draw: () => {} };
export function PaperPage() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [k, setK] = useState(0);
  useEffect(() => {
    const cv = ref.current!, c = cv.getContext('2d')!, strip = new FrameStrip(i => `${M}/paper/f${String(i).padStart(2, '0')}.webp`, FLIPS, 5);
    let blank: ImageBitmap | undefined, dead = false, raf = 0;
    const paint = () => { raf = 0; const b = strip.get(Math.round(paper.t * (FLIPS - 1))); if (!b) return; c.clearRect(0, 0, cv.width, cv.height); c.drawImage(b, 0, 0, cv.width, cv.height);
      if (paper.t < 0.001 && paper.w < 1 && blank) { const y = cv.height * (0.12 + 0.72 * paper.w), s = blank.height / cv.height; c.clearRect(0, y, cv.width, cv.height - y); c.drawImage(blank, 0, y * s, blank.width, blank.height - y * s, 0, y, cv.width, cv.height - y); }
      setK(Math.min(3, Math.floor(paper.t * 3 + 0.45))); };
    paper.draw = () => { if (!raf) raf = requestAnimationFrame(paint); };
    const io = new IntersectionObserver(([e]) => { if (!e.isIntersecting) return; io.disconnect(); void (async () => { const r = await fetch(`${M}/paper/trang.webp`); if (r.ok) blank = await createImageBitmap(await r.blob()); await strip.load(0); if (dead) return; paper.draw(); setTimeout(paper.draw, 60); await strip.loadAll(); if (!dead) { paper.draw(); setTimeout(paper.draw, 120); } })().catch(() => {}); }, { rootMargin: '1200px 0px' });
    io.observe(cv);
    return () => { dead = true; io.disconnect(); cancelAnimationFrame(raf); paper.draw = () => {}; strip.destroy(); blank?.close(); };
  }, []);
  return <section className="nx-pp" id="soan-thao"><div className="nx-pp-pin lp-wrap">
    <div className="nx-pp-copy"><h2 className="lp-big">Hỏi xong, có luôn<br/><span>văn bản để ký.</span></h2>
      <ul>{KINDS.map((n, i) => <li key={n} className={i === k ? 'is-on' : ''}>{n}</li>)}<li>và 12 loại khác</li></ul>
      <p className="nx-pp-out"><span><FileDown size={17}/>Tải Word</span><span><Printer size={17}/>In hoặc lưu PDF</span></p></div>
    <div className="nx-pp-art"><img src={`${M}/paper/f00.webp`} alt="Tờ trình khổ A4 do Studio soạn theo mẫu hành chính" width={1500} height={1300} loading="lazy"/><canvas ref={ref} width={1500} height={1300} aria-hidden="true"/></div>
  </div></section>;
}

/* ---------- Chìa khóa: 5 mức mật ---------- */
// Quyền đúng theo backend/app/core/access.py: can_view (tài liệu trong tổ chức, không tính tài liệu được chia sẻ riêng).
export const LEVELS = ['Toàn tổ chức', 'Nội bộ phòng', 'Hạn chế', 'Mật', 'Riêng tư'];
export const ROLES: [string, number, string][] = [['Nhân viên', 2, 'Thấy tài liệu chung và tài liệu của phòng mình.'], ['Trưởng phòng', 3, 'Thêm tài liệu hạn chế của phòng mình phụ trách.'], ['Giám đốc', 4, 'Thêm tài liệu mật. Tài liệu riêng tư vẫn chỉ người tải lên thấy.']];
export const DRAWER = [[0.538, 0.7465], [0.5385, 0.6355], [0.539, 0.5235], [0.5395, 0.41], [0.54, 0.291]];
export const KEY_MASKS: Mask[] = [...DRAWER.map(([x, y], i) => ({ x, y, rx: 0.205, ry: 0.0535 + i * 0.0012 })), { x: 0.54, y: 0.92, rx: 0.25, ry: 0.1 }];
const PLATE = [[[0.3807, 0.7732], [0.4613, 0.7641], [0.4614, 0.7894], [0.3811, 0.7988]], [[0.3789, 0.6621], [0.4608, 0.6543], [0.4609, 0.6803], [0.3793, 0.6884]], [[0.3771, 0.5476], [0.4602, 0.5412], [0.4603, 0.568], [0.3775, 0.5747]], [[0.3752, 0.4296], [0.4596, 0.4247], [0.4597, 0.4523], [0.3756, 0.4576]], [[0.3732, 0.3079], [0.4589, 0.3046], [0.4591, 0.3331], [0.3737, 0.3368]]];
export function KeysPage() {
  const api = useMemo(() => litApi(6), []), art = useRef<HTMLDivElement>(null);
  const [role, setRole] = useState(0), [auto, setAuto] = useState(true), [seen, setSeen] = useState(false);
  const n = ROLES[role][1];
  useEffect(() => { LEVELS.forEach((_, i) => gsap.to(api.s, { [`a${i}`]: i < n ? 1 : 0, duration: 0.55, delay: i < n ? i * 0.07 : 0, ease: i < n ? 'steps(6)' : 'power2.out', onUpdate: api.draw })); gsap.to(api.s, { a5: 0.9, duration: 0.6, onUpdate: api.draw }); }, [n, api]);
  useEffect(() => { const io = new IntersectionObserver(([e]) => setSeen(e.isIntersecting), { threshold: 0.35 }); io.observe(art.current!); return () => io.disconnect(); }, []);
  useEffect(() => { if (!auto || !seen || matchMedia('(prefers-reduced-motion: reduce)').matches) return; const t = setInterval(() => setRole(r => (r + 1) % 3), 2600); return () => clearInterval(t); }, [auto, seen]);
  useEffect(() => { const el = art.current!, fit = () => el.querySelectorAll<HTMLElement>('.nx-ky-plate').forEach((p, i) => { p.style.transform = quadMatrix(184, 58, PLATE[i].map(([x, y]) => [x * el.clientWidth, y * el.clientHeight])); }); fit(); const ro = new ResizeObserver(fit); ro.observe(el); return () => ro.disconnect(); }, []);
  return <section className="nx-ky" id="phan-quyen" data-dark=""><div className="nx-ky-in">
    <div className="nx-ky-copy"><h2 className="lp-big">Cùng một kho.<br/>Mỗi người một chìa.</h2>
      <div className="nx-ky-roles" role="group" aria-label="Xem theo vai trò"><i style={{ transform: `translateX(${role * 100}%)` }} aria-hidden="true"/>{ROLES.map(([r], i) => <button key={r} type="button" aria-pressed={i === role} onClick={() => { setAuto(false); setRole(i); sfx.tick(); }}>{r}</button>)}</div>
      <p key={role}>{ROLES[role][2]}</p>
      <ul>{LEVELS.map((l, i) => <li key={l} className={i < n ? 'is-on' : ''}>{i < n ? <LockOpen size={17}/> : <Lock size={17}/>}{l}</li>).reverse()}</ul></div>
    <div className="nx-ky-art" ref={art}><Lit base={`${M}/k_0.webp`} lit={`${M}/k_1.webp`} masks={KEY_MASKS} api={api} gain={1.2} shape={9} skew={-0.085} w={1800} h={1800} alt="Tháp năm ngăn kính, mỗi ngăn là một mức mật của tài liệu"/>{LEVELS.map(l => <span key={l} className="nx-ky-plate" aria-hidden="true">{l}</span>)}</div>
  </div></section>;
}

/* ---------- Công nghệ ---------- */
const TECH = [['Ollama', 'chạy mô hình ngay trên máy'], ['Qwen3 4B', 'đọc, suy luận và viết'], ['nomic-embed-text', 'hiểu nghĩa để tìm đúng đoạn'], ['Qdrant', 'giữ kho đoạn văn'], ['PostgreSQL', 'giữ người dùng, quyền, lịch sử'], ['FastAPI', 'điều phối 11 Agent'], ['LibreOffice', 'mở Word, Excel thành trang'], ['Tesseract', 'đọc chữ trong ảnh chụp'], ['React', 'giao diện Studio'], ['Three.js', 'Văn phòng 3D']];
export function TechPage() {
  return <section className="nx-tc" aria-label="Công nghệ nền tảng"><div className="nx-tc-row">{[0, 1].map(c => <span key={c} aria-hidden={c === 1}>{TECH.map(([a, b]) => <em key={a}><b>{a}</b><small>{b}</small></em>)}</span>)}</div></section>;
}

/* ---------- Nghiên cứu: phiếu đo in ra ---------- */
export function ResearchPage() {
  return <section className="nx-rs lp-wrap" id="nghien-cuu">
    <div className="nx-rs-copy"><h2 className="lp-big lp-split">Hiệu quả cần được đo,<br/><span>không chỉ được hứa hẹn.</span></h2>
      <p>Con số nào có trên phiếu là con số đã chạy thật, kèm luôn giới hạn của nó. Điều gì chưa biết, chúng tôi ghi “Chưa đo”.</p>
      <p className="nx-rs-note"><Award size={18}/>Đang chờ người chấm độc lập, theo lối chấm mù.</p></div>
    <div className="nx-rs-art"><img className="nx-rs-may" src={`${M}/may.webp`} alt="" width={1000} height={380} loading="lazy"/><div><img className="nx-rs-phieu" src={`${M}/phieu.webp`} width={760} height={1260} loading="lazy" alt="Phiếu đo: 71 trên 75 câu giao đúng chuyên gia, 72 trên 82 câu trả lời đúng. Giới hạn: đáp án mẫu do AI soạn, chấm bằng máy, một mô hình. Người chấm độc lập và mức hài lòng: chưa đo."/></div></div>
  </section>;
}

/* ---------- Hỏi đáp ---------- */
export const ASKS = [
  ['Studio dành cho ai?', 'Cho phòng ban, nhóm nghiên cứu, trường học: những nơi có nhiều tài liệu nội bộ và cần câu trả lời chỉ rõ được nguồn.'],
  ['Nạp được những loại tài liệu nào?', 'PDF, Word, Excel, CSV, Markdown, văn bản thường và ảnh chụp giấy tờ, mỗi tệp tối đa 20 MB. Ảnh được đọc chữ bằng OCR.'],
  ['Tài liệu của tôi đi đâu?', 'Ở trên máy chủ mà bạn cài Studio. Mô hình, kho đoạn văn và cơ sở dữ liệu đều chạy tại đó. Trong tổ chức, mỗi tài liệu có một trong năm mức mật.'],
  ['Nếu không tìm thấy căn cứ thì sao?', 'Câu đó được ghi rõ “Chưa thấy nguồn”, hoặc Studio từ chối trả lời. Bạn luôn mở được trang gốc để tự xem.'],
  ['Mỗi câu mất bao lâu?', 'Hỏi nhanh thường vài giây. Điều phối nhiều chuyên gia lâu hơn: một lượt ba ý trên máy thử có card RTX 3060 mất 62,3 giây. Máy khác sẽ khác.'],
  ['Đã chứng minh tốt hơn cách khác chưa?', 'Chưa. Trên bộ câu hỏi khóa, 72/82 câu trả lời đúng, nhưng đáp án mẫu do AI soạn và chưa có người chấm độc lập. Phiếu đo ở trên ghi đủ giới hạn.'],
];
export function FaqPage() {
  const [on, setOn] = useState<number | null>(0);
  return <section className="nx-fq lp-wrap" id="hoi-dap">
    <div className="nx-fq-side"><h2 className="lp-big lp-split">Trước khi<br/>bắt đầu.</h2><div className="nx-fq-bot" aria-hidden="true"><AssistantRobot size={200} interactive state={on === null ? 'idle' : on === 3 ? 'searching' : on === 5 ? 'thinking' : 'speaking'} colorConfig={{ shell: '#14263a', trim: '#c9d7ee', screen: '#7fd3ff' }}/></div></div>
    <div>{ASKS.map(([q, a], i) => <div key={q} className={`nx-fq-q${on === i ? ' is-on' : ''}`}><h3><button type="button" aria-expanded={on === i} aria-controls={`nx-a${i}`} onClick={() => { setOn(on === i ? null : i); sfx.tick(on !== i); }}>{q}<i aria-hidden="true"/></button></h3><div id={`nx-a${i}`} role="region" aria-label={q}><p>{a}</p></div></div>)}</div>
  </section>;
}

/* ---------- Ô hỏi của Lời mời: câu gõ ở đây nằm sẵn trong ô chat khi Studio mở ---------- */
const HINTS = ['Hợp đồng này có gì bất lợi?', 'Nghỉ bốn ngày thì ai duyệt?', 'Khoản chi nào vượt kế hoạch?', 'Tóm tắt biên bản họp hôm qua'];
export function AskBox({ onOpen }: { onOpen: () => void }) {
  const go = useNavigate(); const [q, setQ] = useState(''), [h, setH] = useState(0);
  useEffect(() => { const t = setInterval(() => setH(x => (x + 1) % HINTS.length), 2800); return () => clearInterval(t); }, []);
  const send = (e: FormEvent) => { e.preventDefault(); const text = q.trim().slice(0, 500); try { if (text) sessionStorage.setItem('orchestriq-ask', text); } catch { /* Trình duyệt chặn lưu: vẫn mở Studio. */ } onOpen(); go('/studio'); };
  return <form className="nx-ask" onSubmit={send}><label className="nx-sr" htmlFor="nx-ask">Câu hỏi của bạn</label>
    <input id="nx-ask" value={q} onChange={e => setQ(e.target.value)} maxLength={500} autoComplete="off" enterKeyHint="go"/>{!q && <span key={h} aria-hidden="true">{HINTS[h]}</span>}
    <button type="submit">{q.trim() ? 'Hỏi ngay' : 'Mở Studio'}<ArrowUp size={18}/></button></form>;
}

/* ---------- Chân trang: C27 ngủ trên chữ, con trỏ tới gần thì thức ---------- */
export function FooterBot() {
  const ref = useRef<HTMLDivElement>(null); const [up, setUp] = useState(false);
  useEffect(() => {
    const el = ref.current!; let seen = false, t = 0;
    const move = (e: PointerEvent) => { if (!seen) return; const b = el.getBoundingClientRect(); if (Math.hypot(e.clientX - b.left - b.width / 2, e.clientY - b.top - b.height / 2) < 340) { clearTimeout(t); setUp(true); t = window.setTimeout(() => setUp(false), 2600); } };
    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; }); io.observe(el); addEventListener('pointermove', move, { passive: true });
    return () => { io.disconnect(); clearTimeout(t); removeEventListener('pointermove', move); };
  }, []);
  return <div className="nx-ft-bot" ref={ref} aria-hidden="true"><AssistantRobot size={190} interactive={up} state={up ? 'happy' : 'sleeping'} colorConfig={{ shell: '#22354d', trim: '#c9d7ee', screen: '#9cdcff' }}/></div>;
}

/** Gắn chuyển động cuộn cho các trang; gọi trong useGSAP của trang sau khi Câu chuyện và trang đêm đã ghim. */
export function setupPages(root: HTMLElement, wide: boolean) {
  const q = (s: string) => root.querySelector<HTMLElement>(s)!, all = (s: string) => gsap.utils.toArray<HTMLElement>(s, root);
  const lamp = (t: gsap.core.Timeline, i: number, at: number) => t.to(office.s, { [`a${i}`]: 0.55, duration: 0.02 }, at).to(office.s, { [`a${i}`]: 0.18, duration: 0.02 }, at + 0.025).to(office.s, { [`a${i}`]: 1, duration: 0.06 }, at + 0.05);
  const chars = all('.nx-of-wall i'), tags = all('.nx-of-wall span');
  // Văn phòng
  const of = gsap.timeline({ defaults: { ease: 'none' }, onUpdate() { office.draw(); q('.nx-of-room').classList.toggle('is-free', this.progress() > 0.85); }, scrollTrigger: wide ? { trigger: '.nx-of-pin', start: 'top top', end: '+=3000', pin: true, scrub: 0.6, anticipatePin: 1, invalidateOnRefresh: true } : { trigger: '.nx-of-pin', start: 'top 60%', toggleActions: 'play none none none' } });
  if (!wide) { of.timeScale(0.16); gsap.fromTo('.nx-of-room', { xPercent: 20 }, { xPercent: -20, ease: 'none', scrollTrigger: { trigger: '.nx-of-pin', start: 'top 70%', end: 'bottom 20%', scrub: 0.6 } }); }
  of.fromTo('.nx-of-room', { scale: 1.06 }, { scale: 1, duration: 0.5 }, 0)
    .fromTo(office.s, { a11: 0 }, { a11: 1, duration: 0.06 }, 0.1).fromTo('.nx-of-wall', { opacity: 0 }, { opacity: 1, duration: 0.05 }, 0.12)
    .fromTo(chars, { opacity: 0 }, { opacity: 1, duration: 0.005, stagger: 0.002 }, 0.14).fromTo(tags, { opacity: 0.22 }, { opacity: 0.22, duration: 0.01 }, 0)
    .to('.nx-of-h h2:first-child', { opacity: 0, yPercent: -40, duration: 0.07 }, 0.42).fromTo('.nx-of-h h2:last-child', { opacity: 0, yPercent: 40 }, { opacity: 1, yPercent: 0, duration: 0.08 }, 0.47);
  lamp(of, 0, 0.34); lamp(of, 1, 0.44); lamp(of, 6, 0.53); lamp(of, 5, 0.57); lamp(of, 9, 0.61); lamp(of, 4, 0.72); lamp(of, 3, 0.8);
  [0.36, 0.46, 0.55, 0.74, 0.82].forEach((at, i) => of.to(tags[i], { opacity: 1, duration: 0.04 }, at));
  of.fromTo('.nx-of-hint', { opacity: 0 }, { opacity: 1, duration: 0.05 }, 0.88).to({}, { duration: 0.07 }, 0.93);
  // Khả năng: mỗi ô vào từ phía của nó
  all('.nx-cell').forEach((el, i) => gsap.from(el, { y: 70 + (i % 3) * 26, opacity: 0, rotateX: 8, transformPerspective: 1100, duration: 1, ease: 'power3.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: el, start: 'top 90%', once: true } }));
  // Phòng ban: cuộn dọc thành đi ngang
  if (wide) {
    const track = q('.nx-rm-track'), go = () => Math.min(0, innerWidth - track.scrollWidth);
    const tw = gsap.to(track, { x: go, ease: 'none', scrollTrigger: { trigger: '.nx-rm-pin', start: 'top top', end: () => `+=${-go() * 0.95}`, pin: true, scrub: 0.7, anticipatePin: 1, invalidateOnRefresh: true, onUpdate: s => gsap.set('.nx-rm-bar b', { scaleX: s.progress }) } });
    all('.nx-rm-card').forEach(c => { gsap.fromTo(c.querySelector('img'), { xPercent: 16, rotation: 2 }, { xPercent: -8, rotation: -1.5, ease: 'none', scrollTrigger: { trigger: c, containerAnimation: tw, start: 'left right', end: 'right left', scrub: true } }); gsap.fromTo(c.querySelector('div'), { x: 70 }, { x: 0, ease: 'none', scrollTrigger: { trigger: c, containerAnimation: tw, start: 'left right', end: 'center center', scrub: true } }); });
  }
  // Tờ giấy: chữ tự viết, rồi lật từng loại
  if (wide) gsap.timeline({ defaults: { ease: 'none' }, onUpdate: () => paper.draw(), scrollTrigger: { trigger: '.nx-pp-pin', start: 'top top', end: '+=2600', pin: true, scrub: 0.5, anticipatePin: 1, invalidateOnRefresh: true } })
    .fromTo(paper, { w: 0 }, { w: 1, duration: 0.24 }, 0.01).fromTo('.nx-pp-art', { scale: 0.95 }, { scale: 1, duration: 0.24 }, 0).fromTo(paper, { t: 0 }, { t: 1, duration: 0.6, ease: 'none' }, 0.28)
    .fromTo('.nx-pp-out span', { opacity: 0, y: 16 }, { opacity: 1, y: 0, stagger: 0.03, duration: 0.05 }, 0.9).to({}, { duration: 0.03 }, 0.97);
  else { paper.w = 1; paper.t = 0; gsap.fromTo(paper, { t: 0 }, { t: 1, ease: 'none', onUpdate: () => paper.draw(), scrollTrigger: { trigger: '.nx-pp-art', start: 'top 45%', end: 'bottom 35%', scrub: 0.5 } }); }
  // Chìa khóa
  gsap.fromTo('.nx-ky-art', { y: 90, scale: 0.94 }, { y: 0, scale: 1, ease: 'none', scrollTrigger: { trigger: '.nx-ky', start: 'top 90%', end: 'top 20%', scrub: 0.6 } });
  gsap.from('.nx-ky-copy > *', { y: 46, opacity: 0, duration: 0.9, stagger: 0.09, ease: 'power3.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: '.nx-ky-copy', start: 'top 80%', once: true } });
  // Phiếu đo in ra từng nấc
  gsap.fromTo('.nx-rs-phieu', { yPercent: -100 }, { yPercent: 0, duration: 3.4, ease: 'steps(34)', scrollTrigger: { trigger: '.nx-rs-art', start: 'top 72%', once: true, onEnter: () => sfx.keys(8) } });
  gsap.from('.nx-fq-q', { y: 34, opacity: 0, duration: 0.8, stagger: 0.07, ease: 'power3.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: '.nx-fq', start: 'top 72%', once: true } });
  // Thanh đầu trang đổi sáng, tối theo phần đang nằm dưới nó; mục đang xem được đánh dấu.
  const links = all('.lp-nav a'); let last = 0, cur = '';
  const head = () => { const el = document.elementFromPoint(innerWidth / 2, 96); if (!el) return; root.classList.toggle('nx-dark', !!el.closest('[data-dark], .v4-paper.is-night, .lp-film .lp-night, .lp-cta, .lp-footer'));
    const id = `#${document.elementFromPoint(innerWidth / 2, innerHeight * 0.4)?.closest('section[id]')?.id ?? ''}`; if (id !== cur) { cur = id; links.forEach(a => { const on = a.getAttribute('href') === id || (id === '#phong-ban' && a.getAttribute('href') === '#kha-nang'); a.classList.toggle('is-on', on); if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); }); } };
  ScrollTrigger.create({ start: 0, end: 'max', onUpdate: () => { const t = performance.now(); if (t - last > 120) { last = t; head(); } } });
  // Phông chữ và ảnh về sau làm chiều cao các phần đổi: đo lại một lần để mọi cảnh ghim khớp chỗ.
  let live = true; void Promise.all([document.fonts.ready, new Promise<void>(ok => document.readyState === 'complete' ? ok() : addEventListener('load', () => ok(), { once: true }))]).then(() => { if (live) ScrollTrigger.refresh(); });
  const idle = () => head(); ScrollTrigger.addEventListener('scrollEnd', idle); idle();
  return () => { live = false; ScrollTrigger.removeEventListener('scrollEnd', idle); root.classList.remove('nx-dark'); Object.keys(office.s).forEach(k => { office.s[k] = 0; office.h[k] = 0; }); paper.t = 0; paper.w = 1; };
}
