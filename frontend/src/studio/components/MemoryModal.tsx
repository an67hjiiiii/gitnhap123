import React, { useCallback, useEffect, useState } from 'react';
import { Brain, RefreshCw, X } from 'lucide-react';
import { createMemory, deleteMemory, listMemories, setMemoryEnabled, updateMemory, UserMemoryItem } from '../services/api';
import { StudioModal } from './StudioModal';

interface MemoryModalProps {
  open: boolean;
  onClose: () => void;
  onChanged?: () => void;
}

/** Hộp thoại quản lý Bộ nhớ dài hạn dùng chung (Menu tài khoản, Cài đặt, Ctrl+K). */
export const MemoryModal: React.FC<MemoryModalProps> = ({ open, onClose, onChanged }) => {
  const [enabled, setEnabled] = useState(true);
  const [items, setItems] = useState<UserMemoryItem[]>([]);
  const [draft, setDraft] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const r = await listMemories();
      setEnabled(r.enabled);
      setItems(r.items);
      setErr(null);
    } catch (e: any) {
      setErr(e?.message || 'Không tải được bộ nhớ dài hạn.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) void refresh();
  }, [open, refresh]);

  if (!open) return null;

  return (
    <StudioModal
      labelId="ws-mem"
      icon={<Brain size={18} />}
      title="Bộ nhớ dài hạn"
      subtitle="Lưu tùy chọn định dạng, ngôn ngữ và ngữ cảnh công việc qua nhiều cuộc trò chuyện. Tắt bộ nhớ chỉ tạm ngưng áp dụng, không xóa mục đã lưu."
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={() => void refresh()} disabled={loading}>
            <RefreshCw size={14} />Làm mới
          </button>
          <button type="button" className="btn btn-dark" onClick={onClose}>Đóng</button>
        </>
      }
    >
      <div className="ws-mem">
        <div className="ws-mem-head">
          <label className="ws-mem-toggle">
            <input
              type="checkbox"
              checked={enabled}
              onChange={e => {
                const next = e.target.checked;
                setEnabled(next);
                void setMemoryEnabled(next)
                  .then(() => { onChanged?.(); })
                  .catch((e2: Error) => { setErr(e2.message); setEnabled(!next); });
              }}
            />
            <span>{enabled ? 'Đang bật bộ nhớ dài hạn' : 'Đang tắt bộ nhớ dài hạn (các mục cũ vẫn được giữ)'}</span>
          </label>
        </div>

        <form
          className="ws-mem-form"
          onSubmit={e => {
            e.preventDefault();
            const val = draft.trim();
            if (!val) return;
            setErr(null);
            void createMemory({ content: val, kind: 'preference', scope_type: 'USER' })
              .then(() => { setDraft(''); onChanged?.(); return refresh(); })
              .catch((e2: Error) => setErr(e2.message));
          }}
        >
          <input
            type="text"
            value={draft}
            onChange={e => setDraft(e.target.value)}
            placeholder="Ví dụ: Mặc định trả lời bằng bảng tiếng Việt ngắn gọn…"
            maxLength={400}
          />
          <button type="submit" className="btn btn-dark is-sm" disabled={!draft.trim()}>Lưu mục nhớ</button>
        </form>

        {err && <p className="note is-error">{err}</p>}

        {items.length === 0 ? (
          <p className="muted-line">Chưa có mục nhớ nào. Bạn có thể thêm tại đây hoặc nhắn “nhớ giúp tôi…” trong khung trò chuyện.</p>
        ) : (
          <ul className="ws-mem-list">
            {items.map(item => (
              <li key={item.memory_id} className={item.status === 'DISABLED' ? 'is-off' : ''}>
                <div className="ws-mem-body">
                  <p>{item.content}</p>
                  <small>
                    {item.kind} · {item.scope_type === 'SPACE' ? 'Không gian' : 'Cá nhân'} · v{item.version}
                    {item.status === 'DISABLED' ? ' · Đang tạm tắt' : ''}
                  </small>
                </div>
                <div className="ws-mem-act">
                  <button
                    type="button"
                    className="btn btn-ghost is-sm"
                    onClick={() => {
                      const nextStatus = item.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE';
                      void updateMemory(item.memory_id, { status: nextStatus })
                        .then(() => { onChanged?.(); return refresh(); })
                        .catch((e2: Error) => setErr(e2.message));
                    }}
                  >
                    {item.status === 'ACTIVE' ? 'Tắt' : 'Bật'}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost is-sm"
                    title="Xóa vĩnh viễn khỏi bộ nhớ"
                    onClick={() => {
                      void deleteMemory(item.memory_id)
                        .then(() => { onChanged?.(); return refresh(); })
                        .catch((e2: Error) => setErr(e2.message));
                    }}
                  >
                    <X size={13} />Xóa
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </StudioModal>
  );
};
