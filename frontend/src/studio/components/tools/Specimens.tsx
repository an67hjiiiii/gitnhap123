// Tờ kết quả mẫu của từng kỹ năng (trang Kỹ năng): hình dạng kết quả, không phải dữ liệu thật của người dùng.
import React from 'react';
import { Check, HelpCircle, Minus, Plus, X } from 'lucide-react';

type Mark = 'ok' | 'no' | 'ask';
const Dot = ({ m }: { m: Mark }) => <i className={`sp-dot is-${m}`}>{m === 'ok' ? <Check size={11} /> : m === 'no' ? <X size={11} /> : <HelpCircle size={11} />}</i>;
const Head = ({ t, c }: { t: string; c?: string }) => <header><b>{t}</b>{c && <em>{c}</em>}</header>;
const Line = ({ w }: { w: number }) => <s style={{ width: `${w}%` }} />;
const Checks = ({ t, rows }: { t: string; rows: [Mark, string, string][] }) => <><Head t={t} />
  <ul className="sp-rows">{rows.map(([m, x, c]) => <li key={x}><Dot m={m} /><span>{x}</span><em>{c}</em></li>)}</ul></>;
const Answer = ({ q, c }: { q: string; c: string }) => <><p className="sp-q">{q}</p><div className="sp-a"><Line w={96} /><Line w={88} /><Line w={62} /><em>{c}</em></div></>;
const ROSTER: [string, Mark, Mark][] = [['SV01', 'ok', 'ok'], ['SV02', 'no', 'ok'], ['SV03', 'ok', 'ok'], ['SV04', 'ok', 'no']];
const TRACE: [string, Mark, Mark, Mark][] = [['FR-01', 'ok', 'ok', 'ok'], ['FR-02', 'ok', 'no', 'ok'], ['FR-03', 'ok', 'ok', 'ask'], ['NFR-01', 'no', 'ok', 'ok']];
const PAPERS: [string, boolean][] = [['Đơn đề nghị', true], ['Bản sao giấy tờ tùy thân', true], ['Giấy xác nhận', false], ['Biên lai lệ phí', false]];

const MAP: Record<string, () => React.ReactNode> = {
  'education:lookup': () => <Answer q="Sinh viên được hoãn thi khi nào?" c="Quy chế, Điều 12" />,
  'business_hr:faq': () => <><Answer q="Báo nghỉ phép trước mấy ngày?" c="Nội quy, Điều 8" /><p className="sp-q is-more">Làm thêm giờ tính thế nào?</p></>,
  'general:conditions': () => <Checks t="Xét một trường hợp" rows={[['ok', 'Đủ thâm niên', 'Điều 4'], ['ok', 'Báo trước đúng hạn', 'Điều 5'], ['no', 'Đã bàn giao việc', 'Điều 6'], ['ask', 'Ngày phép còn lại', 'Thiếu dữ kiện']]} />,
  'general:criteria': () => <Checks t="Danh mục tiêu chí" rows={[['ok', 'Điều khoản thanh toán', 'Điều 3'], ['ok', 'Thời hạn thực hiện', 'Điều 2'], ['no', 'Điều khoản bảo mật', 'Không thấy'], ['ok', 'Xử lý tranh chấp', 'Điều 9']]} />,
  'education:roster': () => <><Head t="Danh sách lớp" c="Ngưỡng: Điều 7" /><div className="sp-table">
    <b>Mã</b><b>Điểm</b><b>Tín chỉ</b><b />{ROSTER.map(([a, x, y]) => <React.Fragment key={a}><span>{a}</span><Dot m={x} /><Dot m={y} />
      <em className={x === y ? 'is-ok' : 'is-no'}>{x === y ? 'Đạt' : 'Chưa đạt'}</em></React.Fragment>)}</div></>,
  'general:procedure': () => <><Head t="Quy trình" /><ol className="sp-steps">{[['Nộp đơn', 'Người lao động'], ['Xác nhận', 'Quản lý'], ['Phê duyệt', 'Giám đốc'], ['Lưu hồ sơ', 'Nhân sự']].map(([x, c]) => <li key={x}><span>{x}</span><em>{c}</em></li>)}</ol></>,
  'business_hr:approval': () => <><Head t="Ai duyệt đơn này?" /><div className="sp-chain"><span>Người gửi</span><i /><span>Trưởng phòng</span><i /><span className="is-on"><Check size={13} />Giám đốc</span></div><p className="sp-note">Vượt ngưỡng trưởng phòng<em>Điều 11</em></p></>,
  'legal_admin:dossier': () => <><Head t="Giấy tờ cần nộp" /><ul className="sp-rows is-box">{PAPERS.map(([x, on]) => <li key={x} className={on ? 'is-on' : ''}><i>{on && <Check size={11} />}</i><span>{x}</span></li>)}</ul></>,
  'legal_admin:compare': () => <div className="sp-diff"><div><b>Bản cũ</b><Line w={90} /><p className="is-del"><Minus size={11} />Báo trước 3 ngày</p><Line w={80} /><Line w={56} /></div><div><b>Bản mới</b><Line w={90} /><p className="is-add"><Plus size={11} />Báo trước 5 ngày</p><Line w={80} /><p className="is-add"><Plus size={11} />Điều 9 mới</p></div></div>,
  'legal_admin:validity': () => <div className="sp-valid"><div><b>Văn bản cũ</b><Line w={84} /><Line w={60} /><em className="is-no">Bị thay thế</em></div><i /><div className="is-on"><b>Văn bản mới</b><Line w={84} /><Line w={60} /><em className="is-ok">Còn hiệu lực</em></div></div>,
  'legal_admin:contract': () => <><Head t="Hợp đồng dịch vụ" /><Line w={94} /><Line w={86} /><p className="sp-mark">Bên B được đơn phương đổi phí</p><Line w={90} /><p className="sp-note is-no">Rủi ro: thiếu giới hạn đổi phí<em>Điều 5</em></p></>,
  'software:criteria': () => <><Head t="Yêu cầu và thiết kế" /><div className="sp-table is-trace"><b>Mã</b><b>CSDL</b><b>API</b><b>Bảo mật</b>{TRACE.map(([a, x, y, z]) => <React.Fragment key={a}><span>{a}</span><Dot m={x} /><Dot m={y} /><Dot m={z} /></React.Fragment>)}</div></>,
  'software:req_quality': () => <><Head t="NFR-01" c="Mơ hồ" /><p className="sp-req">Hệ thống phải phản hồi <mark>nhanh</mark>.</p><p className="sp-note is-ok">Nêu thời gian tối đa khi đo<em>ISO 29148</em></p></>,
  'software:design': () => <div className="sp-er"><div><b>khach_hang</b><span>id</span><span>ho_ten</span></div><i /><div><b>lich_hen</b><span>id</span><span>khach_hang_id</span><span>gio_hen</span></div><code>POST /lich-hen</code></div>,
  'business_hr:pay': () => <><Head t="Tiền làm thêm" c="Điều 14" /><div className="sp-calc"><span>Giờ làm<b>a</b></span><i><X size={12} /></i><span>Đơn giá<b>b</b></span><i><X size={12} /></i><span>Hệ số<b>c</b></span></div><p className="sp-sum">Thành tiền<b>a × b × c</b></p></>,
  'education:quiz': () => <><p className="sp-q">Khóa chính dùng để làm gì?</p><ul className="sp-quiz">{['Định danh từng dòng', 'Mã hóa dữ liệu', 'Sắp xếp bảng', 'Sao lưu dữ liệu'].map((x, i) => <li key={x} className={i ? '' : 'is-on'}><b>{'ABCD'[i]}</b>{x}</li>)}</ul></>,
};
export const Specimen: React.FC<{ id: string }> = ({ id }) => <div className="sp" aria-hidden="true">{MAP[id]?.()}</div>;
