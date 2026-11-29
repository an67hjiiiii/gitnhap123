// Sức khỏe kho: gom cảnh báo theo từng tài liệu của không gian đang mở. Mỗi tài liệu chỉ tính một lần.
type Issue = { level: 'high' | 'medium' | 'low'; code: string; message: string };
type Quality = { docs: { source_id: string; source_name: string; issues: Issue[] }[]; duplicates: { a: string; b: string; a_id: string; b_id: string; score: number; numbers_differ?: boolean }[] };
type Doc = { id: string; name: string; failed: boolean; typed: boolean };
export type HealthReason = { kind: 'failed' | 'quality' | 'type'; message: string; code?: string };
export type HealthRow = { id: string; name: string; reasons: HealthReason[] };

const wordsIn = (message: string) => Number(message.match(/(\d+) từ/)?.[1] ?? 0);

export function libraryHealth(q: Quality, docs: Doc[]) {
  const here = new Set(docs.map(d => d.id));
  const pairs = q.duplicates.filter(p => here.has(p.a_id) && here.has(p.b_id));
  const same = pairs.filter(p => !p.numbers_differ);
  const twins = new Set(same.flatMap(p => [p.a_id, p.b_id]));
  // cùng mẫu khác con số (báo giá, báo cáo tháng): không phải bản trùng, chỉ nhắc
  const template = new Set(pairs.filter(p => p.numbers_differ).flatMap(p => [p.a_id, p.b_id]).filter(id => !twins.has(id))).size;
  const paired = new Set(pairs.flatMap(p => [p.a_id, p.b_id]));
  // gom cặp thành nhóm: 6 bản giống nhau là 1 nhóm, không phải 15 cặp
  const groups: { ids: Set<string>; score: number }[] = [];
  for (const p of same) {
    const hit = groups.filter(g => g.ids.has(p.a_id) || g.ids.has(p.b_id));
    const g = hit[0] ?? { ids: new Set<string>(), score: 1 };
    if (!hit.length) groups.push(g);
    for (const o of hit.slice(1)) { o.ids.forEach(id => g.ids.add(id)); g.score = Math.min(g.score, o.score); groups.splice(groups.indexOf(o), 1); }
    g.ids.add(p.a_id).add(p.b_id); g.score = Math.min(g.score, p.score);
  }
  const nameOf = new Map(docs.map(d => [d.id, d.name]));
  const duplicates = groups.map(g => ({ key: [...g.ids].sort().join(), ids: [...g.ids], score: g.score, names: [...g.ids].map(id => nameOf.get(id)!).sort((a, b) => a.localeCompare(b, 'vi')) }));
  const issuesOf = new Map(q.docs.map(d => [d.source_id, d.issues]));
  const rows: HealthRow[] = [];
  let short = 0;
  for (const d of docs) {
    const brief = (i: Issue) => i.code === 'too_short' && (i.level === 'low' || wordsIn(i.message) >= 20);
    const every = issuesOf.get(d.id) ?? [];
    if (every.some(brief)) short++;
    // báo giá, thông báo vài chục từ là bình thường, kể cả khi máy chủ bản cũ xếp vào lỗi nặng
    const all = every.filter(i => !brief(i));
    const reasons: HealthReason[] = [];
    // lỗi lập chỉ mục luôn kèm "không trích được chữ": chỉ nêu một lần; cặp trùng đã có dòng riêng
    if (d.failed) reasons.push({ kind: 'failed', message: all.find(i => i.code === 'no_text')?.message ?? 'Chưa lập chỉ mục được. Hãy tải lại tệp.' });
    for (const i of all) {
      if (i.level === 'low' || (d.failed && i.code === 'no_text') || (paired.has(d.id) && /^(near_)?duplicate_doc/.test(i.code))) continue;
      reasons.push({ kind: 'quality', message: i.message, code: i.code });
    }
    if (!d.typed) reasons.push({ kind: 'type', message: 'Chưa phân loại. Chọn loại ở danh sách bên dưới.' });
    if (reasons.length) rows.push({ id: d.id, name: d.name, reasons });
  }
  const rank = { failed: 0, quality: 1, type: 2 };
  rows.sort((a, b) => rank[a.reasons[0].kind] - rank[b.reasons[0].kind] || a.name.localeCompare(b.name, 'vi'));
  const count = (k: HealthReason['kind']) => rows.filter(r => r.reasons.some(x => x.kind === k)).length;
  return { rows, duplicates, short, template, attention: new Set([...rows.map(r => r.id), ...twins]).size,
    quality: count('quality'), failed: count('failed'), untyped: count('type') };
}

export type Trouble = { id: string; name: string; bad: boolean; text: string };
const bare = (n: string) => n.replace(/\.[a-z0-9]{1,5}$/i, '');
/** Mỗi tài liệu một câu ngắn: nhìn vào là biết bị gì. Lỗi nặng đứng trước. */
export function troubles(h: ReturnType<typeof libraryHealth>, docs: { id: string; name: string }[]): Trouble[] {
  const out = new Map<string, Trouble>();
  const nameOf = new Map(docs.map(d => [d.id, d.name]));
  for (const g of h.duplicates) for (const id of g.ids) {
    const other = g.ids.filter(x => x !== id).map(x => nameOf.get(x) ?? '');
    out.set(id, { id, name: nameOf.get(id) ?? '', bad: false, text: `Giống ${bare(other[0])}${other.length > 1 ? ` và ${other.length - 1} tệp` : ''}` });
  }
  for (const r of h.rows) {
    const x = r.reasons[0];
    const near = x.message.split(': ').slice(1).join(': ').split(', ');
    const text = x.kind === 'failed' ? 'Không đọc được, hãy tải lại' : x.kind === 'type' ? 'Chưa rõ loại tài liệu'
      : x.code === 'no_text' ? 'Không có chữ, có thể là bản scan' : x.code === 'too_short' ? `Chỉ đọc được ${wordsIn(x.message)} từ` : x.code === 'low_text' ? 'Ít chữ, nhiều ký hiệu'
      : x.code === 'near_duplicate_docs' && near[0] ? `Có đoạn giống ${bare(near[0])}${near.length > 1 ? ` và ${near.length - 1} tệp` : ''}` : x.message;
    const old = out.get(r.id);
    if (!old || x.kind !== 'type') out.set(r.id, { id: r.id, name: r.name, bad: x.kind === 'failed' || x.code === 'no_text', text });
  }
  return [...out.values()].sort((a, b) => Number(b.bad) - Number(a.bad) || a.name.localeCompare(b.name, 'vi', { numeric: true }));
}
