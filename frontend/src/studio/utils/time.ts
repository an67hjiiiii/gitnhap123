// Backend lưu giờ UTC không kèm múi giờ (datetime.utcnow); thêm 'Z' để trình duyệt đổi đúng sang giờ máy.
export const serverDate = (s: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`);

/** Thời lượng tiếng Việt: dưới 60 giây giữ một chữ số thập phân ("12,3 giây"); từ 60 giây đổi sang phút ("1 phút", "1 phút 1 giây"). */
export function durationParts(ms: number): [string, string][] {
  const sec = Math.max(0, ms) / 1000;
  if (sec < 59.95) return [[sec.toLocaleString('vi-VN', { maximumFractionDigits: 1 }), 'giây']];
  const total = Math.round(sec), h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
  return [...(h ? [[String(h), 'giờ']] : []), ...(m ? [[String(m), 'phút']] : []), ...(s ? [[String(s), 'giây']] : [])] as [string, string][];
}
export const durationVi = (ms: number) => durationParts(ms).map(([n, u]) => `${n} ${u}`).join(' ');
