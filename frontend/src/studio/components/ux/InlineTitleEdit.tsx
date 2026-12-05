// Mẫu #033 (Lucian Labs, MIT License): Sửa nhanh tên ngay trên tiêu đề (vệt sáng xác nhận & gạch chân trượt).
// Tiếng Việt 100%, đồng bộ màu #1d66c9 + Be Vietnam Pro.
import React, { useEffect, useRef, useState } from 'react';
import { Check, Pencil, X } from 'lucide-react';
import '../../styles/ux-widgets.css';

interface InlineTitleEditProps {
  value: string;
  onSave: (nextValue: string) => Promise<void> | void;
  ariaLabel?: string;
  placeholder?: string;
  maxLength?: number;
  disabled?: boolean;
  className?: string;
  saveOnBlur?: boolean;
}

export const InlineTitleEdit: React.FC<InlineTitleEditProps> = ({
  value,
  onSave,
  ariaLabel = 'Sửa tiêu đề',
  placeholder = 'Nhập tiêu đề…',
  maxLength = 120,
  disabled = false,
  className = '',
  saveOnBlur = true,
}) => {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const [saving, setSaving] = useState(false);
  const [shake, setShake] = useState(false);
  const [flash, setFlash] = useState(false);
  const [savedLabel, setSavedLabel] = useState('');
  const [err, setErr] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const viewRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!editing) setDraft(value);
  }, [value, editing]);

  const triggerShake = () => {
    setShake(false);
    window.requestAnimationFrame(() => setShake(true));
    window.setTimeout(() => setShake(false), 450);
  };

  const startEdit = () => {
    if (disabled || saving) return;
    setDraft(value);
    setErr('');
    setEditing(true);
    window.setTimeout(() => {
      inputRef.current?.focus();
      inputRef.current?.select();
    }, 10);
  };

  const finish = async (commit: boolean) => {
    if (!editing || saving) return;
    const trimmed = draft.trim();
    if (commit && !trimmed) {
      triggerShake();
      inputRef.current?.focus();
      return;
    }
    if (!commit || trimmed === value.trim()) {
      setEditing(false);
      setDraft(value);
      if (!commit) triggerShake();
      window.setTimeout(() => viewRef.current?.focus(), 0);
      return;
    }
    setSaving(true);
    setErr('');
    try {
      await onSave(trimmed);
      setEditing(false);
      setFlash(false);
      window.requestAnimationFrame(() => setFlash(true));
      window.setTimeout(() => setFlash(false), 900);
      setSavedLabel(`Đã lưu lúc ${new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}`);
      window.setTimeout(() => setSavedLabel(''), 4000);
      window.setTimeout(() => viewRef.current?.focus(), 0);
    } catch (e: any) {
      setErr(e?.message || 'Không lưu được tiêu đề.');
      triggerShake();
      inputRef.current?.focus();
    } finally {
      setSaving(false);
    }
  };

  if (disabled) {
    return <span className={className}>{value || placeholder}</span>;
  }

  return (
    <div
      ref={rootRef}
      className={`ux-title-edit${editing ? ' is-edit' : ''}${shake ? ' is-shake' : ''}${className ? ` ${className}` : ''}`}
    >
      <div className="ux-title-row">
        <button
          ref={viewRef}
          type="button"
          className={`ux-title-view${flash ? ' is-flash' : ''}`}
          aria-label={`${ariaLabel}: ${value || placeholder}`}
          title="Nhấp để sửa trực tiếp"
          onClick={startEdit}
        >
          {value || placeholder}
        </button>
        <button
          type="button"
          className="ux-title-pen"
          aria-label={ariaLabel}
          tabIndex={-1}
          onClick={startEdit}
        >
          <Pencil size={14} aria-hidden="true" />
        </button>
        {editing && (
          <div className="ux-title-form">
            <input
              ref={inputRef}
              className="ux-title-in"
              type="text"
              maxLength={maxLength}
              value={draft}
              disabled={saving}
              placeholder={placeholder}
              aria-label={ariaLabel}
              onChange={e => setDraft(e.target.value)}
              onKeyDown={e => {
                if (e.nativeEvent.isComposing) return;
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void finish(true);
                } else if (e.key === 'Escape') {
                  e.preventDefault();
                  void finish(false);
                }
              }}
              onBlur={() => {
                if (!saveOnBlur) return;
                window.setTimeout(() => {
                  if (rootRef.current && !rootRef.current.contains(document.activeElement)) {
                    void finish(true);
                  }
                }, 0);
              }}
            />
            <button
              type="button"
              className="ux-title-act ok"
              aria-label="Lưu tiêu đề"
              disabled={saving}
              onClick={() => void finish(true)}
            >
              <Check size={15} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="ux-title-act no"
              aria-label="Hủy sửa tiêu đề"
              disabled={saving}
              onClick={() => void finish(false)}
            >
              <X size={15} aria-hidden="true" />
            </button>
            <span className="ux-title-line" aria-hidden="true" />
          </div>
        )}
      </div>
      {err && <span className="ux-title-err" role="alert">{err}</span>}
      {!err && savedLabel && <span className="ux-title-saved" aria-live="polite">{savedLabel}</span>}
    </div>
  );
};
