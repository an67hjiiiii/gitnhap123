// Đọc con số và loại việc từ câu nói thường để điền sẵn ô nhập của kỹ năng. Luật cố định, không gọi mô hình:
// chỉ lấy cái có thật trong câu, không đoán; người dùng vẫn thấy và sửa được trước khi chạy.

const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
const WORDS: Record<string, number> = { mot: 1, hai: 2, ba: 3, bon: 4, nam: 5, sau: 6, bay: 7, tam: 8, chin: 9, muoi: 10 };
const NUM = '(\\d+(?:[.,]\\d+)*|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)';
const val = (t?: string) => (t === undefined ? undefined : WORDS[t] !== undefined ? String(WORDS[t]) : t);
const first = (text: string, ...patterns: string[]) => { for (const p of patterns) { const m = text.match(new RegExp(p)); if (m) return val(m[1]); } return undefined; };

export type Said = { days?: string; notice?: string; left?: string; years?: string; months?: string; hours?: string; amount?: string; count?: number; kind?: 'leave' | 'advance' | 'purchase' | 'overtime'; dayType?: 'weekday' | 'rest' | 'holiday' };

/** "20 triệu" → 20.000.000; "1,5 tỷ" → 1.500.000.000; "300k" → 300.000; "5.000.000 đồng" giữ nguyên. */
export function money(text: string): string | undefined {
  const m = fold(text).match(/(\d+(?:[.,]\d+)*)\s*(ty|trieu|tr|nghin|ngan|k)\b|(\d{1,3}(?:[.,]\d{3})+)\s*(?:dong|d|vnd)?\b/);
  if (!m) return undefined;
  if (m[3]) return m[3].replace(/,/g, '.');
  const unit = { ty: 1e9, trieu: 1e6, tr: 1e6, nghin: 1e3, ngan: 1e3, k: 1e3 }[m[2]]!;
  const n = Number(/[.,]\d{3}(?:[.,]|$)/.test(m[1]) ? m[1].replace(/[.,]/g, '') : m[1].replace(',', '.')) * unit;
  return Number.isFinite(n) && n > 0 ? String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, '.') : undefined;
}

export function parseSay(raw: string): Said {
  const t = fold(raw);
  const notice = first(t, `(?:bao|gui don|xin) truoc ${NUM} ngay`);
  const left = first(t, `con(?: lai)? ${NUM} ngay phep`, `con ${NUM} phep`);
  const rest = t.replace(new RegExp(`(?:bao|gui don|xin) truoc ${NUM} ngay`), ' ').replace(new RegExp(`con(?: lai)? ${NUM} (?:ngay )?phep`), ' ');
  const out: Said = {
    notice, left,
    days: first(rest, `(?:nghi|xin|phep)(?: phep| om| om| viec)? ${NUM} ngay`, `(?<!ky )\\b${NUM} ngay`),
    years: first(t, `(?:lam|tham nien|cong tac|vao)(?: viec)?(?: duoc)? ${NUM} nam`, `${NUM} nam (?:tham nien|lam viec|cong tac)`),
    months: first(t, `(?:lam|cong tac)(?: viec)?(?: duoc)? ${NUM} thang`),
    hours: first(t, `${NUM} (?:gio|tieng)`),
    amount: money(raw),
    kind: /lam them|tang ca|ngoai gio/.test(t) ? 'overtime' : /tam ung/.test(t) ? 'advance' : /\bmua\b|mua sam|trang bi/.test(t) ? 'purchase' : /\bnghi\b|phep/.test(t) ? 'leave' : undefined,
    dayType: /ngay le|\btet\b/.test(t) ? 'holiday' : /cuoi tuan|chu nhat|thu bay|ngay nghi/.test(t) ? 'rest' : /ngay thuong/.test(t) ? 'weekday' : undefined,
  };
  const n = first(t, '(\\d+) cau');
  if (n) out.count = Number(n);
  return out;
}

/** Số gần nhất trong danh sách cho phép (câu hỏi ôn tập, hỏi đáp). */
export const nearest = (n: number | undefined, options: number[], fallback: number) => n === undefined ? fallback : options.reduce((a, b) => (Math.abs(b - n) < Math.abs(a - n) ? b : a));

/** Tài liệu được gọi tên trong câu: phải trùng từ hai chữ có nghĩa của tên tệp trở lên, và là tệp trùng nhiều nhất. */
export function namedDoc<T extends { source_file: string }>(raw: string, docs: T[]): T | undefined {
  const words = new Set(fold(raw).split(/[^a-z0-9]+/).filter(w => w.length > 1));
  const score = (d: T) => new Set(fold(d.source_file.replace(/\.\w+$/, '')).split(/[^a-z0-9]+/).filter(w => w.length > 1 && words.has(w))).size;
  const ranked = docs.map(d => ({ d, n: score(d) })).sort((a, b) => b.n - a.n);
  return ranked[0] && ranked[0].n >= 2 && ranked[0].n > (ranked[1]?.n ?? 0) ? ranked[0].d : undefined;
}
