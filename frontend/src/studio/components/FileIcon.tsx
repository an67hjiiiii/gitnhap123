// Biểu tượng tệp theo định dạng, dùng chung mọi nơi hiện tài liệu. Bản 05/12 (kiểu A đã duyệt): trang giấy có bóng,
// góc gập đổ bóng, ruột trang theo loại (dòng chữ, lưới ô, trang chiếu, ảnh) và ô chữ màu kiểu bộ văn phòng.
// Màu giấy lấy từ biến CSS --fi-p0/--fi-p1/--fi-fold/--fi-ln/--fi-edge để chế độ tối đổi được.
import React, { useId } from 'react';

type Body = 'lines' | 'grid' | 'slide' | 'img';
const KIND: Record<string, { c: string; c2: string; t: string; b: Body }> = {
  doc: { c: '#2b6fd6', c2: '#1a56b8', t: 'W', b: 'lines' }, docx: { c: '#2b6fd6', c2: '#1a56b8', t: 'W', b: 'lines' },
  xls: { c: '#1d8a52', c2: '#146c3f', t: 'X', b: 'grid' }, xlsx: { c: '#1d8a52', c2: '#146c3f', t: 'X', b: 'grid' }, csv: { c: '#1d8a52', c2: '#146c3f', t: 'X', b: 'grid' },
  ppt: { c: '#d4562a', c2: '#b04218', t: 'P', b: 'slide' }, pptx: { c: '#d4562a', c2: '#b04218', t: 'P', b: 'slide' },
  pdf: { c: '#d93025', c2: '#b3261e', t: 'PDF', b: 'lines' },
  md: { c: '#475569', c2: '#334155', t: 'MD', b: 'lines' }, markdown: { c: '#475569', c2: '#334155', t: 'MD', b: 'lines' },
  txt: { c: '#64748b', c2: '#4b5563', t: 'TXT', b: 'lines' }, sql: { c: '#0e7490', c2: '#0b5d73', t: 'SQL', b: 'lines' },
  png: { c: '#7b4fd0', c2: '#6238b5', t: 'IMG', b: 'img' }, jpg: { c: '#7b4fd0', c2: '#6238b5', t: 'IMG', b: 'img' }, jpeg: { c: '#7b4fd0', c2: '#6238b5', t: 'IMG', b: 'img' },
  tif: { c: '#7b4fd0', c2: '#6238b5', t: 'IMG', b: 'img' }, tiff: { c: '#7b4fd0', c2: '#6238b5', t: 'IMG', b: 'img' },
};
export const extOf = (f: string) => (f.match(/\.([a-z0-9]+)$/i)?.[1] ?? '').toLowerCase();

const LN = 'var(--fi-ln,#cfd6df)', EDGE = 'var(--fi-edge,rgba(15,27,43,.14))';
function body(b: Body, c: string) {
  if (b === 'grid') return <><rect x="13.5" y="15.5" width="18" height="5.7" rx="1.5" fill={c} fillOpacity=".18" />
    <rect x="13.5" y="15.5" width="18" height="17" rx="1.5" fill="none" stroke={LN} strokeWidth="1.2" />
    <path d="M13.5 21.2h18M13.5 26.8h18M19.5 15.5v17M25.5 15.5v17" stroke={LN} strokeWidth="1.2" /></>;
  if (b === 'slide') return <><rect x="13" y="16" width="19" height="13" rx="1.6" fill={c} fillOpacity=".12" stroke={LN} strokeWidth="1.1" />
    <path d="M16 20h9" stroke={c} strokeOpacity=".55" strokeWidth="1.6" strokeLinecap="round" /><path d="M16 24h13" stroke={LN} strokeWidth="1.4" strokeLinecap="round" /></>;
  if (b === 'img') return <><rect x="13" y="15.5" width="19" height="16" rx="2" fill={c} fillOpacity=".1" /><circle cx="27.5" cy="20" r="2" fill={c} fillOpacity=".55" />
    <path d="M13 29.5l5-5.5 3.5 3.5 2.5-2.5 8 6.5v.5a2 2 0 0 1-2 2H15a2 2 0 0 1-2-2z" fill={c} fillOpacity=".45" /></>;
  return <path d="M14 18h17M14 22h17M14 26h17M14 30h12" stroke={LN} strokeWidth="1.7" strokeLinecap="round" />;
}

export function FileIcon({ name, size = 32, className = '' }: { name: string; size?: number; className?: string }) {
  const id = useId().replace(/:/g, '');
  const k = KIND[extOf(name)] ?? { c: '#64748b', c2: '#4b5563', t: 'TL', b: 'lines' as Body };
  const wide = k.t.length > 1;
  const [bx, by, bw, bh] = wide ? [1, 26, 25, 14] : [1, 22, 19, 18];
  return <svg className={`file-ico ${className}`.trim()} viewBox="0 0 40 48" width={size} height={size * 48 / 40} aria-hidden="true">
    <defs>
      <linearGradient id={`p${id}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" style={{ stopColor: 'var(--fi-p0,#fff)' }} /><stop offset="1" style={{ stopColor: 'var(--fi-p1,#f3f5f9)' }} /></linearGradient>
      <linearGradient id={`b${id}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={k.c} /><stop offset="1" stopColor={k.c2} /></linearGradient>
      <filter id={`s${id}`} x="-30%" y="-20%" width="160%" height="150%"><feDropShadow dx="0" dy="1.2" stdDeviation="1.1" floodColor="#0f1b2b" style={{ floodOpacity: 'var(--fi-sh,.16)' } as React.CSSProperties} /></filter>
    </defs>
    <path d="M8.5 2.5h17.5l10.5 10.5v30.5a3 3 0 0 1-3 3H8.5a3 3 0 0 1-3-3V5.5a3 3 0 0 1 3-3z" fill={`url(#p${id})`} stroke={EDGE} strokeWidth=".8" filter={`url(#s${id})`} />
    <path d="M26 2.5v7.5a3 3 0 0 0 3 3h7.5" fill="var(--fi-fold,#e6ebf2)" stroke={EDGE} strokeWidth=".8" strokeLinejoin="round" />
    <path d="M26 13h10.5l-3 2.5H26z" fill="#0f1b2b" fillOpacity=".06" />
    {body(k.b, k.c)}
    <rect x={bx} y={by} width={bw} height={bh} rx="3.2" fill={`url(#b${id})`} filter={`url(#s${id})`} />
    <rect x={bx + .5} y={by + .5} width={bw - 1} height={bh - 1} rx="2.8" fill="none" stroke="#fff" strokeOpacity=".22" />
    <text x={bx + bw / 2} y={by + bh / 2 + (wide ? 3.3 : 4.6)} textAnchor="middle" fill="#fff" fontSize={wide ? 9 : 13} fontWeight="800" fontFamily="Segoe UI, Inter, Arial, sans-serif">{k.t}</text>
  </svg>;
}
