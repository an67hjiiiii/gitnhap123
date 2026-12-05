import { PublicThemeToggle, usePublicTheme } from '../components/PublicThemeToggle';
import { Children, cloneElement, isValidElement, useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { ScrollSmoother } from 'gsap/ScrollSmoother';
import { SplitText } from 'gsap/SplitText';
import { ArrowRight, ArrowUp, ArrowUpRight, Menu, X, Play, Volume2, VolumeX, Database, Code2, Shield, FileText, Check, Upload, Search, ListTree, Filter, Users, Layers, Cpu, FileCheck2, Bot, CreditCard, Building2, RefreshCw, KeyRound, Route, Laptop, ScrollText, MessageSquareText } from 'lucide-react';
import { BrandLogo } from '../components/BrandLogo';
import { AssistantRobot } from '../components/robot/AssistantRobot';
import type { RobotState } from '../components/robot/robotEngine';
import '@fontsource/be-vietnam-pro/800.css';
import '@fontsource/be-vietnam-pro/900.css';
import '@fontsource-variable/inter-tight';
import '../styles/landing-2026.css';
import '../styles/landing-paper.css';
import { FilmStage, FILM_STILLS, STORY_CUTS, StorySky, storyFx, storyFilm, PAPER_CHAPTERS } from '../components/landing/PaperStory';
import { sfx, setSound, soundPref } from '../components/landing/sound';
import { armIntro } from '../components/StudioIntro';
import { HeroC27 } from '../components/landing/HeroC27';
import { HeroShowcase } from '../components/landing/HeroShowcase';
import { FilmExpand, setupFilm } from '../components/landing/FilmExpand';
import { WorkSections, setupWork } from '../components/landing/WorkSections';
import { OfficeDemo } from '../components/landing/OfficeDemo';
import { DocFlip, setupFeatures } from '../components/landing/Features';
import '../styles/landing-new.css';
import '../styles/landing-hero.css';
import '../styles/landing-hero-showcase.css';
import { CHAPTERS_NOW, StageNow, setupStory } from '../components/landing/StoryNow';
import '../styles/landing-story.css';
import { AskBox, CapsPage, FaqPage, FooterBot, KeysPage, OfficePage, PaperPage, ResearchPage, RoomsPage, TechPage, setupPages } from '../components/landing/PagesNow';
import '../styles/landing-pages.css';
gsap.registerPlugin(useGSAP, ScrollTrigger, ScrollSmoother, SplitText);
// Thanh địa chỉ trên điện thoại co giãn không làm ScrollTrigger đo lại toàn trang (gây giật).
ScrollTrigger.config({ ignoreMobileResize: true, limitCallbacks: true });
// Kéo thanh cuộn vụt qua một phần: hiệu ứng xuất hiện của phần đó hoàn tất ngay thay vì dồn chạy cùng lúc (người xem đã lướt qua).
ScrollTrigger.defaults({ fastScrollEnd: true });

// Nội dung bám theo chức năng đã có trong mã; không có số đo kết quả vì thực nghiệm chưa xong.
const NAV = [['#cau-chuyen', 'Câu chuyện'], ['#van-phong', 'Văn phòng'], ['#theo-viec', 'Lĩnh vực'], ['#hoi-dap', 'Hỏi đáp']];
const NAV_NEXT: typeof NAV = [['#cau-chuyen', 'Câu chuyện'], ['#kha-nang', 'Khả năng'], ['#hoi-dap', 'Hỏi đáp']];
const AGENTS = [
  { Icon: Layers, label: 'Lõi điều phối (5 Agent)', name: 'Orchestrator · RAG · Analyst · Reviewer · Integrator', task: 'Phân rã · Truy xuất · Kiểm định', tone: 'db', role: 'Tự động phân rã yêu cầu, lọc đoạn tài liệu không trùng lặp, tính toán số liệu, kiểm định bằng chứng và tổng hợp bàn giao.', reads: ['Kế hoạch & nghĩa vụ', 'Ngân sách ngữ cảnh RAG', 'Kiểm định bằng chứng'], gives: 'Điều phối đúng chuyên gia, giữ nguồn trích dẫn chặt chẽ và chống suy diễn.', files: ['ke-hoach-t1-t2.json', 'trich-dan-rag.md', 'kiem-dinh-qc.json'] },
  { Icon: Code2, label: 'Kỹ thuật & Kinh doanh', name: 'Software & IT · Business · Marketing', task: 'Hệ thống · Chiến lược · Thị trường', tone: 'api', role: 'Phân tích kiến trúc phần mềm, API, CSDL, bảo mật cùng mô hình kinh doanh, hợp đồng và chiến dịch tăng trưởng.', reads: ['Đặc tả & mã nguồn', 'Hợp đồng & quy trình', 'Số liệu chiến dịch'], gives: 'Đánh giá kỹ thuật, lộ trình triển khai và khuyến nghị tăng trưởng bám tài liệu.', files: ['dac-ta-he-thong.md', 'hop-dong-dich-vu.docx', 'bao-cao-chien-dich.xlsx'] },
  { Icon: Users, label: 'Tổ chức & Đào tạo', name: 'HR · Finance · Education', task: 'Nhân sự · Tài chính · Học vụ', tone: 'sec', role: 'Tra cứu nội quy lao động, phúc lợi, ngân sách, hóa đơn, quy chế học vụ, tín chỉ và đề tài nghiên cứu.', reads: ['Nội quy & chính sách HR', 'Ngân sách & chứng từ', 'Quy chế đào tạo'], gives: 'Kết luận điều kiện, hạn mức, quy trình phê duyệt rõ căn cứ theo từng điều khoản.', files: ['noi-quy-nhan-su.pdf', 'ngan-sach-quy.xlsx', 'quy-che-dao-tao.pdf'] },
];
const STEPS = [
  { Icon: Search, art: 0, title: 'Hiểu yêu cầu', body: 'Đọc câu hỏi, rút ra những nghĩa vụ bắt buộc phải đáp ứng và các mối quan tâm.' },
  { Icon: Database, art: 4, title: 'Truy xuất để lập kế hoạch', body: 'RAG Specialist tìm tài liệu định hướng trong kho trước khi lập kế hoạch.' },
  { Icon: ListTree, art: 1, title: 'Lập kế hoạch & chọn Agent', body: 'Orchestrator sinh kế hoạch JSON chặt và chọn đúng chuyên gia phù hợp trong đội 11 Agent.' },
  { Icon: FileCheck2, art: 3, title: 'Kiểm tra kế hoạch', body: 'Reviewer kiểm tra kế hoạch; sai thì sửa một lần, vẫn sai thì từ chối, không đoán bừa.' },
  { Icon: Filter, art: 2, title: 'Chuẩn hóa nhiệm vụ', body: 'Gộp nhiệm vụ trùng, kiểm tra mọi nghĩa vụ đều có nhiệm vụ phủ rồi mới bàn giao.' },
  { Icon: Layers, art: 5, title: 'Truy xuất và chia ngân sách', body: 'Mỗi nhiệm vụ truy xuất riêng; ngân sách token chia theo nhu cầu của từng chuyên gia.' },
  { Icon: Cpu, art: 6, title: 'Thực thi chuyên môn', body: 'Tối đa ba chuyên gia liên quan (trong sáu ngành: Phần mềm, Kinh doanh, Marketing, Nhân sự, Tài chính, Giáo dục) được đánh thức, cùng Data Analyst khi cần tính toán, xử lý phần việc của mình trên mô hình cục bộ.' },
  { Icon: Users, art: 7, title: 'Kiểm định & Tổng hợp', body: 'Reviewer đối chiếu bằng chứng, Integrator ghép thành câu trả lời có trích dẫn và lưu lại vết lượt chạy.' },
];
const METHODS = [
  { key: 'A', v: 'V', name: 'Vanilla RAG', body: 'Một lượt truy xuất rồi trả lời ngay, không lập kế hoạch, không chia việc. Làm mốc đối chứng.' },
  { key: 'B', v: 'M', name: 'Multi-Agent cơ bản', body: 'Có chia việc cho các tác tử chuyên môn, nhưng không lập kế hoạch dựa trên truy xuất, không chuẩn hóa nhiệm vụ và không phân bổ ngữ cảnh.' },
  { key: 'C', v: 'A', name: 'Điều phối đầy đủ', body: 'Phương pháp đề xuất: B cộng ba cơ chế — lập kế hoạch dựa trên truy xuất (P), chuẩn hóa và gộp nhiệm vụ trùng (N), phân bổ ngữ cảnh theo ngân sách token (O). Ba biến thể C‑P, C‑N, C‑O bỏ lần lượt từng cơ chế để đo đóng góp của nó.' },
];
const CASES = [
  { Icon: CreditCard, title: 'Hệ thống thanh toán & Bảo mật', q: 'Đánh giá kiến trúc API thanh toán chống lặp, phân quyền RBAC và chi phí hạ tầng.', tags: ['Software & IT', 'Data Analyst', 'Reviewer'], tone: 'blue', files: ['dac-ta-thanh-toan.md', 'luoc-do-giao-dich.sql'] },
  { Icon: Building2, title: 'Phúc lợi nhân sự & Ngân sách', q: 'Đối chiếu quy định nghỉ phép, thưởng KPI với hạn mức ngân sách quý của phòng ban.', tags: ['HR & People', 'Finance', 'Data Analyst'], tone: 'violet', files: ['noi-quy-nhan-su.pdf', 'ngan-sach-quy.xlsx'] },
  { Icon: RefreshCw, title: 'Quy chế học vụ & Học bổng', q: 'Xét điều kiện học bổng khuyến khích, ngưỡng cảnh báo học tập và quy trình phúc khảo.', tags: ['Education', 'Data Analyst', 'Reviewer'], tone: 'teal', files: ['quy-che-dao-tao.pdf', 'bang-diem-hk.xlsx'] },
  { Icon: KeyRound, title: 'Hợp đồng & Rủi ro vận hành', q: 'Rà soát điều khoản thanh toán, phạt vi phạm và thẩm quyền ký duyệt trong hợp đồng.', tags: ['Business', 'Finance', 'Reviewer'], tone: 'amber', files: ['hop-dong-dich-vu.docx', 'quy-trinh-duyet.pdf'] },
  { Icon: Route, title: 'Chiến dịch tăng trưởng đa kênh', q: 'Phân tích tỷ lệ chuyển đổi, chi phí chuyển đổi CPA và đề xuất phân bổ ngân sách quý tới.', tags: ['Marketing', 'Finance', 'Data Analyst'], tone: 'rose', files: ['bao-cao-ads.xlsx', 'ke-hoach-q4.md'] },
];
const STACK = [['Ollama', 'chạy mô hình cục bộ'], ['Qwen3:4b', 'mô hình sinh'], ['nomic-embed-text', 'embedding'], ['Qdrant', 'kho vector'], ['FastAPI', 'điều phối 11 Agent'], ['SQLAlchemy', 'lưu lượt chạy'], ['PostgreSQL', 'cơ sở dữ liệu'], ['React + Three.js', 'giao diện & 3D']];
const FAQS = [
  ['OrchestrIQ Studio dành cho ai?', 'Doanh nghiệp, trường học và mọi tổ chức có kho tài liệu nội bộ lớn, cần câu trả lời nhanh, đúng chuyên môn và kiểm chứng được tới từng nguồn.'],
  ['Dữ liệu của tôi có bị gửi ra ngoài không?', 'Không. Mô hình ngôn ngữ, kho tìm kiếm và cơ sở dữ liệu đều chạy trên hạ tầng của đơn vị. Tài liệu được phân quyền theo phòng ban và cấp bậc, mỗi người chỉ thấy đúng phần của mình.'],
  ['11 Agent có phải 11 mô hình AI riêng biệt không?', 'Không. Cả đội dùng chung một mô hình chạy cục bộ; mỗi Agent có vai trò, chỉ dẫn và phần tài liệu riêng. Mỗi câu hỏi chỉ huy động đúng những chuyên gia cần thiết.'],
  ['Làm sao biết câu trả lời đáng tin?', 'Mỗi ý trong câu trả lời đi kèm nguồn trích dẫn tới tận trang tài liệu. Toàn bộ quá trình xử lý được lưu lại, và bạn có thể bật Agent Kiểm định để rà soát trước khi nhận kết quả.'],
  ['Tôi cần gì để bắt đầu?', 'Một máy chủ hoặc máy tính của đơn vị. Studio được đóng gói sẵn bằng Docker, kèm hướng dẫn cài đặt, vận hành và sao lưu.'],
];

type Variant = 'overload' | 'split' | 'alloc' | 'final' | 'V' | 'M' | 'F' | 'A';
// Mỗi biến thể là một trạng thái minh họa, không phải số đo: vòng tròn chỉ mức đầy ngữ cảnh tương đối.
const FLOW: Record<Variant, { fill: number[]; docs: number; brief: boolean; tasks: boolean; final: boolean; alert?: string; tone: 'bad' | 'ok' | 'done' }> = {
  overload: { fill: [1, 1, 1], docs: 8, brief: false, tasks: false, final: false, alert: 'Ngữ cảnh quá tải', tone: 'bad' },
  split: { fill: [0.08, 0.08, 0.08], docs: 0, brief: false, tasks: true, final: false, tone: 'ok' },
  alloc: { fill: [0.62, 0.4, 0.82], docs: 3, brief: false, tasks: true, final: false, tone: 'ok' },
  final: { fill: [1, 1, 1], docs: 3, brief: false, tasks: true, final: true, tone: 'done' },
  V: { fill: [1], docs: 9, brief: false, tasks: false, final: false, alert: 'Một ngữ cảnh cho mọi chuyên môn', tone: 'bad' },
  M: { fill: [1, 1, 1], docs: 8, brief: false, tasks: true, final: false, alert: 'Cùng tài liệu bị gửi lặp ba lần', tone: 'bad' },
  F: { fill: [0.6, 0.6, 0.6], docs: 3, brief: false, tasks: true, final: false, tone: 'ok' },
  A: { fill: [0.62, 0.4, 0.82], docs: 3, brief: false, tasks: true, final: false, tone: 'ok' },
};
const X3 = [108, 300, 492];

function Paper({ req, i }: { req?: boolean; i: number }) {
  return <i className={`lp-paper${req ? ' is-req' : ''}`} style={{ '--j': i, '--r': `${(i % 2 ? 1 : -1) * (2 + (i % 3))}deg` } as React.CSSProperties}/>;
}

// Ẩn dụ bàn làm việc: giấy tờ = tài liệu, khay = ngữ cảnh của tác tử. Chỉ minh họa, không phải số đo.
function Flow({ v }: { v: Variant }) {
  const f = FLOW[v];
  const single = v === 'V';
  const nodes = single ? [{ Icon: Bot, label: 'Một mô hình', task: 'Mọi nhiệm vụ', tone: 'one' }] : AGENTS;
  const xs = single ? [300] : X3;
  const over = f.tone === 'bad';
  return <div className={`lp-flow is-${f.tone}`} data-v={v} aria-hidden="true">
    <svg className="lp-flow-lines" viewBox="0 0 600 440" preserveAspectRatio="none">
      <defs><marker id={`lp-arrow-${v}`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z"/></marker></defs>
      {xs.map(x => <path key={`i${x}`} markerEnd={`url(#lp-arrow-${v})`} d={`M300 70 C300 118, ${x} 112, ${x} 162`}/>)}
      {f.final && xs.map(x => <path key={`o${x}`} className="is-out" markerEnd={`url(#lp-arrow-${v})`} d={`M${x} 346 C${x} 368, 300 362, 300 378`}/>)}
    </svg>
    <span className="lp-flow-q"><b>Bạn</b>Thiết kế luồng thanh toán an toàn?</span>
    {f.brief && <span className="lp-sticky"><i className="lp-tape"/><strong>Ghi chú chung</strong>Shared Brief · gom một lần</span>}
    {f.alert && <span className="lp-stamp">{f.alert}</span>}
    {nodes.map(({ Icon, label, task, tone }, i) => <div key={tone} className={`lp-desk is-${tone}`} style={{ left: `${xs[i] / 6}%`, '--d': `${i * 0.09}s` } as React.CSSProperties}>
      <div className="lp-desk-head"><span className="lp-sa-icon"><Icon size={16}/></span><strong>{label}</strong></div>
      {f.tasks && <em className="lp-desk-task">{task}</em>}
      <div className="lp-tray">
        {Array.from({ length: f.docs }, (_, j) => <Paper key={j} i={j} req={f.brief && j === 0}/>)}
        {over && [0, 1, 2].map(j => <i key={`f${j}`} className="lp-paper is-fall" style={{ '--j': j } as React.CSSProperties}/>)}
      </div>
      <div className="lp-cap-bar"><span>Ngữ cảnh</span><b><i style={{ width: `${f.fill[i] * 100}%` }}/></b></div>
    </div>)}
    {f.final && <div className="lp-final-doc"><FileText size={16}/><div><strong>Bản thiết kế tổng hợp</strong><span>Dữ liệu · API · Bảo mật</span></div><em>Đã đối chiếu</em></div>}
  </div>;
}

// Minh họa từng bước của một lượt chạy, vẽ như mảnh giao diện thật. Nội dung là ví dụ theo kịch bản
// thanh toán; độ dài các thanh chỉ minh họa, không phải số đo.
const RUN_LANES = [
  { tone: 'db', label: 'Dữ liệu', task: 'Bảng giao dịch, khóa chống lặp', docs: ['luoc-do-giao-dich.sql', 'khoa-idempotency.sql'], w: 62, out: 'Lưu khóa chống lặp trong bảng giao dịch.' },
  { tone: 'api', label: 'API / kiến trúc', task: 'Endpoint thanh toán, webhook', docs: ['dac-ta-thanh-toan.md'], w: 40, out: 'Trả lại kết quả cũ khi yêu cầu bị gửi lặp.' },
  { tone: 'sec', label: 'Bảo mật', task: 'Phân quyền, chữ ký webhook', docs: ['chinh-sach-bao-mat.md', 'chu-ky-hmac.md'], w: 82, out: 'Kiểm tra chữ ký HMAC trước khi nhận webhook.' },
] as const;
const ii = (i: number) => ({ '--i': i } as React.CSSProperties);

// Thanh tiêu đề của từng khung minh họa: tên bước như Studio ghi lại, và trạng thái.
const RUN_HEAD = [['yêu cầu · rút nghĩa vụ', '3 nghĩa vụ'], ['truy xuất · kho tri thức cục bộ', 'Qdrant'], ['planner · qwen3:4b', 'JSON'], ['validate_tasks()', 'Đạt'],
  ['chuẩn hóa · gộp trùng', 'Phủ đủ'], ['truy xuất theo nhiệm vụ', '3 tác tử'], ['thực thi · Ollama cục bộ', 'Đang chạy'], ['tổng hợp · có trích dẫn', 'Đã lưu']];

function RunArt({ k }: { k: number }) {
  return <div className="ra-frame"><div className="ra-head"><span>{RUN_HEAD[k][0]}</span><em>{RUN_HEAD[k][1]}</em></div><RunArtBody k={k}/></div>;
}

function RunArtBody({ k }: { k: number }) {
  if (k === 0) return <div className="ra">
    <span className="ra-cap">Câu hỏi của bạn</span>
    <p className="ra-q">Thiết kế luồng <u className="is-r3">thanh toán</u> <u className="is-r1">không xử lý trùng</u>, có <u className="is-r2">kiểm soát quyền truy cập</u>.</p>
    <div className="ra-tags">{[['r1', 'Không xử lý hai lần'], ['r2', 'Chỉ người có quyền'], ['r3', 'Đủ luồng thanh toán']].map(([r, t], i) => <span key={r} className={`is-${r}`} style={ii(i)}><b>{r}</b>{t}</span>)}</div>
  </div>;
  if (k === 1) return <div className="ra">
    <div className="ra-search"><Search size={17}/>chiến lược thanh toán an toàn</div>
    {[['luoc-do-giao-dich.sql', 'Dữ liệu', 'db', 88], ['dac-ta-thanh-toan.md', 'API', 'api', 72], ['chinh-sach-bao-mat.md', 'Bảo mật', 'sec', 58]].map(([f, t, tone, w], i) => <div key={f as string} className="ra-hit" style={ii(i)}>
      <FileText size={16}/><span>{f}</span><em className={`is-${tone}`}>{t}</em><b><i style={{ width: `${w}%` }}/></b>
    </div>)}
  </div>;
  if (k === 2) return <div className="ra">
    <span className="ra-cap">Kế hoạch JSON do mô hình sinh</span>
    <pre className="ra-code">{[
      <>{'{ '}<b>"id"</b>: <em>"t1"</em>, <b>"domain"</b>: <em>"database"</em>{' }'}</>,
      <>{'{ '}<b>"id"</b>: <em>"t2"</em>, <b>"domain"</b>: <em>"api"</em>, <b>"depends_on"</b>: [<em>"t1"</em>]{' }'}</>,
      <>{'{ '}<b>"id"</b>: <em>"t3"</em>, <b>"domain"</b>: <em>"security"</em>{' }'}</>,
      <><b>"covers"</b>: [<em>"r1"</em>, <em>"r2"</em>, <em>"r3"</em>]</>,
    ].map((l, i) => <span key={i} style={ii(i)}>{l}</span>)}</pre>
  </div>;
  if (k === 3) return <div className="ra ra-split">
    <ul className="ra-checks">{['Đúng cấu trúc JSON', 'Mỗi nhiệm vụ một chuyên môn', 'Không phụ thuộc vòng', 'Phủ đủ r1, r2, r3'].map((t, i) => <li key={t} style={ii(i)}><Check size={14}/>{t}</li>)}</ul>
    <div className="ra-verdict"><span className="ra-stamp">Hợp lệ</span><small>Sai thì sửa một lần, vẫn sai thì từ chối.</small></div>
  </div>;
  if (k === 4) return <div className="ra">
    <div className="ra-dup"><span>Thiết kế bảng giao dịch</span><span className="is-dup">Thiết kế bảng giao dịch</span></div>
    <div className="ra-cover">{['r1', 'r2', 'r3'].map((r, i) => <span key={r} style={ii(i)}><b>{r}</b>đã được phủ<Check size={14}/></span>)}</div>
  </div>;
  if (k === 5) return <div className="ra">
    {RUN_LANES.map(({ tone, label, docs, w }, i) => <div key={tone} className={`ra-lane is-${tone}`} style={ii(i)}>
      <strong>{label}</strong><span className="ra-chips">{docs.map(d => <em key={d}>{d}</em>)}</span><b><i style={{ width: `${w}%` }}/></b>
    </div>)}
    <span className="ra-cap">Ngân sách token chia theo nhu cầu từng nhiệm vụ</span>
  </div>;
  if (k === 6) return <div className="ra">
    {RUN_LANES.map(({ tone, label, task }, i) => <div key={tone} className={`ra-lane ra-exec is-${tone}`} style={ii(i)}>
      <strong>{label}</strong><span className="ra-task">{task}</span><span className="ra-done">Xong</span><b><i/></b>
    </div>)}
  </div>;
  return <div className="ra ra-doc">
    <div className="ra-doc-head"><FileText size={18}/><strong>Bản thiết kế tổng hợp</strong><span className="ra-stamp">Đã đối chiếu</span></div>
    {RUN_LANES.map(({ tone, out, docs }, i) => <p key={tone} className={`is-${tone}`} style={ii(i)}>{out}<em>{docs[0]}</em></p>)}
  </div>;
}

// Tiêu đề phần kêu gọi cuối trang, tách từng ký tự để làm sóng chữ khi rê chuột.
// Dòng 2 tô chuyển sắc theo vị trí ký tự (thay cho background-clip, vốn hỏng khi từng ký tự có transform).
const CTA_LINES = ['Thử với bài toán', 'của chính bạn'];
const ctaMix = (t: number) => `rgb(${Math.round(127 - 84 * t)},${Math.round(211 - 86 * t)},${Math.round(255 - 22 * t)})`;
function CtaTitle({ onRipple }: { onRipple: (e: React.MouseEvent<HTMLElement>) => void }) {
  return <h2 className="lp-cta-title" aria-label={CTA_LINES.join(' ')} onClick={onRipple}>{CTA_LINES.map((line, li) => {
    const words = line.normalize('NFC').split(' '), n = words.join('').length;
    let k = 0;
    return <span key={line} className={`lp-cta-line${li ? ' is-accent' : ''}`} aria-hidden="true">{words.map((w, wi) => <span key={wi}>{wi > 0 && ' '}<span className="lp-cw">{[...w].map(c => {
      const t = k++ / Math.max(n - 1, 1);
      return <span key={k} className="lp-ch" style={li ? { color: ctaMix(t) } : undefined}><i>{c}</i></span>;
    })}</span></span>)}</span>;
  })}</h2>;
}

// Phần giới thiệu: một lượt chạy thu nhỏ. Tin nhắn câu hỏi → Robot C27 nhận và chia việc → ba thẻ tác tử bay ra,
// đọc tài liệu → từng phần được đưa vào bản trả lời có nguồn. Nội dung là ví dụ theo kịch bản thanh toán.
const SCENE_ROBOT: RobotState[] = ['idle', 'receiving', 'assigning', 'executing', 'synthesizing', 'completed'];
const SCENE_STATUS = ['Đang chờ câu hỏi', 'Đã nhận câu hỏi', 'Đang chia việc', 'Các chuyên gia đang đọc tài liệu', 'Đang tổng hợp', 'Hoàn tất, có nguồn'];
// Lời lẽ đời thường để người không chuyên cũng hiểu; mỗi tác tử một việc, một tài liệu, một ý trong câu trả lời.
const SCENE_AGENTS = [
  { tone: 'db', task: 'Ghi nhận giao dịch', doc: 'Thiết kế dữ liệu', point: 'Mỗi lần thanh toán có một mã riêng, chỉ được ghi nhận một lần.' },
  { tone: 'api', task: 'Cách hệ thống phản hồi', doc: 'Đặc tả thanh toán', point: 'Khách bấm lại thì trả về kết quả cũ, không trừ tiền thêm.' },
  { tone: 'sec', task: 'Xác minh nguồn thông báo', doc: 'Chính sách bảo mật', point: 'Chỉ tin thông báo có chữ ký thật của cổng thanh toán.' },
] as const;
function RunScene({ store, live }: { store: ScrollValue; live: boolean }) {
  const v = useValue(store);
  const k = live ? v : 5; // không có hiệu ứng cuộn: hiện sẵn trạng thái hoàn tất
  return <div className="lp-sc" data-live={live ? '' : undefined}>
    <div className="lp-sc-pos is-msg"><div className="lp-card lp-sc-msg"><span className="lp-sc-who">Bạn</span><p>Làm sao để khách không bị trừ tiền hai lần khi bấm thanh toán?</p></div></div>
    <div className="lp-sc-pos is-bot" aria-hidden="true"><div className="lp-sc-bot">
      <AssistantRobot size={180} interactive={false} state={SCENE_ROBOT[k]} colorConfig={{ shell: '#14263a', trim: '#c9d7ee', screen: '#7fd3ff' }}/>
      <span className="lp-sc-status" key={k}>{SCENE_STATUS[k]}</span>
    </div></div>
    {AGENTS.map(({ Icon, label, tone }, i) => <div key={tone} className={`lp-sc-pos is-agent is-a${i}`}>
      <div className={`lp-card lp-agent-card lp-sc-agent is-${tone}`}>
        <span className="lp-sa-icon"><Icon size={20}/></span>
        <div><strong>{label}</strong><span>{SCENE_AGENTS[i].task}</span><small><FileText size={12}/>Đang đọc: {SCENE_AGENTS[i].doc}</small><b className="lp-sc-read"><i/></b></div>
      </div>
    </div>)}
    {/* Bản trả lời kiểu tin nhắn: tóm tắt, ba ý đánh số có chú thích nguồn, danh sách nguồn ở cuối */}
    <div className="lp-sc-pos is-ans"><div className="lp-card lp-sc-ans">
      <div className="lp-sc-ans-head"><span className="lp-sc-ava"><Bot size={15}/></span><strong>OrchestrIQ</strong><em><Check size={12}/>Đã đối chiếu</em></div>
      <p className="lp-sc-sum">Có 3 việc cần làm:</p>
      <ol className="lp-sc-points">{SCENE_AGENTS.map((a, i) => <li key={a.tone} className={`lp-sc-line is-${a.tone}`}><b>{i + 1}</b><span>{a.point}</span></li>)}</ol>
      <div className="lp-sc-done"><span className="lp-sc-src-k">Nguồn đã dùng</span>
        <ul>{SCENE_AGENTS.map((a, i) => <li key={a.tone} className={`is-${a.tone}`}><b>{i + 1}</b><FileText size={13}/>{a.doc}</li>)}</ul></div>
    </div></div>
  </div>;
}

function VideoDialog({ onClose }: { onClose: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const smoother = ScrollSmoother.get();
    smoother?.paused(true);
    document.body.style.overflow = 'hidden';
    box.current?.querySelector<HTMLElement>('button')?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { onClose(); return; }
      if (e.key !== 'Tab' || !box.current) return;
      const items = [...box.current.querySelectorAll<HTMLElement>('button, video')];
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', onKey);
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = ''; smoother?.paused(false); opener?.focus(); };
  }, [onClose]);
  return <div className="lp-video-backdrop" onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className="lp-video-box" ref={box} role="dialog" aria-modal="true" aria-labelledby="lp-video-title">
      <div className="lp-video-bar"><strong id="lp-video-title">OrchestrIQ Studio trong 1 phút</strong><button type="button" onClick={onClose} aria-label="Đóng video"><X size={20}/></button></div>
      <video src="/media/orchestriq-intro.mp4" poster="/media/orchestriq-intro-poster.jpg" controls autoPlay playsInline preload="metadata" tabIndex={0}/>
    </div>
  </div>;
}

function VideoTeaser({ onOpen, children }: { onOpen: () => void; children?: ReactNode }) {
  return <button type="button" className="lp-teaser" onClick={onOpen} aria-label="Xem video giới thiệu OrchestrIQ Studio, khoảng 1 phút">
    <img src="/media/orchestriq-intro-poster.jpg" alt="" width={1280} height={720} loading="lazy"/>
    <span className="lp-teaser-play"><Play size={26} fill="currentColor"/></span>
    <span className="lp-teaser-label">{children}</span>
  </button>;
}


// Giá trị đổi theo cuộn (chương câu chuyện, bước đường ray): chỉ khối nhỏ đọc nó render lại,
// không render lại cả trang mỗi lần qua mốc (rất tốn ở React 19 chế độ phát triển, gây giật khi cuộn).
type ScrollValue = { v: number; subs: Set<() => void> };
const createValue = (v: number): ScrollValue => ({ v, subs: new Set() });
const setValue = (s: ScrollValue, v: number) => { if (s.v === v) return; s.v = v; s.subs.forEach(f => f()); };
function useValue(s: ScrollValue) {
  return useSyncExternalStore(cb => { s.subs.add(cb); return () => { s.subs.delete(cb); }; }, () => s.v);
}

// Tách tiêu đề chương thành từng từ (giữ thẻ <i>) để mỗi từ lật lên lần lượt khi chương mở.
function riseWords(node: ReactNode): ReactNode {
  let w = 0;
  const split = (n: ReactNode): ReactNode => {
    if (typeof n === 'string') return n.split(/(\s+)/).map((t, k) => !t || /^\s+$/.test(t) ? t
      : <span key={k} className="v4-rw"><span style={{ '--w': w++ } as React.CSSProperties}>{t}</span></span>);
    if (isValidElement<{ children?: ReactNode }>(n)) return cloneElement(n, undefined, Children.map(n.props.children, split));
    return n;
  };
  return split(node);
}

// Tách chữ tiêu đề chương một lần; đổi chương chỉ đổi class, React bỏ qua phần chữ không đổi.
const CHAPTER_TITLES = PAPER_CHAPTERS.map(c => <h2>{riseWords(c.title)}</h2>), CHAPTER_TITLES_NOW = CHAPTERS_NOW.map(c => <h2>{riseWords(c.title)}</h2>);
function ChapterCopy({ store, next }: { store: ScrollValue; next?: boolean }) {
  const pch = useValue(store);
  return <>{(next ? CHAPTERS_NOW : PAPER_CHAPTERS).map((c, i) => <div key={c.tag} className={`v4-chapter${i === pch ? ' is-on' : ''}${i >= 2 ? ' is-dark' : ''}`} aria-hidden={i !== pch}>
    <p className="v4-kicker"><b className="v4-num" aria-hidden="true">0{i + 1}</b><span>{c.tag}</span></p>{(next ? CHAPTER_TITLES_NOW : CHAPTER_TITLES)[i]}<p>{c.body}</p>
  </div>)}</>;
}

/** Robot C27 trong màn hình Studio của Câu chuyện, đổi trạng thái theo chương. */
function StoryBot({ store }: { store: ScrollValue }) {
  return <AssistantRobot size={180} interactive={false} state={(['speaking', 'error', 'assigning', 'happy'] as const)[useValue(store)]} colorConfig={{ shell: '#14263a', trim: '#c9d7ee', screen: '#7fd3ff' }}/>;
}

function ChapterTabs({ store }: { store: ScrollValue }) {
  const pch = useValue(store);
  return <div className="v4-tabs" aria-hidden="true">{PAPER_CHAPTERS.map((c, i) => <span key={c.tag} className={i === pch ? 'is-on' : ''}><b/>0{i + 1} {c.tag}</span>)}</div>;
}

function RailCount({ store }: { store: ScrollValue }) {
  const rail = useValue(store);
  return <div className="lp-rail-count" aria-hidden="true"><b key={rail}>{String(rail + 1).padStart(2, '0')}</b><span>/ 08</span><em>{STEPS[rail].title}</em></div>;
}

// Hộp ba điều kiện tự chuyển mỗi 4,5 giây: giữ trạng thái riêng để không render lại cả trang.
function MethodsBox({ motionOn }: { motionOn: boolean }) {
  const [method, setMethod] = useState(2);
  const [autoMethod, setAutoMethod] = useState(true);
  useEffect(() => {
    if (!motionOn || !autoMethod) return;
    const t = window.setInterval(() => setMethod(m => (m + 1) % METHODS.length), 4500);
    return () => window.clearInterval(t);
  }, [motionOn, autoMethod]);
  return <div className="lp-methods-box lp-reveal">
          <div className="lp-methods-tabs" role="tablist" aria-label="Chọn phương pháp">
            {METHODS.map((m, i) => <button key={m.key} role="tab" id={`lp-m-${i}`} aria-selected={method === i} aria-controls="lp-m-panel" tabIndex={method === i ? 0 : -1}
              onClick={() => { setMethod(i); setAutoMethod(false); sfx.tick(); }}
              onKeyDown={e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); const n = (i + (e.key === 'ArrowRight' ? 1 : METHODS.length - 1)) % METHODS.length; setMethod(n); setAutoMethod(false); document.getElementById(`lp-m-${n}`)?.focus(); } }}>
              <b>{m.key}</b><span>{m.name}</span>
              {method === i && autoMethod && motionOn && <i className="lp-tab-timer" key={method}/>}
            </button>)}
          </div>
          <div className="lp-methods-panel" role="tabpanel" id="lp-m-panel" aria-labelledby={`lp-m-${method}`}>
            <div className="lp-methods-text" key={method}>
              <h3>{METHODS[method].name}{METHODS[method].key === 'C' && <em>Đề xuất</em>}</h3>
              <p>{METHODS[method].body}</p>
            </div>
            <Flow v={METHODS[method].v as Variant} key={`m${method}`}/>
          </div>
  </div>;
}

/** next: bản đang thiết kế lại ba trang đầu (/landing-moi); không có next là landing gốc. */
export function LandingPage({ next = false }: { next?: boolean }) {
  const publicTheme = usePublicTheme();
  const root = useRef<HTMLDivElement>(null);
  const [fullMotion, setFullMotion] = useState(() => {
    if (new URLSearchParams(window.location.search).get('motion') === 'full') return true;
    // Bật sẵn khi bàn giao hoặc mở trên trình duyệt mới. Không kế thừa
    // giá trị auto do bản cũ tự ghi khi người dùng chưa chọn gì.
    try { return localStorage.getItem('orchestriq-motion-v2') !== 'auto'; } catch { return true; }
  });
  const [systemReduced, setSystemReduced] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [wide, setWide] = useState(() => window.matchMedia('(min-width: 1024px) and (min-height: 600px)').matches);
  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
    const size = window.matchMedia('(min-width: 1024px) and (min-height: 600px)');
    const update = () => { setSystemReduced(reduce.matches); setWide(size.matches); };
    reduce.addEventListener('change', update); size.addEventListener('change', update);
    return () => { reduce.removeEventListener('change', update); size.removeEventListener('change', update); };
  }, []);
  useEffect(() => {
    try { localStorage.setItem('orchestriq-motion-v2', fullMotion ? 'full' : 'auto'); } catch { /* Trình duyệt có thể chặn lưu tùy chọn. */ }
    const url = new URL(window.location.href);
    if (url.searchParams.has('motion')) {
      url.searchParams.delete('motion');
      window.history.replaceState(window.history.state, '', url);
    }
  }, [fullMotion]);
  const nav = next ? NAV_NEXT : NAV;
  const motionOn = fullMotion || !systemReduced;
  const pinned = motionOn && wide;
  const [menuOpen, setMenuOpen] = useState(false);
  const [videoOpen, setVideoOpen] = useState(false);
  const closeVideo = useCallback(() => { setVideoOpen(false); sfx.tick(false); }, []);
  const pchStore = useRef(createValue(0)).current;
  const railStore = useRef(createValue(0)).current;
  const sceneStore = useRef(createValue(0)).current;
  const [soundOn, setSoundOn] = useState(soundPref);
  useEffect(() => { setSound(soundOn); }, [soundOn]);
  const toggleSound = () => { const next = !soundOn; setSound(next); setSoundOn(next); if (next) sfx.on(); };
  // Âm theo chương của cảnh chồng tài liệu và theo bước của đường ray; bỏ qua lần render đầu.
  useEffect(() => {
    let from = pchStore.v;
    const onChange = () => {
      const pch = pchStore.v;
      // Thuộc tính data-ch điều khiển nền sáng/tối của cảnh; cập nhật thẳng vào DOM, không render lại trang.
      document.getElementById('cau-chuyen')?.setAttribute('data-ch', String(pch));
      if (from === pch) return;
      // Âm của tài liệu, quá tải, giao việc do FilmStage/StoryDevice phát đúng lúc hình xảy ra; ở đây chỉ còn âm chuyển cảnh.
      if (pch > from && pch === 2) sfx.scan();
      else if (pch > from && pch === 3) sfx.done();
      from = pch;
    };
    pchStore.subs.add(onChange);
    return () => { pchStore.subs.delete(onChange); };
  }, [pchStore]);
  // Âm khi từng phần xuất hiện, độc lập với chế độ chuyển động; mỗi phần một kiểu âm.
  useEffect(() => {
    const cues: [string, () => void][] = [
      ['.lp-sc', () => sfx.connect()], ['.lp-stack-card', () => sfx.whoosh()], ['.lp-cases-grid', () => sfx.pops(5)],
      ['.lp-methods-box', () => sfx.sparkle(4)], ['.lp-caps-grid', () => sfx.keys(8)], ['.lp-tech', () => sfx.whoosh()],
      ['.lp-cta', () => sfx.finale()], ['.nx-cap', () => sfx.pops(5)], ['.nx-ky', () => sfx.whoosh()], ['.nx-tc', () => sfx.whoosh()],
      // Màn hình hẹp không ghim cảnh, nên phát âm khi các khối xuất hiện.
      ...(wide ? [] : [['.v4-paper-flow', () => sfx.paper(4)], ['.lp-night', () => sfx.swell()]] as [string, () => void][]),
    ];
    const triggers = cues.filter(([sel]) => document.querySelector(sel)).map(([sel, play]) => ScrollTrigger.create({ trigger: sel, start: 'top 72%', onEnter: play }));
    return () => triggers.forEach(t => t.kill());
  }, [wide]);
  const lastHover = useRef<Element | null>(null);
  const hoverSound = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse') return;
    const el = (e.target as HTMLElement).closest('a.lp-btn, .lp-nav a, .lp-link, .lp-login, .lp-sound, .lp-teaser, .lp-methods-tabs button, .lp-faq summary, .hs-cta-primary, .hs-cta-secondary, .hs-xray-toggle');
    if (el && el !== lastHover.current) sfx.hover();
    lastHover.current = el;
  };
  useEffect(() => {
    const onChange = () => {
      sfx.step(railStore.v);
    };
    railStore.subs.add(onChange);
    return () => { railStore.subs.delete(onChange); };
  }, [railStore]);
  useEffect(() => {
    if (!menuOpen) return;
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuOpen(false); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [menuOpen]);

  // Tạm dừng mọi animation CSS lặp vô hạn của phần đã cuộn khuất (nét đứt chạy, băng chữ, vầng sáng...): đỡ vẽ lại vô ích.
  useEffect(() => {
    const els = root.current?.querySelectorAll<HTMLElement>('section, .lp-marquee, .hs-sequence, footer');
    if (!els?.length) return;
    const io = new IntersectionObserver(entries => entries.forEach(e => e.target.classList.toggle('lp-off', !e.isIntersecting)), { rootMargin: '200px 0px' });
    els.forEach(el => io.observe(el));
    return () => io.disconnect();
  }, []);

  // Neo nội bộ: khi ScrollSmoother bật, nhảy bằng smoother để vị trí đúng.
  const jump = (e: React.MouseEvent<HTMLElement>) => {
    const href = (e.target as HTMLElement).closest('a')?.getAttribute('href');
    if (!href?.startsWith('#') || href.length < 2) return;
    sfx.whoosh();
    const target = document.querySelector(href);
    const smoother = ScrollSmoother.get();
    if (!target || !smoother) return;
    e.preventDefault();
    smoother.scrollTo(target, true, 'top 72px');
  };

  // Phần kêu gọi cuối trang: đèn theo con trỏ, sóng chữ nảy quanh con trỏ, biểu tượng lệch theo chiều sâu.
  // Tâm từng ký tự được đo một lần khi chuột vào (tọa độ theo khung phần), tránh đo lại mỗi lần di chuột.
  const ctaChars = useRef<{ el: HTMLElement; x: number; y: number }[]>([]);
  const measureCta = (sec: HTMLElement) => {
    const r = sec.getBoundingClientRect();
    ctaChars.current = [...sec.querySelectorAll<HTMLElement>('.lp-ch')].map(el => { const b = el.getBoundingClientRect(); return { el, x: b.left - r.left + b.width / 2, y: b.top - r.top + b.height / 2 }; });
  };
  const ctaMove = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' || !motionOn) return;
    const sec = e.currentTarget, r = sec.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    sec.style.setProperty('--mx', `${x}px`); sec.style.setProperty('--my', `${y}px`);
    sec.style.setProperty('--nx', (x / r.width - 0.5).toFixed(3)); sec.style.setProperty('--ny', (y / r.height - 0.5).toFixed(3));
    if (!ctaChars.current.length) measureCta(sec);
    for (const c of ctaChars.current) c.el.style.setProperty('--lift', Math.max(0, 1 - Math.hypot(x - c.x, (y - c.y) * 1.3) / 170).toFixed(3));
  };
  const ctaLeave = (e: React.PointerEvent<HTMLElement>) => {
    ctaChars.current.forEach(c => c.el.style.setProperty('--lift', '0'));
    ctaChars.current = [];
    e.currentTarget.style.setProperty('--nx', '0'); e.currentTarget.style.setProperty('--ny', '0');
  };
  // Bấm vào tiêu đề: một làn sóng nhảy lan ra từ ký tự gần chỗ bấm.
  const ctaRipple = (e: React.MouseEvent<HTMLElement>) => {
    if (!motionOn) return;
    const chars = [...e.currentTarget.querySelectorAll<HTMLElement>('.lp-ch')];
    let from = 0, best = Infinity;
    chars.forEach((el, i) => { const b = el.getBoundingClientRect(), d = Math.hypot(e.clientX - b.left - b.width / 2, e.clientY - b.top - b.height / 2); if (d < best) { best = d; from = i; } });
    gsap.fromTo(chars, { y: 0 }, { y: -22, duration: 0.22, ease: 'power2.out', yoyo: true, repeat: 1, stagger: { each: 0.025, from } });
    sfx.tick();
  };
  // Nút "hút" nhẹ theo con trỏ.
  const magnet = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' || !motionOn) return;
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--bx', `${(((e.clientX - r.left) / r.width) - 0.5) * 16}px`);
    e.currentTarget.style.setProperty('--by', `${(((e.clientY - r.top) / r.height) - 0.5) * 12}px`);
  };
  const unmagnet = (e: React.PointerEvent<HTMLElement>) => { e.currentTarget.style.setProperty('--bx', '0px'); e.currentTarget.style.setProperty('--by', '0px'); };

  // Chân trang: đèn theo con trỏ và lớp chữ sáng quanh con trỏ trên tên thương hiệu cỡ lớn.
  const footMove = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' || !motionOn) return;
    const f = e.currentTarget, r = f.getBoundingClientRect();
    f.style.setProperty('--fx', `${e.clientX - r.left}px`); f.style.setProperty('--fy', `${e.clientY - r.top}px`);
    const m = f.querySelector<HTMLElement>('.lp-footer-marks');
    if (m) { const b = m.getBoundingClientRect(); m.style.setProperty('--lx', `${e.clientX - b.left}px`); m.style.setProperty('--ly', `${e.clientY - b.top}px`); }
  };

  const tilt = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType !== 'mouse' || !motionOn) return;
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty('--rx', `${((e.clientY - r.top) / r.height - 0.5) * -10}deg`);
    e.currentTarget.style.setProperty('--ry', `${((e.clientX - r.left) / r.width - 0.5) * 12}deg`);
  };
  const untilt = (e: React.PointerEvent<HTMLElement>) => { e.currentTarget.style.setProperty('--rx', '0deg'); e.currentTarget.style.setProperty('--ry', '0deg'); };

  useGSAP(() => {
    const mm = gsap.matchMedia();
    mm.add(fullMotion ? '(min-width: 0px)' : '(prefers-reduced-motion: no-preference)', () => {
      const smoother = wide && window.matchMedia('(pointer: fine)').matches
        ? ScrollSmoother.create({ wrapper: '.lp-smooth', content: '.lp-smooth-content', smooth: 1.1, smoothTouch: false, normalizeScroll: false })
        : null;

      const endFilm = root.current ? setupFilm(root.current, wide) : null;
      let endWork: (() => void) | null = null;
      if (root.current?.querySelector('.hx-root')) {
        gsap.timeline({ defaults: { ease: 'expo.out' } })
          .from('.hx-root h1 .lp-line > span', { yPercent: 110, duration: 1.1, stagger: 0.09 })
          .fromTo('.lp-brush path', { strokeDashoffset: 620 }, { strokeDashoffset: 0, duration: 1, ease: 'power2.inOut' }, '-=0.5');
      }

      const splits = gsap.utils.toArray<HTMLElement>('.lp-split').map(el => {
        const split = SplitText.create(el, { type: 'words', mask: 'words', wordsClass: 'lp-w' });
        gsap.from(split.words, { yPercent: 135, duration: 0.9, ease: 'expo.out', stagger: 0.04, scrollTrigger: { trigger: el, start: 'top 85%', once: true } });
        // Từ khóa (phần trong <span>) được quét màu từ trái sang phải theo nhịp cuộn.
        const accent = el.querySelectorAll('span .lp-w');
        if (accent.length) gsap.fromTo(accent, { '--sweep': '0%' }, { '--sweep': '100%', ease: 'none', stagger: 0.35, scrollTrigger: { trigger: el, start: 'top 78%', end: 'top 36%', scrub: 0.5 } });
        return split;
      });
      gsap.utils.toArray<HTMLElement>('.lp-reveal').forEach(el => {
        gsap.from(el, { y: 44, opacity: 0, duration: 0.9, ease: 'power3.out', scrollTrigger: { trigger: el, start: 'top 88%', once: true } });
      });
      gsap.utils.toArray<HTMLElement>('.lp-stagger').forEach(group => {
        gsap.from(group.children, { y: 50, opacity: 0, duration: 0.9, ease: 'power3.out', stagger: 0.1, scrollTrigger: { trigger: group, start: 'top 85%', once: true } });
      });
      gsap.utils.toArray<HTMLElement>('.lp-fill').forEach(el => {
        gsap.fromTo(el.querySelectorAll(':scope > span'), { color: '#c4ccd6' }, { color: '#0f1d2b', stagger: 0.1, ease: 'none', scrollTrigger: { trigger: el, start: 'top 80%', end: 'bottom 55%', scrub: true } });
      });

      if (wide) {
        // Khung tối nở từ thẻ bo góc ra toàn màn hình, rồi hiện từng dòng.
        const night = () => {
        const film = gsap.timeline({ scrollTrigger: { trigger: '.lp-film', start: 'top top', end: '+=1800', pin: true, scrub: 0.6, anticipatePin: 1, onEnter: () => sfx.swell() } });
        // Chỉ dùng transform/opacity (GPU); clip-path bo góc và blur chữ lớn buộc vẽ lại cả màn hình mỗi khung hình nên giật.
        film.fromTo('.lp-night', { scale: 0.84, borderRadius: 36 }, { scale: 1.06, borderRadius: 36, duration: 1, ease: 'none' })
          .from('.lp-night-line:not(.is-accent)', { opacity: 0, y: 50, stagger: 0.45, duration: 0.8 }, 0.1)
          .from('.lp-night-line.is-accent', { opacity: 0, y: 50, duration: 0.8 }, 0.95)
          .fromTo('.lp-night-glow', { scale: 0.7, opacity: 0.3 }, { scale: 1.4, opacity: 1, duration: 2.2 }, 0)
          .to({}, { duration: 0.9 });
        };
        if (next && root.current) { setupStory(root.current, n => setValue(pchStore, n), () => sfx.paper(5)); night(); }
        // Câu chuyện: phim dựng sẵn phát theo cuộn (FilmStage đọc storyFilm.p), nền loang tối dần sang mục 3.
        if (root.current?.querySelector('.v4-film')) {
          // Chương 1 đã bật sẵn nên chữ không có lúc "đổi chương" để hiện: cho chữ hiện theo cuộn (CSS đọc --p0).
          gsap.fromTo('.v4-paper-copy', { '--p0': 0 }, { '--p0': 1, ease: 'none', scrollTrigger: { trigger: '.v4-paper', start: 'top 85%', end: 'top 15%', scrub: 0.8, invalidateOnRefresh: true } });
          // Cảnh minh họa trồi lên cùng nhịp với chữ, không hiện sẵn nguyên khối khi phần trước trượt đi.
          gsap.fromTo('.v4-film', { opacity: 0, y: 90, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, ease: 'power2.out', scrollTrigger: { trigger: '.v4-paper', start: 'top 85%', end: 'top 10%', scrub: 0.8, invalidateOnRefresh: true } });
          const tabBars = gsap.utils.toArray<HTMLElement>('.v4-tabs b');
          gsap.timeline({ defaults: { ease: 'power2.inOut' }, scrollTrigger: {
            trigger: '.v4-paper', start: 'top top', end: '+=4800', pin: true, scrub: 0.8, anticipatePin: 1, invalidateOnRefresh: true,
            onUpdate: self => {
              const p = self.progress * 4, [c1, c2, c3] = STORY_CUTS;
              storyFilm.p = p;
              setValue(pchStore, p < c1 ? 0 : p < c2 ? 1 : p < c3 ? 2 : 3);
              tabBars.forEach((b, i) => { const a = [0, c1, c2, c3, 4][i], z = [0, c1, c2, c3, 4][i + 1]; gsap.set(b, { scaleX: gsap.utils.clamp(0, 1, (p - a) / (z - a)) }); });
            },
          } })
            .fromTo('.v4-dark', { clipPath: 'inset(0% 0% 100% 0%)' }, { clipPath: 'inset(0% 0% 0% 0%)', duration: 0.5, ease: 'none' }, 2.2)
            // Nền tối loang ra (shader); lớp .v4-dark ở trên chỉ dùng khi máy không có WebGL.
            .fromTo(storyFx, { dark: 0 }, { dark: 1, duration: 0.55, ease: 'power1.inOut' }, 2.08)  // khớp mốc sang mục 3 (tiến độ 2 ≈ thời điểm 2,1)
            .fromTo('.v4-fade', { opacity: 0 }, { opacity: 1, duration: 0.55, ease: 'power1.inOut' }, 2.08)  // đáy cảnh tối tan vào khối tối phía sau
            .fromTo('.v4-scan', { top: '0%', opacity: 1 }, { top: '100%', duration: 0.5, ease: 'none' }, 2.2)
            .to('.v4-scan', { opacity: 0, duration: 0.05 }, 2.7)
            .to({}, { duration: 0.2 }, 4);
        }
        // Sau câu chuyện (đã tạo ghim trước để thứ tự đo vị trí đúng thứ tự trang).
        if (!next && root.current?.querySelector('.lp-film')) night();
        if (!next && root.current) endWork = setupWork(root.current, true);
        if (!next) setupFeatures(true);
      }
      const endPages = next && root.current ? setupPages(root.current, wide) : null;
      // Phần kêu gọi cuối trang: ký tự lật lên lần lượt, rồi đoạn mô tả, nút và ba biểu tượng; vầng sáng nở theo cuộn.
      gsap.timeline({ scrollTrigger: { trigger: '.lp-cta', start: 'top 72%', once: true, onEnter: () => document.querySelector('.lp-cta')?.classList.add('is-in') } })
        .from('.lp-cta-title .lp-ch', { yPercent: 115, opacity: 0, rotateX: -75, transformOrigin: '50% 100%', stagger: 0.022, duration: 0.95, ease: 'expo.out' })
        .from('.lp-cta-inner > p', { y: 18, opacity: 0, duration: 0.6 }, '-=0.6')
        .from('.lp-cta .lp-hero-actions > *', { y: 22, opacity: 0, scale: 0.92, stagger: 0.08, duration: 0.6, ease: 'back.out(1.8)', clearProps: 'transform,opacity' }, '-=0.4');
      // Khối tối cuối trang nở từ thẻ bo góc ra tràn màn hình, cùng kiểu với khối tối giữa trang.
      if (wide) gsap.fromTo('.lp-cta', { clipPath: 'inset(0% 5% 0% 5% round 36px)' }, { clipPath: 'inset(0% 0% 0% 0% round 0px)', ease: 'none', scrollTrigger: { trigger: '.lp-cta', start: 'top bottom', end: 'top 25%', scrub: 0.6 } });
      gsap.fromTo('.lp-night-glow.is-cta', { xPercent: -50, yPercent: -50, scale: 0.7, opacity: 0.35 }, { xPercent: -50, yPercent: -50, scale: 1.3, opacity: 1, ease: 'none', scrollTrigger: { trigger: '.lp-cta', start: 'top bottom', end: 'bottom bottom', scrub: true } });
      // Chân trang: các chữ của tên thương hiệu trồi lên lần lượt.
      gsap.from('.lp-footer-mark span', { yPercent: 105, duration: 1.1, ease: 'expo.out', stagger: 0.045, scrollTrigger: { trigger: '.lp-footer-marks', start: 'top 96%', once: true } });
      if (!wide && !next && root.current) endWork = setupWork(root.current, false);
      return () => { endWork?.(); endPages?.(); endFilm?.(); splits.forEach(s => s.revert()); smoother?.kill(); };
    });
    return () => mm.revert();
  }, { scope: root, dependencies: [fullMotion, wide], revertOnUpdate: true });


  // Trang đêm: landing gốc đặt trước Câu chuyện, bản mới đặt ngay sau.
  const nightLines = next ? ['Hỏi một lần', 'Nghĩ nhiều phía', 'Tin có căn cứ'] : ['Một câu hỏi', 'Đúng chuyên gia', 'Một câu trả lời'];
  const night = <section className={next ? "lp-film" : "lp-film is-to-work"} aria-label={nightLines.join(', ')}>
    <div className="lp-night">
      <div className="lp-night-glow" aria-hidden="true"/>
      <div className="lp-night-grid" aria-hidden="true"/>
      {nightLines.map((t, i) => <p key={t} className={`lp-night-line${i === 2 ? ' is-accent' : ''}`}>{t}</p>)}
    </div>
  </section>;
  const fill = (text: string) => text.split(' ').map((w, i) => <span key={i}>{w} </span>);

  return <div className="lp" data-theme={publicTheme} ref={root} data-motion={motionOn ? 'on' : 'off'} onClick={jump} onPointerOver={hoverSound}>
    <a className="lp-skip" href="#noi-dung">Đến nội dung chính</a>
    <header className="lp-header">
      <Link to="/" aria-label="OrchestrIQ Studio — trang chủ"><BrandLogo showSubtitle={false}/></Link>
      <nav className="lp-nav" aria-label="Điều hướng chính">{nav.map(([href, label]) => <a key={href} href={href}>{label}</a>)}</nav>
      <div className="lp-header-actions">
        <PublicThemeToggle/>
        <button type="button" className={`lp-sound${soundOn ? ' is-on' : ''}`} aria-pressed={soundOn} aria-label={soundOn ? 'Tắt hiệu ứng âm thanh' : 'Bật hiệu ứng âm thanh'} title={soundOn ? 'Tắt âm thanh' : 'Bật âm thanh'} onClick={toggleSound}>
          {soundOn ? <Volume2 size={18}/> : <VolumeX size={18}/>}
        </button>
        <Link to="/login" className="lp-login">Đăng nhập</Link>
        <Link to="/studio" onClick={armIntro} className="lp-btn">Mở Studio <ArrowUpRight size={16}/></Link>
        <button className="lp-menu-btn" aria-label={menuOpen ? 'Đóng menu' : 'Mở menu'} aria-expanded={menuOpen} aria-controls="lp-mobile-nav" onClick={() => { sfx.tick(!menuOpen); setMenuOpen(!menuOpen); }}>{menuOpen ? <X size={22}/> : <Menu size={22}/>}</button>
      </div>
    </header>
    {menuOpen && <nav id="lp-mobile-nav" className="lp-mobile-nav" aria-label="Điều hướng di động">
      {nav.map(([href, label]) => <a key={href} href={href} onClick={() => setMenuOpen(false)}>{label}<ArrowUpRight size={18}/></a>)}
      <Link to="/login" onClick={() => setMenuOpen(false)}>Đăng nhập<ArrowUpRight size={18}/></Link>
    </nav>}

    {videoOpen && <VideoDialog onClose={closeVideo}/>}

    <div className="lp-smooth"><div className="lp-smooth-content">
    <main id="noi-dung">
      {next ? <>
      <HeroC27 live={motionOn} onVideo={() => { const t = document.querySelector('#video'), sm = ScrollSmoother.get(); if (t && sm) sm.scrollTo(sm.offset(t, 'top top') + window.innerHeight * 1.2, true); else t?.scrollIntoView({ behavior: 'smooth' }); }}
        notice={systemReduced && !fullMotion && <p className="lp-motion-notice">Thiết bị đang bật giảm chuyển động. <button type="button" onClick={() => setFullMotion(true)}>Bật hiệu ứng cho trang này</button></p>}/>
      <FilmExpand/>
      </> : <>
      <HeroShowcase
        live={motionOn}
        onVideo={() => { const t = document.querySelector('#video'), sm = ScrollSmoother.get(); sfx.tick(); if (t && sm) sm.scrollTo(sm.offset(t, 'top top') + window.innerHeight * 1.2, true); else t?.scrollIntoView({ behavior: 'smooth' }); }}
        notice={systemReduced && !fullMotion && (
          <p className="lp-motion-notice">
            Thiết bị đang bật giảm chuyển động.{' '}
            <button type="button" onClick={() => setFullMotion(true)}>Bật hiệu ứng cho trang này</button>
          </p>
        )}
      />

      {/* Phần 2: tiêu đề tô dần, video nở ra toàn màn hình rồi tự chạy; cuộn tiếp là thoát sang phần sau */}
      <FilmExpand/>
      </>}

      <section className="v4-paper" id="cau-chuyen" data-ch={pchStore.v} data-mode={pinned ? 'pin' : 'flow'}>
        {pinned ? <div className="v4-paper-inner">
          <div className="v4-dark" aria-hidden="true"/>
          <StorySky/>
          <div className="v4-scan" aria-hidden="true"/>
          <div className="v4-fade" aria-hidden="true"/>
          <div className="v4-paper-copy" aria-live="polite">
            <ChapterCopy store={pchStore} next={next}/>
          </div>
          {next ? <StageNow bot={<StoryBot store={pchStore}/>}/> : <FilmStage/>}
          <ChapterTabs store={pchStore}/>
        </div> : <div className="lp-wrap v4-paper-flow">{(next ? CHAPTERS_NOW : PAPER_CHAPTERS).map((c, i) => <article key={c.tag} className="lp-reveal">
          <p className="v4-kicker"><b className="v4-num" aria-hidden="true">0{i + 1}</b><span>{c.tag}</span></p><h2>{c.title}</h2><p>{c.body}</p>
          {next ? <img className="sn-still" src={`/media/story/ch${i + 1}.webp`} alt="" width={1290} height={1020} loading="lazy"/> : FILM_STILLS[i] && <img className="v4-still" src={FILM_STILLS[i]} alt="" width={1280} height={800} loading="lazy"/>}
        </article>)}</div>}
      </section>

      {night}
      {next ? null : <>
      <OfficeDemo/>
      <WorkSections/>
      <DocFlip pinned={pinned}/>
      <section className="lp-faq lp-wrap" id="hoi-dap">
        <div><p className="lp-eyebrow">Hỏi đáp</p><h2 className="lp-big lp-split">Trước khi<br/>bắt đầu</h2></div>
        <div className="lp-stagger">{FAQS.map(([q, a]) => <details key={q} onToggle={e => sfx.tick(e.currentTarget.open)}><summary>{q}<span aria-hidden="true">+</span></summary><p>{a}</p></details>)}</div>
      </section>
      </>}

      <section className="lp-cta" onPointerMove={ctaMove} onPointerLeave={ctaLeave}>
        <div className="lp-night-glow is-cta" aria-hidden="true"/>
        <div className="lp-night-grid" aria-hidden="true"/>
        <div className="lp-cta-spot" aria-hidden="true"/>
        {!next && <div className="lp-orbit" aria-hidden="true">{AGENTS.map(({ Icon, tone, label }, i) => <span key={tone} className={`lp-orbit-item is-${tone}`} style={{ '--i': i, '--d': [1, 1.7, 0.8][i] } as React.CSSProperties}><Icon size={22}/><em>{label}</em></span>)}</div>}
        <div className="lp-wrap lp-cta-inner">
          <CtaTitle onRipple={ctaRipple}/>
          {next ? <><AskBox onOpen={armIntro}/><p className="nx-ask-sub">Đã có tài khoản? <Link to="/login" className="lp-link">Đăng nhập <ArrowRight size={16}/></Link></p></> : <>
          <p>Nạp tài liệu của bạn, đặt một câu hỏi và xem các chuyên gia phối hợp.</p>
          <div className="lp-hero-actions"><Link to="/studio" onClick={armIntro} className="lp-btn lp-btn-lg lp-btn-light" onPointerMove={magnet} onPointerLeave={unmagnet}>Mở Studio <ArrowUpRight size={18}/></Link><Link to="/login" className="lp-link" onPointerMove={magnet} onPointerLeave={unmagnet}>Đăng nhập <ArrowRight size={16}/></Link></div>
          </>}
        </div>
      </section>
    </main>

    <footer className="lp-footer" onPointerMove={footMove}>
      <div className="lp-footer-spot" aria-hidden="true"/>
      <div className="lp-wrap lp-footer-grid">
        <div className="lp-footer-brand"><BrandLogo theme="dark"/><p>{next ? 'Hỏi tài liệu của bạn. Kiểm được từng câu.' : 'Điều phối thích ứng cho hệ thống Multi-Agent LLM, chạy trọn trên máy của bạn.'}</p></div>
        <nav aria-label="Liên kết chân trang"><strong>Khám phá</strong>{nav.map(([href, label]) => <a key={href} href={href} className="lp-flink">{label}</a>)}</nav>
        <div><strong>Bắt đầu</strong><Link to="/studio" onClick={armIntro} className="lp-flink">Không gian làm việc</Link><Link to="/login" className="lp-flink">Đăng nhập</Link>
          <button type="button" className="lp-motion-setting" aria-pressed={fullMotion} onClick={() => setFullMotion(value => !value)}>{fullMotion ? 'Hiệu ứng: đầy đủ' : 'Hiệu ứng: theo thiết bị'}</button></div>
        <div><strong>Hỗ trợ</strong><a href="#hoi-dap" className="lp-flink">Câu hỏi thường gặp</a><Link to="/register" className="lp-flink">Tạo tài khoản</Link></div>
      </div>
      {/* Tên thương hiệu cỡ lớn khép trang: lớp nền mờ, lớp sáng chỉ hiện quanh con trỏ */}
      <div className="lp-footer-marks" aria-hidden="true">
        {next && <FooterBot/>}
        {['', ' is-lit'].map(k => <div key={k} className={`lp-footer-mark${k}`}>{[...'OrchestrIQ'].map((c, i) => <span key={i}>{c}</span>)}</div>)}
      </div>
      <div className="lp-wrap lp-footer-bottom">
        <span>© 2026 OrchestrIQ Studio</span>
        <a href="#noi-dung" className="lp-totop" aria-label="Về đầu trang" onPointerMove={magnet} onPointerLeave={unmagnet}><ArrowUp size={18}/></a>
      </div>
    </footer>
    </div></div>
  </div>;
}
