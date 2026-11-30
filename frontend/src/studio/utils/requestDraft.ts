// Đơn vừa kiểm ở kỹ năng Duyệt đơn từ, chuyển sang thẻ Đơn từ để xem lại rồi gửi.
export type RequestDraft = { kind: string; title: string; details: string; days: string; check: Record<string, any> };
let draft: RequestDraft | null = null;

export const setRequestDraft = (d: RequestDraft) => { draft = d; };
export const peekRequestDraft = () => draft;
export const clearRequestDraft = () => { draft = null; };
