import { useEffect, useState } from 'react';
import { ArrowUp, CheckCircle2, FileText, Layers, Sparkles } from 'lucide-react';

// Hội thoại minh họa cho hero, không phải số liệu hay kết quả đo thật (thẻ ghi rõ "Ví dụ minh họa").
const DEMOS = [
  {
    q: 'Hợp đồng mua sắm quy định phạt chậm tiến độ thế nào?',
    a: 'Bên bán chịu phạt theo từng ngày chậm giao, tối đa bằng mức trần ghi trong hợp đồng. Cần đối chiếu thêm phụ lục thanh toán trước khi áp dụng.',
    agents: ['Pháp chế', 'Tài chính'],
    src: [['PDF', 'hop-dong.pdf', 'tr.12'], ['DOC', 'phu-luc.docx', 'tr.3']],
  },
  {
    q: 'Quy trình xin nghỉ phép năm gồm những bước nào?',
    a: 'Nhân viên gửi đơn trước thời hạn quy định, trưởng bộ phận duyệt, sau đó phòng nhân sự cập nhật bảng chấm công.',
    agents: ['Nhân sự', 'Kiểm định'],
    src: [['PDF', 'so-tay-nhan-su.pdf', 'tr.8'], ['DOC', 'quy-che.docx', 'tr.21']],
  },
  {
    q: 'Tóm tắt rủi ro chính trong báo cáo kiểm toán quý IV.',
    a: 'Ba nhóm rủi ro nổi bật: chứng từ thiếu chữ ký, công nợ quá hạn chưa đối soát và phân quyền truy cập hệ thống còn rộng.',
    agents: ['Tài chính', 'Rủi ro'],
    src: [['PDF', 'kiem-toan-q4.pdf', 'tr.5'], ['DOC', 'bien-ban.docx', 'tr.2']],
  },
] as const;

type Phase = 'typing' | 'thinking' | 'answer' | 'done';

export function HeroChatDemo({ live }: { live: boolean }) {
  const [idx, setIdx] = useState(0);
  const [phase, setPhase] = useState<Phase>(live ? 'typing' : 'done');
  const [n, setN] = useState(live ? 0 : 999); // số ký tự câu hỏi / số từ câu trả lời đã hiện
  const demo = DEMOS[idx];
  const words = demo.a.split(' ');

  useEffect(() => {
    if (!live) { setPhase('done'); setN(999); return; }
    let t = 0;
    if (phase === 'typing') t = n < demo.q.length ? window.setTimeout(() => setN(n + 1), 34) : window.setTimeout(() => { setPhase('thinking'); setN(0); }, 520);
    else if (phase === 'thinking') t = window.setTimeout(() => setPhase('answer'), 1300);
    else if (phase === 'answer') t = n < words.length ? window.setTimeout(() => setN(n + 1), 55) : window.setTimeout(() => setPhase('done'), 200);
    else t = window.setTimeout(() => { setIdx((idx + 1) % DEMOS.length); setN(0); setPhase('typing'); }, 4200);
    return () => window.clearTimeout(t);
  }, [live, phase, n, idx, demo.q.length, words.length]);

  const typed = phase === 'typing' ? demo.q.slice(0, n) : demo.q;
  const shown = phase === 'answer' ? words.slice(0, n).join(' ') : demo.a;

  return (
    <>
      <div className="hs-float hs-ask" aria-hidden="true">
        <div className="hs-float-in">
          <div className="hs-ask-head">
            <Sparkles size={14} />
            <span>Hỏi kho tài liệu</span>
            <em>Ví dụ minh họa</em>
          </div>
          <p className="hs-ask-field">
            {typed}
            {phase === 'typing' && <i className="hs-caret" />}
          </p>
          <div className="hs-ask-bar">
            <span className="hs-chip"><Layers size={12} />Toàn bộ kho</span>
            <span className={`hs-send${phase === 'typing' ? '' : ' is-sent'}`}><ArrowUp size={15} /></span>
          </div>
        </div>
      </div>

      <div className="hs-float hs-reply" data-phase={phase} aria-hidden="true">
        <div className="hs-float-in">
          <div className="hs-reply-head">
            <span className="hs-reply-mark">Q</span>
            <strong>OrchestrIQ</strong>
            <small className="hs-reply-note">Ví dụ minh họa</small>
            {phase === 'typing' || phase === 'thinking'
              ? <em className="hs-thinking">Đang đối chiếu<i /><i /><i /></em>
              : <em className="hs-verified"><CheckCircle2 size={13} />Đã đối chiếu {demo.src.length} nguồn</em>}
          </div>
          {phase === 'typing' || phase === 'thinking' ? (
            <div className="hs-skeleton"><i /><i /><i /></div>
          ) : (
            <>
              <p className="hs-reply-text">
                {shown}
                {phase === 'done' && <span className="hs-cites"><sup>1</sup><sup>2</sup></span>}
              </p>
              <div className="hs-reply-agents">
                {demo.agents.map((a) => <span key={a}>{a}</span>)}
              </div>
              {phase === 'done' && <ul className="hs-reply-src">
                {demo.src.map(([kind, name, page], i) => (
                  <li key={name} style={{ animationDelay: `${i * 90}ms` }}>
                    <b data-kind={kind}><FileText size={12} />{kind}</b>
                    <span>{name}</span>
                    <small>{page}</small>
                    <i>{i + 1}</i>
                  </li>
                ))}
              </ul>}
            </>
          )}
        </div>
      </div>
    </>
  );
}
