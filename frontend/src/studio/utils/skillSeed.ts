// Câu người dùng vừa nói ở trang Kỹ năng: kỹ năng được mở điền sẵn vào ô nhập của nó.
let seed = '';

export const setSkillSeed = (text: string) => { seed = text; };
export const skillSeed = () => seed;
