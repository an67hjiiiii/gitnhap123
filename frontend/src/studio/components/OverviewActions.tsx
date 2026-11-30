// Tổng quan có hành động (Đợt 9): tiếp tục việc đang dở, cảnh báo kho, đơn chờ duyệt, tài liệu mới thay bản cũ.
// Mỗi thẻ dẫn tới đúng chỗ xử lý; số lấy từ máy chủ; không có gì thì thẻ nói rõ "không có", không bịa.
import React, { useEffect, useState } from 'react';
import { ArrowRight, ClipboardList, FileWarning, GitCompareArrows, MessageSquareText } from 'lucide-react';
import { listRequests, listWorkItems } from '../services/api';
import type { NavigationTab } from '../types';
import { serverDate } from '../utils/time';
import { hue } from './library/LibraryParts';

const TILE: Record<string, string> = { continue: 'blue', kb: 'orange', req: 'violet', watch: 'teal' };

type Conv = { conversation_id: string; title: string; updated_at: string };
const ago = (iso: string) => {
  const m = Math.round((Date.now() - serverDate(iso).getTime()) / 60000);
  return m < 1 ? 'vừa xong' : m < 60 ? `${m} phút trước` : m < 1440 ? `${Math.round(m / 60)} giờ trước` : `${Math.round(m / 1440)} ngày trước`;
};

export const OverviewActions: React.FC<{ recent: Conv[]; spaceId?: string; workspaceId?: number | string; onOpenConversation: (id: string) => void; onGo: (t: NavigationTab) => void }> = ({ recent, spaceId, workspaceId, onOpenConversation, onGo }) => {
  const [issues, setIssues] = useState<number | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  const [watch, setWatch] = useState<number | null>(null);
  useEffect(() => {
    let alive = true;
    listWorkItems().then(w => { if (!alive) return; const docs = (k: string[]) => new Set(w.open.filter(i => k.includes(i.kind)).flatMap(i => i.source_ids)).size;
      setIssues(docs(['quality', 'duplicate'])); setWatch(w.open.filter(i => i.kind === 'replace' || i.kind === 'conflict').length); })
      .catch(() => { if (alive) { setIssues(null); setWatch(null); } });
    if (spaceId) listRequests(spaceId).then(r => alive && setPending(r.to_me.filter(x => x.status === 'PENDING' && x.can_decide).length)).catch(() => alive && setPending(null));
    else setPending(null);
    return () => { alive = false; };
  }, [spaceId, workspaceId]);
  const last = recent[0];
  const card = (key: string, I: typeof ClipboardList, tone: string, title: string, body: React.ReactNode, cta: string, go: () => void, quiet = false) =>
    <button key={key} type="button" className={`oxa${quiet ? ' is-quiet' : ''}`} onClick={go} title={cta}>
      <span className="lx-tile" style={hue(TILE[key])} aria-hidden="true"><I size={19} /></span><span className="oxa-t"><b>{title}</b><small>{body}</small></span><span className="oxa-go" aria-hidden="true"><ArrowRight size={17} /></span>
    </button>;
  return (
    <section className="oxa-row" aria-label="Việc cần làm ngay">
      {card('continue', MessageSquareText, 'blue', 'Tiếp tục',
        last ? <>“{last.title || 'Không tên'}” · {ago(last.updated_at)}</> : 'Chưa có cuộc trò chuyện nào',
        last ? 'Mở cuộc trò chuyện' : 'Hỏi câu đầu tiên', () => last ? onOpenConversation(last.conversation_id) : onGo('orchestration'), !last)}
      {card('kb', FileWarning, issues ? 'amber' : 'green', 'Cảnh báo kho',
        issues === null ? 'Chưa tải được.' : issues ? `${issues} tài liệu trùng nhau hoặc khó đọc` : 'Không có vấn đề nào',
        'Mở Tài liệu', () => onGo('library'), !issues)}
      {spaceId && card('req', ClipboardList, pending ? 'violet' : 'green', 'Đơn chờ bạn duyệt',
        pending === null ? 'Chưa tải được.' : pending ? `${pending} đơn đang chờ.` : 'Không có đơn nào chờ bạn.',
        'Mở Đơn từ', () => onGo('tasks'), !pending)}
      {card('watch', GitCompareArrows, watch ? 'teal' : 'green', 'Bản mới, mâu thuẫn',
        watch === null ? 'Chưa tải được.' : watch ? `${watch} việc cần bạn xem` : 'Không có việc nào',
        watch ? 'Xem việc cần làm' : 'So sánh phiên bản', () => onGo(watch ? 'results' : 'compare'), !watch)}
    </section>
  );
};
