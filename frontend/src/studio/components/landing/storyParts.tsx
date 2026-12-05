import type { CSSProperties, ReactNode } from 'react';

// Giấy tờ và máy tính bảng dùng chung cho phần câu chuyện 4 mục. Nội dung là ví dụ minh họa.
/* ---------- Tài liệu giấy ---------- */
export function Contract({ hl, style, dim }: { hl?: boolean; style?: CSSProperties; dim?: boolean }) {
  return (
    <div className={`pp pp-pdf${dim ? ' is-dim' : ''}`} style={style}>
      <span className="pp-tag pdf">PDF</span>
      <p className="pp-c">CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</p>
      <p className="pp-c pp-sub">Độc lập – Tự do – Hạnh phúc</p>
      <p className="pp-t">HỢP ĐỒNG BẢO TRÌ PHẦN MỀM</p>
      <p className="pp-c pp-sub">Số: 12/2026/HĐBT</p>
      <p className="pp-h">Điều 4. Thời gian xử lý sự cố</p>
      <p>Bên B tiếp nhận yêu cầu trong giờ hành chính và khắc phục theo mức độ ưu tiên đã thỏa thuận.</p>
      <p className="pp-h">Điều 5. Phạt vi phạm</p>
      <p>Bên B chậm tiến độ chịu phạt theo từng ngày, tối đa bằng mức trần ghi tại Phụ lục 2.</p>
      <p className="pp-h">Điều 6. Chấm dứt hợp đồng</p>
      <p className={hl ? 'pp-hl' : undefined}>Bên B được đơn phương chấm dứt hợp đồng khi báo trước 05 ngày làm việc.</p>
      <p className="pp-h">Điều 7. Giải quyết tranh chấp</p>
      <p>Tranh chấp được thương lượng; không thành thì đưa ra Tòa án có thẩm quyền.</p>
      <span className="pp-page">Trang 1/4</span>
    </div>
  );
}

export function Sheet({ style, dim }: { style?: CSSProperties; dim?: boolean }) {
  const rows = [['Bản quyền phần mềm', '420', '380'], ['Bảo trì máy chủ', '260', '255'], ['Đào tạo nội bộ', '90', '40'], ['Dự phòng', '120', '—']];
  return (
    <div className={`pp pp-xls${dim ? ' is-dim' : ''}`} style={style}>
      <span className="pp-tag xls">XLSX</span>
      <p className="pp-t pp-left">Ngân sách CNTT – Quý IV</p>
      <table>
        <thead><tr><th>Hạng mục</th><th>Kế hoạch</th><th>Đã chi</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r[0]}>{r.map((c, i) => <td key={i}>{c}</td>)}</tr>)}</tbody>
      </table>
      <span className="pp-page">Trang tính “Q4”</span>
    </div>
  );
}

export function Memo({ title, style, dim }: { title: string; style?: CSSProperties; dim?: boolean }) {
  return (
    <div className={`pp pp-doc${dim ? ' is-dim' : ''}`} style={style}>
      <span className="pp-tag doc">DOCX</span>
      <p className="pp-t pp-left">{title}</p>
      {Array.from({ length: 9 }, (_, i) => <i key={i} className="pp-ln" style={{ width: `${[96, 88, 92, 70, 94, 84, 90, 62, 80][i]}%` }} />)}
    </div>
  );
}

/* ---------- Máy tính bảng chạy giao diện Studio ---------- */
export function Tablet({ children, tilt = 'r' }: { children: ReactNode; tilt?: 'r' | 'l' | 'n' }) {
  return (
    <div className={`tb tb-${tilt}`}>
      <div className="tb-body">
        <i className="tb-cam" />
        <div className="tb-screen">
          <aside className="ui-side">
            <b className="ui-logo"><span>Q</span>OrchestrIQ</b>
            {['Không gian làm việc', 'Soạn thảo AI', 'Văn phòng Agent', 'Tài liệu', 'Kết quả & công việc', 'Tổng quan'].map((t, i) => (
              <span key={t} className={i === 0 ? 'is-on' : undefined}><i />{t}</span>
            ))}
          </aside>
          <div className="ui-main">{children}</div>
          <i className="tb-glare" />
        </div>
      </div>
      <i className="tb-shadow" />
    </div>
  );
}

export const Q = 'Hợp đồng bảo trì với Sông Hàn có gì bất lợi, ngân sách Quý IV còn đủ không?';

