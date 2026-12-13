import type { NavigationTab } from '../types';

// trang mở được bằng liên kết; giá trị lạ quay về Không gian làm việc
const TABS: NavigationTab[] = ['orchestration', 'composer', 'overview', 'documents', 'toolkit', 'consistency', 'evaluation', 'benchmarks',
  'rating', 'users', 'db_explorer', 'organization', 'library', 'results', 'tasks', 'settings', 'compare', 'notifications', 'office', 'guide', 'doi-chung'];

export function tabFromSearch(search: string): NavigationTab {
  const tab = new URLSearchParams(search).get('tab') as NavigationTab;
  return TABS.includes(tab) ? tab : 'orchestration';
}

export function searchForTab(search: string, tab: NavigationTab): string {
  const p = new URLSearchParams(search);
  if (tab === 'orchestration') p.delete('tab'); else p.set('tab', tab);
  const q = p.toString();
  return q ? `?${q}` : '';
}

/** Chỉ nhận đường dẫn trong Studio: chặn ?next=https://… hoặc //… dẫn người dùng ra trang lạ sau khi đăng nhập. */
export const safeNext = (next: string | null) => (next && /^\/studio(?:\?|$)/.test(next) ? next : '/studio');
