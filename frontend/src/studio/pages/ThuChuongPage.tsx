import type { CSSProperties, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Check, CheckCircle2, FileSpreadsheet, FileText, History, Layers, Sparkles } from 'lucide-react';
import '@fontsource/be-vietnam-pro/800.css';
import '@fontsource/be-vietnam-pro/900.css';
import { HERO_AGENTS } from '../components/landing/heroAgents';
import '../styles/thu-chuong.css';
import { Contract, Memo, Q, Sheet, Tablet } from '../components/landing/storyParts';
import { StoryV5 } from '../components/landing/StoryV5';

// Bảng duyệt nội dung và hình cho 4 mục câu chuyện. Tài liệu và câu trả lời là ví dụ minh họa.

/* ---------- 4 khung ---------- */
function Frame1() {
  return (
    <div className="fr fr-1">
      <Tablet>
        <p className="ui-q">{Q}</p>
        <div className="ui-a">
          <b>AI</b>
          <p>Hợp đồng có một số điều khoản cần lưu ý về thời hạn, chi phí và trách nhiệm các bên. Ngân sách Quý IV nhìn chung vẫn trong tầm kiểm soát, nên rà soát thêm các khoản phát sinh…</p>
        </div>
        <div className="ui-meter"><span>Đã nạp vào một lần hỏi</span><b><i style={{ width: '100%' }} /></b><em>18 tệp</em></div>
      </Tablet>
      <div className="fly">
        <Contract style={{ '--x': '-30px', '--y': '40px', '--r': '-9deg' } as CSSProperties} />
        <Sheet style={{ '--x': '120px', '--y': '10px', '--r': '6deg' } as CSSProperties} />
        <Memo title="Quy chế chi tiêu nội bộ" style={{ '--x': '60px', '--y': '90px', '--r': '-2deg' } as CSSProperties} />
      </div>
    </div>
  );
}

function Frame2() {
  return (
    <div className="fr fr-2">
      <Tablet>
        <p className="ui-q">{Q}</p>
        <div className="ui-a">
          <b>AI</b>
          <p>
            <mark>Hợp đồng không cho phép bên B tự chấm dứt.</mark> Ngân sách Quý IV <mark>đã chi hết phần dự phòng</mark>…
          </p>
          <span className="ui-warn"><AlertTriangle size={12} />Không câu nào ghi được nguồn</span>
        </div>
        <div className="ui-meter is-over"><span>Ngữ cảnh</span><b><i style={{ width: '100%' }} /></b><em>Vượt giới hạn · bị cắt bớt</em></div>
      </Tablet>
      <div className="fall">
        <Contract dim style={{ '--x': '40px', '--y': '0px', '--r': '14deg' } as CSSProperties} />
        <span className="fall-note">Điều 6 bị cắt khỏi ngữ cảnh</span>
      </div>
    </div>
  );
}

const CALLED: Record<string, string> = { business: 'Điều 5–6 · hop-dong.pdf', finance: 'Trang tính Q4 · ngan-sach.xlsx', integrator: 'Ghép câu trả lời' };
function Frame3() {
  return (
    <div className="fr fr-3">
      <Tablet tilt="n">
        <div className="ui-proc">
          <p className="ui-proc-h"><Layers size={14} />Quá trình xử lý</p>
          <p className="ui-step ok"><Check size={13} />Orchestrator lập kế hoạch: 2 nhiệm vụ</p>
          <p className="ui-step ok"><Check size={13} />Kế hoạch đã kiểm tra, đủ nghĩa vụ</p>
          <div className="ui-team">
            {HERO_AGENTS.map((a) => (
              <span key={a.id} className={CALLED[a.id] ? 'is-on' : undefined} style={{ '--ac': a.accent } as CSSProperties}>
                <img src={`/media/v3/ag_${a.id}.webp`} alt="" />
                <em>{a.shortName}</em>
              </span>
            ))}
          </div>
          <p className="ui-step"><i className="ui-spin" />Reviewer đang soát câu trả lời với tài liệu</p>
        </div>
      </Tablet>
      <div className="lanes">
        {Object.entries(CALLED).filter(([id]) => id !== 'integrator').map(([id, t]) => {
          const a = HERO_AGENTS.find((x) => x.id === id)!;
          return (
            <div key={id} className="lane" style={{ '--ac': a.accent } as CSSProperties}>
              <img src={`/media/v3/ag_${id}.webp`} alt="" />
              <div><strong>{a.name}</strong><small>{t}</small></div>
              {id === 'business' ? <Contract style={{ '--r': '-4deg' } as CSSProperties} /> : <Sheet style={{ '--r': '3deg' } as CSSProperties} />}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Frame4() {
  return (
    <div className="fr fr-4">
      <Tablet tilt="l">
        <p className="ui-q">{Q}</p>
        <div className="ui-a ui-cited">
          <b>AI</b>
          <p>Bên B được đơn phương chấm dứt hợp đồng khi báo trước 05 ngày làm việc.<span className="ui-cite is-hot">Điều 6 · tr.1</span></p>
          <p>Khoản dự phòng Quý IV chưa dùng tới; đào tạo nội bộ mới chi 40 trên 90.<span className="ui-cite">Trang tính Q4</span></p>
          <span className="ui-ok"><CheckCircle2 size={12} />Đã đối chiếu 2 nguồn · Reviewer đã soát</span>
        </div>
      </Tablet>
      <svg className="thread" viewBox="0 0 200 120" preserveAspectRatio="none" aria-hidden="true"><path d="M2 60 C 70 60, 110 100, 198 96" /></svg>
      <Contract hl style={{ '--r': '3deg' } as CSSProperties} />
      <div className="log">
        <p><History size={14} />Nhật ký lượt chạy</p>
        <span><Check size={12} />Kế hoạch và kết quả kiểm tra</span>
        <span><Check size={12} />Đoạn tài liệu đã cấp cho từng chuyên gia</span>
        <span><Check size={12} />Mọi lượt gọi mô hình, kể cả lượt lỗi</span>
      </div>
    </div>
  );
}

const CHAPTERS = [
  { tag: 'Thói quen', title: <>Ta tin câu trả lời của AI vì nó <mark>trôi chảy</mark>.</>, frame: <Frame1 />,
    body: 'Dồn cả kho tài liệu vào một lần hỏi, AI vẫn viết ra một đoạn mạch lạc, nghe rất chuyên nghiệp.',
    note: 'Hình: máy tính bảng chạy giao diện chat, ba tài liệu thật (hợp đồng PDF, ngân sách XLSX, quy chế DOCX) bay vào; thanh nạp đầy. Câu trả lời nghe hay nhưng chung chung.' },
  { tag: 'Rủi ro', title: <>Nhưng trôi chảy chưa chắc <mark>có căn cứ</mark>.</>, frame: <Frame2 />,
    body: 'Tài liệu quá nhiều thì phần quan trọng bị cắt bớt. Câu trả lời sai mà vẫn tự tin, và không câu nào chỉ ra được nguồn.',
    note: 'Hình: cùng câu hỏi, câu trả lời có 2 chỗ sai được tô đỏ; trang hợp đồng chứa Điều 6 rơi ra ngoài, mờ đi, kèm nhãn "bị cắt khỏi ngữ cảnh".' },
  { tag: 'Cách khác', title: <>OrchestrIQ giao việc cho <mark>đúng chuyên gia</mark>.</>, frame: <Frame3 />,
    body: 'Orchestrator lập kế hoạch và kiểm tra trước khi giao. Chỉ chuyên gia liên quan được gọi, mỗi người đọc đúng phần tài liệu của mình; Reviewer soát lại trước khi trả lời.',
    note: 'Làm lại: thay 3 khay "Dữ liệu / API / Bảo mật" bằng bảng "Quá trình xử lý" với đúng 11 agent hiện tại. Ví dụ này gọi Kinh doanh & Pháp chế (đọc Điều 5–6), Tài chính (đọc trang tính Q4) và Integrator (ghép câu trả lời); 8 agent còn lại không được gọi.' },
  { tag: 'Dấu vết', title: <>Mỗi câu trả lời giữ <mark>sợi dây</mark> về nguồn.</>, frame: <Frame4 />,
    body: 'Từng ý ghi rõ điều khoản và trang. Bấm vào trích dẫn là mở đúng trang gốc, đoạn liên quan được tô sáng; mọi bước đều được lưu để kiểm tra lại.',
    note: 'Làm lại: bỏ quả cầu vòng tròn. Câu trả lời đúng, mỗi ý có chip trích dẫn; một sợi dây nối chip "Điều 6 · tr.1" sang đúng đoạn tô sáng trên trang hợp đồng; thẻ "Nhật ký lượt chạy" liệt kê những gì được lưu.' },
];

export function ChapterBoard() {
  return (
    <div className="tc">
      <header className="tc-top">
        <strong>Bản duyệt nội dung và hình cho 4 mục <em>chưa có hiệu ứng cuộn</em></strong>
        <Link to="/">Về trang chủ</Link>
      </header>
      {CHAPTERS.map((c, i) => (
        <section key={c.tag} className={`tc-row${i >= 2 ? ' is-dark' : ''}`}>
          <div className="tc-copy">
            <p className="tc-kicker"><b>{String(i + 1).padStart(2, '0')}</b><span>{c.tag}</span></p>
            <h2>{c.title}</h2>
            <p className="tc-body">{c.body}</p>
            <p className="tc-note"><Sparkles size={13} />{c.note}</p>
          </div>
          <div className="tc-visual">{c.frame}</div>
        </section>
      ))}
      <footer className="tc-end"><FileText size={14} /> <FileSpreadsheet size={14} /> Tài liệu, công ty và câu trả lời trong hình là ví dụ minh họa.</footer>
    </div>
  );
}

/** Trang thử: cảnh cuộn 4 mục; thiết bị bật giảm chuyển động thì xem bảng tĩnh. */
export function ThuChuongPage() {
  if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return <ChapterBoard />;
  return (
    <div className="tc">
      <header className="tc-top">
        <strong>Bản thử 4 mục câu chuyện <em>cuộn xuống để xem</em></strong>
        <Link to="/">Về trang chủ</Link>
      </header>
      <section className="tc-lead"><p>Cuộn xuống để xem 4 mục</p></section>
      <StoryV5 />
      <footer className="tc-end">Hết bản thử.</footer>
    </div>
  );
}
