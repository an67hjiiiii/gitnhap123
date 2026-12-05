import React, { useId } from 'react';

export interface SidebarUploadAnim {
  id: number;
  fileName: string;
  fileSize: number;
  phase: 'uploading' | 'done' | 'error' | 'exiting';
  progress: number;
  errorText?: string;
  batchLabel?: string;
}

interface SidebarKnowledgeDropzoneProps {
  mode: 'empty' | 'overlay';
  isDrag: boolean;
  upload: SidebarUploadAnim | null;
  onPickFiles: () => void;
  disabled?: boolean;
}

const EXT_COLORS: Record<string, string> = {
  pdf: '#E5484D',
  doc: '#2B63D9',
  docx: '#2B63D9',
  xls: '#16804A',
  xlsx: '#16804A',
  csv: '#0D9488',
  md: '#4F46E5',
  markdown: '#4F46E5',
  sql: '#7C3AED',
  txt: '#64748B',
  png: '#8E4EC6',
  jpg: '#0284C7',
  jpeg: '#0284C7',
  tif: '#C27A12',
  tiff: '#C27A12',
};

const RING_CIRCUMFERENCE = 289;

function formatFileSize(bytes: number): string {
  if (bytes < 1048576) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
}

function getFileExt(name: string): string {
  const m = /\.([a-z0-9]+)$/i.exec(name);
  return (m ? m[1] : 'tệp').toLowerCase();
}

/**
 * Thẻ thả tài liệu cho khối Kho tri thức trên thanh bên (mẫu #432 nâng cấp).
 * Thiết kế đồng bộ kính mờ + icon men 3D của Studio, kết hợp hiệu ứng tài liệu rơi nảy và vòng tiến trình.
 */
export const SidebarKnowledgeDropzone: React.FC<SidebarKnowledgeDropzoneProps> = ({
  mode,
  isDrag,
  upload,
  onPickFiles,
  disabled = false,
}) => {
  const uid = useId().replace(/:/g, '');
  const isUp = upload !== null;
  const isErr = upload?.phase === 'error' || (upload?.phase === 'exiting' && Boolean(upload.errorText));
  const isDone = upload?.phase === 'done' || (upload?.phase === 'exiting' && !upload.errorText);
  const isOut = upload?.phase === 'exiting';
  const showDrag = isDrag && !isUp;

  const progress = upload ? Math.max(0, Math.min(100, upload.progress)) : 0;
  const dashOffset = Number((RING_CIRCUMFERENCE * (1 - progress / 100)).toFixed(1));
  const ext = upload ? getFileExt(upload.fileName) : 'pdf';
  const tagColor = EXT_COLORS[ext] || '#6B7280';
  const tagLabel = ext.slice(0, 4).toUpperCase();
  const ringGradId = `${uid}-${isErr ? 'err' : isDone ? 'done' : 'acc'}`;

  let pillText = '';
  let liveText = '';
  if (upload) {
    if (isErr) {
      const errMsg = upload.errorText || 'Lỗi tải tệp';
      pillText = errMsg;
      liveText = `${upload.fileName}: ${errMsg}`;
    } else if (isDone) {
      pillText = formatFileSize(upload.fileSize);
      liveText = `Đã nạp ${upload.fileName} (${formatFileSize(upload.fileSize)})`;
    } else {
      const pct = Math.round(progress);
      pillText = upload.batchLabel ? `${pct}% · ${upload.batchLabel}` : `${pct}%`;
      liveText = `Đang tải lên ${upload.fileName} ${pct}%`;
    }
  } else if (showDrag) {
    liveText = 'Thả tệp vào đây để tải lên';
  }

  const rootCls = [
    'ux-kdz',
    mode === 'empty' ? 'is-empty' : 'is-overlay',
    showDrag ? 'is-drag' : '',
    isUp ? 'is-up' : '',
    isDone ? 'is-done' : '',
    isErr ? 'is-err' : '',
    isOut ? 'is-out' : '',
  ]
    .filter(Boolean)
    .join(' ');

  const triggerPick = () => {
    if (!disabled && !isUp) onPickFiles();
  };

  return (
    <div className={rootCls}>
      <div
        className="ux-kdz-dz"
        tabIndex={mode === 'empty' && !isUp ? 0 : -1}
        role="button"
        aria-label="Nạp tài liệu vào kho tri thức"
        aria-disabled={disabled || isUp}
        onClick={triggerPick}
        onKeyDown={e => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            triggerPick();
          }
        }}
      >
        <div className="ux-kdz-idle">
          <div className="ux-kdz-emblem" aria-hidden="true">
            <span className="ux-kdz-leaf is-l">
              <i />
              <i />
            </span>
            <span className="ux-kdz-leaf is-r">
              <i />
              <i />
            </span>
            <span className="ux-kdz-orb">
              <svg viewBox="0 0 24 24">
                <path d="M12 16V5.5M7.5 9.8 12 5.2l4.5 4.6" />
                <path d="M5.5 15.5v2a2.2 2.2 0 0 0 2.2 2.2h8.6a2.2 2.2 0 0 0 2.2-2.2v-2" />
              </svg>
            </span>
          </div>

          <b className="ux-kdz-ttl">Nạp tài liệu vào kho</b>
          <b className="ux-kdz-ttl is-alt" aria-hidden="true">
            Thả tệp vào đây
          </b>
          <small className="ux-kdz-meta">Kéo thả từ máy · tối đa 20 MB</small>

          <button
            type="button"
            className="ux-kdz-cta"
            tabIndex={-1}
            disabled={disabled || isUp}
            onClick={e => {
              e.stopPropagation();
              triggerPick();
            }}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true">
              <path d="M8 3.2v9.6M3.2 8h9.6" />
            </svg>
            <span>Chọn tài liệu</span>
          </button>

          {mode === 'empty' && <span className="ux-kdz-fmts">PDF · DOCX · XLSX · SQL · Ảnh</span>}
        </div>

        <div className="ux-kdz-up" aria-hidden={!isUp}>
          <div className="ux-kdz-st">
            <svg className="ux-kdz-ring" viewBox="0 0 100 100">
              <defs>
                <linearGradient id={`${uid}-acc`} x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#60a5fa" />
                  <stop offset="100%" stopColor="#1d66c9" />
                </linearGradient>
                <linearGradient id={`${uid}-done`} x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#34d399" />
                  <stop offset="100%" stopColor="#15803d" />
                </linearGradient>
                <linearGradient id={`${uid}-err`} x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#f87171" />
                  <stop offset="100%" stopColor="#dc2626" />
                </linearGradient>
              </defs>
              <circle className="tk" cx="50" cy="50" r="46" />
              <circle
                className="pg"
                cx="50"
                cy="50"
                r="46"
                style={{
                  stroke: `url(#${ringGradId})`,
                  strokeDasharray: RING_CIRCUMFERENCE,
                  strokeDashoffset: dashOffset,
                }}
              />
            </svg>

            {upload && (
              <svg
                key={upload.id}
                className="ux-kdz-doc"
                viewBox="0 0 48 58"
                style={{ ['--tag-c' as string]: tagColor }}
              >
                <path
                  className="pp"
                  d="M7 1.5h23.5L45.5 16.5V50a6.5 6.5 0 0 1-6.5 6.5H9A6.5 6.5 0 0 1 2.5 50V8A6.5 6.5 0 0 1 9 1.5z"
                />
                <path className="fd" d="M30.5 1.5V12a4.5 4.5 0 0 0 4.5 4.5h10.5z" />
                <rect className="ux-kdz-ln" x="9" y="21.5" width="21" height="2.6" rx="1.3" />
                <rect className="ux-kdz-ln" x="9" y="27.5" width="28" height="2.6" rx="1.3" />
                <rect className="ux-kdz-ln is-short" x="9" y="33.5" width="17" height="2.6" rx="1.3" />
                <rect className="tg" x="6" y="40" width="36" height="13" rx="4" />
                <text x="24" y="49" textAnchor="middle">
                  {tagLabel}
                </text>
              </svg>
            )}

            <span className="ux-kdz-ok">
              <svg viewBox="0 0 24 24">
                <path d="m5.5 12.5 4.2 4.2L18.5 7.5" />
              </svg>
            </span>
          </div>

          {upload && (
            <p className="ux-kdz-nm" title={upload.fileName}>
              <span>{upload.fileName}</span>
              <span className="ux-kdz-pill">{pillText}</span>
            </p>
          )}
        </div>
      </div>

      <p className="ux-kdz-live" role="status" aria-live="polite">
        {liveText}
      </p>
    </div>
  );
};
