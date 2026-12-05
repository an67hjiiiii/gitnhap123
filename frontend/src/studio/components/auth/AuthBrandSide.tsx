import { useEffect, useState } from 'react';
import { AssistantRobot } from '../robot/AssistantRobot';
import { BrandLogo } from '../BrandLogo';

// Nửa thương hiệu trang tài khoản: ảnh render Robot C27 ngồi trên chồng hồ sơ, logo OrchestrIQ Studio phía trên.
// Màn hình hẹp: ảnh thành dải ngang kèm tiêu đề và Robot tương tác (ẩn trên màn hình rộng vì ảnh đã có Robot).

export function AuthBrandSide({ quote = 'Phân rã yêu cầu, khám phá tri thức và đối chiếu kết quả trong một không gian làm việc.' }: { quote?: string }) {
  // Robot nhắm mắt khi người dùng gõ mật khẩu (sự kiện từ AuthPageFrame); trạng thái đặt qua prop nên không bị thao tác chuột đánh thức.
  const [pw, setPw] = useState(false);
  useEffect(() => { const on = (e: Event) => setPw((e as CustomEvent<boolean>).detail); window.addEventListener('auth-password-focus', on); return () => window.removeEventListener('auth-password-focus', on); }, []);
  return <aside className="auth-brand-panel">
    <img className="auth-photo" src="/media/auth-c27.webp" alt="" width={1000} height={1300} decoding="async"/>
    <div className="auth-mark"><BrandLogo size="sm" showSubtitle={false} theme="dark"/></div>
    <div className="auth-brand-heading"><h2>Từ tri thức chung.<br/><span>Đến lời giải có cơ sở.</span></h2><p>{quote}</p></div>
    <div className="auth-desk" aria-hidden="true">
      <div className="auth-robot-stage"><AssistantRobot size={150} interactive state={pw ? 'sleeping' : undefined} colorConfig={{ shell: '#22354d', trim: '#c9d7ee', screen: '#9cdcff' }}/></div>
    </div>
  </aside>;
}
