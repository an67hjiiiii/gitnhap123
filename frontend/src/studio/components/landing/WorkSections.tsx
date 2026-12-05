// Hai mục sau khối "Một câu hỏi": theo từng việc, riêng tư.
// Mục 1 dựng lại hiệu ứng "On-Scroll Expanding Image Animation within Typography" của Codrops (MIT, github.com/codrops/ImageExpansionTypography):
// Chuyển động Flip phỏng theo Codrops; giấy phép: frontend/THIRD_PARTY_NOTICES.md.
// Ảnh minh họa từ Pexels, không đại diện khách hàng; nguồn tại public/media/domains/SOURCES.md.
import gsap from 'gsap';
import { Flip } from 'gsap/Flip';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import '../../styles/landing-work.css';

gsap.registerPlugin(Flip, ScrollTrigger);

const img = (src: string, alt: string, height = 1067, position = '50% 50%') => <span className="wk-img"><img className="wk-img-in" src={`/media/domains/${src}.webp`} alt={alt} width={1600} height={height} style={{ objectPosition: position }} loading="lazy" decoding="async"/></span>;


export function WorkSections() {
  return <>
    <section className="wk" id="theo-viec" aria-labelledby="wk-title">
      <div className="wk-head"><span className="wk-eyebrow">ỨNG DỤNG ĐA LĨNH VỰC</span>
        <h2 id="wk-title" className="lp-reveal">Tri thức của bạn<br/><span className="wk-heading-accent">Ứng dụng đa lĩnh vực</span></h2>
        <p className="lp-reveal">Từ nội quy doanh nghiệp đến hợp đồng và quy chế đào tạo, khai thác tài liệu của bạn để tra cứu, đối chiếu và tìm câu trả lời có nguồn.</p>
      </div>

      <div className="wk-row is-left"><span className="wk-meta">01 / Nhân sự</span>
        <h3 className="wk-type" data-wk>
          <span className="wk-line">Hiểu chính sách,</span><br/><span className="wk-lead">rõ </span>
          <span className="wk-x is-inline is-reveal">{img('nhan-su-badge', 'Thẻ nhân viên đeo trên áo vest, không thấy mặt', 1067, '50% 40%')}<span className="wk-anim is-skew">quyền lợi</span></span>
        </h3>
        <p className="wk-block">Tra cứu quyền lợi, giờ làm và điều kiện nghỉ phép trong nội quy, hợp đồng lao động. Đối chiếu từng câu trả lời với điều khoản được trích dẫn.</p>
      </div>

      <div className="wk-row is-center"><span className="wk-meta">02 / Kinh doanh & hợp đồng</span>
        <h3 className="wk-type" data-wk>
          <span className="wk-line">Đọc rõ điều khoản,</span><br/>
          <span className="wk-x is-reveal is-center"><span className="wk-right">nắm chắc </span>{img('kinh-doanh-deal', 'Hai đối tác bắt tay trên bàn có hồ sơ', 1067, '55% 45%')}<span className="wk-anim is-skew">nghĩa vụ</span></span>
          
        </h3>
        <p className="wk-block">Tập trung vào điều khoản thanh toán, chấm dứt và trách nhiệm các bên. Nguồn trích dẫn giúp bạn xem lại những điểm cần lưu ý.</p>
      </div>

      <div className="wk-row is-right"><span className="wk-meta">03 / Tài chính</span>
        <p className="wk-block">Tìm và đối chiếu thông tin trong các báo cáo liên quan. Giữ nguồn tham chiếu để kiểm tra từng khoản thu, chi.</p>
        <h3 className="wk-type" data-wk>
          <span className="wk-line">Đối chiếu báo cáo,</span><br/>
          <span className="wk-x is-full">{img('tai-chinh-calc', 'Máy tính, tiền xu và bút đỏ trên sổ ghi chép', 1067, '50% 50%')}</span>
          <span className="wk-lead">rõ từng </span><span className="wk-emphasis">khoản mục</span>
        </h3>
      </div>

      <div className="wk-row is-left is-last"><span className="wk-meta">04 / Giáo dục</span>
        <h3 className="wk-type" data-wk>
          <span className="wk-line">Tra cứu học vụ,</span><br/><span className="wk-lead">nắm rõ </span>
          <span className="wk-x is-inline is-reveal">{img('giao-duc-grad', 'Những bàn tay giơ mũ tốt nghiệp giữa tán cây', 1067, '50% 40%')}<span className="wk-anim is-skew">quy chế</span></span>
          
        </h3>
        <p className="wk-block">Tra cứu điều kiện học phần, học bổng và tốt nghiệp trong quy chế, đề cương đã nạp. Xem lại nguồn trước khi áp dụng cho trường hợp của bạn.</p>
      </div>
    </section>
  </>;
}

/** Hiệu ứng cuộn desktop; mobile/giảm chuyển động dùng bố cục CSS đầy đủ. */
export function setupWork(root: HTMLElement, pinned: boolean) {
  let ctx: gsap.Context | undefined;
  let disposed = false;
  let timer: ReturnType<typeof setTimeout>;
  const build = () => {
    if (disposed) return;
    ctx?.revert();
    ctx = gsap.context(() => {
      // CSS dùng bố cục tĩnh khi giảm chuyển động; không để Flip ghi đè kích thước đó.
      if (!pinned || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      gsap.set('.wk-img, .wk-anim', { clearProps: 'all' });
      gsap.utils.toArray<HTMLElement>('.wk-type[data-wk]').forEach(el => {
        el.classList.add('is-open');
        const state = Flip.getState([el.querySelector('.wk-img')!, ...el.querySelectorAll('.wk-anim')], { props: 'transform' });
        el.classList.remove('is-open');
        const row = el.closest('.wk-row')!;
        const centered = row.classList.contains('is-center');
        Flip.to(state, {
          ease: centered ? 'sine.inOut' : 'power1.inOut',
          scrollTrigger: { trigger: el, start: 'clamp(top bottom)', end: '+=110%', scrub: true },
        });
        // Đoạn mô tả đứng yên để đọc; chỉ ảnh và từ nhấn chuyển động theo cuộn.
      });
    }, root);
    ScrollTrigger.refresh();
  };
  const resize = () => { clearTimeout(timer); timer = setTimeout(build, 200); };
  void document.fonts.ready.then(build);
  window.addEventListener('resize', resize);
  return () => { disposed = true; clearTimeout(timer); window.removeEventListener('resize', resize); ctx?.revert(); };
}
