// Phần đầu và phần ký của thư, đơn: sửa thẳng trên giấy, in ra đúng như bản Word (backend reading.letter_frame). Ô trống thì không in.
import React from 'react';
import type { ComposerTemplate } from '../../services/api';

type D = Record<string, string>;
type Set = (key: string, value: string) => void;

export const today = (lang: 'vi' | 'en' = 'vi') => {
  const d = new Date();
  return lang === 'en' ? d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) : `ngày ${String(d.getDate()).padStart(2, '0')} tháng ${String(d.getMonth() + 1).padStart(2, '0')} năm ${d.getFullYear()}`;
};
/** Thư tiếng Anh khi cả bài không có chữ tiếng Việt. */
export const langOf = (text: string): 'vi' | 'en' => text.trim().split(/\s+/).length > 12 && !/[À-ỹĐđ]/.test(text.replace(/[A-ZĐ][\wÀ-ỹ]*/g, '')) ? 'en' : 'vi';

const In = ({ k, d, set, hint, cls }: { k: string; d: D; set: Set; hint: string; cls?: string }) =>
  <textarea rows={1} className={`cz-in${cls ? ` ${cls}` : ''}`} value={d[k] ?? ''} maxLength={300} onChange={e => set(k, e.target.value.replace(/\n+/g, ' '))} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault(); }} placeholder={hint} aria-label={hint} />;
const Row = ({ label, ...p }: { label: string; k: string; d: D; set: Set; hint: string }) => <label className={p.d[p.k]?.trim() ? undefined : 'is-empty'}><span>{label}:</span><In {...p} /></label>;

export function LetterHead({ cur, d, set, place, lang, children }: { cur: ComposerTemplate; d: D; set: Set; place: string; lang: 'vi' | 'en'; children: React.ReactNode }) {
  const dd = { ...d, place: d.place ?? place, date: d.date ?? today(lang) };
  if (cur.layout === 'petition') return <div className="cz-lt is-don">
    <p className="cz-qh"><b>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</b><strong>Độc lập - Tự do - Hạnh phúc</strong><i /></p>
    {children}
    <div className="cz-kg"><Row label="Kính gửi" k="recipient" d={d} set={set} hint="Phòng, công ty, trường" /></div>
    <Row label={`${(d.pronoun ?? '').toLowerCase() === 'em' ? 'Em' : 'Tôi'} tên là`} k="signer" d={d} set={set} hint="Họ và tên" />
    <Row label="Ngày sinh" k="birthday" d={d} set={set} hint="Để trống thì không in" />
    <Row label="Hiện là" k="study" d={d} set={set} hint="Đang học, đang làm" />
    <div className="cz-2"><Row label="Điện thoại" k="phone" d={d} set={set} hint="Số điện thoại" /><Row label="Email" k="email" d={d} set={set} hint="Email" /></div>
  </div>;
  const en = lang === 'en', personal = cur.fields.some(f => f.key === 'phone');
  return <div className={`cz-lt${en ? ' is-en' : ''}`}>
    {personal && <div className="cz-fr"><In k="signer" d={d} set={set} hint="Họ và tên của bạn" cls="is-n" /><In k="study" d={d} set={set} hint="Đang học, đang làm" />
      <div className="cz-2"><Row label={en ? 'Phone' : 'Điện thoại'} k="phone" d={d} set={set} hint="Số điện thoại" /><Row label="Email" k="email" d={d} set={set} hint="Email" /></div></div>}
    {cur.id !== 'email' && <p className="cz-dl">{!en && <><In k="place" d={dd} set={set} hint="Địa danh" />, </>}<In k="date" d={dd} set={set} hint="Ngày viết" /></p>}
    {children}
    <div className="cz-kg"><Row label={en ? 'To' : 'Kính gửi'} k="recipient" d={d} set={set} hint={cur.fields.find(f => f.key === 'recipient')?.hint ?? 'Người nhận'} /></div>
    {en && <p>{d.position ? 'Dear Hiring Manager,' : 'Dear Sir or Madam,'}</p>}
  </div>;
}

export function LetterTail({ layout, d, set, place, lang }: { layout: string; d: D; set: Set; place: string; lang: 'vi' | 'en' }) {
  const dd = { ...d, place: d.place ?? place, date: d.date ?? today(lang) };
  return <div className={`cz-ky${lang === 'en' ? ' is-en' : ''}`}>{layout === 'petition' ? <><p className="cz-dl"><In k="place" d={dd} set={set} hint="Địa danh" />, <In k="date" d={dd} set={set} hint="Ngày viết" /></p><b>NGƯỜI LÀM ĐƠN</b><i>(Ký, ghi rõ họ tên)</i></> : <span>{lang === 'en' ? 'Yours sincerely,' : 'Trân trọng,'}</span>}
    <In k="signer" d={d} set={set} hint="Họ và tên" cls="is-n" /></div>;
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
/** Bản in dự phòng khi máy chủ không tạo được PDF: cùng bố cục với tệp Word. */
export function letterHtml(layout: string, title: string, body: string, raw: D, lang: 'vi' | 'en') {
  const d = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, esc(v.trim())])), t = esc(title);
  const reach = (a: string) => [d.phone && `${a}: ${d.phone}`, d.email && `Email: ${d.email}`].filter(Boolean).join('&emsp;&emsp;');
  const css = `<style>@page{size:A4;margin:20mm 20mm 20mm 30mm}body{font:13pt/1.5 "Times New Roman",Tinos,serif!important;color:#000!important;max-width:none!important;margin:0!important;padding:0!important}p{margin:0 0 6pt!important}.c{text-align:center}.b p{text-align:justify${lang === 'en' ? '' : ';text-indent:1cm'}}.k{margin-left:45%;text-align:center;margin-top:14pt;break-inside:avoid}.s{height:52pt}h1{font-size:15pt!important;color:#000!important;text-align:center;margin:14pt 0!important}</style>`;
  const dated = [lang === 'vi' && d.place, d.date || today(lang)].filter(Boolean).join(', ');
  if (layout === 'petition') return `${css}<p class="c"><b>CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM<br>Độc lập - Tự do - Hạnh phúc</b><br>———————</p><h1>${t.toUpperCase()}</h1>${d.recipient ? `<p class="c"><b>Kính gửi: ${d.recipient}</b></p>` : ''}<p>${d.pronoun?.toLowerCase() === 'em' ? 'Em' : 'Tôi'} tên là: ${d.signer || '………………………………'}</p>${d.birthday ? `<p>Ngày sinh: ${d.birthday}</p>` : ''}${d.study ? `<p>Hiện là: ${d.study}</p>` : ''}${reach('Điện thoại') ? `<p>${reach('Điện thoại')}</p>` : ''}<div class="b">${body}</div><div class="k"><i>${dated}</i><br><b>NGƯỜI LÀM ĐƠN</b><br><i>(Ký, ghi rõ họ tên)</i><div class="s"></div><b>${d.signer ?? ''}</b></div>`;
  const from = d.signer && (d.phone || d.email) ? `<p><b>${d.signer}</b><br>${[d.study, reach(lang === 'en' ? 'Phone' : 'Điện thoại')].filter(Boolean).join('<br>')}</p>` : '';
  return lang === 'en' ? `${css}${from}<p>${dated}</p>${d.recipient ? `<p>${d.recipient.replace(', ', '<br>')}</p>` : ''}<p><b>Re: ${t}</b></p><p>${d.position ? 'Dear Hiring Manager,' : 'Dear Sir or Madam,'}</p><div class="b">${body}</div><p>Yours sincerely,</p><div class="s"></div><b>${d.signer ?? ''}</b>`
    : `${css}${from}${d.no_date ? '' : `<p style="text-align:right"><i>${dated}</i></p>`}<h1>${t}</h1>${d.recipient ? `<p><b>Kính gửi: ${d.recipient}</b></p>` : ''}<div class="b">${body}</div><div class="k">Trân trọng,<div class="s"></div><b>${d.signer ?? ''}</b></div>`;
}
