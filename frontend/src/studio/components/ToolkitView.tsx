// Trang "Bộ công cụ <ngành>": mỗi ngành có bộ công cụ riêng theo nghiệp vụ của ngành đó (thẻ công cụ -> mở công cụ).
// Công cụ dùng chung (Hồ sơ tài liệu, Kiểm tra mâu thuẫn) nằm ở thanh bên, không lặp lại ở đây.
import React, { useState } from 'react';
import {
  ArrowLeft, ArrowRight, BookOpenText, Calculator, FileSignature, FileText, FolderCheck, GraduationCap, ListChecks, ListOrdered,
  MessageCircleQuestion, PencilRuler, Scale, SpellCheck, Users, GitCompareArrows,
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
import { Doc } from './analysis/shared';
import { suggestSkill } from '../services/api';
import { setSkillSeed } from '../utils/skillSeed';
import { pendingKind } from '../utils/pendingReport';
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

const GENERAL_EXAMPLE = { question: 'Trường hợp này có đáp ứng điều kiện trong quy định không?', case: 'Mô tả các dữ kiện của trường hợp, kèm con số nếu có.', topic: 'Quy trình phê duyệt đề xuất' };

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
    { id: 'validity', title: 'Hiệu lực văn bản', Icon: Scale, what: 'Số hiệu, ngày hiệu lực, văn bản đã bị thay thế trong kho.', when: 'Trước khi viện dẫn một văn bản.', render: p => <DocumentValidity docs={p.docs} /> },
  ] },
  software: { tagline: 'Dành cho phân tích nghiệp vụ, kiến trúc, kiểm thử phần mềm', tools: [
    { id: 'criteria', title: 'Rà soát theo tiêu chí', Icon: ListChecks, what: 'Đối chiếu yêu cầu có mã, tiêu chí OWASP ASVS hoặc danh mục tự nhập.', when: 'Kiểm thiết kế đã đáp ứng đặc tả chưa.', render: p => <SoftwareCriteria {...p} /> },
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
const GROUPS: { id: string; label: string; hue: string; Icon: typeof Scale }[] = [
  { id: 'ask', label: 'Hỏi quy định', hue: 'blue', Icon: BookOpenText },
  { id: 'judge', label: 'Xét và tính', hue: 'green', Icon: Scale },
  { id: 'review', label: 'Soát văn bản', hue: 'pink', Icon: FileText },
  { id: 'make', label: 'Tạo nội dung', hue: 'amber', Icon: PencilRuler },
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
const TITLE_OVERRIDE: Record<string, string> = { 'software:criteria': 'Truy vết yêu cầu và bảo mật', 'general:criteria': 'Rà soát theo tiêu chí' };
// kỹ năng gọi được ngay trong ô chat (bộ định tuyến chọn hoặc gõ "/")
const IN_CHAT: Record<string, string> = { procedure: 'procedure', conditions: 'conditions', quiz: 'quiz', validity: 'validity', contract: 'contract_review', compare: 'compare', approval: 'approver', lookup: 'lookup', faq: 'faq' };
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
// loại tài liệu mỗi kỹ năng dùng được (khóa DOC_TYPES); 'any' = loại nào cũng được
const RULES = ['regulation', 'internal_rules', 'internal_policy', 'legal_doc'];
const FITS: Record<string, string[]> = {
  'education:lookup': RULES, 'general:conditions': RULES, 'education:roster': RULES, 'general:criteria': ['any'], 'general:procedure': RULES, 'business_hr:approval': ['internal_rules', 'internal_policy'],
  'legal_admin:dossier': RULES, 'legal_admin:compare': [...RULES, 'contract'], 'legal_admin:validity': ['legal_doc', 'regulation'], 'legal_admin:contract': ['contract'],
  'software:criteria': ['software_spec'], 'software:req_quality': ['software_spec'], 'software:design': ['software_spec'], 'business_hr:pay': ['internal_rules', 'internal_policy'], 'education:quiz': ['lecture'], 'business_hr:faq': ['internal_rules', 'internal_policy'],
};
type Entry = Tool & { pack: string };
const keyOf = (t: { pack: string; id: string }) => `${t.pack}:${t.id}`;
const groupOf = (t: { pack: string; id: string }) => META[keyOf(t)]?.group ?? 'ask';
// hai bản "Rà soát theo tiêu chí" (dùng chung / phần mềm) là hai kỹ năng khác nhau: giữ cả hai, khóa theo bộ:id
const ALL: Entry[] = Object.keys(META).map(k => {
  const [pack, id] = k.split(':');
  return { ...TOOLS[pack].tools.find(t => t.id === id)!, title: TITLE_OVERRIDE[k] ?? TOOLS[pack].tools.find(t => t.id === id)!.title, pack };
});
const need = (t: Entry) => (t.id === 'compare' ? 2 : 1);
const EXAMPLES = ['Nghỉ 4 ngày thì trình ai?', 'Hợp đồng này có gì bất lợi?', 'Hai bản quy chế khác nhau chỗ nào?', 'Ra đề trắc nghiệm từ bài giảng'];

/** Gợi ý rút từ chính tài liệu trong kho: mỗi loại tài liệu một việc làm được ngay. */
type Idea = { key: string; label: string; docs: Doc[] };
function ideasFor(docs: Doc[]): Idea[] {
  const of = (...types: string[]) => docs.filter(d => types.includes(d.doc_type ?? ''));
  const out: Idea[] = [];
  const add = (key: string, label: string, list: Doc[]) => { if (list.length) out.push({ key, label, docs: list }); };
  add('legal_admin:contract', 'Soát điều khoản rủi ro', of('contract').slice(0, 1));
  // hai tệp cùng tên, chỉ khác năm: gần như chắc là hai phiên bản
  const stem = (d: Doc) => fold(d.source_file).replace(/(19|20)\d\d/g, '#');
  const pair = docs.find((d, i) => stem(d).includes('#') && docs.slice(i + 1).some(e => stem(e) === stem(d) && e.source_file !== d.source_file));
  if (pair) add('legal_admin:compare', 'Xem bản mới đổi gì', docs.filter(d => stem(d) === stem(pair)).sort((a, b) => a.source_file.localeCompare(b.source_file)).slice(0, 2));
  add('education:quiz', 'Tạo câu hỏi ôn tập', of('lecture').slice(0, 1));
  add('software:req_quality', 'Tìm yêu cầu viết mơ hồ', of('software_spec').slice(0, 1));
  add('business_hr:faq', 'Soạn bộ hỏi đáp nội quy', of('internal_rules', 'internal_policy').slice(0, 1));
  add('education:lookup', 'Tra cứu theo Điều', of('regulation', 'legal_doc').slice(0, 1));
  add('general:conditions', 'Xét một trường hợp', of(...RULES).slice(0, 1));
  add('general:criteria', 'Soát theo tiêu chí', docs.slice(0, 1));
  return out.slice(0, 4);
}

type Found = { text: string; key: string | null };
export const ToolkitView: React.FC<{ pack?: string | null; initialTool?: { pack: string; id: string } | null; onAsk: (text: string) => void; onGo: (tab: 'library') => void } & Props> = ({ docs, workspaceId, initialTool, onAsk, onGo }) => {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState<Found | null>(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState<{ pack: string; id: string } | null>(initialTool ?? null);
  const [only, setOnly] = useState<Doc[] | null>(null); // tài liệu chọn sẵn khi mở từ gợi ý
  const ask = React.useRef(0);
  React.useEffect(() => { if (initialTool) { setSkillSeed(''); setOnly(null); setOpen(initialTool); } }, [initialTool?.pack, initialTool?.id]);
  const fits = React.useMemo(() => Object.fromEntries(ALL.map(t => { const want = FITS[keyOf(t)] ?? []; return [keyOf(t), docs.filter(d => want[0] === 'any' || want.includes(d.doc_type ?? ''))]; })), [docs]);
  const ideas = React.useMemo(() => ideasFor(docs), [docs]);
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
    const fit = fits[keyOf(tool)], mine = only ?? (fit.length >= need(tool) ? fit : docs);
    // hai kỹ năng này chọn tệp từ chính danh sách truyền vào: đưa tệp hợp lên đầu, vẫn giữ cả kho (loại tự nhận có thể sai)
    const use = tool.id === 'contract' || tool.id === 'compare' ? [...mine, ...docs.filter(d => !mine.includes(d))] : mine;
    const pair = tool.id === 'compare' && only?.length === 2 ? { old: String(only[0].id), new: String(only[1].id) } : null;
    return (
      <div className={`tk is-${open.pack}`}>
        <div className="tk-crumb sk-crumb">
          <button type="button" className="sk-backbtn" onClick={() => setOpen(null)} aria-label="Danh mục kỹ năng" title="Danh mục kỹ năng"><ArrowLeft size={18} /></button>
          <span className="lx-tile" style={hue(g.hue)} aria-hidden="true"><tool.Icon size={17} /></span><span className="sk-where"><small>{g.label}</small><b>{tool.title}</b></span>
          {siblings.length > 1 && <nav className="tk-switch" aria-label="Chuyển kỹ năng cùng nhóm">{siblings.map(t => { const on = t === tool;
            return <button key={keyOf(t)} className={on ? 'is-on' : ''} aria-current={on ? 'page' : undefined} onClick={() => start(keyOf(t))}>{t.title}</button>; })}</nav>}
        </div>
        <React.Fragment key={keyOf(tool)}>{tool.render({ docs: use, workspaceId, pair })}</React.Fragment>
      </div>
    );
  }

  const hit = found?.key ? ALL.find(t => keyOf(t) === found.key) : undefined;
  const hitDocs = hit ? fits[keyOf(hit)] : [];
  return (
    <main className="pg tk sk">
      <div className="sk-wrap">
        <h1 className="sk-h">Kỹ năng</h1>
        <section className={`sk-hero${hit ? ' has-hit' : ''}`} aria-label="Nói việc cần làm">
          <div className="sk-talk">
            <h2>Nói việc bạn cần làm</h2>
            <p>C27 chọn kỹ năng và tài liệu phù hợp trong kho của bạn.</p>
            <form onSubmit={e => { e.preventDefault(); void find(text); }}>
              <input value={text} onChange={e => { setText(e.target.value); setFound(null); setError(''); }} maxLength={400} placeholder="Ví dụ: nghỉ 4 ngày thì trình ai?" aria-label="Việc bạn cần làm" />
              <button type="submit" disabled={busy || text.trim().length < 3} aria-label="Tìm kỹ năng">{busy ? <i className="spin" /> : <ArrowRight size={20} />}</button>
            </form>
            {!found && !error && <div className="sk-eg" role="group" aria-label="Ví dụ">{EXAMPLES.map(x => <button key={x} type="button" disabled={busy} onClick={() => void find(x)}>{x}</button>)}</div>}
            <div aria-live="polite">
              {error && <p className="sk-msg">{error} <button type="button" onClick={() => void find(text)}>Thử lại</button></p>}
              {found && !hit && <div className="sk-hit"><b>Chưa có kỹ năng riêng cho việc này</b><p>Ô chat trả lời được từ tài liệu trong kho.</p>
                <div className="sk-acts"><button type="button" className="sk-go" onClick={() => onAsk(found.text)}>Hỏi trong chat<MessageCircleQuestion size={17} /></button></div></div>}
              {hit && <div className="sk-hit"><b>{hit.title}</b><p>{hit.what}</p>
                {hitDocs.length >= need(hit) ? <ul>{hitDocs.slice(0, 2).map(d => <li key={String(d.id)} title={d.source_file}><FileIcon name={d.source_file} size={18} /><span>{titleOf(d.source_file)}</span></li>)}{hitDocs.length > 2 && <li className="is-more">+{hitDocs.length - 2}</li>}</ul>
                  : <p className="sk-need">Kho chưa có: {META[keyOf(hit)].needs.toLowerCase()}. <button type="button" onClick={() => onGo('library')}>Thêm tài liệu</button></p>}
                <div className="sk-acts"><button type="button" className="sk-go" onClick={() => start(keyOf(hit), { seed: found!.text })}>Bắt đầu<ArrowRight size={17} /></button>
                  {IN_CHAT[hit.id] && <button type="button" className="sk-chat" onClick={() => onAsk(found!.text)}>Hỏi trong chat</button>}</div></div>}
            </div>
          </div>
          <div className="sk-scene" key={hit ? keyOf(hit) : 'x'} aria-hidden="true"><span className="sk-back" /><Specimen id={hit ? keyOf(hit) : 'general:conditions'} /></div>
        </section>

        <section className="sk-sec" aria-label="Làm được ngay với kho của bạn">
          <h2>Làm được ngay với kho của bạn</h2>
          {ideas.length ? <div className="sk-ideas" data-n={ideas.length}>{ideas.map(i => <button key={i.key} type="button" className="sk-idea" onClick={() => start(i.key, { docs: i.docs })}>
              <span className="sk-mini"><Specimen id={i.key} /></span>
              <span className="sk-idea-t"><b>{i.label}</b><small title={i.docs.map(d => d.source_file).join(', ')}><FileIcon name={i.docs[0].source_file} size={17} /><span>{titleOf(i.docs[0].source_file)}{i.docs.length > 1 ? ` và ${i.docs.length - 1} bản khác` : ''}</span></small></span></button>)}</div>
            : <div className="sk-none"><p>Thêm tài liệu, C27 sẽ gợi ý việc làm được với từng tệp.</p><button type="button" onClick={() => onGo('library')}>Thêm tài liệu</button></div>}
        </section>

        <section className="sk-sec" aria-label="Tất cả kỹ năng">
          <h2>Tất cả kỹ năng</h2>
          <div className="sk-all">{GROUPS.map(g => <section key={g.id} className="sk-col" aria-label={g.label}>
            <header><span className="lx-tile" style={hue(g.hue)} aria-hidden="true"><g.Icon size={18} /></span><h3>{g.label}</h3></header>
            <ul className="tk-ways">{ALL.filter(t => groupOf(t) === g.id).map(t => { const ok = fits[keyOf(t)].length >= need(t); return <li key={keyOf(t)}>
              <button type="button" onClick={() => start(keyOf(t))} title={`${t.what} ${META[keyOf(t)].how}.`}><b>{t.title}</b>{ok ? <small>{META[keyOf(t)].short}</small> : <small className="is-need">Cần {META[keyOf(t)].needs.charAt(0).toLowerCase() + META[keyOf(t)].needs.slice(1)}</small>}</button></li>; })}</ul>
          </section>)}</div>
        </section>
      </div>
    </main>
  );
};
