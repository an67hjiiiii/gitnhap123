// Trang "Bộ công cụ <ngành>": mỗi ngành có bộ công cụ riêng theo nghiệp vụ của ngành đó (thẻ công cụ -> mở công cụ).
// Công cụ dùng chung (Hồ sơ tài liệu, Kiểm tra mâu thuẫn) nằm ở thanh bên, không lặp lại ở đây.
import React, { useState } from 'react';
import {
  ArrowLeft, ArrowRight, BookOpenText, Calculator, FileSignature, FileText, FolderCheck, GraduationCap, ListChecks, ListOrdered,
  MessageCircleQuestion, PencilRuler, Scale, SpellCheck, Users, Search, GitCompareArrows,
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
import { pendingKind } from '../utils/pendingReport';
import { FileIcon } from './FileIcon';
import { hue, titleOf } from './library/LibraryParts';
import { Specimen } from './tools/Specimens';
import './casework.css';
import '../styles/library-2026.css';
import '../styles/skills-2026.css';
import '../styles/specimens-2026.css';

type Props = { docs: Doc[]; workspaceId: number | string };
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
    { id: 'compare', title: 'So sánh phiên bản', Icon: GitCompareArrows, what: 'Bản mới khác bản cũ ở Chương, Điều, Khoản nào: thêm, sửa, bỏ, giữ, di chuyển.', when: 'Có quy chế, quy định, hợp đồng bản mới thay bản cũ.', render: p => <CompareView key={`cmp-${p.workspaceId}`} docs={p.docs} workspaceId={p.workspaceId} /> },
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

// Danh mục kỹ năng theo nhóm nghiệp vụ (29/11, checklist Skills V1.1 mục 1): 6 nhóm + 2 tiện ích thay cho lọc theo ngành.
// Khóa "<bộ>:<id>" giữ nguyên id và deep link cũ (oq-open-tool { pack, id }).
const GROUPS: { id: string; label: string; desc: string }[] = [
  { id: 'G01', label: 'Tra cứu tri thức', desc: 'Đúng Điều, Khoản, có căn cứ' },
  { id: 'G02', label: 'Xét duyệt hồ sơ', desc: 'Một hồ sơ hoặc cả danh sách' },
  { id: 'G03', label: 'Quy trình và thủ tục', desc: 'Các bước, giấy tờ, cấp duyệt' },
  { id: 'G04', label: 'So sánh văn bản', desc: 'Khác ở đâu, còn hiệu lực không' },
  { id: 'G05', label: 'Rà soát hợp đồng', desc: 'Nội dung chủ yếu và điều khoản rủi ro' },
  { id: 'G06', label: 'Phân tích phần mềm', desc: 'Yêu cầu, truy vết, thiết kế' },
  { id: 'T01', label: 'Tính toán', desc: 'Phép năm, tiền làm thêm' },
  { id: 'T02', label: 'Tạo câu hỏi ôn tập', desc: 'Trắc nghiệm từ bài giảng' },
];
// nhóm, tài liệu cần, phần do mã tính / do AI (để người dùng biết kết quả nào kiểm lại được bằng tay)
const META: Record<string, { group: string; needs: string; how: string }> = {
  'education:lookup': { group: 'G01', needs: 'Quy chế, quy định có "Điều N"', how: 'Mã tìm Điều, AI tóm câu trả lời' },
  'general:conditions': { group: 'G02', needs: 'Quy định + mô tả trường hợp', how: 'AI trích điều kiện, mã so con số' },
  'education:roster': { group: 'G02', needs: 'Quy chế + bảng Excel danh sách', how: 'AI trích ngưỡng, mã chấm từng dòng' },
  'general:criteria': { group: 'G02', needs: 'Tài liệu + danh mục tiêu chí', how: 'AI đối chiếu từng tiêu chí, có trích dẫn' },
  'general:procedure': { group: 'G03', needs: 'Quy định có mô tả quy trình', how: 'AI trích bước, mã kiểm căn cứ' },
  'business_hr:approval': { group: 'G03', needs: 'Nội quy có cấp duyệt', how: 'AI đọc, mã chọn cấp duyệt theo ngưỡng' },
  'legal_admin:dossier': { group: 'G03', needs: 'Văn bản hướng dẫn thủ tục', how: 'AI trích giấy tờ, bước, lệ phí' },
  'legal_admin:compare': { group: 'G04', needs: 'Hai phiên bản của một văn bản', how: 'Mã tính toàn bộ' },
  'legal_admin:validity': { group: 'G04', needs: 'Văn bản quy phạm có số hiệu', how: 'Mã tính toàn bộ' },
  'legal_admin:contract': { group: 'G05', needs: 'Hợp đồng', how: 'Luật cố định + AI nhận định rủi ro' },
  'software:criteria': { group: 'G06', needs: 'Đặc tả có mã yêu cầu, thiết kế', how: 'AI đối chiếu, mã kiểm mã yêu cầu' },
  'software:req_quality': { group: 'G06', needs: 'Đặc tả yêu cầu', how: 'Luật ISO 29148 + AI gợi ý viết lại' },
  'software:design': { group: 'G06', needs: 'Một yêu cầu + tài liệu kỹ thuật', how: 'AI viết bản nháp thiết kế' },
  'business_hr:pay': { group: 'T01', needs: 'Nội quy có hệ số phép, làm thêm', how: 'AI trích hệ số, mã tính tiền và ngày' },
  'education:quiz': { group: 'T02', needs: 'Bài giảng, giáo trình', how: 'AI viết câu hỏi, mã kiểm đáp án có trong tài liệu' },
  'business_hr:faq': { group: 'G01', needs: 'Nội quy, chính sách', how: 'AI viết, mã chặn số liệu bịa' },
};
const TITLE_OVERRIDE: Record<string, string> = { 'software:criteria': 'Truy vết yêu cầu và bảo mật', 'general:criteria': 'Rà soát theo tiêu chí' };
// kỹ năng gọi được ngay trong ô chat (bộ định tuyến chọn hoặc gõ "/")
const IN_CHAT: Record<string, string> = { procedure: 'procedure', conditions: 'conditions', quiz: 'quiz', validity: 'validity', contract: 'contract_review', compare: 'compare', approval: 'approver', lookup: 'lookup', faq: 'faq' };
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
const HUES: Record<string, string> = { G01: 'blue', G02: 'green', G03: 'amber', G04: 'teal', G05: 'pink', G06: 'violet', T01: 'orange', T02: 'slate' };
// loại tài liệu mỗi kỹ năng dùng được (khóa DOC_TYPES); 'any' = loại nào cũng được
const RULES = ['regulation', 'internal_rules', 'internal_policy', 'legal_doc'];
const FITS: Record<string, string[]> = {
  'education:lookup': RULES, 'general:conditions': RULES, 'education:roster': RULES, 'general:criteria': ['any'], 'general:procedure': RULES, 'business_hr:approval': ['internal_rules', 'internal_policy'],
  'legal_admin:dossier': RULES, 'legal_admin:compare': [...RULES, 'contract'], 'legal_admin:validity': ['legal_doc', 'regulation'], 'legal_admin:contract': ['contract'],
  'software:criteria': ['software_spec'], 'software:req_quality': ['software_spec'], 'software:design': ['software_spec'], 'business_hr:pay': ['internal_rules', 'internal_policy'], 'education:quiz': ['lecture'], 'business_hr:faq': ['internal_rules', 'internal_policy'],
};
const LEFT = ['G01', 'G02', 'G04', 'G05']; // cột trái; còn lại cột phải
type Entry = Tool & { pack: string };
const keyOf = (t: { pack: string; id: string }) => `${t.pack}:${t.id}`;
const groupOf = (t: { pack: string; id: string }) => META[keyOf(t)]?.group ?? 'T01';
// hai bản "Rà soát theo tiêu chí" (dùng chung / phần mềm) là hai kỹ năng khác nhau: giữ cả hai, khóa theo bộ:id
const ALL: Entry[] = Object.entries(TOOLS).flatMap(([k, kit]) => kit.tools.map(t => ({ ...t, title: TITLE_OVERRIDE[`${k}:${t.id}`] ?? t.title, pack: k })));
const need = (t: Entry) => (t.id === 'compare' ? 2 : 1);
const go = (tab: string) => window.dispatchEvent(new CustomEvent('oq-go', { detail: tab }));

/** Sân khấu bên phải: tờ kết quả mẫu, cần gì, phần nào do mã hay AI làm, tài liệu hợp trong kho. */
const Stage: React.FC<{ tool: Entry; fit: Doc[]; onOpen: () => void }> = ({ tool, fit, onOpen }) => {
  const k = keyOf(tool), m = META[k];
  return <aside className="sk-stage" aria-label={`Xem trước: ${tool.title}`}>
    <div className="sk-scene" key={k}><span className="sk-back" aria-hidden="true" /><Specimen id={k} /><small>Kết quả mẫu</small></div>
    <div className="sk-info">
      <h2>{tool.title}</h2><p>{tool.what}</p>
      <dl><div><dt>Cần có</dt><dd>{m.needs}</dd></div><div><dt>Cách làm</dt><dd>{m.how}</dd></div></dl>
      <div className="sk-fit"><h3>{fit.length >= need(tool) ? 'Có sẵn trong kho' : fit.length ? 'Cần thêm một bản nữa' : 'Kho chưa có tài liệu hợp'}</h3>
        {fit.length > 0 ? <ul>{fit.slice(0, 2).map(d => <li key={String(d.id)} title={d.source_file}><FileIcon name={d.source_file} size={20} /><span>{titleOf(d.source_file)}</span></li>)}{fit.length > 2 && <li className="is-more">và {fit.length - 2} tài liệu khác</li>}</ul>
          : <button type="button" className="sk-add" onClick={() => go('library')}>Thêm tài liệu</button>}</div>
      <div className="sk-acts"><button type="button" className="sk-go" onClick={onOpen}>Mở kỹ năng<ArrowRight size={17} /></button>
        {IN_CHAT[tool.id] && <button type="button" className="sk-chat" title="Sang ô chat, gõ / để chọn kỹ năng" onClick={() => go('orchestration')}><MessageCircleQuestion size={17} />Trong chat</button>}</div>
    </div>
  </aside>;
};

export const ToolkitView: React.FC<{ pack?: string | null; initialTool?: { pack: string; id: string } | null } & Props> = ({ docs, workspaceId, initialTool }) => {
  const [q, setQ] = useState('');
  const [only, setOnly] = useState<'' | 'ready' | 'chat'>('');
  const [open, setOpen] = useState<{ pack: string; id: string } | null>(initialTool ?? null);
  const [seen, setSeen] = useState('');
  React.useEffect(() => { if (initialTool) setOpen(initialTool); }, [initialTool?.pack, initialTool?.id]);
  const fits = React.useMemo(() => Object.fromEntries(ALL.map(t => { const want = FITS[keyOf(t)] ?? []; return [keyOf(t), docs.filter(d => want[0] === 'any' || want.includes(d.doc_type ?? ''))]; })), [docs]);
  const ready = (t: Entry) => fits[keyOf(t)].length >= need(t);
  const tool = open ? ALL.find(t => t.pack === open.pack && t.id === open.id) : undefined;

  if (tool && open) {
    const g = GROUPS.find(x => x.id === groupOf(tool))!, siblings = ALL.filter(t => groupOf(t) === g.id);
    return (
      <div className={`tk is-${open.pack}`}>
        <div className="tk-crumb sk-crumb">
          <button type="button" className="sk-backbtn" onClick={() => setOpen(null)} aria-label="Danh mục kỹ năng" title="Danh mục kỹ năng"><ArrowLeft size={18} /></button>
          <span className="lx-tile" style={hue(HUES[g.id])} aria-hidden="true"><tool.Icon size={17} /></span><span className="sk-where"><small>{g.label}</small><b>{tool.title}</b></span>
          {siblings.length > 1 && <nav className="tk-switch" aria-label="Chuyển kỹ năng cùng nhóm">{siblings.map(t => { const on = t === tool;
            return <button key={keyOf(t)} className={on ? 'is-on' : ''} aria-current={on ? 'page' : undefined} onClick={() => setOpen({ pack: t.pack, id: t.id })}>{t.title}</button>; })}</nav>}
        </div>
        {tool.render({ docs, workspaceId })}
      </div>
    );
  }

  const k = fold(q.trim());
  // gõ tên kỹ năng cũ thì thẻ nhóm còn đúng kỹ năng đó, bấm là mở thẳng
  const cards = GROUPS.map(g => {
    const tools = ALL.filter(t => groupOf(t) === g.id && (only === 'ready' ? ready(t) : only !== 'chat' || IN_CHAT[t.id]));
    const hit = !k || fold(`${g.label} ${g.desc}`).includes(k) ? tools
      : tools.filter(t => fold(`${t.title} ${t.what} ${t.when} ${META[keyOf(t)]?.needs ?? ''}`).includes(k));
    return { ...g, tools: hit };
  }).filter(g => g.tools.length);
  const shown = cards.flatMap(g => g.tools);
  const cur = shown.find(t => keyOf(t) === seen) ?? shown.find(ready) ?? shown[0];
  const pill = (id: typeof only, label: string, n: number) => <button type="button" className="sk-pill" aria-pressed={only === id} onClick={() => setOnly(id)}>{label}<em>{n}</em></button>;
  return (
    <main className="pg tk sk">
      <div className="sk-2">
        <div className="sk-main">
          <h1 className="sr">Kỹ năng theo nghiệp vụ</h1>
          <label className="sk-find"><span aria-hidden="true"><Search size={18} /></span><input value={q} onChange={e => setQ(e.target.value)} placeholder="Bạn cần làm việc gì?" aria-label="Tìm kỹ năng" /></label>
          <div className="sk-bar"><h2>Nghiệp vụ</h2><span role="group" aria-label="Lọc kỹ năng">{pill('', 'Tất cả', ALL.length)}{pill('ready', 'Có sẵn tài liệu', ALL.filter(ready).length)}{pill('chat', 'Trong chat', ALL.filter(t => IN_CHAT[t.id]).length)}</span></div>
          {cards.length === 0 && <div className="sk-none"><p>{q ? `Không có kỹ năng nào khớp “${q}”.` : 'Chưa có kỹ năng nào hợp với tài liệu trong kho.'}</p><button type="button" className="sk-pill" onClick={() => { setQ(''); setOnly(''); }}>Hiện tất cả</button></div>}
          <div className="sk-grid">{[0, 1].map(side => <div className="sk-col" key={side}>{cards.filter(g => LEFT.includes(g.id) === !side).map(g => { const Icon = g.tools[0].Icon; return (
            <section key={g.id} className={`tk-card2 sk-card${cur && groupOf(cur) === g.id ? ' is-cur' : ''}`} aria-label={g.label}>
              <header><span className="lx-tile" style={hue(HUES[g.id])} aria-hidden="true"><Icon size={18} /></span><span><h3>{g.label}</h3><small>{g.desc}</small></span></header>
              <ul className="tk-ways">{g.tools.map(t => { const id = keyOf(t); return <li key={id}>
                <button type="button" className={cur === t ? 'is-cur' : ''} onMouseEnter={() => setSeen(id)} onFocus={() => setSeen(id)} onClick={() => setOpen({ pack: t.pack, id: t.id })}>
                  <i className={ready(t) ? 'is-ready' : ''} title={ready(t) ? 'Kho có tài liệu hợp' : 'Kho chưa có tài liệu hợp'} /><span>{t.title}</span><ArrowRight size={16} /></button></li>; })}</ul>
            </section>); })}</div>)}</div>
          <p className="sk-foot">Kết quả kèm trích dẫn để đối chiếu. Người có thẩm quyền quyết định cuối cùng.</p>
        </div>
        {cur && <Stage tool={cur} fit={fits[keyOf(cur)]} onOpen={() => setOpen({ pack: cur.pack, id: cur.id })} />}
      </div>
    </main>
  );
};
