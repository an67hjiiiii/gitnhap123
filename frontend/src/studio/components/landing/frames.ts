export type Quad = [number, number][];

/** matrix3d đưa hình chữ nhật w×h về tứ giác [TL, TR, BR, BL] (px). */
export function quadMatrix(w: number, h: number, q: Quad): string {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q;
  const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3, dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
  const det = dx1 * dy2 - dx2 * dy1, g = (dx3 * dy2 - dx2 * dy3) / det, k = (dx1 * dy3 - dx3 * dy1) / det;
  const a = x1 - x0 + g * x1, b = x3 - x0 + k * x3, d = y1 - y0 + g * y1, e = y3 - y0 + k * y3;
  return `matrix3d(${[a / w, d / w, 0, g / w, b / h, e / h, 0, k / h, 0, 0, 1, 0, x0, y0, 0, 1].map(v => +v.toFixed(8)).join(',')})`;
}

/** Dãy khung hình dựng sẵn: giữ tệp nén trong bộ nhớ, chỉ giải mã vài khung quanh chỗ đang xem. */
export class FrameStrip {
  private blobs: (Blob | undefined)[] = [];
  private maps = new Map<number, ImageBitmap>();
  private busy = new Set<number>();
  private ac = new AbortController();
  private at = 0;
  private url: (i: number) => string;
  readonly count: number;
  private keep: number;
  constructor(url: (i: number) => string, count: number, keep = 7) { this.url = url; this.count = count; this.keep = keep; }

  async load(i: number) {
    const r = await fetch(this.url(i), { signal: this.ac.signal });
    if (r.ok) { this.blobs[i] = await r.blob(); if (Math.abs(i - this.at) <= this.keep) await this.decode(i); }
  }
  /** Tải mọi khung; khung lỗi bỏ qua, lúc vẽ dùng khung gần nhất. */
  async loadAll() { let k = 0; await Promise.all(Array.from({ length: 8 }, async () => { while (k < this.count && !this.ac.signal.aborted) { const i = k++; if (!this.blobs[i]) await this.load(i).catch(() => {}); } })); }
  get loaded() { return this.blobs.filter(Boolean).length; }

  private async decode(i: number) {
    const b = this.blobs[i];
    if (!b || this.maps.has(i) || this.busy.has(i)) return;
    this.busy.add(i);
    try { const m = await createImageBitmap(b); if (this.ac.signal.aborted || Math.abs(i - this.at) > this.keep + 1) m.close(); else this.maps.set(i, m); } finally { this.busy.delete(i); }
  }
  /** Khung thứ i, hoặc khung đã giải mã gần nhất. */
  get(i: number): ImageBitmap | undefined {
    this.at = i;
    for (let d = 0; d <= this.keep; d++) { void this.decode(i - d); void this.decode(i + d); }
    for (const [k, m] of this.maps) if (Math.abs(k - i) > this.keep + 1 && this.maps.size > 2) { m.close(); this.maps.delete(k); }
    for (let d = 0; d < this.count; d++) { const m = this.maps.get(i - d) ?? this.maps.get(i + d); if (m) return m; }
  }
  destroy() { this.ac.abort(); this.maps.forEach(m => m.close()); this.maps.clear(); this.blobs = []; }
}
