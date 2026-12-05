// Hàng đợi tải tệp, sống ngoài trang Tài liệu: chuyển trang khác tệp vẫn nạp tiếp.
// Máy chủ không báo phần trăm nên chỉ có trạng thái thật: chờ, đang nạp, xong, lỗi. Không giả tiến độ.
export type UploadState = 'wait' | 'run' | 'done' | 'fail' | 'same' | 'bad';
export type UploadItem = { key: number; ws: string; name: string; size: number; state: UploadState; error?: string; run: () => Promise<void> };

export const ACCEPT = ['pdf', 'docx', 'xlsx', 'csv', 'md', 'txt', 'sql', 'png', 'jpg', 'jpeg', 'tif', 'tiff'];
let items: UploadItem[] = [];
let seq = 0;
let epoch = 0;
let busy = false;
const subs = new Set<() => void>();
const set = (next: UploadItem[]) => { items = next; subs.forEach(f => f()); };
const patch = (key: number, p: Partial<UploadItem>) => set(items.map(i => i.key === key ? { ...i, ...p } : i));

export const getUploads = () => items;
export const onUploads = (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; };

export function checkFile(f: { name: string; size: number }, maxMb: number): string {
  const ext = f.name.includes('.') ? f.name.split('.').pop()!.toLowerCase() : '';
  if (!ACCEPT.includes(ext)) return 'Định dạng chưa hỗ trợ.';
  if (!f.size) return 'Tệp rỗng.';
  if (f.size > maxMb * 1_000_000) return `Tệp vượt quá ${maxMb} MB.`;
  return '';
}

/** Xếp tệp vào hàng đợi. Tệp trùng tên dừng lại chờ người dùng quyết định; tệp sai không gửi lên máy chủ. */
export function enqueue<F extends { name: string; size: number }>(files: F[], ws: string, names: string[], maxMb: number, send: (f: F) => Promise<void>) {
  const have = new Set(names.map(n => n.toLowerCase()));
  for (const i of items) if (i.ws === ws && (i.state === 'wait' || i.state === 'run')) have.add(i.name.toLowerCase());
  set([...items, ...files.map(f => {
    const error = checkFile(f, maxMb);
    const state: UploadState = error ? 'bad' : have.has(f.name.toLowerCase()) ? 'same' : 'wait';
    if (state === 'wait') have.add(f.name.toLowerCase());
    return { key: ++seq, ws, name: f.name, size: f.size, state, error: error || undefined, run: () => send(f) };
  })]);
  return pump();
}

export function startUpload(key: number) {
  const i = items.find(x => x.key === key);
  if (!i || (i.state !== 'fail' && i.state !== 'same')) return;
  patch(key, { state: 'wait', error: undefined });
  return pump();
}
/** Bỏ khỏi danh sách. Tệp đang gửi không hủy được (máy chủ đã nhận) nên giữ lại. */
export const dropUpload = (key: number) => set(items.filter(i => i.key !== key || i.state === 'run'));
export const clearDone = (ws: string) => set(items.filter(i => i.ws !== ws || i.state === 'run' || i.state === 'wait'));
/** Đăng xuất hoặc đổi tài khoản: bỏ hết để người sau không thấy tên tệp của người trước. */
export const resetUploads = () => { epoch++; busy = false; set([]); };

async function pump() {
  if (busy) return;
  busy = true;
  const mine = epoch;
  for (;;) {
    const next = items.find(i => i.state === 'wait');
    if (!next) break;
    patch(next.key, { state: 'run' });
    let result: Partial<UploadItem>;
    try { await next.run(); result = { state: 'done' }; }
    catch (e: any) { result = { state: 'fail', error: e?.message || 'Không tải được tệp.' }; }
    if (mine !== epoch) return;
    patch(next.key, result);
  }
  busy = false;
}
