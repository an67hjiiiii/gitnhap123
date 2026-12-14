// Đang mở một tài liệu mà bị thu hồi quyền: đóng ngay, không để nội dung còn trên màn hình.
import { canStillRead } from '../services/api';
import { useLive } from '../services/live';
import { studioToast } from '../components/ux/StudioToast';

export function useStillReadable(sourceId: string, onGone: () => void): void {
  useLive(() => {
    void canStillRead(sourceId).then(ok => { if (!ok) { onGone(); studioToast.info('Tài liệu đã đóng', 'Bạn không còn quyền xem tài liệu này.'); } });
  });
}
