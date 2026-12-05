// Giao diện C1SE.27 (trang giới thiệu, Robot C27, Studio), nạp riêng cùng CSS của nó.
import './index.css';
import './styles/research-studio.css';
import './styles/research-v2.css';
import './styles/research-v3.css';
import './styles/ux-widgets.css';
import App from './App';
import { StudioToastStack } from './components/ux/StudioToast';

export default function StudioRoot() {
  return (
    <>
      <App />
      <StudioToastStack />
    </>
  );
}
