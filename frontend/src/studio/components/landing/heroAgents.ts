export interface HeroAgentSpot {
  id: string;
  code: string;
  name: string;
  shortName: string;
  group: 'Lõi điều phối' | 'Chuyên gia ngành';
  role: string;
  accent: string;
  /** Tọa độ chuẩn hóa (0..1) khớp chính xác vị trí từng mini-robot trên xray.webp (1760×1100). */
  u: number;
  v: number;
}

/**
 * 11 Agent chuyên môn của OrchestrIQ Studio,
 * sắp xếp thẳng hàng từ trên xuống dưới, từ trái sang phải (01 → 11) trên 3 tầng kệ trong Robot.
 */
export const HERO_AGENTS: HeroAgentSpot[] = [
  // ===== TẦNG 1 (3 Lõi điều phối & tổng hợp) =====
  {
    id: 'orchestrator',
    code: '01',
    name: 'Orchestrator',
    shortName: 'Điều phối',
    group: 'Lõi điều phối',
    role: 'Phân rã câu hỏi phức tạp thành các đầu việc rõ ràng và đánh thức đúng chuyên gia.',
    accent: '#dc2626',
    u: 0.576,
    v: 0.468,
  },
  {
    id: 'rag',
    code: '02',
    name: 'RAG Specialist',
    shortName: 'Truy xuất',
    group: 'Lõi điều phối',
    role: 'Tìm đúng đoạn tài liệu liên quan từ kho tri thức nội bộ và phân bổ ngữ cảnh riêng.',
    accent: '#d97706',
    u: 0.654,
    v: 0.472,
  },
  {
    id: 'integrator',
    code: '03',
    name: 'Integrator',
    shortName: 'Tổng hợp',
    group: 'Lõi điều phối',
    role: 'Hợp nhất phân tích của nhiều chuyên gia thành câu trả lời mạch lạc, có trích dẫn nguồn.',
    accent: '#7c3aed',
    u: 0.732,
    v: 0.482,
  },

  // ===== TẦNG 2 (Phân tích, Kiểm định & Kỹ thuật / Kinh doanh) =====
  {
    id: 'analyst',
    code: '04',
    name: 'Data Analyst',
    shortName: 'Số liệu',
    group: 'Lõi điều phối',
    role: 'Tính toán chỉ số, đối chiếu bảng số liệu và xu hướng từ chứng từ doanh nghiệp.',
    accent: '#ea580c',
    u: 0.522,
    v: 0.618,
  },
  {
    id: 'reviewer',
    code: '05',
    name: 'Reviewer',
    shortName: 'Kiểm định',
    group: 'Lõi điều phối',
    role: 'Đối chiếu chéo từng nhận định với tài liệu gốc để ngăn suy diễn trước khi trả lời.',
    accent: '#0891b2',
    u: 0.594,
    v: 0.625,
  },
  {
    id: 'software',
    code: '06',
    name: 'Software & IT',
    shortName: 'Kỹ thuật',
    group: 'Chuyên gia ngành',
    role: 'Đánh giá kiến trúc phần mềm, API, cơ sở dữ liệu và tiêu chuẩn bảo mật hệ thống.',
    accent: '#a21caf',
    u: 0.668,
    v: 0.632,
  },
  {
    id: 'business',
    code: '07',
    name: 'Business',
    shortName: 'Kinh doanh',
    group: 'Chuyên gia ngành',
    role: 'Rà soát quy trình vận hành, điều khoản hợp đồng và rủi ro pháp lý doanh nghiệp.',
    accent: '#2563eb',
    u: 0.744,
    v: 0.638,
  },

  // ===== TẦNG 3 (Chuyên gia phòng ban) =====
  {
    id: 'marketing',
    code: '08',
    name: 'Marketing',
    shortName: 'Marketing',
    group: 'Chuyên gia ngành',
    role: 'Phân tích kênh tăng trưởng, hiệu quả chiến dịch và định vị thị trường từ dữ liệu thực tế.',
    accent: '#3730a3',
    u: 0.504,
    v: 0.768,
  },
  {
    id: 'hr',
    code: '09',
    name: 'HR & People',
    shortName: 'Nhân sự',
    group: 'Chuyên gia ngành',
    role: 'Tra cứu chính sách nhân sự, quy chế phúc lợi, KPI và quy trình nội bộ.',
    accent: '#9a3412',
    u: 0.572,
    v: 0.778,
  },
  {
    id: 'finance',
    code: '10',
    name: 'Finance',
    shortName: 'Tài chính',
    group: 'Chuyên gia ngành',
    role: 'Kiểm tra hạn mức ngân sách, cấu trúc chi phí, hóa đơn và dòng tiền theo phòng ban.',
    accent: '#15803d',
    u: 0.642,
    v: 0.785,
  },
  {
    id: 'education',
    code: '11',
    name: 'Education',
    shortName: 'Đào tạo',
    group: 'Chuyên gia ngành',
    role: 'Tổng hợp tài liệu đào tạo, quy chuẩn chuyên môn và tri thức nghiên cứu chuyên sâu.',
    accent: '#db2777',
    u: 0.716,
    v: 0.795,
  },
];
