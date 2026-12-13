"""Nhiệm vụ phụ thuộc nhận kết quả nhiệm vụ trước trong lời nhắc; nhiệm vụ độc lập thì không."""
import asyncio
from types import SimpleNamespace

from app.core.types import RunMetrics, SourceChunk, Task, TaskResult, Usage
from app.research.worker import execute_task

EV = [SourceChunk("s_c0", "s", "a.md", "Bảng payments có cột amount BIGINT.", 0)]


class Spy:
    def __init__(self):
        self.user = ""

    async def generate(self, *, system, user):
        self.user = user
        return SimpleNamespace(text='{"status":"COMPLETE","answer":"ok","citations":["s_c0"],"missing_information":[]}', usage=Usage(1, 1))


def test_upstream_results_are_in_prompt_only_when_given():
    spy = Spy()
    up = TaskResult("t1", "software", "COMPLETE", "Bảng payments dùng BIGINT cho amount.")
    asyncio.run(execute_task(spy, Task("t2", "Thiết kế API tạo đơn", "software", ["t1"]), EV, RunMetrics(), upstream=[up]))
    assert "[UPSTREAM]" in spy.user and "Bảng payments dùng BIGINT" in spy.user and spy.user.index("[UPSTREAM]") < spy.user.index("[EVIDENCE]")
    asyncio.run(execute_task(spy, Task("t3", "Thiết kế API", "software"), EV, RunMetrics()))
    assert "[UPSTREAM]" not in spy.user


def test_multi_task_plan_scopes_each_task_to_its_goal():
    spy = Spy()
    t = Task("T1", "Lập báo giá nháp: thành tiền từng dòng", "software")
    asyncio.run(execute_task(spy, t, EV, RunMetrics(), product=True, user_request="Báo giá và có được miễn phí giao không",
                             other_goals=["Xác định có được miễn phí giao hàng không"]))
    assert "[PHẠM VI]" in spy.user and "miễn phí giao hàng" in spy.user.split("[PHẠM VI]")[1]
    asyncio.run(execute_task(spy, t, EV, RunMetrics(), product=True, user_request="Báo giá"))
    assert "[PHẠM VI]" not in spy.user


def test_moi_viec_chi_thay_dong_yeu_cau_cua_minh():
    from app.research.worker import own_request
    q = "Lập báo giá nháp, tôi cần:\n1. Tính thành tiền từng dòng và tổng tiền hàng.\n2. Đơn này có được miễn phí giao hàng không, vì sao.\nGiấy A4 | 30 ram"
    t1, t2 = "Tính thành tiền từng dòng và tổng tiền hàng theo danh sách", "Xác định phí; Nghĩa vụ: Đơn này có được miễn phí giao hàng không, vì sao"
    assert "miễn phí" not in own_request(q, t1, [t2]) and "Giấy A4 | 30 ram" in own_request(q, t1, [t2]) and "1. Tính" in own_request(q, t1, [t2])
    assert "2. Đơn này" in own_request(q, t2, [t1]) and "1. Tính" not in own_request(q, t2, [t1])
    assert own_request(q, t1, []) == q
