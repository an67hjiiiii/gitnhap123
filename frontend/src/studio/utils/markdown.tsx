import React from 'react';
import { TableAutoChart } from '../components/TableAutoChart';

// Hiển thị markdown đơn giản từ đầu ra mô hình thành phần tử React (không dùng HTML thô, nên không có rủi ro chèn mã).
// Hỗ trợ thêm nút trích dẫn nội tuyến an toàn [[cite:chunk_id|nhãn]] để người dùng bấm mở thẳng đúng đoạn nguồn.
function inline(text: string, key: string, onCite?: (id: string) => void): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re = /(\[\[cite:[^|\]]+\|[^\]]+\]\]|\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith('[[cite:')) {
      const inner = t.slice(7, -2);
      const bar = inner.indexOf('|');
      const cid = bar >= 0 ? inner.slice(0, bar) : inner;
      const lbl = bar >= 0 ? inner.slice(bar + 1) : inner;
      out.push(
        onCite ? (
          <button key={`${key}-${i++}`} type="button" className="md-cite" onClick={() => onCite(cid)} title={`Mở đoạn trích dẫn (${cid})`}>{lbl}</button>
        ) : (
          <span key={`${key}-${i++}`} className="md-cite">({lbl})</span>
        )
      );
    } else if (t.startsWith('**')) out.push(<strong key={`${key}-${i++}`}>{t.slice(2, -2)}</strong>);
    else if (t.startsWith('`')) out.push(<code key={`${key}-${i++}`}>{t.slice(1, -1)}</code>);
    else out.push(<em key={`${key}-${i++}`}>{t.slice(1, -1)}</em>);
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// dấu | bên trong token trích dẫn [[cite:id|nhãn]] không phải ranh giới cột
const cells = (row: string) => row.trim().replace(/^\||\|$/g, '').split(/\|(?![^[]*\]\])/).map(c => c.trim());

export function Markdown({ text, enableCharts = false, onCite }: { text: string; enableCharts?: boolean; onCite?: (id: string) => void }) {
  const lines = text.replace(/\r/g, '').split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const k = `b${i}`;
    if (!line.trim()) { i++; continue; }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) { const Tag = (['h3', 'h3', 'h4', 'h5'] as const)[h[1].length - 1]; blocks.push(<Tag key={k}>{inline(h[2].replace(/\*\*/g, ''), k, onCite)}</Tag>); i++; continue; }
    if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { blocks.push(<hr key={k} />); i++; continue; }
    if (/^\s*\|/.test(line)) {
      const rows: string[] = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      const body = rows.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r));
      const [head, ...rest] = body;
      const headCells = head ? cells(head) : [];
      const bodyRows = rest.map(r => cells(r));
      blocks.push(
        <React.Fragment key={k}>
          <div className="md-table"><table>
            {head && <thead><tr>{headCells.map((c, j) => <th key={j}>{inline(c, `${k}h${j}`, onCite)}</th>)}</tr></thead>}
            <tbody>{bodyRows.map((rc, ri) => <tr key={ri}>{rc.map((c, j) => <td key={j}>{inline(c, `${k}r${ri}c${j}`, onCite)}</td>)}</tr>)}</tbody>
          </table></div>
          {enableCharts && headCells.length >= 2 && bodyRows.length >= 2 && (
            <TableAutoChart headers={headCells} rows={bodyRows} />
          )}
        </React.Fragment>
      );
      continue;
    }
    if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {
      const numMatch = line.match(/^\s*(\d+)[.)]\s+/);
      const ordered = Boolean(numMatch);
      const startNum = numMatch ? Number(numMatch[1]) : 1;
      const itemRe = ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*+]\s+/;
      const items: string[] = [];
      while (i < lines.length) {
        if (itemRe.test(lines[i])) {
          items.push(lines[i++].replace(itemRe, ''));
          continue;
        }
        // Gộp danh sách bị ngắt bởi dòng trống giữa các mục (tránh sinh nhiều <ol> đều đánh số 1.)
        if (!lines[i].trim() && i + 1 < lines.length && itemRe.test(lines[i + 1])) {
          i++;
          continue;
        }
        break;
      }
      blocks.push(
        ordered
          ? <ol key={k} start={startNum > 1 ? startNum : undefined}>{items.map((it, j) => <li key={j}>{inline(it, `${k}l${j}`, onCite)}</li>)}</ol>
          : <ul key={k}>{items.map((it, j) => <li key={j}>{inline(it, `${k}l${j}`, onCite)}</li>)}</ul>
      );
      continue;
    }
    if (/^\s*>\s?/.test(line)) {
      const q: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, ''));
      blocks.push(<blockquote key={k}>{inline(q.join(' '), k, onCite)}</blockquote>);
      continue;
    }
    if (/^```/.test(line)) {
      const code: string[] = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
      i++;
      blocks.push(<pre key={k} className="md-code">{code.join('\n')}</pre>);
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\s*>|\s*\||\s*([-*+]|\d+[.)])\s+|```|\s*-{3,}\s*$)/.test(lines[i])) para.push(lines[i++]);
    if (!para.length) { para.push(lines[i++]); }
    blocks.push(<p key={k}>{inline(para.join(' '), k, onCite)}</p>);
  }
  return <div className="md">{blocks}</div>;
}
