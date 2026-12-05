import type { ReactNode } from 'react';
import gsap from 'gsap';
import { ArrowUp, Bell, Building2, Check, ChartNoAxesColumn, ChevronsUpDown, Database, FilePenLine, FileSpreadsheet, FileText, FolderOpen, History, Inbox, Link2, MessagesSquare, Mic, MousePointer2, Paperclip, Plus, Search, Sparkles, WandSparkles, Zap, Bot } from 'lucide-react';
import { storyFx } from './PaperStory';

// Trang Câu chuyện bản hiện tại. Một thiết bị, một giao diện Studio sống đi suốt bốn chương: trả lời trôi chảy → bị soi nguồn →
// (mực loang) giao cho ba chuyên gia bước ra khỏi màn hình → từng câu nối về đúng dòng trên trang gốc.
// Nội dung hồ sơ là minh họa theo tài liệu mẫu, không phải kết quả chạy thật. Vật thể dựng bằng Blender (docs/research/landing-2026-11-30).
export const CHAPTERS_NOW: { tag: string; title: ReactNode; body: string }[] = [
  { tag: 'Thói quen', title: <>Ta tin câu trả lời của AI vì nó <i>trôi chảy</i>.</>, body: 'Đưa cả chồng hồ sơ vào, vài giây sau là một đoạn văn gọn gàng, đâu ra đấy.' },
  { tag: 'Rủi ro', title: <>Nhưng trôi chảy chưa chắc <i>có căn cứ</i>.</>, body: 'Soi lại từng câu, không câu nào chỉ được mình nằm ở trang nào. Studio gọi thẳng tên điều đó: Chưa thấy nguồn.' },
  { tag: 'Cách khác', title: <>OrchestrIQ giao hồ sơ cho <i>đúng chuyên gia</i>.</>, body: 'C27 lập kế hoạch, soát lại kế hoạch rồi mới giao việc. Ai cũng chỉ mở đúng phần của mình.' },
  { tag: 'Dấu vết', title: <>Mỗi câu giữ một <i>sợi dây</i> về nguồn.</>, body: 'Chạm vào câu nào, trang gốc mở ra ngay dòng đó. Bạn không cần tin, bạn chỉ cần xem.' },
];

const FILES = ['Hop-dong-Song-Han.pdf', 'Noi-quy-lao-dong.docx', 'Dieu-khoan-sao-luu.docx', 'Phu-luc-hop-dong.docx', 'Quy-dinh-thanh-toan.pdf', 'Phu-luc-pham-vi.docx', 'Chi-tieu-theo-kenh.xlsx', 'Bao-cao-thu-chi-2026.xlsx',
  'Bien-ban-nghiem-thu.pdf', 'Bien-ban-ky-ket.pdf', 'Noi-quy-2024.pdf', 'Du-toan-2027.xlsx', 'Nhat-ky-su-co.xlsx', 'Bien-ban-hop.pdf', 'Tham-quyen-duyet-chi.pdf', 'Hop-dong-2025.pdf'];
/** Tờ nào thuộc chuyên gia nào (0..2); -1 là hồ sơ không liên quan. */
const OWNER = [0, -1, 1, 0, 2, 1, -1, 2, 0, -1, -1, -1, 1, -1, 2, -1];
const AGENTS = [
  { id: 'business', name: 'Kinh doanh & Pháp chế', file: 'Hop-dong-Song-Han.pdf' },
  { id: 'software', name: 'Phần mềm', file: 'Dieu-khoan-sao-luu.docx' },
  { id: 'finance', name: 'Tài chính', file: 'Quy-dinh-thanh-toan.pdf' },
];
// Đầu dòng được tô trên ảnh trang nguồn (tỉ lệ theo ảnh), đo từ điểm ảnh tô xanh.
const PAGES = [
  { id: 'hd', b: [0.134, 0.628] }, { id: 'sl', b: [0.112, 0.278] }, { id: 'tt', b: [0.114, 0.322] },
];
const QUESTION = 'Hợp đồng bảo trì với Sông Hàn có gì bất lợi, dữ liệu có được sao lưu, ai duyệt khoản chi?';
const ANSWER = [
  { text: 'Bên B được đơn phương chấm dứt hợp đồng, chỉ cần báo trước 05 ngày.', at: 'Điều 6 · trang 1' },
  { text: 'Dữ liệu được sao lưu hằng tuần, vào tối Chủ nhật.', at: 'Mục 1 · trang 1' },
  { text: 'Khoản chi 120 triệu do Giám đốc Tài chính duyệt.', at: 'Mục 4 · trang 1' },
];
const ext = (n: string) => n.split('.').pop()!;
const base = (n: string) => n.slice(0, n.lastIndexOf('.'));
const Ext = ({ n }: { n: string }) => <em className={`sv-ext is-${ext(n)}`}>{ext(n) === 'xlsx' ? <FileSpreadsheet/> : <FileText/>}</em>;
const WORK: [ReactNode, string, string][] = [[<MessagesSquare/>, 'Không gian làm việc', '#4b8cf0'], [<FilePenLine/>, 'Soạn thảo AI', '#21b6a0'], [<Sparkles/>, 'Kỹ năng', '#f0a63a'], [<Bot/>, 'Văn phòng Agent', '#f0637e']];
const KNOW: [ReactNode, string, string][] = [[<FolderOpen/>, 'Tài liệu', '#f58a3c'], [<Inbox/>, 'Kết quả & công việc', '#3fba63'], [<ChartNoAxesColumn/>, 'Tổng quan', '#1fa896'], [<Building2/>, 'Tổ chức', '#7c6cf0']];
const Menu = ({ items, on }: { items: typeof WORK; on?: boolean }) => <>{items.map(([I, t, c], i) => <p key={t} className={on && !i ? 'sv-item is-on' : 'sv-item'}><i style={{ background: `linear-gradient(160deg,color-mix(in srgb,${c} 78%,#fff),${c})` }}>{I}</i>{t}</p>)}</>;

/** Nội dung màn hình Studio (dựng lại bằng DOM, dữ liệu minh họa); dùng chung cho Câu chuyện và cửa sổ ở hero. */
export function StudioScreen({ bot }: { bot: ReactNode }) {
  return <>
      <div className="sv-ui">
        <aside className="sv-side">
          <p className="sv-brand"><img src="/orchestriq-mark.svg" alt=""/>OrchestrIQ</p>
          <p className="sv-find"><Search/>Tìm nhanh<kbd>Ctrl K</kbd></p>
          <small>Làm việc</small><Menu items={WORK} on/>
          <small>Tri thức & quản lý</small><Menu items={KNOW}/>
          <div className="sv-kho"><i><Database/></i><b>Kho tri thức</b><span>16 tài liệu</span><Plus/><u><s/></u><em><q/>Sẵn sàng truy xuất</em></div>
        </aside>
        <div className="sv-pill"><i>KC</i><span><small>Cá nhân</small>Kho chính</span><ChevronsUpDown/><u/><History/>Lịch sử<Bell/><b>M</b></div>
        <main className="sv-main">
          <div className="sv-bot">{bot}</div>
          <p className="sv-hello">Chào bạn, <span>cần tìm gì hôm nay?</span></p>
          <div className="sv-chat">
            <p className="sv-says"><span>Mình đọc xong 16 tệp.</span><span>Chưa câu nào có căn cứ.</span><span>Đã gọi ba chuyên gia.</span><span>Từng câu đã có nguồn.</span></p>
            <p className="sv-user">{QUESTION}</p>
            <div className="sv-ans">
              {ANSWER.map(a => <p key={a.text} className="sv-line"><u>{a.text}</u><em>Chưa thấy nguồn</em><cite><Link2/>{a.at}</cite></p>)}
              <div className="sv-wait">{AGENTS.map(a => <span key={a.id}/>)}</div>
            </div>
          </div>
          <div className="sv-ask">
            <p className="sv-type">{[...QUESTION].map((c, i) => <i key={i}>{c}</i>)}</p><p className="sv-ph">Hỏi bất kỳ điều gì, dán ảnh, hoặc gõ "/" để chọn kỹ năng</p>
            <div><Paperclip/><WandSparkles/><b>Kỹ năng</b><span className="sv-tog"><i/><em><Zap/>Hỏi nhanh</em><em><Sparkles/>Điều phối</em></span><Mic/><s className="sv-send"><ArrowUp/></s></div>
          </div>
        </main>
        <aside className="sv-right">
          <p className="sv-tabs"><b>Nguồn & Tài liệu</b><b>Quá trình xử lý</b><i/></p>
          <div className="sv-pan is-files"><p><FolderOpen/>Tài liệu trong kho<em>16 tệp</em></p><ul>{FILES.slice(0, 8).map(n => <li key={n}><Ext n={n}/>{base(n)}</li>)}</ul><div className="sv-none">Không tìm thấy trích dẫn nào cho 3 câu trả lời</div></div>
          <div className="sv-pan is-run"><p><Sparkles/>Kế hoạch đã kiểm tra</p>
            <ul><li><q/>Điều phối chia 3 việc<Check/></li><li><q/>Kiểm kế hoạch<Check/></li>{AGENTS.map(a => <li key={a.id} className={`is-${a.id}`}><img src={`/media/story/${a.id}.webp`} alt=""/><span>{a.name}<u><s/></u></span></li>)}<li><q/>Tổng hợp<Check/></li><li><q/>Reviewer soát lại<Check/></li></ul></div>
          <div className="sv-pan is-src"><p><FileText/>Tài liệu đã sử dụng<em>3 tệp</em></p><ul>{AGENTS.map(a => <li key={a.id}><Ext n={a.file}/>{base(a.file)}</li>)}</ul></div>
        </aside>
      </div>
      <MousePointer2 className="sv-cur"/>
      <i className="sv-sheen"/>
  </>;
}

/** bot: Robot C27 thật của Studio, đổi trạng thái theo chương (LandingPage truyền vào). */
export function StageNow({ bot }: { bot: ReactNode }) {
  return <div className="sv" aria-hidden="true">
    <div className="sv-persp">
      <div className="sv-dev">
        <div className="sv-screen">
          <StudioScreen bot={bot}/>
        </div>
        <img className="sv-frame" src="/media/story/tablet.webp" alt="" width={1700} height={1150} loading="lazy"/>
      </div>
    </div>
    <i className="sv-floor"/>
    <svg className="sv-beams"><defs><linearGradient id="sv-bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#8fd0ff" stopOpacity=".3"/><stop offset="1" stopColor="#4aa0ff" stopOpacity="0"/></linearGradient></defs>{AGENTS.map(a => <polygon key={a.id} fill="url(#sv-bg)"/>)}</svg>
    {AGENTS.map(a => <div key={a.id} className={`sv-pod is-${a.id}`}><i/><img src={`/media/story/pod_${a.id}.webp`} alt="" width={440} height={432} loading="lazy"/><p>{a.name}<span>Đang đọc <b>{base(a.file)}</b></span></p></div>)}
    {FILES.map((n, i) => <img key={n} className="sv-sheet" src={`/media/story/s${String(i).padStart(2, '0')}.webp`} alt="" loading="lazy"/>)}
    {PAGES.map((p, i) => <div key={p.id} className="sv-page"><img src={`/media/story/pg_${p.id}_s.webp`} alt="" width={868} height={1146} loading="lazy"/><span><Ext n={AGENTS[i].file}/>{base(AGENTS[i].file)}</span></div>)}
    <small className="sv-note">Hồ sơ và câu trả lời là minh họa</small>
    <svg className="sv-threads">{PAGES.map(p => <g key={p.id}><path/><path/><circle r="5"/></g>)}</svg>
  </div>;
}

const END = 5.2; // độ dài timeline; chương đổi tại 1 · 2.2 · 3.5
const AT = [0, 1, 2.2, 3.5, END];

/** Gắn chuyển động cuộn cho Câu chuyện; gọi trong useGSAP của trang, sau khi ScrollSmoother đã tạo. */
export function setupStory(root: HTMLElement, setChapter: (n: number) => void, sfxPaper: () => void) {
  const st = root.querySelector<HTMLElement>('.sv');
  if (!st) return;
  const $ = (s: string) => gsap.utils.toArray<HTMLElement>(s, st);
  const W = () => st.clientWidth, H = () => st.clientHeight;
  const sheets = $('.sv-sheet'), pods = $('.sv-pod'), pages = $('.sv-page'), jit = (i: number, k: number) => ((i * 37 + k * 11) % 21) - 10;
  const polys = [...st.querySelectorAll('polygon')], threads = [...st.querySelectorAll('.sv-threads g')], lines = $('.sv-line'), cites = $('.sv-line cite'), screen = st.querySelector('.sv-screen')!;
  const bars = gsap.utils.toArray<HTMLElement>('.v4-tabs b', root);
  const fx = { beam: 0, th: [0, 0, 0] };
  // Chùm sáng từ màn hình xuống từng chuyên gia và sợi dây từ câu trả lời tới dòng trên trang: đo lại theo vị trí thật.
  const draw = () => {
    const b = st.getBoundingClientRect();
    if (fx.beam > 0.01) {
      const s = screen.getBoundingClientRect();
      polys.forEach((p, i) => { const r = pods[i].getBoundingClientRect(), cx = s.left - b.left + s.width * (0.3 + i * 0.2), y0 = s.bottom - b.top + s.height * 0.05, x0 = r.left - b.left, y1 = r.top - b.top + r.height * 0.72;
        p.setAttribute('points', `${cx - 34},${y0} ${cx + 34},${y0} ${x0 + r.width * 0.84},${y1} ${x0 + r.width * 0.16},${y1}`); });
    }
    polys.forEach(p => { (p as SVGElement).style.opacity = String(fx.beam); });
    threads.forEach((g, i) => {
      const k = fx.th[i]; (g as SVGElement).style.opacity = k > 0.01 ? '1' : '0'; if (k <= 0.01) return;
      const c = lines[i].getBoundingClientRect(), p = pages[i].firstElementChild!.getBoundingClientRect(), x0 = c.right - b.left, y0 = c.top + c.height / 2 - b.top, x1 = p.left - b.left + p.width * (PAGES[i].b[0] * 700 + 84) / 868, y1 = p.top - b.top + p.height * (PAGES[i].b[1] * 978 + 84) / 1146, dx = Math.max(60, (x1 - x0) * 0.55);
      const d = `M${x0} ${y0}C${x0 + dx} ${y0} ${x1 - dx} ${y1} ${x1} ${y1}`, [p1, p2, dot] = [...g.children] as SVGPathElement[], len = 2400;
      for (const q of [p1, p2]) { q.setAttribute('d', d); const L = q.getTotalLength() || len; q.style.strokeDasharray = `${L}`; q.style.strokeDashoffset = `${L * (1 - k)}`; }
      const L = p1.getTotalLength(), e = p1.getPointAtLength(L * k); dot.setAttribute('cx', `${e.x}`); dot.setAttribute('cy', `${e.y}`);
    });
  };
  // Vị trí con trỏ tính theo phần trăm màn hình.
  const cur = (x: number, y: number) => ({ left: `${x}%`, top: `${y}%` });
  const says = $('.sv-says span'), chars = $('.sv-type i'), flags = $('.sv-line em');
  gsap.fromTo(sheets, { x: (i: number) => W() * jit(i, 1) / 22, y: () => -H(), rotation: (i: number) => jit(i, 2) * 5, opacity: 0 },
    { x: (i: number) => W() * jit(i, 3) / 24, y: (i: number) => H() * (0.3 + jit(i, 4) / 70), rotation: (i: number) => jit(i, 5) * 2, opacity: 1, stagger: 0.03, ease: 'power3.out', scrollTrigger: { trigger: '.v4-paper', start: 'top 85%', end: 'top 12%', scrub: 0.8, invalidateOnRefresh: true, onEnter: sfxPaper } });
  gsap.fromTo('.v4-paper-copy', { '--p0': 0 }, { '--p0': 1, ease: 'none', scrollTrigger: { trigger: '.v4-paper', start: 'top 85%', end: 'top 15%', scrub: 0.8, invalidateOnRefresh: true } });
  const t = gsap.timeline({ defaults: { ease: 'power2.inOut' }, onUpdate: draw, scrollTrigger: { trigger: '.v4-paper', start: 'top top', end: '+=5200', pin: true, scrub: 0.8, anticipatePin: 1, invalidateOnRefresh: true,
    onUpdate: self => { const p = self.progress * END; setChapter(AT.findIndex((a, i) => p >= a && p < (AT[i + 1] ?? 99)) === 4 ? 3 : Math.max(0, AT.findIndex((a, i) => p >= a && p < (AT[i + 1] ?? 99)))); bars.forEach((b, i) => gsap.set(b, { scaleX: gsap.utils.clamp(0, 1, (p - AT[i]) / (AT[i + 1] - AT[i])) })); } } });
  const say = (i: number, at: number) => { if (i) t.to(says[i - 1], { opacity: 0, duration: 0.06 }, at); t.fromTo(says[i], { opacity: 0, y: 6 }, { opacity: 1, y: 0, duration: 0.1 }, at + 0.06); };

  // Chương 1: hồ sơ chui vào máy, câu hỏi tự gõ, bấm gửi, câu trả lời trôi ra.
  t.fromTo('.sv-dev', { rotationY: -22, rotationX: 9, scale: 0.94 }, { rotationY: -11, rotationX: 4, scale: 1, duration: 1.1, ease: 'none' }, 0)
    .to(sheets, { x: () => W() * 0.27, y: () => -H() * 0.06, scale: 0.2, rotation: 0, opacity: 0, stagger: 0.022, duration: 0.34, ease: 'power2.in' }, 0.02)
    .fromTo('.sv-pan.is-files li', { opacity: 0, x: 14 }, { opacity: 1, x: 0, stagger: 0.05, duration: 0.14 }, 0.1)
    .fromTo('.sv-kho s', { scaleX: 0.06 }, { scaleX: 1, duration: 0.5, ease: 'none' }, 0.08)
    .fromTo('.sv-cur', { ...cur(58, 92), opacity: 0 }, { ...cur(69.6, 64), opacity: 1, duration: 0.34 }, 0.12)
    .fromTo('.sv-ph', { opacity: 1 }, { opacity: 0, duration: 0.02 }, 0.1)
    .fromTo(chars, { opacity: 0 }, { opacity: 1, duration: 0.01, stagger: 0.0036 }, 0.12)
    .to('.sv-send', { scale: 0.8, duration: 0.04, yoyo: true, repeat: 1 }, 0.5)
    .to('.sv-type', { opacity: 0, duration: 0.05 }, 0.56).to('.sv-ph', { opacity: 1, duration: 0.06 }, 0.6)
    .fromTo('.sv-ask', { y: 0 }, { y: () => st.querySelector<HTMLElement>('.sv-main')!.clientHeight * 0.97 - st.querySelector<HTMLElement>('.sv-ask')!.offsetTop - st.querySelector<HTMLElement>('.sv-ask')!.offsetHeight, duration: 0.2 }, 0.54)
    .fromTo('.sv-bot', { left: '50%', top: '25%', scale: 1 }, { left: '8.5%', top: '7.4%', scale: 0.36, duration: 0.22 }, 0.54)
    .to('.sv-hello', { opacity: 0, y: -20, duration: 0.12 }, 0.52)
    .to('.sv-cur', { ...cur(62, 78), opacity: 0, duration: 0.2 }, 0.58)
    .fromTo('.sv-user', { opacity: 0, y: 30, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.14, ease: 'power3.out' }, 0.62)
    .fromTo('.sv-ans', { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.14 }, 0.7)
    .fromTo('.sv-line u', { clipPath: 'inset(0% 100% 0% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', stagger: 0.08, duration: 0.1, ease: 'none' }, 0.74);
  say(0, 0.66);
  // Chương 2: hồ sơ bung ngược ra quanh máy, từng câu bị gắn nhãn.
  t.to(sheets, { x: (i: number) => { const a = i / 16 * Math.PI * 2 + 0.2; return Math.max(-W() * 0.47, Math.cos(a) * W() * (0.53 + (i % 3) * 0.03)); }, y: (i: number) => Math.sin(i / 16 * Math.PI * 2 + 0.2) * H() * (0.42 + (i % 4) * 0.03), rotation: (i: number) => jit(i, 7) * 3.2, scale: 1, opacity: 1, duration: 0.6, stagger: 0.014, ease: 'power3.out' }, 1.06)
    .set(sheets, { zIndex: (i: number) => i % 5 === 1 && i > 1 ? 1 : -1 }, 1.02)
    .to('.sv-dev', { rotationY: -7, rotationX: 2, rotationZ: -0.8, duration: 0.8 }, 1.1)
    .fromTo(flags, { opacity: 0, scale: 0.5 }, { opacity: 1, scale: 1, stagger: 0.13, duration: 0.14, ease: 'back.out(2.4)' }, 1.3)
    .to('.sv-line u', { '--w': 1, stagger: 0.13, duration: 0.14 }, 1.3)
    .fromTo('.sv-none', { opacity: 0, y: 10 }, { opacity: 1, y: 0, duration: 0.14 }, 1.66);
  say(1, 1.5);
  t.to(sheets, { rotation: (i: number) => jit(i, 7) * 3.2 + (i % 2 ? 7 : -7), y: `+=${14}`, duration: 0.4, ease: 'sine.inOut' }, 1.7)
    // Nền tối loang như mực trong nước (shader của StorySky); lớp .v4-dark chỉ dùng khi máy không có WebGL.
    .fromTo('.v4-dark', { clipPath: 'inset(0% 0% 100% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', duration: 0.5, ease: 'none' }, 2.0)
    .fromTo(storyFx, { dark: 0 }, { dark: 1, duration: 0.55, ease: 'power1.inOut' }, 1.9)
    // Chương 3: gạt sang Điều phối, ba chuyên gia bước ra khỏi màn hình.
    .fromTo('.sv-cur', { ...cur(62, 70) }, { ...cur(51.2, 92.4), opacity: 1, duration: 0.22, immediateRender: false }, 2.04)
    .fromTo('.sv-tog>i', { xPercent: 0 }, { xPercent: 100, duration: 0.1 }, 2.28)
    .fromTo('.sv-tog em:nth-of-type(1)', { color: '#1d66c9' }, { color: '#6b7a8a', duration: 0.1 }, 2.28).fromTo('.sv-tog em:nth-of-type(2)', { color: '#6b7a8a' }, { color: '#1d66c9', duration: 0.1 }, 2.28)
    .to('.sv-cur', { opacity: 0, duration: 0.1 }, 2.4)
    .to([flags, '.sv-none'], { opacity: 0, duration: 0.1 }, 2.3)
    .to('.sv-line u', { '--w': 0, opacity: 0, duration: 0.12 }, 2.34)
    .fromTo('.sv-wait', { opacity: 0 }, { opacity: 1, duration: 0.14 }, 2.38)
    .fromTo('.sv-tabs>i', { xPercent: 0 }, { xPercent: 100, duration: 0.14 }, 2.4)
    .to('.sv-pan.is-files', { opacity: 0, x: -14, duration: 0.12 }, 2.38).fromTo('.sv-pan.is-run', { opacity: 0, x: 18 }, { opacity: 1, x: 0, duration: 0.14 }, 2.44)
    .fromTo('.sv-pan.is-run li:nth-child(-n+5)', { opacity: 0.25 }, { opacity: 1, stagger: 0.1, duration: 0.1 }, 2.46).fromTo('.sv-pan.is-run li:nth-child(n+6)', { opacity: 0.25 }, { opacity: 1, stagger: 0.06, duration: 0.08 }, 3.22)
    .fromTo('.sv-pan.is-run li s', { scaleX: 0 }, { scaleX: 1, stagger: 0.1, duration: 0.45, ease: 'none' }, 2.75)
    .to('.sv-dev', { rotationY: 0, rotationX: 13, rotationZ: 0, scale: 0.75, y: () => -H() * 0.175, duration: 0.5 }, 2.3)
    .fromTo('.sv-floor', { opacity: 1 }, { opacity: 0, duration: 0.2 }, 2.2)
    .fromTo(pods, { y: () => H() * 0.3, opacity: 0, scale: 0.7 }, { y: 0, opacity: 1, scale: 1, stagger: 0.09, duration: 0.42, ease: 'back.out(1.25)' }, 2.5)
    .fromTo(fx, { beam: 0 }, { beam: 1, duration: 0.3 }, 2.72)
    .to(sheets, { x: (i: number) => OWNER[i] < 0 ? W() * (i % 2 ? 0.85 : -0.75) : W() * (OWNER[i] - 1) * 0.335, y: (i: number) => OWNER[i] < 0 ? -H() * 0.5 : H() * 0.2, rotation: (i: number) => jit(i, 8) * (OWNER[i] < 0 ? 8 : 1), scale: (i: number) => OWNER[i] < 0 ? 0.8 : 0.32, opacity: 0, duration: 0.55, stagger: 0.02 }, 2.4)
    .fromTo('.sv-pod p', { opacity: 0, y: 12 }, { opacity: 1, y: 0, stagger: 0.09, duration: 0.2 }, 2.86);
  say(2, 2.42);
  // Chương 4: chuyên gia lui xuống, câu trả lời trở lại, từng trang gốc bước ra và nối dây.
  t.to(fx, { beam: 0, duration: 0.16 }, 3.36)
    .to(pods, { y: () => H() * 0.34, opacity: 0, scale: 0.72, stagger: 0.05, duration: 0.3, ease: 'power2.in' }, 3.38)
    .to('.sv-dev', { rotationY: 9, rotationX: 3, scale: 0.9, x: () => -W() * 0.075, y: 0, duration: 0.5 }, 3.5)
    .to('.sv-wait', { opacity: 0, duration: 0.1 }, 3.5)
    .to('.sv-line u', { opacity: 1, stagger: 0.06, duration: 0.1 }, 3.56)
    .to('.sv-pan.is-run', { opacity: 0, x: -14, duration: 0.1 }, 3.5).to('.sv-tabs>i', { xPercent: 0, duration: 0.12 }, 3.52).fromTo('.sv-pan.is-src', { opacity: 0, x: 16 }, { opacity: 1, x: 0, duration: 0.14 }, 3.56)
    .fromTo(cites, { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, stagger: 0.08, duration: 0.12, ease: 'back.out(2)' }, 3.66)
    .set('.sv-cur', cur(50, 70), 3.6);
  say(3, 3.52);
  // Tư thế từng trang theo lượt: đang xem (trước, to) và đã xem (lùi sau, xòe quạt).
  PAGES.forEach((_, i) => {
    const at = 3.78 + i * 0.4;
    t.fromTo(pages[i], { x: () => -W() * 0.12, y: () => H() * 0.04, scale: 0.3, rotation: -8, opacity: 0, rotationY: -50 }, { x: 0, y: 0, scale: 1, rotation: 0, opacity: 1, rotationY: 0, duration: 0.26, ease: 'power3.out' }, at)
      .to('.sv-cur', { ...cur(34, 43.6 + i * 9.2), opacity: 1, duration: 0.16 }, at - 0.06)
      .to(lines[i], { '--hot': 1, duration: 0.08 }, at + 0.04)
      .to(fx.th, { [i]: 1, duration: 0.24, ease: 'power1.inOut' }, at + 0.08);
    if (i < 2) t.to(fx.th, { [i]: 0, duration: 0.1 }, at + 0.34).to(lines[i], { '--hot': 0, duration: 0.08 }, at + 0.36)
      .to(pages[i], { x: () => W() * (i ? 0.05 : 0.1), y: () => -H() * (i ? 0.06 : 0.115), scale: i ? 0.94 : 0.88, rotation: i ? 4 : 8, duration: 0.24 }, at + 0.38);
  });
  t.to({}, { duration: 0.1 }, END - 0.1);
}
