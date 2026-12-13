// Cột ngữ cảnh bên phải của Không gian làm việc. Làm lại 21/11 theo mẫu "nguồn đánh số + đoạn trích xem trước"
// (kiểu bảng nguồn của các trợ lý có trích dẫn): mỗi đoạn được dùng là một thẻ có số, tên tài liệu, loại và 2 dòng trích;
// bấm thẻ mở đoạn đầy đủ (có tô từ khóa, chuyển qua lại giữa các nguồn). Tab "Quá trình" gộp các bước thật thành 4 giai đoạn.
// Điện thoại: ngăn kéo từ dưới lên (giữ như cũ).
import { Hint, TOKEN_TIP } from './ui/Hint';
import { canView, lengthLabel, pageInfo, pageOf, partLabel } from '../utils/pages';
import { pageUrl } from '../services/api';
import { durationParts } from '../utils/time';
import React, { useEffect, useMemo, useState } from 'react';
import { Check, ChevronDown, ChevronLeft, ChevronRight, Clock, Copy, Cpu, ExternalLink, FolderCog, Play, Plus, Sparkles, Upload, Users, X } from 'lucide-react';
import { DOC_TYPES, DocValidity, documentValidity, getChunk, SKILL_LIST, SkillKey } from '../services/api';
import { FileIcon } from './FileIcon';
import { highlightParts, keyTerms, suggestSkills, traceOf } from '../utils/workspaceAssist';

export type CtxTab = 'sources' | 'process';
type Doc = { id?: number | string; source_file: string; chunks_count: number; doc_type?: string | null };
// tên tác tử/lĩnh vực máy chủ trả về → tiếng Việt; tên lạ thì bỏ gạch dưới
const AGENT_VI: Record<string, string> = {
  conditions: 'Điều kiện', procedure: 'Quy trình', terms: 'Điều khoản', figures: 'Số liệu', general: 'Tổng hợp',
  // bộ office (văn phòng 3D)
  software: 'Phần mềm', business: 'Kinh doanh & Pháp chế', marketing: 'Marketing', hr: 'Nhân sự', finance: 'Tài chính', education: 'Giáo dục – Nghiên cứu', analyst: 'Phân tích số liệu',
  api_architecture: 'Kiến trúc API', database: 'Cơ sở dữ liệu', security: 'Bảo mật', frontend: 'Giao diện', backend: 'Máy chủ',
  requirements: 'Yêu cầu', testing: 'Kiểm thử', deployment: 'Triển khai', performance: 'Hiệu năng',
};
export const agentName = (a: string) => AGENT_VI[a] ?? a.replace(/Agent$/, '').replace(/_/g, ' ');
const cap = (t: string) => t ? t[0].toUpperCase() + t.slice(1) : t;
const docTitle = (f: string) => f.replace(/\.[^.]+$/, '').replace(/_/g, ' ');
// đoạn gốc thường là Markdown: bỏ dấu tiêu đề, kẻ bảng, in đậm để đọc như văn bản (chỉ để hiển thị, không đổi dữ liệu)
const plain = (t: string) => t.replace(/^\s*#{1,6}\s*/gm, '').replace(/^\s*\|?[\s:|-]{3,}\|?\s*$/gm, '').replace(/\s*\|\s*/g, ' · ').replace(/[*`]+/g, '').replace(/\n{3,}/g, '\n\n').trim();

const fmtDate = (d?: string | null) => { if (!d) return ''; const m = d.match(/^(\d{4})-(\d{2})-(\d{2})/); return m ? `${m[3]}/${m[2]}/${m[1]}` : d; };
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
/** Tiêu đề của một đoạn: dòng tiêu đề Markdown đầu tiên, không có thì câu đầu (để đặt tên trong danh sách chọn). */
// mốc trang do hệ thống thêm khi đọc PDF, và số trang in ngay sau nó: nhãn 'trang N' đã nói rồi
const unmark = (t: string) => t.replace(/^\[(?:Slide|Page|Trang)\s+(\d+)\]\s*(?:\1\s*\n)?/i, '');
function passageTitle(raw: string): string {
  const text = unmark(raw);
  const h = text.match(/^\s*#{1,6}\s*(.+)$/m)?.[1] ?? text.split('\n').find(l => l.trim())?.trim() ?? '';
  const t = h.replace(/[*`|#]+/g, '').trim();
  return t.length > 64 ? t.slice(0, 62) + '…' : t;
}
type Block = { kind: 'h' | 'p' | 'li' | 'row'; text: string };
function isAllCapsHeading(line: string): boolean {
  if (line.length < 8 || line.length > 110 || line.includes('|')) return false;
  const letters = line.replace(/[^\p{L}]/gu, '');
  return letters.length >= 6 && letters === letters.toUpperCase();
}
function blocksOf(text: string): Block[] {
  const out: Block[] = [];
  for (const raw of text.split('\n')) {
    const l = raw.trim();
    if (!l || /^\|?[\s:|-]{3,}\|?$/.test(l)) continue;
    const h = l.match(/^#{1,6}\s*(.+)$/), li = l.match(/^[-*+]\s+(.+)$/) ?? l.match(/^\d+[.)]\s+(.+)$/);
    if (h) out.push({ kind: 'h', text: h[1] });
    else if (isAllCapsHeading(l)) out.push({ kind: 'h', text: l });
    else if (l.includes('|') && l.split('|').length >= 2) out.push({ kind: 'row', text: l.replace(/^\||\|$/g, '').split('|').map(c => c.trim()).filter(Boolean).join(' · ') });
    else if (li) out.push({ kind: 'li', text: li[1] });
    else out.push({ kind: 'p', text: l });
  }
  return out;
}
/** Chữ trong một khối: **đậm** thành chữ đậm, từ khóa câu hỏi được tô; dấu Markdown thừa bị bỏ. */
function Inline({ text, terms }: { text: string; terms: string[] }) {
  return <>{text.split(/(\*\*[^*]+\*\*)/).map((seg, i) => {
    const bold = /^\*\*[^*]+\*\*$/.test(seg), t = (bold ? seg.slice(2, -2) : seg).replace(/[*`]+/g, '');
    const parts = highlightParts(t, terms).map((p, k) => p.hit ? <mark key={k}>{p.t}</mark> : <React.Fragment key={k}>{p.t}</React.Fragment>);
    return bold ? <strong key={i}>{parts}</strong> : <React.Fragment key={i}>{parts}</React.Fragment>;
  })}</>;
}
function Passage({ text, terms }: { text: string; terms: string[] }) {
  const blocks = blocksOf(unmark(text));
  // dòng nội dung có nhiều cụm từ/từ khóa khớp nhất (không tính tiêu đề) được tô nền .is-key
  const score = (b: Block) => {
    const hits = highlightParts(b.text, terms).filter(p => p.hit);
    return hits.reduce((acc, p) => acc + (/\s/.test(p.t.trim()) ? 2 : 1), 0);
  };
  let key = -1, best = 1;
  blocks.forEach((b, i) => { const sc = b.kind === 'h' ? 0 : score(b); if (sc > best) { best = sc; key = i; } });
  const out: React.ReactNode[] = []; let list: React.ReactNode[] = [];
  const flush = () => { if (list.length) { out.push(<ul key={`u${out.length}`}>{list}</ul>); list = []; } };
  blocks.forEach((b, i) => {
    const cls = i === key ? 'is-key' : undefined, body = <Inline text={b.text} terms={terms} />;
    if (b.kind === 'li') { list.push(<li key={i} className={cls}>{body}</li>); return; }
    flush();
    out.push(b.kind === 'h' ? <h4 key={i}>{body}</h4> : <p key={i} className={[cls, b.kind === 'row' ? 'is-row' : ''].filter(Boolean).join(' ') || undefined}>{body}</p>);
  });
  flush();
  return <div className="cx-pass">{out}</div>;
}

// biểu tượng đặc cho thanh tab kính (nét đậm dễ đọc trên nền mờ)
const IcoBook = () => <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M11.25 4.533A9.707 9.707 0 0 0 6 3a9.735 9.735 0 0 0-3.25.555.75.75 0 0 0-.5.707v14.25a.75.75 0 0 0 1 .707A8.237 8.237 0 0 1 6 18.75c1.995 0 3.823.707 5.25 1.886V4.533ZM12.75 20.636A8.214 8.214 0 0 1 18 18.75c.966 0 1.89.166 2.75.47a.75.75 0 0 0 1-.708V4.262a.75.75 0 0 0-.5-.707A9.735 9.735 0 0 0 18 3a9.707 9.707 0 0 0-5.25 1.533v16.103Z" /></svg>;
const IcoList = () => <svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="6" r="2.4" /><circle cx="5" cy="12" r="2.4" /><circle cx="5" cy="18" r="2.4" /><rect x="9.5" y="4.7" width="12" height="2.6" rx="1.3" /><rect x="9.5" y="10.7" width="12" height="2.6" rx="1.3" /><rect x="9.5" y="16.7" width="9" height="2.6" rx="1.3" /></svg>;
/** Nhãn loại tệp nhỏ (PDF, DOC…) dùng trong thẻ trích dẫn và danh sách tài liệu. */
const FileGlyph = ({ name }: { name: string }) => <FileIcon name={name} size={30} />;

/** Mục có dải tiêu đề bấm để thu/mở (như bản phác của nhóm). */
function Sect({ title, icon, open: initial = true, children, right }: { title: React.ReactNode; icon?: React.ReactNode; open?: boolean; children: React.ReactNode; right?: React.ReactNode }) {
  const [open, setOpen] = useState(initial);
  useEffect(() => setOpen(initial), [initial]);  // mặc định đổi theo dữ liệu (vd. nguồn vừa tải xong)
  return <section className={`cx-sect${open ? ' is-open' : ''}`}>
    <button type="button" className="cx-sect-h" onClick={() => setOpen(o => !o)} aria-expanded={open}>
      <ChevronDown size={16} className="cx-sect-chev" aria-hidden="true" />{icon}<span>{title}</span>{right}
    </button>
    {open && <div className="cx-sect-b">{children}</div>}
  </section>;
}

// gộp các bước thật (nhãn của progressLabel) thành giai đoạn; bước không khớp nhóm nào vào "Hiểu câu hỏi"
type Phase = { key: string; title: string; steps: string[] };
function phasesOf(steps: string[]): Phase[] {
  const ph: Record<string, Phase> = {
    understand: { key: 'understand', title: 'Hiểu yêu cầu', steps: [] },
    plan: { key: 'plan', title: 'Lập và kiểm tra kế hoạch', steps: [] },
    agents: { key: 'agents', title: 'Tác tử đọc tài liệu', steps: [] },
    write: { key: 'write', title: 'Viết câu trả lời', steps: [] },
  };
  for (const s of steps) {
    if (/kế hoạch/i.test(s)) ph.plan.steps.push(s);
    else if (/^(Nhiệm vụ|Tác tử)/.test(s)) ph.agents.steps.push(s);
    else if (/viết câu trả lời/i.test(s)) ph.write.steps.push(s);
    else ph.understand.steps.push(s);
  }
  return Object.values(ph).filter(p => p.steps.length);
}
const PHASE_ORDER = ['understand', 'plan', 'agents', 'write'];
const PHASE_TITLE: Record<string, string> = { understand: 'Hiểu yêu cầu', plan: 'Lập và kiểm tra kế hoạch', agents: 'Tác tử đọc tài liệu', write: 'Viết câu trả lời' };
function phaseNote(p: Phase): string {
  if (p.key === 'plan') {
    const rounds = p.steps.filter(s => /lập kế hoạch nhiều bước/i.test(s)).length;
    const ok = p.steps.some(s => /Kế hoạch đạt/.test(s)), bad = p.steps.some(s => /chưa qua/.test(s));
    return `${rounds > 1 ? `${rounds} vòng lập và kiểm tra` : 'Một vòng lập và kiểm tra'}${ok ? ' · kế hoạch đạt' : bad ? ' · chưa qua kiểm tra' : ''}`;
  }
  if (p.key === 'agents') {
    const done = p.steps.filter(s => /xong$/.test(s)).length, total = p.steps.filter(s => /đang đọc/.test(s)).length || done;
    return `${done}/${total} nhiệm vụ xong`;
  }
  return p.steps[p.steps.length - 1];
}

interface Props {
  tab: CtxTab;
  onTab: (t: CtxTab) => void;
  docs: Doc[];
  /** tài liệu được chọn để trả lời; rỗng = cả không gian */
  chunk: { id: string; source?: string; sourceId?: string; text?: string; error?: string } | null;
  question?: string;
  onCloseChunk: () => void;
  onOpenFull?: (sourceId: string, name?: string, chunkId?: string, text?: boolean) => void;
  run?: Parameters<typeof traceOf>[0];
  live?: { steps: string[]; elapsed: number } | null;
  draft: string;
  onUseSkill: (k: SkillKey) => void;
  manage?: React.ReactNode;
  mobileOpen: boolean;
  onMobileClose: () => void;
  /** nguồn của lượt trả lời đang xem (mã đoạn + nhãn) */
  cites?: { id: string; label: string }[];
  onCite?: (id: string) => void;
  collapsed: boolean;
  onCollapse: (v: boolean) => void;
  /** mở hộp chọn tệp tải lên (trạng thái kho trống) */
  onUpload?: () => void;
}

export const WorkspaceContext: React.FC<Props> = ({ tab, onTab, docs, chunk, question = '', onCloseChunk, onOpenFull, run, live, draft, onUseSkill, manage, mobileOpen, onMobileClose, cites = [], onCite, collapsed, onCollapse, onUpload }) => {
  const ids = useMemo(() => docs.map(d => String(d.id ?? '')).filter(Boolean), [docs]);
  // nhãn bản cũ/mới: luật đọc số hiệu và "thay thế" trong văn bản (không gọi mô hình)
  const [validity, setValidity] = useState<Record<string, DocValidity>>({});
  useEffect(() => {
    if (!ids.length) { setValidity({}); return; }
    let alive = true;
    documentValidity(ids.slice(0, 40)).then(r => alive && setValidity(Object.fromEntries(r.documents.map(d => [d.source_id, d])))).catch(() => alive && setValidity({}));
    return () => { alive = false; };
  }, [ids.join(',')]);
  const scopeTypes = docs.map(d => d.doc_type);
  const trace = traceOf(run);
  const terms = useMemo(() => keyTerms(question), [question]);

  // nguồn đánh số: mỗi đoạn một thẻ; đoạn trích xem trước lấy từ máy chủ (tối đa 8 đoạn, lưu lại theo mã)
  const sources = useMemo(() => cites.slice(0, 12).map((c, i) => {
    const sid = c.id.replace(/_c\d+$/, ''), doc = docs.find(d => String(d.id) === sid);
    const part = c.label.match(/(?:đoạn|trang)\s*\d+/)?.[0];
    return { n: i + 1, id: c.id, sid, name: doc ? docTitle(doc.source_file) : c.label.replace(/\s*·\s*(?:đoạn|trang).*$/, ''), part, type: doc?.doc_type ? DOC_TYPES[doc.doc_type] ?? doc.doc_type : undefined };
  }), [cites, docs]);
  // toàn văn từng đoạn được trích (tối đa 8), lưu theo mã; null = đang tải, '' = lỗi
  const [texts, setTexts] = useState<Record<string, string | null>>({});
  useEffect(() => {
    const need = sources.slice(0, 8).filter(s => !(s.id in texts));
    if (!need.length) return;
    setTexts(m => ({ ...m, ...Object.fromEntries(need.map(s => [s.id, null])) }));
    need.forEach(s => getChunk(s.id).then(r => setTexts(m => ({ ...m, [s.id]: r.text }))).catch(() => setTexts(m => ({ ...m, [s.id]: '' }))));
  }, [sources.map(s => s.id).join(',')]);
  // đoạn đang xem: bấm nguồn trong câu trả lời thì theo đó, không thì mở sẵn nguồn 1
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => { if (chunk?.id) setSel(chunk.id); }, [chunk?.id]);
  const directChunk = useMemo(() => {
    if (!chunk?.id) return undefined;
    const m = chunk.id.match(/^(.*)_c(\d+)$/i);
    const sid = chunk.sourceId || (m ? m[1] : chunk.id);
    const doc = docs.find(d => String(d.id) === sid);
    return {
      n: 0,
      id: chunk.id,
      sid,
      name: chunk.source ? docTitle(chunk.source) : doc ? docTitle(doc.source_file) : sid,
      part: m ? partLabel(chunk.id) : undefined,
      type: doc?.doc_type ? DOC_TYPES[doc.doc_type] ?? doc.doc_type : undefined,
    };
  }, [chunk, docs]);
  const cur = sources.find(s => s.id === sel) ?? (sel && directChunk?.id === sel ? directChunk : undefined) ?? sources[0];
  const at = cur ? sources.findIndex(s => s.id === cur.id) : -1;
  const curText = cur ? (chunk?.id === cur.id && chunk.text != null ? chunk.text : texts[cur.id]) : undefined;
  const [copied, setCopied] = useState(false);
  const copyCite = () => { if (!cur || !curText) return; void navigator.clipboard?.writeText(`"${plain(curText)}"\n(${cur.name}${cur.part ? `, ${cur.part}` : ''})`).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 1600); }); };
  // tài liệu đã dùng: gộp các đoạn theo tài liệu, kèm ngày ban hành/hiệu lực và nhãn bản cũ/mới nếu hệ thống đọc được
  const used = useMemo(() => {
    const m = new Map<string, { sid: string; name: string; file: string; type?: string; n: number[]; first: string }>();
    for (const s of sources) {
      const doc = docs.find(d => String(d.id) === s.sid);
      if (!m.has(s.sid)) m.set(s.sid, { sid: s.sid, name: s.name, file: doc?.source_file ?? '', type: s.type, n: [], first: s.id });
      m.get(s.sid)!.n.push(s.n);
    }
    return [...m.values()];
  }, [sources, docs]);
  const citedTypes = used.map(u => docs.find(d => String(d.id) === u.sid)?.doc_type);
  const skills = suggestSkills(citedTypes.some(Boolean) ? citedTypes : scopeTypes, draft || question);
  // thu gọn: có nguồn mới trong lúc cột đang gấp → nút Nguồn sáng lên vài giây
  const citeKey = cites.map(c => c.id).join(',');
  const [fresh, setFresh] = useState(false);
  const prevKey = React.useRef(citeKey);
  useEffect(() => {
    if (citeKey === prevKey.current) return;
    prevKey.current = citeKey;
    if (!collapsed || !citeKey) return;
    setFresh(true); const t = window.setTimeout(() => setFresh(false), 6000);
    return () => window.clearTimeout(t);
  }, [citeKey]);
  const phases = phasesOf(trace?.steps ?? []);
  const livePhases = live ? phasesOf(live.steps) : [];
  const [rawOpen, setRawOpen] = useState(false);

  // nút tròn trên mép trái, giống nút thu gọn của thanh bên trái
  const edge = <button type="button" className="cx-edge" onClick={() => onCollapse(!collapsed)} aria-label={collapsed ? 'Mở rộng cột ngữ cảnh' : 'Thu gọn cột ngữ cảnh'} title={collapsed ? 'Mở rộng' : 'Thu gọn'}>
    {collapsed ? <ChevronLeft size={18} strokeWidth={2.6} /> : <ChevronRight size={18} strokeWidth={2.6} />}</button>;

  // thu gọn: không giữ cột trống; chỉ còn một viên nhỏ nổi ở góc trên phải khung chat (khung chat rộng hết cỡ)
  if (collapsed && !mobileOpen) return (
    <aside className={`cx-pill${fresh ? ' is-new' : ''}`} aria-label="Ngữ cảnh câu trả lời (đã thu gọn)">
      <button type="button" onClick={() => { onTab('sources'); onCollapse(false); }} aria-label={cites.length ? `Mở Nguồn và tài liệu, ${cites.length} đoạn` : 'Mở Nguồn và tài liệu'} title="Mở cột Nguồn & Tài liệu">
        <IcoBook /><span>Nguồn</span>{cites.length > 0 && <i>{cites.length}</i>}</button>
      <button type="button" onClick={() => { onTab('process'); onCollapse(false); }} aria-label="Mở Quá trình xử lý" title="Mở cột Quá trình xử lý">
        <IcoList /><span>Quá trình</span>{live && <i className="is-live" />}</button>
      <button type="button" className="cx-pill-open" onClick={() => onCollapse(false)} aria-label="Mở rộng cột ngữ cảnh" title="Mở rộng"><ChevronLeft size={18} strokeWidth={2.6} /></button>
    </aside>
  );

  const usedIds = new Set(used.map(u => u.sid));
  const ordered = [...docs].sort((a, b) => Number(usedIds.has(String(b.id))) - Number(usedIds.has(String(a.id))));
  const docList = <ul className="cx-kb">{ordered.map(d => {
    const id = String(d.id ?? ''), on = usedIds.has(id), v = validity[id], u = used.find(x => x.sid === id);
    return <li key={id} className={on ? 'is-used' : ''}>
      <FileGlyph name={d.source_file} />
      <span className="cx-src"><b title={d.source_file}>{docTitle(d.source_file)}</b>
        <small>{lengthLabel(d as any)}{d.doc_type ? ` · ${DOC_TYPES[d.doc_type] ?? d.doc_type}` : ''}</small></span>
      {on ? <em className="cx-tag is-use" title={`Câu trả lời dùng ${u?.n.length ?? 0} đoạn của tài liệu này`}><Check size={12} strokeWidth={3} />Đã dùng{u && u.n.length > 1 ? ` · ${u.n.length} đoạn` : ''}</em>
        : v?.status === 'REPLACED' ? <em className="cx-tag is-old" title={v.status_note}>Bản cũ</em> : null}
    </li>;
  })}</ul>;
  const versions = used.filter(u => validity[u.sid]?.status === 'REPLACED' || (validity[u.sid]?.replaces.length ?? 0) > 0).length;
  const usedTitle = used.length === 2 && versions === 2 ? 'Hai phiên bản đã sử dụng' : `Tài liệu đã sử dụng (${used.length})`;

  return (
    <>
      {mobileOpen && <div className="wc-scrim" onClick={onMobileClose} />}
      <aside className={`wc cx${mobileOpen ? ' is-open' : ''}`} aria-label="Ngữ cảnh câu trả lời">
        <div className="wc-grab" aria-hidden="true" />
        <div className="cx-top">
          <div className="cx-tabs" role="tablist" aria-label="Ngữ cảnh">
            <button role="tab" aria-selected={tab === 'sources'} className={tab === 'sources' ? 'is-on' : ''} onClick={() => onTab('sources')} title="Nguồn & Tài liệu"><IcoBook />Nguồn{cites.length > 0 && <i className="cx-count">{cites.length}</i>}</button>
            <button role="tab" aria-selected={tab === 'process'} className={tab === 'process' ? 'is-on' : ''} onClick={() => onTab('process')} title="Quá trình xử lý"><IcoList />Quá trình{live && <i className="wc-live" aria-label="đang chạy" />}</button>
          </div>
          {edge}
          <button className="wc-x" onClick={onMobileClose} aria-label="Đóng ngữ cảnh"><X size={18} /></button>
        </div>

        <div className="wc-body cx-body" role="tabpanel">
          {tab === 'sources' ? <>
            {/* tài liệu đã dùng: chỉ hiện riêng khi có từ 2 tài liệu hoặc có thông tin ban hành/phiên bản; 1 tài liệu thì thẻ trích dẫn đã nói đủ */}
            {used.length > 0 && (used.length > 1 || used.some(u => validity[u.sid]?.issued || validity[u.sid]?.effective || validity[u.sid]?.status === 'REPLACED' || (validity[u.sid]?.replaces.length ?? 0) > 0)) && <Sect title={usedTitle}>
              <ul className="cx-used cx-card">{used.map(u => {
                const v = validity[u.sid];
                const dates = [v?.issued && `Ban hành: ${fmtDate(v.issued)}`, v?.effective && `Hiệu lực: ${fmtDate(v.effective)}`].filter(Boolean).join(' · ');
                return <li key={u.sid}><button type="button" className={cur?.sid === u.sid ? 'is-on' : ''} onClick={() => setSel(u.first)}>
                  <FileGlyph name={u.file || '.md'} />
                  <span className="cx-src"><b title={u.name}>{u.name}</b>
                    <small>{dates || [u.type, `${u.n.length} đoạn được trích`].filter(Boolean).join(' · ')}</small></span>
                  {v?.status === 'REPLACED' ? <em className="cx-tag is-old" title={v.status_note}>Bản cũ</em>
                    : v && v.replaces.length > 0 ? <em className="cx-tag is-new" title={`Thay thế ${v.replaces.join(', ')}`}>Bản mới</em> : null}
                </button></li>;
              })}</ul>
            </Sect>}

            {cur && <Sect title="Trích dẫn cho câu trả lời" right={sources.length > 0 ? <small className="cx-sect-r">{sources.length} đoạn</small> : undefined}>
              <div className="cx-card cx-ev">
                <div className="cx-ev-h">
                  <FileGlyph name={docs.find(d => String(d.id) === cur.sid)?.source_file ?? '.md'} />
                  <span className="cx-ev-t"><b title={cur.name}>{cur.name}</b>
                    <span className="cx-pick">
                      <select value={cur.id} onChange={e => setSel(e.target.value)} aria-label="Chọn trích dẫn" disabled={sources.length + (at < 0 ? 1 : 0) < 2}>
                        {at < 0 && <option key={cur.id} value={cur.id}>{cur.part ? `${cap(cur.part)} · ` : ''}{curText ? passageTitle(curText) : cur.name}</option>}
                        {sources.map(s => <option key={s.id} value={s.id}>{s.n}. {s.part ? `${cap(s.part)} · ` : ''}{texts[s.id] ? passageTitle(texts[s.id]!) : s.name}</option>)}
                      </select>
                      {sources.length + (at < 0 ? 1 : 0) > 1 && <ChevronDown size={13} className="cx-pick-chev" aria-hidden="true" />}
                    </span></span>
                  {sources.length > 1 && <span className="cx-nav">
                    <button type="button" disabled={at <= 0} onClick={() => setSel(sources[at - 1].id)} aria-label="Trích dẫn trước"><ChevronLeft size={14} /></button>
                    <small>{at + 1}/{sources.length}</small>
                    <button type="button" disabled={at >= sources.length - 1} onClick={() => setSel(sources[at + 1].id)} aria-label="Trích dẫn sau"><ChevronRight size={14} /></button></span>}
                </div>
                {onOpenFull && canView(cur.sid) && !pageInfo(cur.sid)?.secret && <div className="cx-stage"><button type="button" className="cx-page" onClick={() => onOpenFull(cur.sid, cur.name, cur.id)} aria-label={`Mở ${cur.name}, ${cur.part ?? 'tệp gốc'}`}>
                  <img key={cur.id} src={pageUrl(cur.sid, pageOf(cur.id) ?? 1)} alt="" loading="lazy" onError={e => { (e.currentTarget.closest('.cx-stage') as HTMLElement).hidden = true; }} /></button></div>}
                <div className="cx-doc">
                  <span className="cx-doc-l">Đoạn được trích</span>
                  {curText == null ? <p className="cx-load"><span className="spin is-dark" />Đang tải đoạn…</p>
                    : curText === '' ? <p className="note is-error">Không tải được đoạn này.</p>
                    : <Passage text={curText} terms={terms} />}
                </div>
                <div className="cx-acts">
                  {onOpenFull && <button type="button" onClick={() => onOpenFull(cur.sid, cur.name, cur.id)}><ExternalLink size={14} />{canView(cur.sid) ? `Xem ${pageOf(cur.id) ? `trang ${pageOf(cur.id)}` : 'tệp gốc'}` : 'Xem toàn văn'}</button>}
                  {onOpenFull && canView(cur.sid) && <button type="button" onClick={() => onOpenFull(cur.sid, cur.name, cur.id, true)}>Toàn văn</button>}
                  <button type="button" onClick={copyCite} disabled={!curText}>{copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Đã chép' : 'Sao chép'}</button>
                </div>
              </div>
            </Sect>}

            {skills.length > 0 && <Sect title="Kỹ năng đề xuất" icon={<Sparkles size={15} className="cx-sect-ico" />}>
              <div className="cx-card cx-skills">{skills.map(s => { const k = SKILL_LIST.find(x => x.key === s.key);
                return <button key={s.key} type="button" onClick={() => onUseSkill(s.key)} title={s.why}>
                  <span className="cx-ico"><Sparkles size={16} /></span>
                  <span className="cx-src"><b>{k?.label}</b><small>{k?.hint}</small></span>
                  <Play size={13} className="cx-go" fill="currentColor" aria-hidden="true" /></button>; })}</div>
            </Sect>}

            {docs.length === 0 ? <>
              <div className="cx-card cx-empty-docs">
                <div className="cx-art" aria-hidden="true"><span className="is-l"><i>DOC</i></span><span className="is-r"><i>XLS</i></span><span className="is-m"><i>PDF</i></span><b><Plus size={16} strokeWidth={2.6} /></b></div>
                <h3>Chưa có tài liệu nào</h3>
                <p>Tải tài liệu lên để C27 trả lời dựa trên nội dung của bạn, kèm trích dẫn từng đoạn.</p>
                {onUpload && <button type="button" className="cx-cta" onClick={onUpload}><Upload size={15} />Tải tài liệu lên</button>}
                <div className="cx-fmt" aria-label="Định dạng hỗ trợ"><span>PDF</span><span>WORD</span><span>EXCEL</span><span>ẢNH</span></div>
              </div>
              <Sect title="Bắt đầu trong 3 bước">
                <ol className="cx-guide cx-card">
                  <li><b>Tải tài liệu lên</b><small>PDF, Word, Excel hoặc ảnh chụp</small></li>
                  <li><b>Đặt câu hỏi</b><small>C27 tìm trong mọi tài liệu của không gian</small></li>
                  <li><b>Xem trích dẫn</b><small>Đoạn gốc hiện ở cột này, dòng khớp được tô</small></li>
                </ol>
              </Sect>
            </> : <Sect title="Tài liệu trong không gian" open={sources.length === 0 || docs.length <= 6}
              right={<small className="cx-sect-r">{used.length ? `Dùng ${used.length}/${docs.length}` : `${docs.length} tài liệu`}</small>}>
              <div className="cx-card">{live && <p className="cx-kb-live"><span className="spin is-dark" />Đang tìm trong {docs.length} tài liệu…</p>}{docList}</div>
            </Sect>}

            {manage && <Sect title="Kho tài liệu" icon={<FolderCog size={15} className="cx-sect-ico" />} open={false}>{manage}</Sect>}
          </> : <>
            {(live || trace) && <Sect title={live ? 'Đang xử lý' : 'Lượt trả lời gần nhất'}
              right={live ? <small className="cx-sect-r is-live"><i />Trực tiếp</small>
                : (run as any)?.mode_requested ? <small className="cx-sect-r">{(run as any).mode_requested === 'quick' ? 'Hỏi nhanh' : 'Điều phối'}</small> : undefined}>
              <dl className="cx-metrics cx-card">
                <div><dt><Clock size={13} />Thời gian</dt><dd>{live || trace!.ms != null ? durationParts(live ? live.elapsed * 1000 : trace!.ms!).map(([n, u], i) => <React.Fragment key={u}>{i ? ' ' : ''}{n}<small>{u}</small></React.Fragment>) : <span className="is-na">Chưa đo</span>}</dd></div>
                <div><dt><Hint tip={TOKEN_TIP} side="bottom"><Cpu size={13} />Token</Hint></dt><dd>{live || trace!.tokens == null ? <span className="is-na">Chưa đo</span> : trace!.tokens.toLocaleString('vi-VN')}</dd></div>
                <div><dt><Users size={13} />Nhiệm vụ</dt><dd>{live ? <span className="is-na">…</span> : trace!.tasks}</dd></div>
              </dl>
              {!live && run && ((run as any).route_effective || (run as any).effective_config?.effective_num_ctx) && <div className="cx-mode-meta">
                {(run as any).route_effective && <span>Đường chạy: <code>{(run as any).route_effective}</code></span>}
                {(run as any).effective_config?.effective_num_ctx && <span>num_ctx: <code>{(run as any).effective_config.effective_num_ctx}</code></span>}
              </div>}
            </Sect>}

            {(live ? livePhases : phases).length > 0 && (() => {
              const shown = live ? livePhases : phases;
              // đang chạy: hiện cả các giai đoạn chưa tới (mờ) để thấy còn bao nhiêu bước; chỉ là nhãn, không thêm dữ liệu
              // lượt dừng giữa chừng: bước cuối đánh dấu dừng, không tick xong
              const stopped = !live && /^(FAILED|CANCELLED|INTERRUPTED)$/i.test(String((run as any)?.status || ''));
              const rest = live ? PHASE_ORDER.filter(k => !shown.some(p => p.key === k) && PHASE_ORDER.indexOf(k) > PHASE_ORDER.indexOf(shown[shown.length - 1].key)) : [];
              return <Sect title={live ? 'Tiến trình' : 'Các bước đã chạy'} right={<small className="cx-sect-r">{live ? `Bước ${shown.length}/${shown.length + rest.length}` : stopped ? `Dừng ở bước ${shown.length}` : `${shown.length}/${shown.length}`}</small>}>
                <div className="cx-card cx-tl" aria-live={live ? 'polite' : undefined}>
                  <ol className="cx-time">{shown.map((p, i, arr) => {
                    const now = !!live && i === arr.length - 1, fail = stopped && i === arr.length - 1;
                    return <li key={p.key} className={now ? 'is-now' : fail ? 'is-fail' : 'is-done'}>
                      <span className="cx-dot" aria-hidden="true">{now ? <i /> : fail ? <X size={12} strokeWidth={3} /> : <Check size={12} strokeWidth={3} />}</span>
                      <div><b>{p.title}</b><small>{live ? phaseNote(p) : cap(phaseNote(p).replace(/, đang viết câu trả lời$/, ' và viết câu trả lời').replace(/^Đang /i, ''))}</small>
                        {p.key === 'agents' && !live && trace!.agents.length > 0 && <span className="cx-agents">{trace!.agents.map(a => <em key={a}>{agentName(a)}</em>)}</span>}</div>
                    </li>;
                  })}
                  {rest.map(k => <li key={k} className="is-wait"><span className="cx-dot" aria-hidden="true" /><div><b>{PHASE_TITLE[k]}</b></div></li>)}</ol>
                  {!live && trace!.steps.length > 0 && <>
                    <button type="button" className="cx-raw-t" onClick={() => setRawOpen(o => !o)} aria-expanded={rawOpen}><ChevronDown size={14} className={`cx-chev${rawOpen ? ' is-up' : ''}`} />{rawOpen ? 'Ẩn' : 'Xem'} {trace!.steps.length} bước chi tiết</button>
                    {rawOpen && <ol className="cx-raw">{trace!.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>}
                  </>}
                </div>
              </Sect>;
            })()}

            {live && live.steps.length === 0 && <p className="cx-empty"><span className="spin is-dark" />Đã gửi yêu cầu, chờ máy chủ báo bước đầu tiên…</p>}
            {!live && trace && trace.steps.length === 0 && <p className="cx-empty">Lượt này không ghi sự kiện tiến trình (ví dụ thẻ kỹ năng).</p>}
            {!live && !trace && <div className="cx-card cx-blank">
              <div className="cx-art2" aria-hidden="true"><span><i /><u style={{ width: '70%' }} /></span><span><i /><u style={{ width: '85%' }} /></span><span><i /><u style={{ width: '55%' }} /></span><span><i /><u style={{ width: '75%' }} /></span></div>
              <h3>Chưa có lượt trả lời</h3><p>Gửi một câu hỏi để xem hệ thống hiểu yêu cầu, lập kế hoạch và đọc tài liệu thế nào, từng bước một.</p></div>}
          </>}
        </div>
      </aside>
    </>
  );
};
