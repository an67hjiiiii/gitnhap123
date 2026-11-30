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
