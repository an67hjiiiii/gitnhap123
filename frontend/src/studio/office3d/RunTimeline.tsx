// Đợt 5 (23/11): dòng thời gian 2D "ai làm gì, mất bao lâu" trong mỗi câu trả lời. Bấm một người: văn phòng tua tới bước đó.
// 13/12: câu trả lời đã xong thì gấp sẵn thành một dòng; đang chạy thì vẫn mở để theo dõi.
import { CaretDownIcon, PathIcon } from '@phosphor-icons/react';
import type { TimelineGroup } from './timeline';
import { fmtMs } from './timeline';

export function RunTimeline({ groups, onSeek, live = false }: { groups: TimelineGroup[]; onSeek: (eventIndex: number) => void; live?: boolean }) {
  if (!groups.length) return null;
  const failed = groups.filter(g => g.state === 'fail').length;
  const chain = (
    <div className="ws-tl">
      {live && <span className="ws-tl-title" title="Thời gian đo lúc trình duyệt nhận sự kiện">Ai làm gì</span>}
      <ol aria-label="Ai làm gì trong lượt này">
        {groups.map((g, i) => (
          <li key={`${g.actor}-${i}`}>
            <button type="button" className={`is-${g.state}`} onClick={() => onSeek(g.eventIndex)}
              title={`${g.steps.join(' → ')}${g.state === 'fail' ? ' (chưa qua)' : ''}. Bấm để xem trong văn phòng`}>
              <b>{g.who}</b>{g.ms !== null && <span>{g.state === 'now' ? 'đang làm' : fmtMs(g.ms)}</span>}
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
  if (live) return chain;
  return (
    <details className="ws-tlx">
      <summary title="Thời gian lấy từ mốc đã lưu của lượt chạy"><PathIcon size={19} weight="duotone" aria-hidden="true" /><b>Ai làm gì</b>
        <span>{new Set(groups.map(g => g.actor)).size} Agent, {groups.length} bước</span>{failed > 0 && <em>{failed} bước chưa qua</em>}<CaretDownIcon className="ws-tlx-caret" size={13} aria-hidden="true" /></summary>
      {chain}
    </details>
  );
}
