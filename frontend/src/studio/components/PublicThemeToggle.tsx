import { useSyncExternalStore } from 'react';
import { Sun, Moon } from 'lucide-react';
import '../styles/public-theme.css';

type Theme = 'light' | 'dark';
const eventName = 'studio-theme-change';
let memory: Theme | undefined;
function snapshot(): Theme {
  try { return localStorage.getItem('studio-theme') === 'dark' ? 'dark' : 'light'; }
  catch { return memory ?? 'light'; }
}
function subscribe(notify: () => void) {
  const sync = () => { memory = undefined; notify(); };
  window.addEventListener('storage', sync);
  window.addEventListener(eventName, notify);
  return () => { window.removeEventListener('storage', sync); window.removeEventListener(eventName, notify); };
}
export function usePublicTheme() {
  return useSyncExternalStore(subscribe, snapshot, () => 'light' as Theme);
}
export function PublicThemeToggle() {
  const theme = usePublicTheme();
  const label = theme === 'light' ? 'Chuyển sang chế độ tối' : 'Chuyển sang chế độ sáng';
  return <button type="button" className="public-theme-toggle" aria-label={label} title={label} aria-pressed={theme === 'dark'} onClick={() => {
    memory = theme === 'light' ? 'dark' : 'light';
    try { localStorage.setItem('studio-theme', memory); } catch { /* Vẫn dùng được khi trình duyệt chặn lưu trữ. */ }
    window.dispatchEvent(new Event(eventName));
  }}>{theme === 'light' ? <Sun size={19}/> : <Moon size={19}/>}</button>;
}
