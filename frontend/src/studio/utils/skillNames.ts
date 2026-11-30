// Tên 16 kỹ năng (khóa "bộ:id"), dùng chung ở trang Kỹ năng, Kết quả và dải bước tiếp theo.
export const SKILL_NAME: Record<string, string> = {
  'education:lookup': 'Tra cứu theo Điều', 'general:procedure': 'Quy trình từng bước', 'legal_admin:dossier': 'Hồ sơ thủ tục', 'business_hr:approval': 'Duyệt đơn từ',
  'general:conditions': 'Kiểm tra điều kiện', 'education:roster': 'Xét cả danh sách', 'general:criteria': 'Rà theo tiêu chí', 'business_hr:pay': 'Tính phép, làm thêm',
  'legal_admin:contract': 'Rà soát hợp đồng', 'legal_admin:compare': 'So sánh phiên bản', 'legal_admin:validity': 'Hiệu lực văn bản', 'software:criteria': 'Truy vết yêu cầu',
  'business_hr:faq': 'Hỏi đáp chính sách', 'education:quiz': 'Câu hỏi ôn tập', 'software:design': 'Gói thiết kế', 'software:req_quality': 'Chất lượng yêu cầu',
};
export const SKILL_HUE: Record<string, string> = Object.fromEntries(Object.keys(SKILL_NAME).map((k, i) => [k, ['blue', 'green', 'pink', 'amber'][Math.floor(i / 4)]]));

// việc thường làm tiếp sau mỗi kỹ năng
export const NEXT: Record<string, string[]> = {
  'education:lookup': ['general:conditions', 'general:procedure'], 'general:procedure': ['legal_admin:dossier', 'business_hr:approval'], 'legal_admin:dossier': ['general:procedure', 'business_hr:approval'],
  'business_hr:approval': ['general:procedure'], 'general:conditions': ['business_hr:approval', 'legal_admin:dossier'], 'education:roster': ['composer'], 'general:criteria': ['composer'],
  'business_hr:pay': ['business_hr:approval'], 'legal_admin:contract': ['legal_admin:compare', 'composer'], 'legal_admin:compare': ['legal_admin:validity', 'composer'], 'legal_admin:validity': ['legal_admin:compare'],
  'software:criteria': ['software:req_quality', 'software:design'], 'business_hr:faq': ['education:quiz', 'composer'], 'education:quiz': ['business_hr:faq'], 'software:design': ['software:criteria'], 'software:req_quality': ['software:criteria', 'software:design'],
};

// loại tài liệu mỗi kỹ năng dùng được (khóa DOC_TYPES); 'any' = loại nào cũng được
const RULES = ['regulation', 'internal_rules', 'internal_policy', 'legal_doc'];
export const FITS: Record<string, string[]> = {
  'education:lookup': RULES, 'general:conditions': RULES, 'education:roster': RULES, 'general:criteria': ['any'], 'general:procedure': RULES, 'business_hr:approval': ['internal_rules', 'internal_policy'],
  'legal_admin:dossier': RULES, 'legal_admin:compare': [...RULES, 'contract'], 'legal_admin:validity': ['legal_doc', 'regulation'], 'legal_admin:contract': ['contract'],
  'software:criteria': ['software_spec'], 'software:req_quality': ['software_spec'], 'software:design': ['software_spec'], 'business_hr:pay': ['internal_rules', 'internal_policy'], 'education:quiz': ['lecture'], 'business_hr:faq': ['internal_rules', 'internal_policy'],
};
export function skillHasDocs(key: string, docs: { doc_type?: string | null }[]): boolean {
  const want = FITS[key] ?? [];
  return docs.filter(d => want[0] === 'any' || want.includes(d.doc_type ?? '')).length >= (key === 'legal_admin:compare' ? 2 : 1);
}

// Ô chat: chỉ mời dùng kỹ năng khi mô hình chọn VÀ câu có dấu hiệu của việc đó. Riêng mô hình gợi ý thừa 5/15 câu hỏi thường.
// Không có tra cứu, hỏi đáp: luồng trả lời thường đã làm đúng việc đó.
const fold = (v: string) => v.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase();
const INTENT: Record<string, RegExp> = {
  'business_hr:approval': /\b(ai|sep|trinh|duyet|ky|cap nao|tham quyen|dong y)\b/,
  'general:conditions': /du (dieu kien|tieu chuan)|co duoc\b.*khong|\bduoc\b.*\b(khong|chua)\b|\bdu\b.*\bchua\b|hop le/,
  'education:roster': /danh sach|ca lop|ca khoa|excel|\bfile\b|hang loat|\bloc\b|ca bang|bang diem/,
  'business_hr:pay': /\btinh\b|tien (lam them|tang ca)|(lam them|tang ca).*tien|bao nhieu tien|phep (con|nam)|con.*phep/,
  'general:criteria': /tieu chi|checklist|danh muc|du (cac )?(muc|phan)|thieu (muc|phan)/,
  'general:procedure': /cac buoc|tung buoc|quy trinh|thu tuc|lan luot|trinh tu|khau nao|phai lam (gi|nhung gi)|lam (the nao|sao) de|huong dan/,
  'legal_admin:dossier': /giay to|giay gi|ho so|\bnop\b|chuan bi (nhung )?gi|mang theo/,
  'legal_admin:contract': /ra soat|\bsoat\b|rui ro|bat loi|\bbay\b|thiet|truoc khi ky|nen ky|qua nang|thieu (noi dung|dieu khoan)/,
  'legal_admin:compare': /khac (nhau|gi|o dau)|thay doi|so sanh|doi chieu|diem moi|sua (gi|doi)|bo (gi|di)|so voi (ban|truoc)/,
  'legal_admin:validity': /hieu luc|het han|bi thay the|con (dung|ap dung)|ap dung tu/,
  'software:criteria': /\b(fr|nfr|uc|req)-?\d|truy vet|asvs|dap ung.*yeu cau|yeu cau.*dap ung/,
  'software:req_quality': /mo ho|chung chung|viet.*(ro|on)|kiem thu duoc/,
  'software:design': /thiet ke|\bapi\b|openapi|co so du lieu|\bcsdl\b/,
  'education:quiz': /trac nghiem|on tap|on bai|ra de|tao de|\d+ cau|cau hoi (kiem tra|on)/,
};
export const chatOffer = (question: string, key: string | null) => Boolean(key && INTENT[key]?.test(fold(question)));
