// Sức khỏe kho: gom cảnh báo theo từng tài liệu của không gian đang mở. Mỗi tài liệu chỉ tính một lần.
type Issue = { level: 'high' | 'medium' | 'low'; code: string; message: string };
type Quality = { docs: { source_id: string; source_name: string; issues: Issue[] }[]; duplicates: { a: string; b: string; a_id: string; b_id: string; score: number }[] };
type Doc = { id: string; name: string; failed: boolean; typed: boolean };
export type HealthReason = { kind: 'failed' | 'quality' | 'type'; message: string };
export type HealthRow = { id: string; name: string; reasons: HealthReason[] };

export function libraryHealth(q: Quality, docs: Doc[]) {
  const here = new Set(docs.map(d => d.id));
  const duplicates = q.duplicates.filter(p => here.has(p.a_id) && here.has(p.b_id));
  const paired = new Set(duplicates.flatMap(p => [p.a_id, p.b_id]));
  const issuesOf = new Map(q.docs.map(d => [d.source_id, d.issues]));
  const rows: HealthRow[] = [];
  let short = 0;
  for (const d of docs) {
    const all = issuesOf.get(d.id) ?? [];
    if (all.some(i => i.code === 'too_short' && i.level === 'low')) short++;
    const reasons: HealthReason[] = [];
    // lỗi lập chỉ mục luôn kèm "không trích được chữ": chỉ nêu một lần; cặp trùng đã có dòng riêng
    if (d.failed) reasons.push({ kind: 'failed', message: all.find(i => i.code === 'no_text')?.message ?? 'Chưa lập chỉ mục được. Hãy tải lại tệp.' });
    for (const i of all) {
      if (i.level === 'low' || (d.failed && i.code === 'no_text') || (paired.has(d.id) && /^(near_)?duplicate_doc/.test(i.code))) continue;
      reasons.push({ kind: 'quality', message: i.message });
    }
    if (!d.typed) reasons.push({ kind: 'type', message: 'Chưa phân loại. Chọn loại ở danh sách bên dưới.' });
    if (reasons.length) rows.push({ id: d.id, name: d.name, reasons });
  }
  const rank = { failed: 0, quality: 1, type: 2 };
  rows.sort((a, b) => rank[a.reasons[0].kind] - rank[b.reasons[0].kind] || a.name.localeCompare(b.name, 'vi'));
  const count = (k: HealthReason['kind']) => rows.filter(r => r.reasons.some(x => x.kind === k)).length;
  return { rows, duplicates, short, attention: new Set([...rows.map(r => r.id), ...paired]).size,
    quality: count('quality'), failed: count('failed'), untyped: count('type') };
}
