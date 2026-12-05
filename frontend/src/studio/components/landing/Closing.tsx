// Các trang giữ lại từ landing gốc, làm kỹ hơn và sửa nội dung cho đúng hệ thống hiện tại: kịch bản, khả năng, nghiên cứu.
import { useEffect, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import gsap from 'gsap';
import { Award, Check, Cpu, Database, FileText, LayoutGrid, Lock, LockOpen, ScrollText, Server, Upload } from 'lucide-react';
import { LEVELS, ROLES } from './PagesNow';
import { sfx } from './sound';

const M = '/media/v3';
const CASES = [
  { img: 'hd', q: 'Hợp đồng này có gì bất lợi cho mình?', out: 'Bảng điều khoản rủi ro, kèm nguyên văn từng câu và mức nặng nhẹ.', room: 'Pháp chế' },
  { img: 'noiquy', q: 'Nghỉ bốn ngày thì ai duyệt?', out: 'Người duyệt và điều khoản căn cứ.', room: 'Nhân sự' },
  { img: 'thuchi', q: 'Khoản nào đang vượt kế hoạch?', out: 'Bảng chênh lệch, chỉ rõ từng dòng.', room: 'Tài chính' },
  { img: 'hocvu', q: 'Bạn này đủ điều kiện học bổng chưa?', out: 'Đạt hay thiếu ở từng điều kiện.', room: 'Đào tạo' },
  { img: 'chiendich', q: 'Kênh nào tốn nhiều mà ra ít đơn?', out: 'Chi phí trên mỗi đơn của từng kênh.', room: 'Marketing' },
];
export function CasesPage() {
  return <section className="lnc" id="kich-ban"><div className="ln-wrap">
    <div className="ln-head"><h2 className="ln-h1 ln-rise">Những câu cả phòng<br/>vẫn <b>hỏi nhau mỗi tuần.</b></h2><p className="ln-rise">Trả lời được những câu này phải lật nhiều giấy tờ và hỏi nhiều người. Ở đây, bạn chỉ cần hỏi một lần.</p></div>
    <div className="lnc-g">{CASES.map(c => <article key={c.img} className={`lnc-c is-${c.img}`}>
      <div className="lnc-art"><img src={`${M}/d_${c.img}.webp`} alt="" width={1400} height={930} loading="lazy"/></div>
      <div className="lnc-b"><p>{c.room}</p><h3>{c.q}</h3><span><Check size={17}/>{c.out}</span></div>
    </article>)}</div>
  </div></section>;
}

// Các chặng của một lượt chạy thật trên máy này (docs/verification/landing-2026-12-01/chay-that): tổng 62,3 giây.
const RUN: [string, string, number][] = [['Điều phối', '11 giây', 11], ['Tìm tài liệu', 'dưới 0,1 giây', 0.3], ['Kinh doanh & Pháp chế', '10 giây', 10], ['Phần mềm', '3,9 giây', 3.9], ['Tổng hợp', '13 giây', 13], ['Soát lại', '5 giây', 5]];
function Keys() {
  const [r, setR] = useState(0), [auto, setAuto] = useState(true), [seen, setSeen] = useState(false), ref = useRef<HTMLDivElement>(null), n = ROLES[r][1];
  useEffect(() => { const io = new IntersectionObserver(([e]) => setSeen(e.isIntersecting), { threshold: 0.4 }); io.observe(ref.current!); return () => io.disconnect(); }, []);
  useEffect(() => { if (!auto || !seen || matchMedia('(prefers-reduced-motion: reduce)').matches) return; const t = setInterval(() => setR(x => (x + 1) % 3), 2300); return () => clearInterval(t); }, [auto, seen]);
  return <div className="lnp-art is-key" ref={ref}><div className="lnp-roles" role="group" aria-label="Xem theo vai trò"><i style={{ transform: `translateX(${r * 100}%)` }} aria-hidden="true"/>{ROLES.map(([t], i) => <button key={t} type="button" aria-pressed={i === r} onClick={() => { setAuto(false); setR(i); sfx.tick(); }}>{t}</button>)}</div>
    <ul>{LEVELS.map((l, i) => <li key={l} className={i < n ? 'is-on' : ''}><span>{l}</span>{i < n ? <LockOpen size={17}/> : <Lock size={17}/>}</li>)}</ul></div>;
}
export function CapsPage2() {
  return <section className="lnp" id="kha-nang"><div className="ln-wrap">
    <div className="ln-head"><h2 className="ln-h1 ln-rise">Phân tích sâu.<br/><b>Chạy cục bộ.</b><br/>Đo được.</h2><p className="ln-rise">Năm điều giữ cho câu trả lời đáng tin và hồ sơ của bạn không đi lạc.</p></div>
    <div className="lnp-g">
      <article className="lnp-c is-kb"><div className="lnp-art"><span className="lnp-drop"><Upload size={18}/>Thả hồ sơ vào đây</span>{[['p00', 'Hop-dong-Song-Han.pdf', '1 trang'], ['p05', 'Bao-cao-thu-chi-2026.xlsx', '1 bảng'], ['p01', 'Noi-quy-lao-dong.docx', '3 điều']].map(([p, n, t], i) => <div key={p} style={{ '--i': i } as CSSProperties}><img src={`/media/story/${p}.webp`} alt="" width={308} height={440} loading="lazy"/><b>{n}</b><em>{t}</em><Check size={16}/></div>)}</div><h3>Kho tri thức của bạn</h3><p>PDF, Word, Excel, CSV, Markdown và ảnh chụp giấy tờ, mỗi tệp tối đa 20 MB.</p></article>
      <article className="lnp-c is-flow"><div className="lnp-art"><span className="lnp-q">Một câu hỏi, ba việc</span><svg viewBox="0 0 320 90" aria-hidden="true" preserveAspectRatio="none">{[54, 160, 266].map(x => <path key={x} pathLength={1} d={`M160 0C160 52 ${x} 34 ${x} 90`}/>)}</svg><div>{['business', 'software', 'finance'].map((a, i) => <span key={a} style={{ '--i': i } as CSSProperties}><img src={`${M}/ag_${a}.webp`} alt="" width={360} height={585} loading="lazy"/></span>)}</div></div><h3>Chia đúng người</h3><p>Chỉ chuyên gia liên quan được gọi. Kế hoạch được kiểm trước khi giao việc.</p></article>
      <article className="lnp-c is-keys"><Keys/><h3>Mỗi người một chìa</h3><p>Năm mức mật. Ai không có quyền thì câu trả lời cũng không dùng tài liệu đó.</p></article>
      <article className="lnp-c is-home"><div className="lnp-art"><img src="/media/hero/xray.webp" alt="" width={1760} height={1100} loading="lazy"/><ul>{[[<LayoutGrid key="a"/>, 'Giao diện', 'React'], [<Server key="b"/>, 'Điều phối', 'FastAPI'], [<Database key="c"/>, 'Dữ liệu', 'PostgreSQL, Qdrant'], [<Cpu key="d"/>, 'Mô hình', 'Ollama, Qwen3 4B']].map(([I, t, d], i) => <li key={i} style={{ '--i': i } as CSSProperties}>{I}<b>{t}</b><span>{d}</span></li>)}</ul></div><h3>Trọn trên một máy</h3><p>Mô hình, kho tài liệu và câu trả lời đều nằm trên máy chủ bạn cài.</p></article>
      <article className="lnp-c is-log"><div className="lnp-art"><span><ScrollText size={16}/>Một lượt chạy thật, 62,3 giây</span><ol>{RUN.map(([a, b, n], i) => <li key={a} style={{ '--i': i, '--t': n / 13 } as CSSProperties}><b>{a}</b><i><u/></i><em>{b}</em></li>)}</ol></div><h3>Bước nào cũng lưu lại</h3><p>Ai làm, đọc gì, mất bao lâu. Xem lại được từng bước, kể cả bước lỗi.</p></article>
    </div>
  </div></section>;
}

const fill = (t: string) => t.split(' ').map((w, i) => <span key={i} aria-hidden="true">{w} </span>);
const AIM = 'Kiểm chứng bằng thực nghiệm: chia đúng tài liệu cho đúng chuyên gia thì chất lượng, thời gian và chi phí thay đổi ra sao.', VOW = 'Không công bố con số nào chưa đo. Lượt chạy nào cũng được giữ lại, kể cả lượt lỗi.';
export function ResearchPage2() {
  return <section className="lnr ln-wrap" id="nghien-cuu">
    <h2 className="ln-h1 ln-rise">Hiệu quả cần được đo,<br/><b className="is-hl">không chỉ được hứa hẹn.</b></h2>
    <div className="lnr-g"><div className="lnr-rows">
      <div><span>Mục tiêu</span><p className="ln-fill" aria-label={AIM}>{fill(AIM)}</p></div><div><span>Cam kết</span><p className="ln-fill" aria-label={VOW}>{fill(VOW)}</p></div>
      <p className="lnr-note"><Award size={18}/>Đang chờ người chấm độc lập, theo lối chấm mù.</p></div>
      <div className="lnr-art"><img className="lnr-may" src="/media/pages/may.webp" alt="" width={960} height={360} loading="lazy"/><div><img className="lnr-phieu" src="/media/pages/phieu.webp" width={760} height={1210} loading="lazy" alt="Phiếu đo: 71 trên 75 câu giao đúng chuyên gia, 72 trên 82 câu trả lời đúng. Giới hạn: đáp án mẫu do AI soạn, chấm bằng máy, một mô hình qwen3:4b. Người chấm độc lập và hài lòng người dùng: chưa đo."/></div></div>
    </div>
  </section>;
}

/** Xuất hiện theo cuộn cho các trang cuộn tự nhiên. */
export function setupClosing(root: HTMLElement) {
  const all = (s: string) => gsap.utils.toArray<HTMLElement>(s, root);
  all('.ln-rise').forEach(el => gsap.from(el, { y: 54, opacity: 0, duration: 1.1, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: el, start: 'top 88%', once: true } }));
  all('.lnc-c').forEach((el, i) => gsap.from(el, { y: 60, opacity: 0, duration: 1.2, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: el, start: 'top 92%', once: true, onEnter: i ? undefined : () => sfx.pops(5) } }));
  all('.lnc-art>img').forEach(el => gsap.fromTo(el, { yPercent: -7, scale: 1.14 }, { yPercent: 3, scale: 1.14, ease: 'none', scrollTrigger: { trigger: el, start: 'top bottom', end: 'bottom top', scrub: true } }));
  all('.lnp-c').forEach((el, i) => { gsap.from(el, { y: 70 + (i % 3) * 30, opacity: 0, duration: 1.1, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: el, start: 'top 90%', once: true } }); gsap.delayedCall(0, () => { new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { el.classList.add('is-in'); o.disconnect(); } }, { threshold: 0.35 }).observe(el); }); });
  all('.ln-fill').forEach(el => gsap.fromTo(el.children, { color: '#b9c6d4' }, { color: '#0f1b29', stagger: 0.1, ease: 'none', scrollTrigger: { trigger: el, start: 'top 82%', end: 'bottom 58%', scrub: true } }));
  gsap.fromTo('.lnr-phieu', { yPercent: -100 }, { yPercent: 0, duration: 3.2, ease: 'steps(34)', scrollTrigger: { trigger: '.lnr-art', start: 'top 70%', once: true, onEnter: () => sfx.keys(8) } });
  gsap.from('.nx-fq-q', { y: 40, opacity: 0, duration: 0.9, stagger: 0.07, ease: 'expo.out', clearProps: 'transform,opacity', scrollTrigger: { trigger: '.nx-fq', start: 'top 74%', once: true } });
}
void FileText;
