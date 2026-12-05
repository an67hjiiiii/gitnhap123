// Mẫu #250 (Lucian Labs, MIT License): Thanh "Chưa lưu thay đổi" trượt xuống (rung cảnh báo khi chưa lưu, chuyển xanh khi lưu xong).
// Tiếng Việt 100%, đồng bộ màu #1d66c9 + Be Vietnam Pro.
import React, { useEffect, useRef, useState } from 'react';
import '../../styles/ux-widgets.css';

interface DirtySaveBarProps {
  dirtyCount: number;
  saving?: boolean;
  onSave: () => Promise<boolean | void> | boolean | void;
  onDiscard: () => void;
  /** Tăng số này mỗi khi người dùng bấm chuyển mục lúc chưa lưu để kích hoạt hiệu ứng rung nhắc */
  shakeKey?: number;
  saveLabel?: string;
}

export const DirtySaveBar: React.FC<DirtySaveBarProps> = ({
  dirtyCount,
  saving = false,
  onSave,
  onDiscard,
  shakeKey = 0,
  saveLabel = 'Lưu thay đổi',
}) => {
  const [warn, setWarn] = useState(false);
  const [savedOk, setSavedOk] = useState(false);
  const saveBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!shakeKey || dirtyCount <= 0) return;
    setWarn(false);
    const t0 = window.requestAnimationFrame(() => setWarn(true));
    saveBtnRef.current?.focus({ preventScroll: true });
    const t1 = window.setTimeout(() => setWarn(false), 1800);
    return () => {
      window.cancelAnimationFrame(t0);
      window.clearTimeout(t1);
    };
  }, [shakeKey, dirtyCount]);

  useEffect(() => {
    if (dirtyCount > 0) setSavedOk(false);
  }, [dirtyCount]);

  if (dirtyCount <= 0 && !savedOk) return null;

  const handleSave = async () => {
    if (saving) return;
    const res = await onSave();
    if (res !== false) {
      setWarn(false);
      setSavedOk(true);
      window.setTimeout(() => setSavedOk(false), 1100);
    }
  };

  return (
    <div
      className={`ux-savebar${warn ? ' is-warn' : ''}${savedOk ? ' is-ok' : ''}`}
      role="status"
      aria-live="polite"
    >
      <span className="ux-savebar-tx">
        {savedOk ? (
          <span>Đã lưu thay đổi thành công</span>
        ) : warn ? (
          <span>Vui lòng lưu hoặc hủy thay đổi trước khi chuyển mục</span>
        ) : (
          <>
            <span key={dirtyCount} className="ux-savebar-cnt">
              {dirtyCount}
            </span>
            <span>Thay đổi chưa lưu</span>
          </>
        )}
      </span>
      {!savedOk && (
        <>
          <button
            type="button"
            className="ux-savebar-btn ux-savebar-cx"
            disabled={saving}
            onClick={() => {
              setWarn(false);
              onDiscard();
            }}
          >
            Hủy
          </button>
          <button
            ref={saveBtnRef}
            type="button"
            className="ux-savebar-btn ux-savebar-sv"
            disabled={saving}
            onClick={() => void handleSave()}
          >
            {saving && <span className="ux-savebar-sp" aria-hidden="true" />}
            <span>{saving ? 'Đang lưu…' : saveLabel}</span>
          </button>
        </>
      )}
    </div>
  );
};
