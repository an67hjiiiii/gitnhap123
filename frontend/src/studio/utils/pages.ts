// Số trang của từng đoạn: kho gửi kèm danh sách tài liệu, mọi nơi ghi trích dẫn lấy từ đây.
// Tài liệu không có trang cố định (Word, Excel, Markdown) vẫn ghi "đoạn".
export type PageInfo = { name: string; pages: number; of: number[]; file: 'pdf' | 'image' | 'pending' | 'other' | null; secret: boolean };
const known = new Map<string, PageInfo>();

export const rememberPages = (id: string, info: PageInfo) => { known.set(id, info); };
export const forgetPages = () => known.clear();
export const pageInfo = (sourceId: string) => known.get(sourceId);

const split = (chunkId: string) => { const m = chunkId.match(/^(.*)_c(\d+)$/i); return m ? { sid: m[1], index: Number(m[2]) } : null; };
export const sourceOf = (chunkId: string) => split(chunkId)?.sid;
export function pageOf(chunkId: string): number | undefined {
  const c = split(chunkId);
  return c ? known.get(c.sid)?.of[c.index] : undefined;
}
/** "src_ab_c0011" → "trang 12" nếu biết trang, không thì "đoạn 12". */
export function partLabel(chunkId: string): string {
  const page = pageOf(chunkId);
  return page ? `trang ${page}` : `đoạn ${(split(chunkId)?.index ?? 0) + 1}`;
}
/** Có ảnh trang thật để xem không. */
export const canView = (sourceId: string) => { const i = known.get(sourceId); return i?.file === 'pdf' || i?.file === 'image'; };
export const lengthLabel = (d: { page_count?: number | null; chunks_count: number }) => d.page_count ? `${d.page_count} trang` : `${d.chunks_count} đoạn`;
