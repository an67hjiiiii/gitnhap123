// "Ai được xem tài liệu này?": một danh sách dùng chung cho thanh bên, ô chat, trang Tài liệu, nhập đường dẫn và Google Drive.
import React, { useEffect, useRef, useState } from 'react';
import { Check, FilePen, Globe, ShieldAlert, ShieldCheck, UsersRound } from 'lucide-react';
import { StudioModal } from './StudioModal';
import { Classification, MemberLevel, OrgAudience, OrgTerms, ScopeChoice, UploadScope, getAudience, uploadScopes } from '../services/api';
import { useLive } from '../services/live';

export const SCOPE_ICON: Record<Classification, React.ElementType> = { COMPANY: Globe, DEPARTMENT: UsersRound, RESTRICTED: ShieldCheck, SECRET: ShieldAlert, PRIVATE: FilePen };

/** Phạm vi đang chọn cho không gian tổ chức. refresh đổi thì đếm lại người xem (không xóa lựa chọn đang có). */
export function useUploadScope(spaceId: string | undefined, level: MemberLevel | undefined, terms: OrgTerms, refresh?: unknown) {
  const [aud, setAud] = useState<OrgAudience | null>(null);
  const [key, setKey] = useState('');
  const load = () => { if (spaceId) getAudience(spaceId).then(setAud).catch(() => undefined); };
  useEffect(() => { setAud(null); setKey(''); }, [spaceId, level]);
  useEffect(load, [spaceId, level, refresh]);
  useLive(load);
  const scopes = level ? uploadScopes(terms, level, aud) : [];
  const open = scopes.filter(s => !s.off);
  // chưa chọn: Ban giám đốc thường không thuộc phòng nào nên mặc định cả tổ chức, người khác mặc định đơn vị mình.
  // đã chọn mà đơn vị đó vừa bị xóa: lùi về bản nháp, không tự mở rộng người xem.
  const fallback = open.find(s => s.key === (level === 'EXECUTIVE' ? 'COMPANY' : 'DEPARTMENT')) ?? open[0];
  const scope = open.find(s => s.key === key) ?? (key && aud ? open.find(s => s.key === 'PRIVATE') : fallback);
  return { scopes, scope, setKey };
}

export function ScopeOptions({ scopes, value, onPick }: { scopes: ScopeChoice[]; value?: string; onPick: (key: string) => void }) {
  return <>{scopes.map(s => { const Icon = SCOPE_ICON[s.classification];
    return <button key={s.key} type="button" role="option" aria-selected={value === s.key} disabled={!!s.off}
      className={`og-scope-opt is-${s.classification.toLowerCase()}${value === s.key ? ' is-on' : ''}`} onClick={() => onPick(s.key)}>
      <span className="og-scope-ico" aria-hidden="true"><Icon size={15} /></span>
      <span className="og-scope-txt"><b>{s.title}</b><small>{s.off ?? s.note}</small></span>
      {value === s.key && <Check size={15} className="og-scope-check" aria-hidden="true" />}
    </button>; })}</>;
}

export function ScopeSelect({ scopes, value, onPick, disabled, className }: { scopes: ScopeChoice[]; value?: string; onPick: (key: string) => void; disabled?: boolean; className?: string }) {
  return <select className={className} value={value ?? ''} onChange={e => onPick(e.target.value)} disabled={disabled} aria-label="Ai được xem tài liệu này">
    {scopes.map(s => <option key={s.key} value={s.key} disabled={!!s.off}>{s.title}</option>)}</select>;
}

type Ask = { name: string; spaceId: string; level: MemberLevel; terms: OrgTerms; resolve: (scope: UploadScope | null) => void };
/** Hỏi trước khi tải từ ô chat hoặc trang Tài liệu. Trả null khi người dùng hủy. */
export const askUploadScope = (ask: Omit<Ask, 'resolve'>) =>
  new Promise<UploadScope | null>(resolve => window.dispatchEvent(new CustomEvent<Ask>('oq-ask-scope', { detail: { ...ask, resolve } })));

export function UploadScopeHost() {
  const [ask, setAsk] = useState<Ask | null>(null);
  const pending = useRef<Ask | null>(null);
  useEffect(() => {
    const receive = (e: Event) => { pending.current?.resolve(null); pending.current = (e as CustomEvent<Ask>).detail; setAsk(pending.current); };
    window.addEventListener('oq-ask-scope', receive);
    return () => { window.removeEventListener('oq-ask-scope', receive); pending.current?.resolve(null); };
  }, []);
  return ask && <AskDialog key={`${ask.spaceId}-${ask.name}`} ask={ask} onDone={scope => { ask.resolve(scope); pending.current = null; setAsk(null); }} />;
}

function AskDialog({ ask, onDone }: { ask: Ask; onDone: (scope: UploadScope | null) => void }) {
  const { scopes } = useUploadScope(ask.spaceId, ask.level, ask.terms);
  const [key, setKey] = useState('');  // không chọn sẵn: gửi nhầm cho cả tổ chức khó thu hồi hơn một lần bấm
  const scope = scopes.find(s => s.key === key && !s.off);
  return <StudioModal title="Ai được xem tài liệu này?" size="md" labelId="ask-scope-title" onClose={() => onDone(null)} subtitle={`${ask.name}. Tải nhiều tệp cùng lúc thì áp dụng cho tất cả.`}
    footer={<><button type="button" className="btn btn-ghost" onClick={() => onDone(null)}>Hủy</button>
      <button type="button" className="btn btn-dark" disabled={!scope} onClick={() => scope && onDone(scope)}>Tải lên</button></>}>
    <div className="og-ask-scope" role="listbox" aria-labelledby="ask-scope-title"><ScopeOptions scopes={scopes} value={key} onPick={setKey} /></div>
  </StudioModal>;
}
