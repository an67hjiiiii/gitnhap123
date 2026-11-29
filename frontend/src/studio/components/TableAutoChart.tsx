// Biểu đồ SVG tự động vẽ xác định (deterministic) trực tiếp từ bảng số liệu Markdown đã kiểm định.
// Không bịa số, không cần thư viện ngoài, hỗ trợ Biểu đồ cột · Thanh ngang · Biểu đồ tròn và Sáng/Tối.
import React, { useMemo, useState } from 'react';
import { BarChart3, ChevronDown, ChevronUp, PieChart } from 'lucide-react';

interface TableAutoChartProps {
  headers: string[];
  rows: string[][];
}

type ChartKind = 'bar' | 'hbar' | 'pie';

const SUMMARY_ROW_RE = /^\s*(?:tổng(?:\s+cộng)?|toàn\s+(?:trường|công\s+ty|hệ\s+thống)|tong\b|total\b|trung\s+bình\s+chung)/i;
const DATE_LIKE_RE = /\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b/;
const NUM_RE = /(?<![A-Za-z0-9/])([+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?|[+-]?\d+(?:[.,]\d+)?)/;

const PALETTE = ['#1d66c9', '#0f9d7a', '#d97706', '#7c3aed', '#dc2626', '#0284c7', '#059669', '#ea580c'];

function stripMd(raw: string): string {
  return (raw || '').replace(/[*`]/g, '').trim();
}

function parseVnNumber(raw: string): { value: number; unit: string } | null {
  const text = stripMd(raw);
  if (!text || DATE_LIKE_RE.test(text)) return null;
  const m = text.match(NUM_RE);
  if (!m) return null;
  let tok = m[1];
  if (tok.includes('.') && tok.includes(',')) {
    tok = tok.replace(/\./g, '').replace(',', '.');
  } else if (tok.includes(',')) {
    tok = tok.replace(',', '.');
  } else if ((tok.match(/\./g) || []).length >= 2 || /^[+-]?\d{1,3}\.\d{3}$/.test(tok)) {
    tok = tok.replace(/\./g, '');
  }
  const value = Number(tok);
  if (!Number.isFinite(value)) return null;
  const rest = text.slice((m.index ?? 0) + m[1].length).trim();
  const unitMatch = rest.match(/^(%|triệu|tỷ|nghìn|VNĐ|đ|ngày|tháng|giờ|SV|lượt|phiếu|đoạn)/i);
  return { value, unit: unitMatch ? unitMatch[1] : '' };
}

function formatShort(v: number, unit: string): string {
  const s = Math.abs(v) >= 1000
    ? v.toLocaleString('vi-VN', { maximumFractionDigits: 1 })
    : Number.isInteger(v)
      ? String(v)
      : v.toLocaleString('vi-VN', { maximumFractionDigits: 2 });
  return unit ? `${s}${unit === '%' ? '%' : ` ${unit}`}` : s;
}

type MetricSeries = {
  colIdx: number;
  label: string;
  unit: string;
  points: { name: string; value: number }[];
  hasNegative: boolean;
};

export const TableAutoChart: React.FC<TableAutoChartProps> = ({ headers, rows }) => {
  const seriesList = useMemo<MetricSeries[]>(() => {
    if (!headers.length || rows.length < 2) return [];
    const dataRows = rows.filter(r => r[0] && stripMd(r[0]) && !SUMMARY_ROW_RE.test(stripMd(r[0])));
    if (dataRows.length < 2) return [];

    const out: MetricSeries[] = [];
    for (let c = 1; c < headers.length; c++) {
      const pts: { name: string; value: number }[] = [];
      let unit = '';
      for (const r of dataRows.slice(0, 10)) {
        const parsed = parseVnNumber(r[c] || '');
        if (parsed) {
          pts.push({ name: stripMd(r[0]).slice(0, 28), value: parsed.value });
          if (!unit && parsed.unit) unit = parsed.unit;
        }
      }
      if (pts.length >= 2 && pts.some(p => p.value !== 0)) {
        out.push({
          colIdx: c,
          label: stripMd(headers[c]) || `Chỉ số ${c}`,
          unit,
          points: pts,
          hasNegative: pts.some(p => p.value < 0),
        });
      }
    }
    return out;
  }, [headers, rows]);

  const [open, setOpen] = useState(true);
  const [kind, setKind] = useState<ChartKind>('bar');
  const [seriesIdx, setSeriesIdx] = useState(0);

  if (!seriesList.length) return null;

  const active = seriesList[Math.min(seriesIdx, seriesList.length - 1)];
  const activeKind: ChartKind = kind === 'pie' && active.hasNegative ? 'bar' : kind;
  const maxVal = Math.max(...active.points.map(p => Math.abs(p.value)), 1);
  const sumPositive = active.points.reduce((acc, p) => acc + Math.max(0, p.value), 0) || 1;

  return (
    <div className="tac-box" aria-label={`Biểu đồ tự động: ${active.label}`}>
      <div className="tac-bar">
        <div className="tac-bar-left">
          <BarChart3 size={14} aria-hidden="true" />
          <b>Biểu đồ số liệu</b>
          {seriesList.length > 1 ? (
            <select
              className="tac-select"
              value={Math.min(seriesIdx, seriesList.length - 1)}
              onChange={e => setSeriesIdx(Number(e.target.value))}
              aria-label="Chọn chỉ số hiển thị biểu đồ"
            >
              {seriesList.map((s, idx) => (
                <option key={s.colIdx} value={idx}>{s.label}</option>
              ))}
            </select>
          ) : (
            <span className="tac-metric">{active.label}</span>
          )}
        </div>

        <div className="tac-bar-right">
          {open && (
            <div className="tac-modes" role="group" aria-label="Loại biểu đồ">
              <button type="button" className={activeKind === 'bar' ? 'is-on' : ''} onClick={() => setKind('bar')}>Cột</button>
              <button type="button" className={activeKind === 'hbar' ? 'is-on' : ''} onClick={() => setKind('hbar')}>Ngang</button>
              {!active.hasNegative && (
                <button type="button" className={activeKind === 'pie' ? 'is-on' : ''} onClick={() => setKind('pie')}>
                  <PieChart size={11} style={{ verticalAlign: '-1px', marginRight: 3 }} />Tròn
                </button>
              )}
            </div>
          )}
          <button type="button" className="tac-toggle" onClick={() => setOpen(v => !v)}>
            {open ? <><ChevronUp size={13} />Ẩn</> : <><ChevronDown size={13} />Xem biểu đồ</>}
          </button>
        </div>
      </div>

      {open && (
        <div className="tac-body">
          {activeKind === 'bar' && (() => {
            const n = active.points.length;
            const W = 640;
            const H = 225;
            const padL = 44;
            const padR = 16;
            const padT = 26;
            const padB = 54;
            const plotW = W - padL - padR;
            const plotH = H - padT - padB;
            const slot = plotW / n;
            const barW = Math.min(54, slot * 0.56);

            return (
              <svg className="tac-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Biểu đồ cột ${active.label}`}>
                {[0, 0.25, 0.5, 0.75, 1].map(f => {
                  const y = padT + plotH * (1 - f);
                  return (
                    <g key={f}>
                      <line x1={padL} x2={W - padR} y1={y} y2={y} className="tac-grid" />
                      <text x={padL - 6} y={y + 3} textAnchor="end" className="tac-axis">
                        {formatShort(Math.round(maxVal * f * 10) / 10, '')}
                      </text>
                    </g>
                  );
                })}
                {active.points.map((pt, i) => {
                  const h = Math.max(4, (Math.abs(pt.value) / maxVal) * plotH);
                  const x = padL + i * slot + (slot - barW) / 2;
                  const y = padT + plotH - h;
                  const color = PALETTE[i % PALETTE.length];
                  const shortLbl = pt.name.length > 15 ? `${pt.name.slice(0, 14)}…` : pt.name;
                  return (
                    <g key={`${pt.name}-${i}`}>
                      <rect x={x} y={y} width={barW} height={h} rx="6" fill={color} opacity="0.9">
                        <title>{`${pt.name}: ${formatShort(pt.value, active.unit)}`}</title>
                      </rect>
                      <text x={x + barW / 2} y={y - 6} textAnchor="middle" className="tac-val">
                        {formatShort(pt.value, active.unit)}
                      </text>
                      <text x={x + barW / 2} y={padT + plotH + 18} textAnchor="middle" className="tac-lbl">
                        {shortLbl}
                      </text>
                    </g>
                  );
                })}
              </svg>
            );
          })()}

          {activeKind === 'hbar' && (
            <div className="tac-hbars">
              {active.points.map((pt, i) => {
                const pct = Math.max(4, (Math.abs(pt.value) / maxVal) * 100);
                return (
                  <div key={`${pt.name}-${i}`} className="tac-hbar-row">
                    <span className="tac-hbar-lbl" title={pt.name}>{pt.name}</span>
                    <div className="tac-hbar-track">
                      <div className="tac-hbar-fill" style={{ width: `${pct}%`, background: PALETTE[i % PALETTE.length] }} />
                    </div>
                    <b className="tac-hbar-val">{formatShort(pt.value, active.unit)}</b>
                  </div>
                );
              })}
            </div>
          )}

          {activeKind === 'pie' && (() => {
            const R = 68;
            const C = 2 * Math.PI * R;
            let offset = 0;
            return (
              <div className="tac-pie-wrap">
                <svg className="tac-pie-svg" viewBox="0 0 180 180" role="img" aria-label={`Biểu đồ tròn ${active.label}`}>
                  {active.points.map((pt, i) => {
                    const frac = Math.max(0, pt.value) / sumPositive;
                    const len = frac * C;
                    const dash = `${len} ${C - len}`;
                    const curOffset = offset;
                    offset += len;
                    return (
                      <circle
                        key={`${pt.name}-${i}`}
                        cx="90"
                        cy="90"
                        r={R}
                        fill="none"
                        stroke={PALETTE[i % PALETTE.length]}
                        strokeWidth="26"
                        strokeDasharray={dash}
                        strokeDashoffset={-curOffset}
                        transform="rotate(-90 90 90)"
                      >
                        <title>{`${pt.name}: ${formatShort(pt.value, active.unit)} (${(frac * 100).toFixed(1)}%)`}</title>
                      </circle>
                    );
                  })}
                  <text x="90" y="87" textAnchor="middle" className="tac-pie-center">{active.points.length} mục</text>
                  <text x="90" y="103" textAnchor="middle" className="tac-pie-sub">{active.unit || 'tỷ trọng'}</text>
                </svg>
                <ul className="tac-legend">
                  {active.points.map((pt, i) => {
                    const pct = ((Math.max(0, pt.value) / sumPositive) * 100).toFixed(1);
                    return (
                      <li key={`${pt.name}-${i}`}>
                        <i style={{ background: PALETTE[i % PALETTE.length] }} />
                        <span>{pt.name}</span>
                        <b>{formatShort(pt.value, active.unit)} ({pct}%)</b>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
