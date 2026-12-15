// Mọi bài đã viết: tìm cả trong nội dung, xếp theo ngày, mở lại, đổi tên, xóa.
import React, { useEffect, useRef, useState } from 'react';
import { Check, Lock, Pencil, Search, Trash2 } from 'lucide-react';
import { ComposerTemplate, deleteReport, listReports, REPORT_PAGE, SavedReport, setReportMeta } from '../../services/api';
import { serverDate } from '../../utils/time';
import { StudioModal } from '../StudioModal';
import { byId } from './parts';

const dayOf = (iso: string) => {
  const d = serverDate(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  return days <= 0 ? 'Hôm nay' : days === 1 ? 'Hôm qua' : days < 7 ? 'Trong tuần này' : d.toLocaleDateString('vi-VN', { month: 'long', year: 'numeric' });
};

export function HistoryModal({ templates, current, inOrg, onOpen, onClose, onChanged }: {
  templates: ComposerTemplate[]; current: string | null; inOrg: boolean; onOpen: (id: string) => void; onClose: () => void; onChanged: (gone?: string, renamed?: string) => void;
}) {
  const [q, setQ] = useState('');
  const [list, setList] = useState<SavedReport[] | null>(null);
  const [more, setMore] = useState(false);
  const [err, setErr] = useState('');
  const [name, setName] = useState<{ id: string; text: string } | null>(null);
  const turn = useRef(0);
  const load = async (offset: number) => {
    const mine = ++turn.current;
    try { const r = await listReports('composer', q.trim(), offset); if (mine !== turn.current) return; setList(p => offset && p ? [...p, ...r.filter(x => !p.some(y => y.report_id === x.report_id))] : r); setMore(r.length === REPORT_PAGE); setErr(''); }
    catch (e: any) { if (mine === turn.current) { setErr(e?.message || 'Không tải được lịch sử.'); setList(p => p ?? []); } }
  };
  useEffect(() => { const t = window.setTimeout(() => void load(0), q ? 300 : 0); return () => window.clearTimeout(t); }, [q]); // eslint-disable-line react-hooks/exhaustive-deps
  const rename = async () => {
    if (!name) return; const t = name.text.trim(); const id = name.id; setName(null);
    if (!t || t === list?.find(x => x.report_id === id)?.title) return;
    try { await setReportMeta(id, { title: t }); setList(p => p && p.map(x => x.report_id === id ? { ...x, title: t } : x)); onChanged(undefined, id === current ? t : undefined); } catch (e: any) { setErr(e?.message || 'Không đổi được tên.'); }
  };
  const remove = async (d: SavedReport) => {
    if (!window.confirm(`Xóa hẳn bài “${d.title}”? Không khôi phục được.`)) return;
    try { await deleteReport(d.report_id); setList(p => p && p.filter(x => x.report_id !== d.report_id)); onChanged(d.report_id); } catch (e: any) { setErr(e?.message || 'Không xóa được.'); }
  };
  let day = '';
  return <StudioModal labelId="cz-hi-t" title="Lịch sử soạn thảo" subtitle={inOrg ? 'Chỉ mình bạn thấy các bài này' : undefined} onClose={onClose}>
    <label className="cz-find"><Search size={16} /><input data-autofocus value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm theo tên hoặc nội dung" aria-label="Tìm trong lịch sử" /></label>
    {err && <p className="note is-error" role="alert">{err}</p>}
    {!list ? <p className="muted-line"><span className="spin is-dark" />Đang tải</p> : !list.length && !err ? <p className="cz-mut">{q ? 'Không có bài nào khớp.' : 'Chưa có bài nào. Văn bản viết xong sẽ tự lưu ở đây.'}</p>
      : <ul className="cz-hi">{[...list].sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? '')).map(d => {
        const when = d.updated_at ?? d.created_at, g = dayOf(when), head = g !== day; day = g;
        return <React.Fragment key={d.report_id}>{head && <li className="cz-hid">{g}</li>}
          <li className={d.report_id === current ? 'is-cur' : undefined}>
            {name?.id === d.report_id ? <form onSubmit={e => { e.preventDefault(); void rename(); }}><input autoFocus value={name.text} maxLength={200} onChange={e => setName({ ...name, text: e.target.value })} onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); setName(null); } }} aria-label="Tên mới" /><button type="submit" aria-label="Lưu tên"><Check size={17} /></button></form>
              : <><button type="button" className="cz-hio" disabled={d.locked} onClick={() => onOpen(d.report_id)}>{d.locked && <Lock size={15} />}<b>{d.title}</b><small>{[byId(templates, d.template_id ?? '')?.name, serverDate(when).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }), d.source_count ? `${d.source_count} tài liệu` : 'không dùng tài liệu', d.report_id === current ? 'đang mở' : ''].filter(Boolean).join(', ')}</small></button>
                {!d.locked && <button type="button" onClick={() => setName({ id: d.report_id, text: d.title })} aria-label={`Đổi tên ${d.title}`}><Pencil size={16} /></button>}
                <button type="button" onClick={() => void remove(d)} aria-label={`Xóa ${d.title}`}><Trash2 size={16} /></button></>}
          </li></React.Fragment>;
      })}</ul>}
    {more && <button type="button" className="cz-sky" onClick={() => void load(list!.length)}>Xem thêm</button>}
  </StudioModal>;
}
