import React, { useEffect, useRef, useState } from 'react';
import { Check, MessageSquarePlus, Pencil, Pin, PinOff, Search, Trash2, X } from 'lucide-react';
import { Conversation, updateConversation } from '../services/api';
import { serverDate } from '../utils/time';
import '../styles/inbox-2026.css';

const STEP = 30; // mỗi lần hiện thêm, danh sách dài không phải vẽ hết một lượt

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onOpen: (id: string) => void;
  onNew: () => void;
  /** gọi sau khi đổi tên / ghim / xóa / hoàn tác để tải lại danh sách */
  onChanged?: () => void;
}

// tạo bộ định dạng một lần: toLocale*String tạo mới mỗi lần gọi, chạy cho mọi dòng mỗi lần thanh bên vẽ lại (chuyển trang)
const TIME = new Intl.DateTimeFormat('vi-VN', { hour: '2-digit', minute: '2-digit' });
const DAY = new Intl.DateTimeFormat('vi-VN', { day: '2-digit', month: '2-digit' });
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

const WEEK = ['Chủ nhật', 'Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy'];
/** Mỗi ngày một tờ lịch: số ngày lớn, dưới là tháng; hai ngày gần nhất gọi bằng tên. */
function leaf(t: number, today: number) {
  const d = new Date(t), n = Math.round((today - t) / 86_400_000);
  return { day: d.getDate(), month: `Th ${d.getMonth() + 1}`, name: n <= 0 ? 'Hôm nay' : n === 1 ? 'Hôm qua' : WEEK[d.getDay()], now: n <= 0 };
}
/** Bôi đậm phần khớp với ô tìm (không phân biệt dấu). */
function Hit({ text, term }: { text: string; term: string }) {
  const at = term ? fold(text).indexOf(term) : -1;
  // bỏ dấu không đổi số ký tự khi chữ ở dạng dựng sẵn; khác độ dài thì không tô để khỏi tô lệch
  if (at < 0 || fold(text).length !== text.length) return <>{text}</>;
  return <>{text.slice(0, at)}<mark>{text.slice(at, at + term.length)}</mark>{text.slice(at + term.length)}</>;
}

// Lịch sử thống nhất ở thanh bên: mỗi cuộc trò chuyện chứa cả câu hỏi nhanh lẫn lượt phân tích sâu.
// Xóa = ẩn khỏi danh sách (backend giữ tin nhắn và lượt chạy cho nghiên cứu), nên hoàn tác được ngay.
export const ConversationHistory: React.FC<Props> = React.memo(function ConversationHistory({ conversations, activeId, onOpen, onNew, onChanged }) {
  const [q, setQ] = useState('');
  const [only, setOnly] = useState(false); // chỉ xem mục đã ghim
  const [limit, setLimit] = useState(STEP);
  useEffect(() => setLimit(STEP), [q, only]);
  const [editing, setEditing] = useState<{ id: string; title: string } | null>(null);
  const [removed, setRemoved] = useState<Conversation | null>(null);
  const [error, setError] = useState('');
  const undoTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(undoTimer.current), []);

  const run = async (id: string, patch: Parameters<typeof updateConversation>[1]) => {
    setError('');
    try { await updateConversation(id, patch); onChanged?.(); return true; }
    catch (e) { setError(e instanceof Error ? e.message : 'Không thực hiện được.'); return false; }
  };
  const saveTitle = async () => {
    if (!editing) return;
    const title = editing.title.trim();
    const old = conversations.find(c => c.conversation_id === editing.id)?.title;
    if (title && title !== old && !(await run(editing.id, { title }))) return;
    setEditing(null);
  };
  const remove = async (c: Conversation) => {
    if (!(await run(c.conversation_id, { hidden: true }))) return;
    if (c.conversation_id === activeId) onNew();
    setRemoved(c);
    window.clearTimeout(undoTimer.current);
    undoTimer.current = window.setTimeout(() => setRemoved(null), 7000);
  };
  const undo = async () => {
    if (!removed) return;
    window.clearTimeout(undoTimer.current);
    if (await run(removed.conversation_id, { hidden: false })) setRemoved(null);
  };

  const term = fold(q.trim());
  const pinned = conversations.filter(c => c.pinned).length;
  const found = conversations.filter(c => (!only || c.pinned) && (!term || fold(c.title || '').includes(term)));
  const shown = found.slice(0, limit);
  const today = startOfDay(new Date());
  const groups: [string, number, Conversation[]][] = [];
  for (const c of shown) {
    const t = startOfDay(serverDate(c.updated_at)), g = c.pinned ? 'pin' : String(t), last = groups[groups.length - 1];
    if (last && last[0] === g) last[2].push(c); else groups.push([g, t, [c]]);
  }
  useEffect(() => { if (only && !pinned) setOnly(false); }, [only, pinned]);

  return (
    <section className="hist hx" aria-label="Cuộc trò chuyện">
      <button type="button" className="hy-new" onClick={onNew}><MessageSquarePlus size={20} aria-hidden="true" /><b>Cuộc trò chuyện mới</b></button>
      <label className="hy-find"><Search size={18} aria-hidden="true" /><span className="sr">Tìm cuộc trò chuyện</span>
        <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder={`Tìm trong ${conversations.length} cuộc trò chuyện`} />
        {q && <button type="button" onClick={() => setQ('')} aria-label="Xóa ô tìm"><X size={15} /></button>}</label>
      {pinned > 0 && <div className="hy-seg" role="group" aria-label="Lọc" style={{ ['--i' as string]: only ? 1 : 0 }}><button type="button" aria-pressed={!only} onClick={() => setOnly(false)}>Tất cả</button><button type="button" aria-pressed={only} onClick={() => setOnly(true)}>Đã ghim {pinned}</button></div>}
      {removed && <div className="hy-undo" role="status">
        <span>Đã xóa “{removed.title}”</span><button type="button" onClick={undo}>Hoàn tác</button>
      </div>}
      {error && <p className="hy-err" role="alert">{error}</p>}
      <div className="hy-list">
        {!conversations.length ? <div className="hy-none"><MessageSquarePlus size={34} strokeWidth={1.4} aria-hidden="true" /><b>Chưa có cuộc trò chuyện nào</b><p>Câu hỏi đầu tiên của bạn sẽ nằm ở đây.</p></div>
          : !found.length ? <div className="hy-none"><Search size={32} strokeWidth={1.4} aria-hidden="true" /><b>Không tìm thấy “{q.trim()}”</b><p>Thử từ khác ngắn hơn.</p></div>
            : groups.map(([g, t, list]) => { const l = leaf(t, today); return <section key={g} className={`hy-day${g === 'pin' ? ' is-pin' : ''}${l.now && g !== 'pin' ? ' is-now' : ''}`} aria-label={g === 'pin' ? 'Đã ghim' : `${l.name}, ${l.day} ${l.month}`}>
              <div className="hy-leaf" aria-hidden="true">{g === 'pin' ? <Pin size={20} /> : <><b>{l.day}</b><small>{l.month}</small></>}</div>
              <div><h3>{g === 'pin' ? 'Đã ghim' : l.name}</h3><ul>{list.map(c => {
                const on = activeId === c.conversation_id;
                if (editing?.id === c.conversation_id) return <li key={c.conversation_id}><form className="hy-edit" onSubmit={e => { e.preventDefault(); void saveTitle(); }}>
                  <input autoFocus value={editing.title} maxLength={120} aria-label="Tên cuộc trò chuyện" onChange={e => setEditing({ ...editing, title: e.target.value })} onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setEditing(null); } }} onFocus={e => e.currentTarget.select()} />
                  <button type="submit" aria-label="Lưu tên" title="Lưu"><Check size={16} /></button><button type="button" aria-label="Hủy đổi tên" title="Hủy" onClick={() => setEditing(null)}><X size={16} /></button></form></li>;
                const d = serverDate(c.updated_at);
                return <li key={c.conversation_id} className={on ? 'is-on' : undefined}>
                  <button type="button" className="hy-row" onClick={() => onOpen(c.conversation_id)} aria-current={on ? 'true' : undefined} title={c.title}><b><Hit text={c.title || 'Không tên'} term={term} /></b><small>{on ? 'Đang mở' : g === 'pin' ? `${DAY.format(d)}, ${TIME.format(d)}` : TIME.format(d)}</small></button>
                  <span className="hy-acts"><button type="button" aria-label={`Đổi tên “${c.title}”`} title="Đổi tên" onClick={() => setEditing({ id: c.conversation_id, title: c.title })}><Pencil size={15} /></button>
                    <button type="button" aria-label={c.pinned ? `Bỏ ghim “${c.title}”` : `Ghim “${c.title}”`} title={c.pinned ? 'Bỏ ghim' : 'Ghim lên đầu'} onClick={() => void run(c.conversation_id, { pinned: !c.pinned })}>{c.pinned ? <PinOff size={15} /> : <Pin size={15} />}</button>
                    <button type="button" className="is-red" aria-label={`Xóa “${c.title}”`} title="Xóa" onClick={() => void remove(c)}><Trash2 size={15} /></button></span></li>;
              })}</ul></div></section>; })}
        {found.length > limit && <button type="button" className="hy-more" onClick={() => setLimit(x => x + STEP)}>Xem thêm {Math.min(STEP, found.length - limit)} cuộc trò chuyện</button>}
      </div>
    </section>
  );
});
