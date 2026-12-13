import React, { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, CalendarCheck, Check, Lightbulb, MessageCircleHeart, MoreHorizontal, Pause, Pencil, Play, Plus, Search, Sparkles, Trash2 } from 'lucide-react';
import { createMemory, deleteMemory, listMemories, memoryScopeKey, setMemoryEnabled, updateMemory, UserMemoryItem } from '../services/api';
import { StudioModal } from './StudioModal';
import { Menu } from './library/Menu';
import { hue } from './library/LibraryParts';
import '../styles/library-2026.css';

interface MemoryModalProps { open: boolean; onClose: () => void; onChanged?: () => void }
type Kind = UserMemoryItem['kind'];
const names: Record<Kind, string> = { preference: 'Cách trả lời', project_context: 'Bối cảnh dự án', decision: 'Quyết định', milestone: 'Mốc công việc' };
const examples: Record<Kind, string> = {
  preference: 'Gọi tôi là anh Minh. Trả lời ngắn gọn, kết luận trước.',
  project_context: 'Dự án này dùng FastAPI và React, triển khai nội bộ.',
  decision: 'Đã thống nhất dùng tài liệu đã duyệt làm nguồn chính.',
  milestone: 'Hoàn thành bản thuyết trình trước buổi nghiệm thu.',
};
const ICON: Record<Kind, React.ReactNode> = { preference: <MessageCircleHeart size={19} />, project_context: <BookOpen size={19} />, decision: <Lightbulb size={19} />, milestone: <CalendarCheck size={19} /> };
// cùng bảng màu ô bóng của thanh bên và trang Tài liệu
const HUE: Record<Kind, string> = { preference: 'blue', project_context: 'teal', decision: 'amber', milestone: 'pink' };
type Filter = 'all' | 'USER' | 'SPACE';
const expired = (item: UserMemoryItem) => !!item.expires_at && new Date(item.expires_at).getTime() <= Date.now();

export const MemoryModal: React.FC<MemoryModalProps> = ({ open, onClose, onChanged }) => {
  const [enabled, setEnabled] = useState(false);
  const [items, setItems] = useState<UserMemoryItem[]>([]);
  const [scope, setScope] = useState<string | null>(null);
  const [scopeName, setScopeName] = useState('');
  const [kind, setKind] = useState<Kind>('preference');
  const [target, setTarget] = useState<'USER' | 'SPACE'>('USER');
  const [draft, setDraft] = useState('');
  const [editing, setEditing] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [deleting, setDeleting] = useState<string | null>(null);
  const [err, setErr] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  const pending = useRef(false);
  const generation = useRef(0);
  const changed = useRef(onChanged);
  changed.current = onChanged;

  const refresh = useCallback(async () => {
    const version = ++generation.current;
    const key = memoryScopeKey();
    setLoading(true);
    try {
      const r = await listMemories();
      if (version !== generation.current || key !== memoryScopeKey()) return;
      setEnabled(r.enabled); setItems(r.items); setScope(r.scope_id);
      setScopeName(r.scope_name || 'Dự án hiện tại'); setReady(true); setErr('');
    } catch (e) {
      if (version !== generation.current || key !== memoryScopeKey()) return;
      setErr(e instanceof Error ? e.message : 'Không tải được ghi nhớ.'); setReady(false);
    } finally {
      if (version === generation.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    const reload = () => {
      setReady(false); setItems([]); setScope(null); setDraft(''); setNotice('');
      setKind('preference'); setTarget('USER'); setEditing(null); setDeleting(null); setQ(''); setFilter('all');
      void refresh();
    };
    reload();
    window.addEventListener('oq-memory-scope-changed', reload);
    return () => { generation.current++; window.removeEventListener('oq-memory-scope-changed', reload); };
  }, [open, refresh]);

  const act = async (action: () => Promise<unknown>, message: string, done?: () => void) => {
    if (pending.current) return;
    pending.current = true; setBusy(true); setErr(''); setNotice('');
    const key = memoryScopeKey();
    const version = generation.current;
    try {
      await action();
      changed.current?.();
      window.dispatchEvent(new Event('oq-memory-changed'));
      if (version !== generation.current || key !== memoryScopeKey()) return;
      done?.(); setNotice(message); await refresh();
    } catch (e) {
      if (version === generation.current && key === memoryScopeKey()) setErr(e instanceof Error ? e.message : 'Không lưu được thay đổi.');
    } finally { pending.current = false; setBusy(false); }
  };
  // Ghi chú trạng thái chỉ hiện 3 giây, không chiếm chỗ cố định.
  useEffect(() => { if (!notice) return; const t = setTimeout(() => setNotice(''), 3000); return () => clearTimeout(t); }, [notice]);
  if (!open) return null;
  const locked = loading || busy || !ready;
  const save = (text: string) => { if (locked || text.trim().length < 3) return;
    void act(() => createMemory({ content: text.trim(), kind, scope_type: target }), 'Đã lưu ghi nhớ.', () => setDraft('')); };
  const scopeOf = (item: UserMemoryItem) => item.scope_type === 'SPACE' ? scopeName : 'Mọi dự án';
  const needle = q.trim().toLocaleLowerCase('vi');
  const shown = items.filter(i => (filter === 'all' || i.scope_type === filter) && (!needle || i.content.toLocaleLowerCase('vi').includes(needle)));
  return (
    <StudioModal size="lg" labelId="ws-mem" icon={<Sparkles size={18} />} title="Trí nhớ cá nhân hóa"
      subtitle="Những điều AI nhớ về bạn để trả lời hợp ý hơn." onClose={onClose}>
      <div className="ws-mem me" aria-busy={loading || busy}>
        <div className="me-col">
          <label className={`me-card me-power${enabled ? ' is-on' : ''}`}>
            <span className="me-power-ic" aria-hidden="true"><Sparkles size={19} /></span>
            <span className="me-power-t"><b>Dùng trí nhớ khi trả lời</b><small>{loading ? 'Đang tải…' : !ready ? 'Không tải được' : enabled ? 'Đang bật' : 'Đang tắt · ghi nhớ vẫn được giữ'}</small></span>
            <input type="checkbox" role="switch" aria-label="Dùng trí nhớ khi trả lời" checked={enabled} disabled={locked}
              onChange={e => { const next = e.target.checked; void act(() => setMemoryEnabled(next), next ? 'Đã bật trí nhớ.' : 'Đã tắt. Ghi nhớ vẫn được giữ.'); }} />
          </label>

          <form className="me-card me-add" onSubmit={e => { e.preventDefault(); save(draft); }}>
            <header className="me-card-h"><h3>Thêm ghi nhớ</h3><span className="me-tag">Chỉ bạn thấy</span></header>
            <div className="me-drop">
              <span className="me-plus lx-tile" style={hue('blue')} aria-hidden="true"><Plus size={18} /></span>
              <label className="sr-only" htmlFor="memory-content">Nội dung ghi nhớ</label>
              <textarea id="memory-content" rows={3} value={draft} disabled={locked} onChange={e => setDraft(e.target.value)}
                placeholder={examples[kind]} maxLength={500}
                onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); save(draft); } }} />
            </div>
            <div className="me-kinds" role="radiogroup" aria-label="Loại ghi nhớ">
              {(Object.keys(names) as Kind[]).map(k => { const off = k !== 'preference' && !scope;
                return <button key={k} type="button" role="radio" aria-checked={kind === k} disabled={locked || off}
                  title={off ? 'Mở một dự án để lưu loại này' : undefined}
                  onClick={() => { setKind(k); setTarget(k === 'preference' ? 'USER' : 'SPACE'); }}><span className="me-dot lx-tile" style={hue(HUE[k])} aria-hidden="true" />{names[k]}</button>; })}
            </div>
            <div className="me-add-foot">
              {kind === 'preference'
                ? <label className="me-scope">Áp dụng
                    <select value={target} disabled={locked} onChange={e => setTarget(e.target.value as 'USER' | 'SPACE')}>
                      <option value="USER">Mọi dự án</option>{scope && <option value="SPACE">{scopeName || 'Dự án này'}</option>}
                    </select></label>
                : <span className="me-scope">Lưu trong <b>{scopeName}</b></span>}
              {draft.length > 400 && <small className="me-count">{draft.length}/500</small>}
              <button type="submit" className="me-save" disabled={locked || draft.trim().length < 3}>Lưu ghi nhớ</button>
            </div>
            {items.length === 0 && <div className="me-try">{['Gọi tôi là anh Minh', 'Trả lời ngắn gọn, kết luận trước', 'Luôn trả lời bằng tiếng Việt'].map(t =>
              <button key={t} type="button" disabled={locked} onClick={() => { setKind('preference'); setTarget('USER'); setDraft(t); }}>+ {t}</button>)}</div>}
          </form>
        </div>

        <section className="me-card me-saved">
          <header className="me-card-h"><h3>Đã nhớ{ready && <span className="me-num">{items.length}</span>}</h3>
            <div className="me-seg" role="group" aria-label="Lọc ghi nhớ">
              {([['all', 'Tất cả'], ['USER', 'Mọi dự án'], ['SPACE', 'Dự án này']] as const).map(([k, l]) =>
                <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}>{l}</button>)}
            </div>
          </header>
          {items.length > 3 && <label className="me-search"><Search size={15} aria-hidden="true" /><span className="sr-only">Tìm ghi nhớ</span>
            <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder={`Tìm trong ${items.length} ghi nhớ`} /></label>}
          <div className="me-status" aria-live="polite">
            {err && <p className="is-error" role="alert">{err}</p>}
            {!err && notice && <p><Check size={14} />{notice}</p>}
          </div>
          {loading && !items.length && <p role="status" className="me-empty-line">Đang tải ghi nhớ…</p>}
          {!loading && ready && items.length === 0 && <div className="me-empty"><span className="lx-tile" style={hue('blue')} aria-hidden="true"><Sparkles size={22} /></span><b>Chưa có ghi nhớ</b><small>Thêm ở khung bên cạnh, hoặc nhắn “Gọi tôi là sếp” khi trò chuyện.</small></div>}
          {items.length > 0 && shown.length === 0 && <p className="me-empty-line">Không có ghi nhớ khớp.</p>}
          {shown.length > 0 && <ul className="me-list">
            {shown.map(item => { const off = item.status === 'DISABLED' || expired(item); return <li key={item.memory_id} className={off ? 'is-off' : ''}>
              <span className={`me-ic lx-tile is-${item.kind}`} style={hue(off ? 'slate' : HUE[item.kind])} aria-hidden="true">{ICON[item.kind]}</span>
              {editing === item.memory_id ? <form className="me-edit" onSubmit={e => { e.preventDefault(); if (locked || editText.trim().length < 3) return;
                  void act(() => updateMemory(item.memory_id, { content: editText.trim() }), 'Đã cập nhật ghi nhớ.', () => setEditing(null)); }}>
                <label htmlFor={'edit-' + item.memory_id} className="sr-only">Sửa nội dung</label>
                <textarea id={'edit-' + item.memory_id} value={editText} onChange={e => setEditText(e.target.value)} rows={2} maxLength={500} disabled={locked} autoFocus />
                <div className="me-row-btns"><button className="btn btn-ghost is-sm" type="button" disabled={busy} onClick={() => setEditing(null)}>Hủy</button><button className="me-save is-sm" type="submit" disabled={locked || editText.trim().length < 3}>Lưu</button></div>
              </form> : <>
                <div className="me-body">
                  <p>{item.content}</p>
                  <small><span className={`me-kind is-${item.kind}`}>{names[item.kind]}</span>{scopeOf(item)}{item.updated_at ? ' · ' + new Date(item.updated_at).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' }).replace('-', '/') : ''}</small>
                </div>
                {deleting === item.memory_id
                  ? <div className="me-row-btns me-confirm"><span>Xóa hẳn?</span><button type="button" className="btn btn-ghost is-sm" disabled={busy} onClick={() => setDeleting(null)}>Giữ</button><button type="button" className="btn btn-danger is-sm" disabled={locked} onClick={() => void act(() => deleteMemory(item.memory_id), 'Đã xóa ghi nhớ.', () => setDeleting(null))}>Xóa</button></div>
                  : <>
                    <span className={`me-state${off ? ' is-off' : ''}`}>{off ? (item.status === 'DISABLED' ? 'Tạm tắt' : 'Hết hạn') : 'Đang dùng'}<i aria-hidden="true" /></span>
                    <Menu label={`Thao tác: ${item.content.slice(0, 40)}`} className="me-kebab" align="end" disabled={locked || !!editing || !!deleting} items={[
                      { label: 'Sửa', icon: <Pencil size={15} />, onSelect: () => { setEditing(item.memory_id); setEditText(item.content); } },
                      { label: item.status === 'ACTIVE' ? 'Tạm tắt' : 'Bật lại', icon: item.status === 'ACTIVE' ? <Pause size={15} /> : <Play size={15} />, disabled: expired(item),
                        onSelect: () => void act(() => updateMemory(item.memory_id, { status: item.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE' }), item.status === 'ACTIVE' ? 'Đã tạm tắt ghi nhớ.' : 'Đã bật lại ghi nhớ.') },
                      'sep',
                      { label: 'Xóa', icon: <Trash2 size={15} />, danger: true, onSelect: () => setDeleting(item.memory_id) },
                    ]}><MoreHorizontal size={18} /></Menu>
                  </>}
              </>}
            </li>; })}
          </ul>}
          <p className="me-help">Yêu cầu trong câu hỏi luôn được ưu tiên; ghi nhớ không thay tài liệu nguồn.</p>
        </section>
      </div>
    </StudioModal>
  );
};
