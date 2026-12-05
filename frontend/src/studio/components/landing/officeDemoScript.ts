// Kịch bản minh họa cho mục "Văn phòng Agent" trên landing: viết tay, không lấy từ lượt chạy thật.
// Từ khóa trong câu hỏi quyết định chuyên gia nào được đánh thức; không khớp gì thì chỉ 3 Agent cốt lõi làm.
import type { ActivityStage, AgentId, ComplexityScenario } from '../../office3d/types';

export type Spec = 'business' | 'finance' | 'hr' | 'education';

interface SpecInfo { name: string; kw: RegExp; task: string; doc: string; source: string; finding: string }

export const SPECS: Record<Spec, SpecInfo> = {
  business: { name: 'Kinh doanh', kw: /hợp đồng|điều khoản|đối tác|thanh toán|pháp chế/, task: 'Đọc điều khoản hợp đồng', doc: 'Hợp đồng dịch vụ', source: 'Hợp đồng dịch vụ · Điều 7', finding: 'Điều 7 có quy định phạt khi chậm thanh toán, kèm thời hạn được gia hạn.' },
  finance: { name: 'Tài chính', kw: /ngân sách|chi phí|tài chính|thu chi|khoản chi/, task: 'Đối chiếu ngân sách', doc: 'Kế hoạch ngân sách năm', source: 'Kế hoạch ngân sách · Mục 3', finding: 'Mục 3 ghi hạn mức cho hạng mục này; khoản chi cần đối chiếu với hạn mức đó.' },
  hr: { name: 'Nhân sự', kw: /nghỉ phép|lương|nhân sự|phụ cấp|chấm công/, task: 'Tra nội quy nhân sự', doc: 'Sổ tay nhân sự', source: 'Sổ tay nhân sự · Điều 12', finding: 'Điều 12 nêu phép năm vẫn được hưởng lương; nghỉ quá phép thì tính theo quy định riêng.' },
  education: { name: 'Giáo dục', kw: /học bổng|tín chỉ|học phần|tốt nghiệp|học vụ/, task: 'Tra quy chế học vụ', doc: 'Quy chế học bổng', source: 'Quy chế học bổng · Điều 5', finding: 'Điều 5 xét học bổng theo điểm và số tín chỉ đăng ký tối thiểu trong học kỳ.' },
};

export const CHIPS: [string, string][] = [
  ['Hợp đồng', 'Hợp đồng này có phạt khi chậm thanh toán không?'],
  ['Nhân sự', 'Nghỉ phép năm có bị trừ lương không?'],
  ['Hợp đồng + Ngân sách', 'Hợp đồng thuê ngoài có vượt ngân sách không?'],
];

const norm = (s: string) => s.toLowerCase().normalize('NFC');

export function route(question: string): Spec[] {
  const q = norm(question);
  return (Object.keys(SPECS) as Spec[]).filter(k => SPECS[k].kw.test(q));
}

export const STEP_NAMES = ['Tiếp nhận', 'Lập kế hoạch', 'Tìm tài liệu', 'Chuyên gia làm việc', 'Tổng hợp'];

export interface Line { who: AgentId; to?: AgentId; text: string }
export interface Demo { specs: Spec[]; scenario: ComplexityScenario; lines: Line[][]; speaker: AgentId[]; wall: string[][]; tasks: string[]; answer: string[]; sources: string[] }

const HOLD = 999; // màn hình tự chuyển bước theo đồng hồ của trang, không để cảnh 3D tự chạy

export function buildDemo(question: string): Demo {
  const specs = route(question);
  const team: AgentId[] = specs.length ? specs : [];
  const tasks = specs.length ? specs.map(s => SPECS[s].task) : ['Tìm đoạn tài liệu liên quan'];
  const docs = specs.length ? specs.map(s => SPECS[s].doc) : ['Tài liệu chung đã nạp'];
  const sources = specs.length ? specs.map(s => SPECS[s].source) : ['Tài liệu chung · trang liên quan'];
  const names = specs.map(s => SPECS[s].name).join(' và ');
  const awake: AgentId[] = ['orchestrator', 'rag', 'integrator', ...team];
  const first: AgentId = team[0] ?? 'rag';

  const stage = (i: number, lead: AgentId, dirs: ActivityStage['agentDirectives'], extra: Partial<ActivityStage> = {}): ActivityStage => ({
    id: `demo-${i}`, stepLabel: `${i + 1}. ${STEP_NAMES[i]}`, headline: STEP_NAMES[i], detail: '', durationSec: HOLD, leadActor: lead, agentDirectives: dirs, ...extra,
  });
  const idle = (ids: AgentId[], text: string) => ids.map(agentId => ({ agentId, action: 'idle' as const, actionText: text }));

  const stages: ActivityStage[] = [
    stage(0, 'orchestrator', [
      { agentId: 'orchestrator', action: 'receiving', actionText: 'Nhận câu hỏi', carryItem: 'request_brief', targetSpot: 'huddle' },
      ...team.map(agentId => ({ agentId, action: 'waking_up' as const, actionText: 'Được gọi vào việc', targetSpot: 'huddle' as const })),
      { agentId: 'rag', action: 'waking_up', actionText: 'Sẵn sàng tìm tài liệu', targetSpot: 'huddle' },
    ], { effects: { requestArrived: true } }),
    stage(1, 'orchestrator', [
      { agentId: 'orchestrator', action: 'planning_board', actionText: 'Chia việc lên bảng', carryItem: 'plan_card', targetSpot: 'whiteboard' },
      ...idle(['rag', ...team], 'Chờ phân việc'),
    ], { effects: { requestArrived: true, whiteboardCards: tasks.length } }),
    stage(2, 'rag', [
      { agentId: 'rag', action: 'cabinet_rag', actionText: 'Lấy tài liệu từ tủ hồ sơ', carryItem: 'rag_folder', targetSpot: 'cabinet' },
      ...idle(['orchestrator', ...team], 'Chờ tài liệu'),
    ], { effects: { cabinetOpen: true, whiteboardCards: tasks.length }, dispatchTargets: { from: 'rag', toList: team.length ? team : ['integrator'], label: 'Gửi tài liệu' } }),
    stage(3, first, [
      ...(team.length
        ? team.map(agentId => ({ agentId, action: 'working_computer' as const, actionText: 'Đọc tài liệu, ghi kết luận', carryItem: 'specialist_doc' as const }))
        : [{ agentId: 'rag' as const, action: 'working_computer' as const, actionText: 'Đọc đoạn tài liệu', carryItem: 'rag_folder' as const }]),
      ...idle(['orchestrator'], 'Theo dõi tiến độ'),
    ], { effects: { whiteboardCards: tasks.length } }),
    stage(4, 'integrator', [
      { agentId: 'integrator', action: 'integrating', actionText: 'Ghép câu trả lời kèm nguồn', carryItem: 'final_report' },
      ...idle(['orchestrator', 'rag', ...team], 'Đã xong phần việc'),
    ], { effects: { finalReportReady: true, whiteboardCards: tasks.length }, handoff: { from: first, to: 'integrator', item: 'specialist_doc', label: 'Gửi kết luận' } }),
  ];

  const scenario: ComplexityScenario = {
    id: 'landing-demo', tier: specs.length > 1 ? 'medium' : 'easy', tierLabelVi: 'Ví dụ minh họa', durationRangeVi: '', targetDurationSec: HOLD,
    userRole: 'Khách', requestTitle: question, summary: '', awakeAgents: awake, stages,
  };

  const lines: Line[][] = [
    [{ who: 'orchestrator', text: specs.length ? `Câu này cần chuyên gia ${names}. Mình chia việc ngay.` : 'Câu chung, không cần gọi chuyên gia riêng.' }],
    tasks.map((t, i) => ({ who: 'orchestrator' as const, to: team[i] ?? 'rag', text: `Việc ${i + 1}: ${t}.` })),
    team.length ? team.map(s => ({ who: 'rag' as const, to: s, text: `Gửi bạn ${SPECS[s as Spec].doc}, đã đánh dấu đoạn cần đọc.` })) : [{ who: 'rag', to: 'integrator', text: `Gửi bạn ${docs[0]}, đã đánh dấu đoạn liên quan.` }],
    specs.length ? specs.map(s => ({ who: s as AgentId, to: 'integrator' as const, text: SPECS[s].finding })) : [{ who: 'rag', to: 'integrator', text: 'Đoạn liên quan đã sẵn sàng để trích dẫn.' }],
    [{ who: 'integrator', text: `Đã ghép câu trả lời, ${sources.length} nguồn, mỗi ý chỉ về trang gốc.` }],
  ];
  const answer = specs.length ? specs.map(s => SPECS[s].finding) : ['Câu trả lời lấy từ đoạn tài liệu liên quan.'];
  const speaker: AgentId[] = ['orchestrator', 'orchestrator', 'rag', first, 'integrator'];
  const wall = [
    ['Câu hỏi đã nhận'],
    [...tasks.map((t, i) => `Việc ${i + 1}: ${t}`), 'Đã kiểm tra'],
    [`Tìm tài liệu: ${docs.length} nguồn`],
    specs.length ? specs.map(s => `${SPECS[s].name}: đang làm`) : ['Đọc tài liệu'],
    ['Tổng hợp câu trả lời'],
  ];
  return { specs, scenario, lines, speaker, wall, tasks, answer, sources };
}
