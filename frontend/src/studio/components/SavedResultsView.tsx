// Kết quả đã lưu (đợt 6, mục 2b): mở lại những gì AI đã làm (hồ sơ tài liệu, mâu thuẫn, gói thiết kế, đánh giá…).
// Báo cáo lưu ở backend (/studio/reports) theo từng người; mở = đi tới công cụ đã tạo ra nó (công cụ tự nạp bản đã lưu).
import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowUpRight,
  BookOpen,
  ClipboardCheck,
  FileDown,
  FilePenLine,
  FileSearch,
  GitCompareArrows,
  Layers,
  ListChecks,
  MessageSquareText,
  Network,
  Pencil,
  RefreshCw,
  Save,
  Search,
  ShieldAlert,
  Trash2,
  Wrench,
  X,
} from 'lucide-react';
import { deleteReport, exportDocx, getChunk, getReport, listAllReports, SavedReport, updateReport } from '../services/api';
import { StudioModal } from './StudioModal';
import { Markdown } from '../utils/markdown';
import { saveBlob } from './analysis/exporters';
import type { NavigationTab } from '../types';
import '../styles/pages-2b.css';
import '../styles/results-hub.css';

type KindMeta = {
  label: string;
  tab?: NavigationTab;
  hue: 'blue' | 'amber' | 'green' | 'violet' | 'red' | 'slate';
  Icon: typeof FileSearch;
};

// loại báo cáo → tên hiển thị, trang công cụ mở lại được, màu nhận diện, biểu tượng nhất quán
const KINDS: Record<string, KindMeta> = {
  doc_profile: { label: 'Hồ sơ tài liệu', tab: 'documents', hue: 'blue', Icon: FileSearch },
  mindmap: { label: 'Sơ đồ tư duy', tab: 'documents', hue: 'blue', Icon: Network },
  consistency: { label: 'Kiểm tra mâu thuẫn', tab: 'consistency', hue: 'amber', Icon: GitCompareArrows },
  evaluation: { label: 'Phòng đánh giá', tab: 'evaluation', hue: 'green', Icon: ClipboardCheck },
  eval_set: { label: 'Bộ câu hỏi đánh giá', tab: 'evaluation', hue: 'green', Icon: ListChecks },
  design: { label: 'Gói thiết kế', tab: 'toolkit', hue: 'violet', Icon: Layers },
  req_quality: { label: 'Chất lượng yêu cầu', tab: 'toolkit', hue: 'violet', Icon: ClipboardCheck },
  security_review: { label: 'Rà soát bảo mật', tab: 'toolkit', hue: 'red', Icon: ShieldAlert },
  traceability: { label: 'Rà soát theo tiêu chí', tab: 'toolkit', hue: 'violet', Icon: ListChecks },
  criteria: { label: 'Danh mục tiêu chí', tab: 'toolkit', hue: 'violet', Icon: ListChecks },
  answer: { label: 'Câu trả lời', hue: 'blue', Icon: MessageSquareText }, // mở ngay tại đây, sửa trước khi xuất
  compare: { label: 'So sánh phiên bản', tab: 'compare', hue: 'amber', Icon: GitCompareArrows },
  composer: { label: 'Soạn thảo AI', tab: 'composer', hue: 'blue', Icon: FilePenLine },
};

// những công cụ tạo ra kết quả lưu được
const MAKERS: { tab: NavigationTab; title: string; desc: string; Icon: typeof FileSearch }[] = [
  { tab: 'composer', title: 'Soạn thảo AI đa tài liệu', desc: '11 Agent viết từng mục có trích dẫn, xuất Word/PDF', Icon: FilePenLine },
  { tab: 'documents', title: 'Lập hồ sơ tài liệu', desc: 'Tóm tắt, thuật ngữ, sơ đồ tư duy', Icon: FileSearch },
  { tab: 'consistency', title: 'Kiểm tra mâu thuẫn', desc: 'Phát hiện câu trái nhau giữa các tài liệu', Icon: GitCompareArrows },
  { tab: 'toolkit', title: 'Kỹ năng chuyên sâu', desc: 'Rà soát bảo mật, gói thiết kế, bộ câu hỏi…', Icon: Wrench },
  { tab: 'evaluation', title: 'Phòng đánh giá', desc: 'So sánh cách trả lời trên bộ câu hỏi chuẩn', Icon: ClipboardCheck },
];

type SortMode = 'newest' | 'oldest' | 'name';

const when = (r: SavedReport) => new Date(r.updated_at ?? r.created_at);
const DAY = 86400000;
function group(d: Date) {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  if (d >= start) return 'Hôm nay';
  if (d.getTime() >= start.getTime() - 6 * DAY) return '7 ngày qua';
  return 'Cũ hơn';
}

type Props = { onOpen: (tab: NavigationTab, report: SavedReport) => void; onGo: (tab: NavigationTab) => void };

/** Câu trả lời đã lưu: sửa nội dung trước khi xuất Word; nguồn đi kèm tệp. Mở đoạn nguồn thì máy chủ kiểm quyền lại. */
function AnswerViewer({ id, onClose }: { id: string; onClose: () => void }) {
  const [r, setR] = useState<SavedReport | null>(null);
  const [text, setText] = useState('');
  const [edit, setEdit] = useState(false);
  const [msg, setMsg] = useState('');
  const [src, setSrc] = useState<Record<string, string>>({});
  useEffect(() => {
    getReport(id)
      .then((x) => {
        setR(x);
        setText(x.payload?.markdown ?? '');
      })
      .catch((e) => setMsg(e.message));
  }, [id]);
  const cites: string[] = r?.payload?.citations ?? [];
  const openCite = (c: string) =>
    getChunk(c)
      .then((x) => setSrc((s) => ({ ...s, [c]: `${x.source_name}: ${x.text.slice(0, 400)}` })))
      .catch((e) => setSrc((s) => ({ ...s, [c]: e.message })));
  const withSources = () =>
    `# ${r?.payload?.question || r?.title}\n\n${text}` +
    (cites.length ? `\n\n## Nguồn\n\n${cites.map((c) => `- ${c}`).join('\n')}` : '');
  return (
    <StudioModal
      labelId="sav-answer"
      icon={<BookOpen size={18} />}
      title={r?.title || 'Câu trả lời đã lưu'}
      subtitle={r ? `Lưu lúc ${new Date(r.updated_at ?? r.created_at).toLocaleString('vi-VN')}` : 'Đang tải…'}
      onClose={onClose}
      footer={
        <>
          {msg && <span className="sav-msg">{msg}</span>}
          <button type="button" className="btn btn-ghost" onClick={() => setEdit((e) => !e)}>
            <Pencil size={14} />
            {edit ? 'Xem' : 'Sửa'}
          </button>
          {edit && (
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() =>
                r &&
                updateReport(r.report_id, { ...r.payload, markdown: text })
                  .then(() => setMsg('Đã lưu thay đổi'))
                  .catch((e) => setMsg(e.message))
              }
            >
              <Save size={14} />
              Lưu thay đổi
            </button>
          )}
          <button
            type="button"
            className="btn rh-btn-primary"
            disabled={!r}
            onClick={async () => {
              try {
                saveBlob(`tra-loi_${id.slice(-8)}.docx`, await exportDocx(withSources()));
              } catch (e: any) {
                setMsg(e.message);
              }
            }}
          >
            <FileDown size={14} />
            Xuất Word kèm nguồn
          </button>
        </>
      }
    >
      {r?.payload?.question && (
        <p className="sav-q">
          <b>Câu hỏi:</b> {r.payload.question}
        </p>
      )}
      {edit ? (
        <textarea
          className="sav-edit"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={14}
          aria-label="Sửa nội dung câu trả lời"
        />
      ) : (
        <div className="md">
          <Markdown text={text} />
        </div>
      )}
      {cites.length > 0 && (
        <div className="sav-cites">
          <b>Nguồn</b>
          {cites.map((c) => (
            <div key={c}>
              <button type="button" className="skc-cite" onClick={() => openCite(c)}>
                {r?.payload?.sources?.[cites.indexOf(c)] ?? c}
              </button>
              {src[c] && <small>{src[c]}</small>}
            </div>
          ))}
        </div>
      )}
    </StudioModal>
  );
}

export const SavedResultsView: React.FC<Props> = ({ onOpen, onGo }) => {
  const [viewing, setViewing] = useState<string | null>(null);
  const [rows, setRows] = useState<SavedReport[] | null>(null);
  const [kind, setKind] = useState('');
  const [q, setQ] = useState('');
  const [sort, setSort] = useState<SortMode>('newest');
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = (showSpin = false) => {
    setError('');
    if (showSpin) setRefreshing(true);
    listAllReports()
      .then(setRows)
      .catch((e) => setError(e.message))
      .finally(() => setRefreshing(false));
  };
  useEffect(() => {
    load(false);
  }, []);

  const all = rows ?? [];
  const byKind = useMemo(
    () =>
      Object.entries(all.reduce<Record<string, number>>((m, r) => ({ ...m, [r.kind]: (m[r.kind] || 0) + 1 }), {}))
        .sort((a, b) => b[1] - a[1]),
    [all],
  );

  const shown = useMemo(() => {
    const k = q.trim().toLowerCase();
    const filtered = all.filter((r) => {
      if (kind && r.kind !== kind) return false;
      if (!k) return true;
      const label = (KINDS[r.kind]?.label ?? r.kind).toLowerCase();
      return r.title.toLowerCase().includes(k) || label.includes(k);
    });
    return filtered.sort((a, b) => {
      if (sort === 'name') return a.title.localeCompare(b.title, 'vi');
      if (sort === 'oldest') return when(a).getTime() - when(b).getTime();
      return when(b).getTime() - when(a).getTime();
    });
  }, [all, kind, q, sort]);

  const groups = useMemo(() => {
    if (sort === 'name') {
      return shown.length ? [['Theo thứ tự A → Z', shown] as [string, SavedReport[]]] : [];
    }
    return shown.reduce<[string, SavedReport[]][]>((acc, r) => {
      const g = group(when(r));
      const last = acc[acc.length - 1];
      if (last && last[0] === g) last[1].push(r);
      else acc.push([g, [r]]);
      return acc;
    }, []);
  }, [shown, sort]);

  const latest = useMemo(
    () => (all.length > 0 ? all.reduce((a, b) => (when(b) > when(a) ? b : a)) : null),
    [all],
  );

  const openReport = (r: SavedReport) => {
    const k = KINDS[r.kind];
    if (r.kind === 'answer') {
      setViewing(r.report_id);
      return;
    }
    if (k?.tab) {
      onOpen(k.tab, r);
    }
  };

  const confirmDelete = async (r: SavedReport) => {
    setDeletingId(r.report_id);
    setError('');
    try {
      await deleteReport(r.report_id);
      setRows((v) => (v ?? []).filter((x) => x.report_id !== r.report_id));
      setConfirmId(null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setDeletingId(null);
    }
  };

  const isFiltered = Boolean(kind || q.trim());

  const summaryText =
    rows === null
      ? 'Đang tải danh sách kết quả đã lưu…'
      : all.length === 0
        ? 'Chưa có kết quả nào. Những gì bạn bấm “Lưu” trong các công cụ sẽ nằm tại đây để mở lại ngay.'
        : `${all.length} kết quả đã lưu${
            latest
              ? ` · gần nhất: “${latest.title}” lúc ${when(latest).toLocaleTimeString('vi-VN', {
                  hour: '2-digit',
                  minute: '2-digit',
                })} ngày ${when(latest).toLocaleDateString('vi-VN')}`
              : ''
          }`;

  return (
    <div className="sav-root">
      {viewing && <AnswerViewer id={viewing} onClose={() => setViewing(null)} />}

      <div className="sav-summary-strip">
        <p className="sav-summary-text" title={summaryText}>
          {summaryText}
        </p>
        <button
          type="button"
          className="rh-subtle-btn"
          onClick={() => load(true)}
          disabled={refreshing}
          aria-label="Tải lại danh sách kết quả"
        >
          <RefreshCw size={14} className={refreshing ? 'is-spinning' : ''} aria-hidden="true" />
          <span>Tải lại</span>
        </button>
      </div>

      {error && (
        <p className="note is-error" role="alert">
          {error}
        </p>
      )}

      <div className="sav-layout">
        <section className="rh-sheet sav-main" aria-label="Danh sách kết quả đã lưu">
          {all.length > 0 && (
            <div className="sav-toolbar">
              <div className="sav-controls">
                <label className="sav-search">
                  <Search size={15} aria-hidden="true" />
                  <input
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                    placeholder="Tìm theo tên tệp hoặc loại kết quả…"
                    aria-label="Tìm theo tên kết quả"
                  />
                  {q && (
                    <button
                      type="button"
                      className="sav-search-clear"
                      onClick={() => setQ('')}
                      aria-label="Xóa từ khóa tìm kiếm"
                    >
                      <X size={13} />
                    </button>
                  )}
                </label>

                <label className="sav-sort">
                  <span className="sr">Sắp xếp kết quả</span>
                  <select
                    value={sort}
                    onChange={(e) => setSort(e.target.value as SortMode)}
                    aria-label="Sắp xếp kết quả"
                  >
                    <option value="newest">Mới nhất</option>
                    <option value="oldest">Cũ nhất</option>
                    <option value="name">Tên A → Z</option>
                  </select>
                </label>
              </div>

              {byKind.length > 1 && (
                <nav className="sav-kinds" aria-label="Lọc theo loại">
                  <button
                    type="button"
                    className={!kind ? 'is-on' : ''}
                    aria-pressed={!kind}
                    onClick={() => setKind('')}
                  >
                    Tất cả <em>{all.length}</em>
                  </button>
                  {byKind.map(([k, n]) => (
                    <button
                      key={k}
                      type="button"
                      className={kind === k ? 'is-on' : ''}
                      aria-pressed={kind === k}
                      onClick={() => setKind(kind === k ? '' : k)}
                    >
                      {KINDS[k]?.label ?? k} <em>{n}</em>
                    </button>
                  ))}
                </nav>
              )}

              {isFiltered && (
                <div className="sav-filter-meta">
                  <span>
                    Hiển thị <b>{shown.length}</b> / {all.length} kết quả
                  </span>
                  <button
                    type="button"
                    className="sav-clear-link"
                    onClick={() => {
                      setKind('');
                      setQ('');
                    }}
                  >
                    Xóa bộ lọc
                  </button>
                </div>
              )}
            </div>
          )}

          {rows === null && !error && (
            <ul className="sav-skel rh-skel-pad" aria-hidden="true">
              <li />
              <li />
              <li />
              <li />
            </ul>
          )}

          {rows && all.length === 0 && (
            <div className="sav-empty">
              <span className="sav-empty-art" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              <b>Chưa lưu kết quả nào</b>
              <p>
                Lập hồ sơ một tài liệu hoặc chạy rà soát rồi bấm “Lưu”: bản tóm tắt, thuật ngữ và sơ đồ tư duy sẽ nằm gọn tại đây để mở lại tức thì.
              </p>
              <button
                type="button"
                className="btn rh-btn-primary"
                onClick={() => onGo('documents')}
              >
                <FileSearch size={15} />
                Lập hồ sơ tài liệu
              </button>
            </div>
          )}

          {all.length > 0 && shown.length === 0 && (
            <div className="sav-no-match">
              <p>Không tìm thấy kết quả phù hợp với bộ lọc hiện tại.</p>
              <button
                type="button"
                className="rh-subtle-btn"
                onClick={() => {
                  setKind('');
                  setQ('');
                }}
              >
                Hiện toàn bộ {all.length} kết quả
              </button>
            </div>
          )}

          {groups.map(([g, list]) => (
            <section key={g} className="sav-group" aria-label={g}>
              <header className="sav-group-head">
                <h3>{g}</h3>
                <em>{list.length}</em>
              </header>
              <ul className="sav-rows">
                {list.map((r) => {
                  const meta = KINDS[r.kind];
                  const Icon = meta?.Icon ?? FileSearch;
                  const canOpen = r.kind === 'answer' || Boolean(meta?.tab);
                  const isConfirming = confirmId === r.report_id;
                  const dt = when(r);
                  return (
                    <li
                      key={r.report_id}
                      className={`sav-row${canOpen ? ' is-clickable' : ''}${isConfirming ? ' is-confirming' : ''}`}
                      data-hue={meta?.hue ?? 'slate'}
                    >
                      <button
                        type="button"
                        className="sav-row-main"
                        disabled={!canOpen || isConfirming}
                        onClick={() => {
                          if (canOpen && !isConfirming) openReport(r);
                        }}
                      >
                        <span className="sav-row-ico" aria-hidden="true">
                          <Icon size={17} />
                        </span>

                        <div className="sav-row-body">
                          <b className="sav-title" title={r.title}>
                            {r.title}
                          </b>
                          <div className="sav-row-sub">
                            <span className="sav-tag">{meta?.label ?? r.kind}</span>
                            <span className="rh-dot" aria-hidden="true">·</span>
                            <time dateTime={dt.toISOString()}>
                              {dt.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })} ·{' '}
                              {dt.toLocaleDateString('vi-VN')}
                            </time>
                          </div>
                        </div>
                      </button>

                      <div className="sav-acts">
                        {isConfirming ? (
                          <div className="sav-confirm" role="group" aria-label={`Xác nhận xóa ${r.title}`}>
                            <button
                              type="button"
                              className="sav-del-yes"
                              disabled={deletingId === r.report_id}
                              onClick={() => confirmDelete(r)}
                            >
                              {deletingId === r.report_id ? 'Đang xóa…' : 'Xóa'}
                            </button>
                            <button
                              type="button"
                              className="sav-del-no"
                              disabled={deletingId === r.report_id}
                              onClick={() => setConfirmId(null)}
                            >
                              Hủy
                            </button>
                          </div>
                        ) : (
                          <>
                            {canOpen && (
                              <button
                                type="button"
                                className="sav-open-btn"
                                onClick={() => openReport(r)}
                              >
                                <span>Mở</span>
                                <ArrowUpRight size={14} aria-hidden="true" />
                              </button>
                            )}
                            <button
                              type="button"
                              className="sav-trash-btn"
                              onClick={() => setConfirmId(r.report_id)}
                              aria-label={`Xóa ${r.title}`}
                              title="Xóa kết quả này"
                            >
                              <Trash2 size={14} aria-hidden="true" />
                            </button>
                          </>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </section>

        <aside className="sav-side" aria-label="Công cụ tạo mới và phân bố">
          <section className="rh-sheet sav-panel sav-make">
            <header className="sav-panel-head">
              <h3>Tạo kết quả mới</h3>
            </header>
            <div className="sav-maker-list">
              {MAKERS.map(({ tab, title, desc: d, Icon }) => (
                <button
                  key={tab}
                  type="button"
                  className="sav-maker"
                  onClick={() => onGo(tab)}
                >
                  <span className="sav-maker-ico" aria-hidden="true">
                    <Icon size={16} />
                  </span>
                  <span className="sav-maker-txt">
                    <b>{title}</b>
                    <small>{d}</small>
                  </span>
                  <ArrowUpRight size={14} className="sav-maker-arrow" aria-hidden="true" />
                </button>
              ))}
            </div>
          </section>

          {byKind.length > 0 && (
            <section className="rh-sheet sav-panel sav-mix">
              <header className="sav-panel-head">
                <h3>Phân bố theo loại</h3>
                {kind && (
                  <button
                    type="button"
                    className="sav-clear-link"
                    onClick={() => setKind('')}
                  >
                    Bỏ lọc
                  </button>
                )}
              </header>
              <ul>
                {byKind.map(([k, n]) => {
                  const pct = Math.max(6, Math.round((n / all.length) * 100));
                  const active = kind === k;
                  return (
                    <li key={k} data-hue={KINDS[k]?.hue ?? 'slate'}>
                      <button
                        type="button"
                        className={`sav-mix-btn${active ? ' is-on' : ''}`}
                        aria-pressed={active}
                        onClick={() => setKind(active ? '' : k)}
                      >
                        <span className="sav-mix-row">
                          <span className="sav-mix-name">
                            <i className="sav-mix-dot" aria-hidden="true" />
                            {KINDS[k]?.label ?? k}
                          </span>
                          <b>{n}</b>
                        </span>
                        <span className="sav-mix-track" aria-hidden="true">
                          <span className="sav-mix-fill" style={{ width: `${pct}%` }} />
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
};
