// Trang "Bộ công cụ <ngành>": mỗi ngành có bộ công cụ riêng theo nghiệp vụ của ngành đó (thẻ công cụ -> mở công cụ).
// Công cụ dùng chung (Hồ sơ tài liệu, Kiểm tra mâu thuẫn) nằm ở thanh bên, không lặp lại ở đây.
import React, { useState } from 'react';
import {
  ArrowLeft, BookOpenText, CalendarCheck, Waypoints, Calculator, FileSignature, FileText, FolderCheck, GraduationCap, ListChecks, ListOrdered,
  MessageCircleQuestion, PencilRuler, Scale, SpellCheck, Users, Search, X, GitCompareArrows,
} from 'lucide-react';
import { CompareView } from './CompareView';
import { ChecklistView, ChecklistMode } from './ChecklistView';
import { ConditionCheckView, ProcedureView } from './CaseworkViews';
import { ReqQualityView } from './ReqQualityView';
import { DesignView } from './DesignView';
import { RosterReview } from './tools/RosterReview';
import { QuizBuilder } from './tools/QuizBuilder';
import { RegulationLookup } from './tools/RegulationLookup';
import { PayCalculator } from './tools/PayCalculator';
import { RequestApproval } from './tools/RequestApproval';
import { PolicyFaq } from './tools/PolicyFaq';
import { ContractReview } from './tools/ContractReview';
import { DossierChecklist } from './tools/DossierChecklist';
import { DocumentValidity } from './tools/DocumentValidity';
import { Doc, SkillKey } from './analysis/shared';
import { canSaveReports, listAllReports, SavedReport, suggestSkill } from '../services/api';
import { setSkillSeed, skillSeed } from '../utils/skillSeed';
import { FITS, SKILL_NAME } from '../utils/skillNames';
import { namedDoc } from '../utils/say';
import { REPORT_TOOL, pendingKind } from '../utils/pendingReport';
import { FileIcon } from './FileIcon';
import { hue, titleOf } from './library/LibraryParts';
import { Specimen } from './tools/Specimens';
import './casework.css';
import '../styles/library-2026.css';
import '../styles/skills-2026.css';
import '../styles/specimens-2026.css';

type Props = { docs: Doc[]; workspaceId: number | string; pair?: { old: string; new: string } | null };
interface Tool { id: string; title: string; Icon: typeof Scale; what: string; when: string; render: (p: Props) => React.ReactNode }

const SOFTWARE_SOURCES: { mode: ChecklistMode; label: string }[] = [
  { mode: 'traceability', label: 'Yêu cầu có mã (FR-, NFR-…)' }, { mode: 'security', label: 'Bảo mật (OWASP ASVS)' }, { mode: 'criteria', label: 'Danh mục tự nhập' },
];
const SoftwareCriteria: React.FC<Props> = ({ docs, workspaceId }) => {
  const [source, setSource] = useState<ChecklistMode>(pendingKind() === 'security_review' ? 'security' : 'traceability');
  return <>
    <div className="tk-sources" role="radiogroup" aria-label="Nguồn tiêu chí"><span>Nguồn tiêu chí:</span>
      {SOFTWARE_SOURCES.map(s => <button key={s.mode} role="radio" aria-checked={source === s.mode} className={`chip${source === s.mode ? ' is-on' : ''}`} onClick={() => setSource(s.mode)}>{s.label}</button>)}</div>
    <ChecklistView key={`${source}-${workspaceId}`} mode={source} workspaceId={workspaceId} docs={docs} />
  </>;
};

const GENERAL_EXAMPLE = { question: 'Đơn nghỉ phép này có đủ điều kiện không?', case: 'Xin nghỉ 4 ngày, gửi đơn trước 1 ngày làm việc, còn 6 ngày phép.', topic: 'Xin nghỉ phép năm' };

const TOOLS: Record<string, { tagline: string; tools: Tool[] }> = {
  education: { tagline: 'Dành cho phòng đào tạo, công tác sinh viên, giảng viên', tools: [
    { id: 'roster', title: 'Xét duyệt theo danh sách', Icon: Users, what: 'Tải bảng điểm, máy so từng sinh viên với ngưỡng trong quy chế.', when: 'Xét học bổng, tốt nghiệp, cảnh báo học tập cho cả lớp, cả khóa.', render: p => <RosterReview docs={p.docs} /> },
    { id: 'quiz', title: 'Tạo câu hỏi ôn tập', Icon: GraduationCap, what: 'Câu trắc nghiệm 4 phương án từ bài giảng, có đáp án và trích dẫn.', when: 'Ra đề ôn tập, kiểm tra nhanh, ngân hàng câu hỏi.', render: p => <QuizBuilder docs={p.docs} /> },
    { id: 'lookup', title: 'Tra cứu quy chế theo Điều', Icon: BookOpenText, what: 'Mục lục Chương, Điều và hỏi đáp trả về đúng Điều.', when: 'Trả lời sinh viên, tra quy định học vụ.', render: p => <RegulationLookup docs={p.docs} /> },
  ] },
  business_hr: { tagline: 'Dành cho phòng nhân sự, hành chính, quản lý', tools: [
    { id: 'pay', title: 'Tính phép năm, tiền làm thêm', Icon: Calculator, what: 'Lấy hệ số từ nội quy, máy tính ngày phép và tiền làm thêm giờ.', when: 'Chốt phép cuối năm, tính lương làm thêm hằng tháng.', render: p => <PayCalculator docs={p.docs} /> },
    { id: 'approval', title: 'Duyệt đơn từ', Icon: FileSignature, what: 'Kiểm đơn nghỉ phép, tạm ứng, mua sắm theo nội quy và chỉ ra cấp duyệt.', when: 'Trước khi trình ký một đơn.', render: p => <RequestApproval docs={p.docs} /> },
    { id: 'faq', title: 'Hỏi đáp chính sách', Icon: MessageCircleQuestion, what: 'Bộ câu hỏi thường gặp sinh từ nội quy, có trích dẫn.', when: 'Hội nhập nhân viên mới, đăng thông báo nội bộ.', render: p => <PolicyFaq docs={p.docs} /> },
  ] },
  legal_admin: { tagline: 'Dành cho pháp chế, văn thư, bộ phận một cửa', tools: [
    { id: 'contract', title: 'Rà soát hợp đồng', Icon: FileText, what: 'Kiểm nội dung chủ yếu theo Điều 398 BLDS 2015, chỉ ra điều khoản rủi ro.', when: 'Trước khi ký hoặc trình duyệt hợp đồng.', render: p => <ContractReview docs={p.docs} /> },
    { id: 'dossier', title: 'Hồ sơ thủ tục', Icon: FolderCheck, what: 'Danh mục giấy tờ cần nộp, đánh dấu đã có, các bước, thời hạn, lệ phí.', when: 'Chuẩn bị hoặc tiếp nhận hồ sơ.', render: p => <DossierChecklist docs={p.docs} /> },
    { id: 'compare', title: 'So sánh phiên bản', Icon: GitCompareArrows, what: 'Bản mới khác bản cũ ở Chương, Điều, Khoản nào: thêm, sửa, bỏ, giữ, di chuyển.', when: 'Có quy chế, quy định, hợp đồng bản mới thay bản cũ.', render: p => <CompareView key={`cmp-${p.workspaceId}`} docs={p.docs} workspaceId={p.workspaceId} initial={p.pair} /> },
    { id: 'validity', title: 'Hiệu lực văn bản', Icon: CalendarCheck, what: 'Số hiệu, ngày hiệu lực, văn bản đã bị thay thế trong kho.', when: 'Trước khi viện dẫn một văn bản.', render: p => <DocumentValidity docs={p.docs} /> },
  ] },
  software: { tagline: 'Dành cho phân tích nghiệp vụ, kiến trúc, kiểm thử phần mềm', tools: [
    { id: 'criteria', title: 'Rà soát theo tiêu chí', Icon: Waypoints, what: 'Đối chiếu yêu cầu có mã, tiêu chí OWASP ASVS hoặc danh mục tự nhập.', when: 'Kiểm thiết kế đã đáp ứng đặc tả chưa.', render: p => <SoftwareCriteria {...p} /> },
    { id: 'req_quality', title: 'Chất lượng yêu cầu', Icon: SpellCheck, what: 'Tìm yêu cầu viết mơ hồ, thiếu số đo, gộp ý (ISO/IEC/IEEE 29148).', when: 'Rà đặc tả trước khi chốt.', render: p => <ReqQualityView key={`rq-${p.workspaceId}`} workspaceId={p.workspaceId} docs={p.docs} /> },
    { id: 'design', title: 'Gói thiết kế', Icon: PencilRuler, what: 'Từ một yêu cầu ra thiết kế CSDL, API, bảo mật (SQL, OpenAPI nháp).', when: 'Bắt đầu thiết kế một tính năng.', render: p => <DesignView key={`ds-${p.workspaceId}`} workspaceId={p.workspaceId} docs={p.docs} /> },
  ] },
  general: { tagline: 'Dùng được với mọi loại quy định, quy trình', tools: [
    { id: 'procedure', title: 'Quy trình từng bước', Icon: ListOrdered, what: 'Các bước, ai làm, thời hạn, hồ sơ cần có, mỗi mục có trích dẫn.', when: 'Cần biết một việc phải làm theo thứ tự nào.', render: p => <ProcedureView docs={p.docs} example={GENERAL_EXAMPLE} /> },
    { id: 'conditions', title: 'Kiểm tra điều kiện', Icon: Scale, what: 'Một trường hợp có đủ điều kiện theo quy định không, từng điều kiện có căn cứ.', when: 'Trả lời câu hỏi "trường hợp này có được không?".', render: p => <ConditionCheckView docs={p.docs} example={GENERAL_EXAMPLE} /> },
    { id: 'criteria', title: 'Rà soát theo tiêu chí', Icon: ListChecks, what: 'Kiểm tài liệu theo danh mục tiêu chí của bạn.', when: 'Kiểm tài liệu có đủ các mục bắt buộc.', render: p => <ChecklistView key={`cr-${p.workspaceId}`} mode="criteria" workspaceId={p.workspaceId} docs={p.docs} /> },
  ] },
};

// Bốn nhóm theo KẾT QUẢ người dùng cần, mỗi nhóm bốn kỹ năng (30/11). Khóa "<bộ>:<id>" giữ nguyên id và deep link cũ (oq-open-tool { pack, id }).
const GROUPS: { id: string; label: string; from: string; hue: string }[] = [
  { id: 'ask', label: 'Hỏi quy định', from: 'Từ nội quy, quy chế', hue: 'blue' },
  { id: 'judge', label: 'Xét và tính', from: 'Theo điều kiện, ngưỡng', hue: 'green' },
  { id: 'review', label: 'Soát văn bản', from: 'Hợp đồng, phiên bản', hue: 'pink' },
  { id: 'make', label: 'Tạo nội dung', from: 'Từ tài liệu có sẵn', hue: 'amber' },
];
// nhóm, tài liệu cần, phần do mã tính / do AI, mô tả ngắn. Thứ tự ở đây là thứ tự hiện.
const META: Record<string, { group: string; needs: string; how: string; short: string }> = {
  'education:lookup': { group: 'ask', needs: 'Quy chế chia theo Điều', how: 'Mã tìm Điều, AI tóm câu trả lời', short: 'Đúng Điều, Khoản, nguyên văn' },
  'general:procedure': { group: 'ask', needs: 'Quy định có quy trình', how: 'AI trích bước, mã kiểm căn cứ', short: 'Các bước, ai làm, thời hạn' },
  'legal_admin:dossier': { group: 'ask', needs: 'Văn bản hướng dẫn thủ tục', how: 'AI trích giấy tờ, bước, lệ phí', short: 'Giấy tờ cần nộp, còn thiếu gì' },
  'business_hr:approval': { group: 'ask', needs: 'Nội quy có cấp duyệt', how: 'AI đọc, mã chọn cấp duyệt theo ngưỡng', short: 'Đơn này hợp lệ không, ai ký' },
  'general:conditions': { group: 'judge', needs: 'Quy định', how: 'AI trích điều kiện, mã so con số', short: 'Một trường hợp có đủ điều kiện' },
  'education:roster': { group: 'judge', needs: 'Quy chế có ngưỡng', how: 'AI trích ngưỡng, mã chấm từng dòng', short: 'Chấm cả bảng Excel theo ngưỡng' },
  'general:criteria': { group: 'judge', needs: 'Tài liệu', how: 'AI đối chiếu từng tiêu chí, có trích dẫn', short: 'Tài liệu đủ mục bắt buộc chưa' },
  'business_hr:pay': { group: 'judge', needs: 'Nội quy có hệ số', how: 'AI trích hệ số, mã tính tiền và ngày', short: 'Ngày phép, tiền làm thêm giờ' },
  'legal_admin:contract': { group: 'review', needs: 'Hợp đồng', how: 'Luật cố định + AI nhận định rủi ro', short: 'Điều khoản rủi ro, còn thiếu' },
  'legal_admin:compare': { group: 'review', needs: 'Hai phiên bản', how: 'Mã tính toàn bộ', short: 'Bản mới thêm, sửa, bỏ gì' },
  'legal_admin:validity': { group: 'review', needs: 'Văn bản có số hiệu', how: 'Mã tính toàn bộ', short: 'Còn hiệu lực hay bị thay thế' },
  'software:criteria': { group: 'review', needs: 'Đặc tả phần mềm', how: 'AI đối chiếu, mã kiểm mã yêu cầu', short: 'Thiết kế đã đáp ứng yêu cầu chưa' },
  'business_hr:faq': { group: 'make', needs: 'Nội quy, chính sách', how: 'AI viết, mã chặn số liệu bịa', short: 'Bộ hỏi đáp có trích dẫn' },
  'education:quiz': { group: 'make', needs: 'Bài giảng', how: 'AI viết câu hỏi, mã kiểm đáp án có trong tài liệu', short: 'Trắc nghiệm có đáp án, nguồn' },
  'software:design': { group: 'make', needs: 'Đặc tả phần mềm', how: 'AI viết bản nháp thiết kế', short: 'Nháp CSDL, API, bảo mật' },
  'software:req_quality': { group: 'make', needs: 'Đặc tả phần mềm', how: 'Luật ISO 29148 + AI gợi ý viết lại', short: 'Tìm câu mơ hồ và viết lại' },
};
// kỹ năng gọi được ngay trong ô chat (bộ định tuyến chọn hoặc gõ "/")
const IN_CHAT: Record<string, string> = { procedure: 'procedure', conditions: 'conditions', quiz: 'quiz', validity: 'validity', contract: 'contract_review', compare: 'compare', approval: 'approver', lookup: 'lookup', faq: 'faq' };
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
type Entry = Tool & { pack: string };
const keyOf = (t: { pack: string; id: string }) => `${t.pack}:${t.id}`;
const groupOf = (t: { pack: string; id: string }) => META[keyOf(t)]?.group ?? 'ask';
// hai bản "Rà soát theo tiêu chí" (dùng chung / phần mềm) là hai kỹ năng khác nhau: giữ cả hai, khóa theo bộ:id
const ALL: Entry[] = Object.keys(META).map(k => {
  const [pack, id] = k.split(':');
  return { ...TOOLS[pack].tools.find(t => t.id === id)!, title: SKILL_NAME[k], pack };
});
const need = (t: Entry) => (t.id === 'compare' ? 2 : 1);

/** Hai tệp cùng tên, chỉ khác năm: gần như chắc là hai phiên bản. Cũ trước, mới sau. */
function pairOf(docs: Doc[]): Doc[] {
  const stem = (d: Doc) => fold(d.source_file).replace(/(19|20)\d\d/g, '#');
  const one = docs.find((d, i) => stem(d).includes('#') && docs.slice(i + 1).some(e => stem(e) === stem(d) && e.source_file !== d.source_file));
  return one ? docs.filter(d => stem(d) === stem(one)).sort((a, b) => a.source_file.localeCompare(b.source_file)).slice(0, 2) : [];
}

type Found = { text: string; key: string | null };
export const ToolkitView: React.FC<{ pack?: string | null; initialTool?: { pack: string; id: string; seed?: string; key?: number } | null; onAsk: (text: string) => void; onOpenReport: (r: SavedReport) => void; onGo: (tab: 'library') => void } & Props> = ({ docs, workspaceId, initialTool, onAsk, onGo, onOpenReport }) => {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState<Found | null>(null);
  const [error, setError] = useState('');
  const [seen, setSeen] = useState('');
  const [open, setOpen] = useState<{ pack: string; id: string } | null>(null);
  const [only, setOnly] = useState<Doc[] | null>(null); // tài liệu chọn sẵn khi mở từ gợi ý
  const ask = React.useRef(0);
  const [recent, setRecent] = useState<SavedReport[]>([]);
  React.useEffect(() => { if (!open && canSaveReports()) listAllReports().then(l => setRecent([...l].sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? '')))).catch(() => undefined); }, [open]);
  // đổi đích ngay trong lượt vẽ: làm ở effect thì kỹ năng dựng hai lần, lần đầu ăn mất bản lưu đang chờ mở
  const [target, setTarget] = useState<typeof initialTool>(null);
  if (initialTool && initialTool !== target) { setTarget(initialTool); setSkillSeed(initialTool.seed ?? ''); setOnly(null); setOpen(initialTool); }
  const fits = React.useMemo(() => Object.fromEntries(ALL.map(t => { const want = FITS[keyOf(t)] ?? []; return [keyOf(t), docs.filter(d => want[0] === 'any' || want.includes(d.doc_type ?? ''))]; })), [docs]);
  const tool = open ? ALL.find(t => t.pack === open.pack && t.id === open.id) : undefined;
  const start = (key: string, opts: { seed?: string; docs?: Doc[] } = {}) => {
    const [pack, id] = key.split(':');
    setSkillSeed(opts.seed ?? ''); setOnly(opts.docs ?? null); setOpen({ pack, id });
  };
  const find = async (raw: string) => {
    const v = raw.trim();
    if (v.length < 3) return;
    const seq = ++ask.current;
    setText(v); setBusy(true); setError(''); setFound(null);
    try { const r = await suggestSkill(v); if (seq === ask.current) setFound({ text: v, key: r.key }); }
    catch (e: any) { if (seq === ask.current) setError(e.message); } finally { if (seq === ask.current) setBusy(false); }
  };

  if (tool && open) {
    const g = GROUPS.find(x => x.id === groupOf(tool))!, siblings = ALL.filter(t => groupOf(t) === g.id);
    // chỉ chọn sẵn tài liệu hợp với kỹ năng; không có thì để cả kho cho người dùng tự chọn
    const fit = fits[keyOf(tool)], named = skillSeed() ? namedDoc(skillSeed(), fit) : undefined, mine = only ?? (named ? [named] : undefined) ?? (fit.length >= need(tool) ? fit : docs);
    // ba kỹ năng này cần cả kho (chọn tệp từ danh sách truyền vào, hoặc đối chiếu đặc tả với tài liệu thiết kế): tệp hợp lên đầu, vẫn giữ phần còn lại
    const use = tool.id === 'contract' || tool.id === 'compare' || keyOf(tool) === 'software:criteria' ? [...mine, ...docs.filter(d => !mine.includes(d))] : mine;
    const pair = tool.id === 'compare' && only?.length === 2 ? { old: String(only[0].id), new: String(only[1].id) } : null;
    return (
      <div className={`tk is-${open.pack}`}>
        <div className="tk-crumb sk-crumb">
          <button type="button" className="sk-backbtn" onClick={() => setOpen(null)} aria-label="Danh mục kỹ năng" title="Danh mục kỹ năng"><ArrowLeft size={18} /></button>
          <span className="lx-tile" style={hue(g.hue)} aria-hidden="true"><tool.Icon size={17} /></span><span className="sk-where"><small>{g.label}</small><b>{SKILL_NAME[keyOf(tool)]}</b></span>
          {siblings.length > 1 && <nav className="tk-switch" aria-label="Chuyển kỹ năng cùng nhóm">{siblings.map(t => { const on = t === tool;
            return <button key={keyOf(t)} className={on ? 'is-on' : ''} aria-current={on ? 'page' : undefined} onClick={() => start(keyOf(t))}>{SKILL_NAME[keyOf(t)]}</button>; })}</nav>}
        </div>
        <SkillKey.Provider value={keyOf(tool)} key={`${keyOf(tool)}-${target?.key ?? 0}`}>{tool.render({ docs: use, workspaceId, pair })}</SkillKey.Provider>
      </div>
    );
  }

  // bản lưu gần nhất của kỹ năng đang xem: báo cáo có loại riêng thì theo loại, còn lại theo khóa kỹ năng
  const lastOf = (t: Entry) => recent.find(r => r.kind === 'skill' ? r.tool === keyOf(t) : r.kind === 'compare' ? keyOf(t) === 'legal_admin:compare' : REPORT_TOOL[r.kind] && `${REPORT_TOOL[r.kind].pack}:${REPORT_TOOL[r.kind].id}` === keyOf(t));
  const hit = found?.key ? ALL.find(t => keyOf(t) === found.key) : undefined;
  const cur = hit ?? ALL.find(t => keyOf(t) === seen) ?? ALL.find(t => fits[keyOf(t)].length >= need(t)) ?? ALL[0];
  const curMeta = META[keyOf(cur)], pairDocs = cur.id === 'compare' ? pairOf(docs) : [];
  const last = lastOf(cur);
  const curDocs = pairDocs.length ? pairDocs : fits[keyOf(cur)], ready = curDocs.length >= need(cur);
  const begin = (t: Entry) => start(keyOf(t), { seed: hit === t ? found!.text : '', docs: t.id === 'compare' && pairOf(docs).length ? pairOf(docs) : undefined });
  // màn hình hẹp không có cột xem trước: bấm là mở luôn
  const pick = (t: Entry) => { if (window.matchMedia('(max-width: 1023px)').matches) start(keyOf(t)); else { setFound(null); setSeen(keyOf(t)); } };
  return (
    <main className="pg tk sk">
      <div className={`sk-2${hit ? ' has-hit' : ''}`}>
        <h1 className="sr">Kỹ năng</h1>
        <div className="sk-top">
          <form className="sk-find" onSubmit={e => { e.preventDefault(); void find(text); }}>
            <button type="submit" disabled={busy || text.trim().length < 3} aria-label="Tìm kỹ năng">{busy ? <i className="spin" /> : <Search size={18} />}</button>
            <input value={text} onChange={e => { setText(e.target.value); setFound(null); setError(''); }} maxLength={400} placeholder="Nói việc cần làm, ví dụ: nghỉ 4 ngày thì trình ai?" aria-label="Việc bạn cần làm" />
            {text && <button type="button" className="sk-x" aria-label="Xóa câu vừa nhập" onClick={() => { setText(''); setFound(null); setError(''); }}><X size={17} /></button>}
          </form>
          <div aria-live="polite">
            {error && <p className="sk-msg">{error}<button type="button" onClick={() => void find(text)}>Thử lại</button></p>}
            {found && !hit && <p className="sk-msg">Chưa có kỹ năng riêng cho việc này.<button type="button" onClick={() => onAsk(found.text)}>Hỏi trong chat</button></p>}
            {hit && <p className="sr">Kỹ năng phù hợp: {hit.title}</p>}
          </div>
        </div>

        <div className="sk-shelves">{GROUPS.map(g => <section key={g.id} className="sk-shelf" aria-label={g.label}>
          <h2>{g.label}<small>{g.from}</small></h2>
          <ul className="tk-ways">{ALL.filter(t => groupOf(t) === g.id).map(t => { const ok = fits[keyOf(t)].length >= need(t); return <li key={keyOf(t)}>
            <button type="button" className={ok ? undefined : 'is-need'} aria-pressed={t === cur} title={ok ? META[keyOf(t)].short : `Kho chưa có: ${META[keyOf(t)].needs}`} onClick={() => pick(t)} onDoubleClick={() => begin(t)}>
              <span className="lx-tile" style={hue(g.hue)} aria-hidden="true"><t.Icon size={28} strokeWidth={1.8} /></span><b>{SKILL_NAME[keyOf(t)]}</b></button></li>; })}</ul>
        </section>)}</div>

        <aside className="sk-side" aria-label={`Xem trước: ${SKILL_NAME[keyOf(cur)]}`}>
          <div className="sk-pre" key={keyOf(cur)}><Specimen id={keyOf(cur)} /></div>
          <h2>{SKILL_NAME[keyOf(cur)]}</h2><p>{cur.what}</p>
          <dl>
            <div><dt>{ready ? 'Tài liệu trong kho' : 'Cần có'}</dt><dd>{ready ? <ul>{curDocs.slice(0, 2).map(d => <li key={String(d.id)} title={d.source_file}><FileIcon name={d.source_file} size={18} /><span>{titleOf(d.source_file)}</span></li>)}{curDocs.length > 2 && <li className="is-more">và {curDocs.length - 2} tài liệu khác</li>}</ul>
              : <>{curMeta.needs}<button type="button" className="sk-add" onClick={() => onGo('library')}>Thêm tài liệu</button></>}</dd></div>
            <div><dt>Cách làm</dt><dd>{curMeta.how}</dd></div>
            <div><dt>Nhận được</dt><dd>{curMeta.short}</dd></div>
            {last && <div><dt>Lần gần nhất</dt><dd><button type="button" className="sk-last" title={last.title} onClick={() => onOpenReport(last)}><span>{last.title}</span><small>{new Date(last.updated_at ?? last.created_at).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}</small></button></dd></div>}
          </dl>
          <div className="sk-acts"><button type="button" className="sk-go" onClick={() => begin(cur)}>Bắt đầu</button>
            {hit && IN_CHAT[hit.id] && <button type="button" className="sk-chat" onClick={() => onAsk(found!.text)}>Hỏi trong chat</button>}</div>
        </aside>
      </div>
    </main>
  );
};
