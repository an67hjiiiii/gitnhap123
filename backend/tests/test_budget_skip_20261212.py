"""12/12 (demo O02): vượt ngân sách token của lượt thì việc còn lại không được bỏ im lặng."""
from app.core.types import Task, TaskResult
from app.research.pipeline import budget_skipped_results


def test_tasks_left_after_budget_are_reported():
    tasks = [Task(task_id=f"T{i}", goal=f"Việc {i}", domain="general") for i in (1, 2, 3)]
    done = {"T1": TaskResult(task_id="T1", domain="general", status="COMPLETE", answer="ok"),
            "T2": TaskResult(task_id="T2", domain="general", status="COMPLETE", answer="ok")}
    left = budget_skipped_results(tasks, done)
    assert [r.task_id for r in left] == ["T3"]
    assert left[0].status == "NO_EVIDENCE" and "Việc 3" in left[0].answer and "ngân sách" in left[0].answer
    assert budget_skipped_results(tasks[:2], done) == []
