// Sức khỏe kho: gom cảnh báo theo từng tài liệu của không gian đang mở. Mỗi tài liệu chỉ tính một lần.
type Issue = { level: 'high' | 'medium' | 'low'; code: string; message: string; other_id?: string | null };
type Quality = { docs: { source_id: string; source_name: string; issues: Issue[] }[]; duplicates: { a: string; b: string; a_id: string; b_id: string; score: number; numbers_differ?: boolean }[] };
type Doc = { id: string; name: string; failed: boolean; typed: boolean };
export type HealthReason = { kind: 'failed' | 'quality' | 'type'; message: string; code?: string; level?: string; other_id?: string };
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
      reasons.push({ kind: 'quality', message: i.message, code: i.code, level: i.level, other_id: i.other_id ?? undefined });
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

export type TroubleAct = 'reload' | 'compare' | 'conflict' | 'profile' | 'type';
/** bad: AI không dùng được hoặc đọc thiếu phần lớn (chấm đỏ). Còn lại: dùng được nhưng nên xem (chấm cam). */
export type Trouble = { id: string; name: string; bad: boolean; text: string; act: TroubleAct; other?: string };
export type Conflict = { a_id: string; b_id: string };
const bare = (n: string) => n.replace(/\.[a-z0-9]{1,5}$/i, '');

/** Mâu thuẫn đã kết luận trong các báo cáo đã lưu (mới nhất trước). DS-18: chỉ bỏ kết luận cũ cho cặp thực sự đã có kết luận hợp lệ (không phải ERROR/chưa xét). */
export function savedConflicts(payloads: any[]): Conflict[] {
  const judgedPairs = new Set<string>();
  const out = new Map<string, Conflict>();
  for (const p of payloads) {
    const resolvedInThisReport = new Set<string>();
    for (const x of Array.isArray(p?.pairs) ? p.pairs : []) {
      const a = x?.a?.source_id, b = x?.b?.source_id;
      if (!a || !b || a === b) continue;
      const pairKey = [a, b].sort().join('|');
      if (judgedPairs.has(pairKey)) continue;
      const verdict = p.review?.[x.pair_id] ?? p.results?.[x.pair_id]?.verdict;
      if (verdict && verdict !== 'ERROR') {
        resolvedInThisReport.add(pairKey);
        if (verdict === 'CONTRADICTION') out.set(pairKey, { a_id: a, b_id: b });
      }
    }
    for (const pk of resolvedInThisReport) judgedPairs.add(pk);
  }
  return [...out.values()];
}

/** Mỗi tài liệu một câu ngắn và một việc để làm. Lỗi nặng đứng trước. */
export function troubles(h: ReturnType<typeof libraryHealth>, docs: { id: string; name: string }[], conflicts: Conflict[] = []): Trouble[] {
  const nameOf = new Map(docs.map(d => [d.id, d.name]));
  const found: (Trouble & { rank: number })[] = [];
  const add = (id: string, rank: number, text: string, act: TroubleAct, other?: string) => {
    const name = nameOf.get(id);
    if (name !== undefined) found.push({ id, name, bad: rank < 10, text, act, other, rank });
  };
  const plus = (n: number) => n > 1 ? ` và ${n - 1} tệp` : '';
  for (const r of h.rows) for (const x of r.reasons) {
    if (x.kind === 'failed') add(r.id, 0, 'Không đọc được', 'reload');
    else if (x.kind === 'type') add(r.id, 40, 'Chưa rõ loại tài liệu', 'type');
    else switch (x.code) {
      case 'no_text': add(r.id, 1, 'Không có chữ, có thể là bản scan', 'reload'); break;
      case 'too_short': add(r.id, 2, `Chỉ đọc được ${wordsIn(x.message)} từ`, 'reload'); break;
      case 'garbled': add(r.id, 3, 'Chữ bị vỡ, khó đọc', 'reload'); break;
      case 'encoding': add(r.id, 4, 'Có ký tự bị lỗi', 'reload'); break;
      case 'pages_unread': add(r.id, x.level === 'high' ? 5 : 21, `${x.message.split(' không đọc')[0]} không đọc được`, 'reload'); break;
      case 'replaced': add(r.id, 10, x.message.replace(/^Bị thay thế\/bãi bỏ bởi /, 'Đã bị thay bởi ').replace(/ \(văn bản.*/, '').replace(/\.$/, ''), x.other_id ? 'compare' : 'profile', x.other_id); break;
      case 'near_duplicate_docs': { const near = x.message.split(': ').slice(1).join(': ').split(', '); add(r.id, 22, `Có đoạn giống ${bare(near[0] ?? '')}${plus(near.length)}`, 'profile'); break; }
      case 'duplicate_chunks': add(r.id, 24, `${x.message.match(/^\d+/)?.[0] ?? 'Nhiều'} đoạn lặp lại trong tệp`, 'profile'); break;
      case 'pages_picture': add(r.id, 23, `${x.message.match(/^\d+/)?.[0] ?? 'Nhiều'} trang chủ yếu là hình`, 'profile'); break;
      case 'low_text': add(r.id, 25, 'Ít chữ, nhiều ký hiệu', 'profile'); break;
      default: add(r.id, 30, x.message, 'profile');
    }
  }
  for (const c of conflicts) for (const [me, other] of [[c.a_id, c.b_id], [c.b_id, c.a_id]]) {
    if (nameOf.has(other)) add(me, 11, `Khác số liệu với ${bare(nameOf.get(other)!)}`, 'conflict', other);
  }
  for (const g of h.duplicates) for (const id of g.ids) {
    const rest = g.ids.filter(x => x !== id);
    add(id, 12, `Giống ${bare(nameOf.get(rest[0]) ?? '')}${plus(rest.length)}`, 'compare', rest[0]);
  }
  const best = new Map<string, Trouble & { rank: number }>();
  for (const t of found) if (!best.has(t.id) || t.rank < best.get(t.id)!.rank) best.set(t.id, t);
  return [...best.values()].sort((a, b) => a.rank - b.rank || a.name.localeCompare(b.name, 'vi', { numeric: true })).map(({ rank, ...t }) => t);
}
