// Mẫu #036 (Lucian Labs, MIT License): Ô nhập mật khẩu kèm thước đo độ mạnh 4 nấc & nút ẩn/hiện sắc nét.
// Chỉ hiện bảng độ mạnh & 4 tiêu chí khi đang focus vào ô mật khẩu và đang nhập; tự thu gọn khi chuyển sang ô khác.
import React, { useId, useRef, useState } from 'react';
import '../../styles/ux-widgets.css';

interface PasswordEyeButtonProps {
  show: boolean;
  onToggle: () => void;
  className?: string;
}

export const PasswordEyeButton: React.FC<PasswordEyeButtonProps> = ({ show, onToggle, className = '' }) => (
  <button
    type="button"
    className={`ux-pw-eye${show ? ' is-show' : ''}${className ? ` ${className}` : ''}`}
    onMouseDown={e => e.preventDefault()}
    onClick={onToggle}
    aria-pressed={show}
    aria-label={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
    title={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
  >
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path
        className="ux-pw-outline"
        d="M2.2 12C4 8.2 7.5 5.8 12 5.8S20 8.2 21.8 12C20 15.8 16.5 18.2 12 18.2S4 15.8 2.2 12Z"
      />
      <circle className="ux-pw-pupil" cx="12" cy="12" r="2.9" />
      <path className="ux-pw-slash-bg" d="M4 4L20 20" />
      <path className="ux-pw-slash" d="M4 4L20 20" />
    </svg>
  </button>
);

interface PasswordStrengthFieldProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  showPassword: boolean;
  onToggleShow: () => void;
  placeholder?: string;
  autoComplete?: string;
  required?: boolean;
  minLength?: number;
  leadingIcon?: React.ReactNode;
  compact?: boolean;
  showRules?: boolean;
}

const LEVELS: readonly { label: string; color: string }[] = [
  { label: 'Chưa nhập', color: 'var(--uxw-line-2)' },
  { label: 'Yếu', color: '#dc2626' },
  { label: 'Trung bình', color: '#d97706' },
  { label: 'Khá', color: '#1d66c9' },
  { label: 'Mạnh', color: '#15803d' },
];

export const PasswordStrengthField: React.FC<PasswordStrengthFieldProps> = ({
  id,
  value,
  onChange,
  showPassword,
  onToggleShow,
  placeholder = '••••••••',
  autoComplete = 'new-password',
  required = false,
  minLength,
  leadingIcon,
  compact = false,
  showRules = true,
}) => {
  const rulesId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const [focused, setFocused] = useState(false);

  const checks = [
    { key: 'len', label: 'Ít nhất 8 ký tự', ok: value.length >= 8 },
    { key: 'case', label: 'Chữ hoa & thường', ok: /[a-z]/.test(value) && /[A-Z]/.test(value) },
    { key: 'num', label: 'Có chữ số', ok: /\d/.test(value) },
    { key: 'sym', label: 'Ký tự đặc biệt', ok: /[^A-Za-z0-9]/.test(value) },
  ];

  const passed = checks.filter(c => c.ok).length;
  const level = !value ? 0 : value.length < 8 ? 1 : Math.min(4, Math.max(1, passed));
  const meta = LEVELS[level];
  const showPanel = focused && value.length > 0;

  return (
    <div
      ref={rootRef}
      className={`ux-pw${showPassword ? ' is-show' : ''}${compact ? ' is-compact' : ''}`}
      style={{ '--lv': meta.color } as React.CSSProperties}
      onFocus={() => setFocused(true)}
      onBlur={e => {
        if (!rootRef.current?.contains(e.relatedTarget as Node | null)) {
          setFocused(false);
        }
      }}
    >
      <div className={`ux-pw-box${leadingIcon ? ' has-lead' : ''}`}>
        {leadingIcon && (
          <span className="ux-pw-lead" aria-hidden="true">
            {leadingIcon}
          </span>
        )}
        <input
          id={id}
          className="ux-pw-in"
          type={showPassword ? 'text' : 'password'}
          value={value}
          onChange={e => onChange(e.target.value)}
          placeholder={placeholder}
          autoComplete={autoComplete}
          required={required}
          minLength={minLength}
          aria-describedby={showRules ? rulesId : undefined}
        />
        <PasswordEyeButton show={showPassword} onToggle={onToggleShow} />
      </div>

      <div className={`ux-pw-panel${showPanel ? ' is-open' : ''}`} aria-hidden={!showPanel}>
        <div className="ux-pw-panel-inner">
          <div className="ux-pw-meter" aria-hidden="true">
            {[0, 1, 2, 3].map(idx => (
              <i key={idx} className={idx < level ? 'on' : ''} />
            ))}
          </div>
          <p className="ux-pw-lv">
            <span>Độ mạnh mật khẩu</span>
            <b aria-live="polite">{meta.label}</b>
          </p>
          {showRules && (
            <ul id={rulesId} className="ux-pw-rules">
              {checks.map(r => (
                <li key={r.key} className={`ux-pw-r${r.ok ? ' ok' : ''}`}>
                  <i aria-hidden="true">
                    <svg viewBox="0 0 20 20">
                      <path d="M5.5 10.5l3 3 6-6.5" />
                    </svg>
                  </i>
                  <span>{r.label}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};
