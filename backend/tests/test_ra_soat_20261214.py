"""Các lỗi tìm thấy khi rà soát 14/12 (docs/verification/ra-soat-2026-12-14): mỗi lỗi một kiểm thử."""
import pytest
from datetime import datetime, timezone

from app.research.checkpoint import commit_task_checkpoint, load_run_checkpoints, mark_interrupted_runs
from app.storage.postgres.models import KnowledgeSourceRecord, RunRecord
from app.storage.postgres.runtime import PostgresRunStore, PostgresSourceStore

from test_org_api import _setup_company, _upload, env  # noqa: F401  (env là fixture)


def _publish(u, who, sp, sid, level, dept=None):
    return u[who].post(f"/api/org/spaces/{sp}/sources/{sid}/publish", json={"classification": level, "department_id": dept})


def _sees(u, who, sp):
    return {s["source_id"] for s in u[who].get(f"/api/org/spaces/{sp}/sources").json()}


def test_executive_sends_to_one_department_and_manager_only_reads(env):  # noqa: F811
    factory, u = env
    sp, kd, kt = _setup_company(factory, u)
    units = {x["department_id"]: x["counts"] for x in u["an"].get(f"/api/org/spaces/{sp}/audience").json()["units"]}
    assert units[kd]["DEPARTMENT"] == 3 and units[kd]["RESTRICTED"] == 2 and units[kt]["DEPARTMENT"] == 1
    assert u["binh"].get(f"/api/org/spaces/{sp}/audience").json()["units"] == []  # cấp dưới không chọn phòng khác
    for sid, level, dept in [(_upload(factory, "an", "quy_che.txt"), "COMPANY", None), (_upload(factory, "an", "gui_kd.txt"), "DEPARTMENT", kd)]:
        assert _publish(u, "an", sp, sid, level, dept).status_code == 200
        assert sid in _sees(u, "binh", sp) and sid in _sees(u, "chi", sp)
        url = f"/api/org/spaces/{sp}/sources/{sid}"
        for new in ("COMPANY", "DEPARTMENT", "RESTRICTED"):
            if new != level:
                assert u["binh"].patch(url, json={"classification": new}).status_code == 403
        assert u["binh"].post(f"{url}/shares", json={"department_id": kt}).status_code == 403
        row = next(s for s in u["binh"].get(f"/api/org/spaces/{sp}/sources").json() if s["source_id"] == sid)
        assert (row["can_delete"], row["can_share"], row["by_executive"]) == (False, False, True)
    # Trưởng phòng vẫn quản lý tài liệu do nhân viên phòng mình đăng
    own = _upload(factory, "chi", "bang_gia.txt")
    assert _publish(u, "chi", sp, own, "DEPARTMENT").status_code == 200
    assert u["binh"].patch(f"/api/org/spaces/{sp}/sources/{own}", json={"classification": "COMPANY"}).status_code == 200


def test_executive_can_attach_department_when_changing_level(env):  # noqa: F811
    factory, u = env
    sp, kd, _ = _setup_company(factory, u)
    sid = _upload(factory, "an", "ke_hoach.txt")
    _publish(u, "an", sp, sid, "SECRET")
    url = f"/api/org/spaces/{sp}/sources/{sid}"
    assert u["an"].patch(url, json={"classification": "DEPARTMENT"}).status_code == 409  # hai phòng: không đoán
    assert u["an"].patch(url, json={"classification": "DEPARTMENT", "department_id": kd}).status_code == 200
    assert sid in _sees(u, "chi", sp)


def test_secret_drops_old_shares(env):  # noqa: F811
    factory, u = env
    sp, kd, kt = _setup_company(factory, u)
    sid = _upload(factory, "binh", "bang_gia.txt")
    _publish(u, "binh", sp, sid, "DEPARTMENT")
    url = f"/api/org/spaces/{sp}/sources/{sid}"
    assert u["binh"].post(f"{url}/shares", json={"user_id": "chi"}).status_code == 200
    assert u["binh"].post(f"{url}/shares", json={"department_id": kt}).status_code == 200
    assert u["an"].patch(url, json={"classification": "SECRET"}).status_code == 200
    assert u["an"].get(f"{url}/shares").json() == [] and sid not in _sees(u, "chi", sp)
    assert u["an"].post(f"{url}/shares", json={"user_id": "chi"}).status_code == 200  # cần thì chia lại có chủ ý
    assert sid in _sees(u, "chi", sp)


def test_reupload_keeps_the_org_copy(env):  # noqa: F811
    factory, u = env
    sp, kd, _ = _setup_company(factory, u)
    first = _upload(factory, "chi", "muon_tb.txt")
    _publish(u, "chi", sp, first, "DEPARTMENT")
    u["an"].patch(f"/api/org/spaces/{sp}/sources/{first}", json={"classification": "SECRET"})
    again = _upload(factory, "chi", "muon_tb.txt")  # bản trong tổ chức không bị đụng tới
    assert again != first
    res = _publish(u, "chi", sp, again, "DEPARTMENT").json()
    assert (res["source_id"], res["classification"], res["already_in_space"]) == (first, "SECRET", True)
    with factory() as db:
        assert db.get(KnowledgeSourceRecord, again) is None and db.get(KnowledgeSourceRecord, first).status == "READY"
    # kho cá nhân: tải lại hai lần vẫn một bản
    assert _upload(factory, "chi", "rieng.txt") == _upload(factory, "chi", "rieng.txt")


def test_reupload_repairs_a_failed_org_copy(env):  # noqa: F811
    factory, u = env
    sp, _, kt = _setup_company(factory, u)
    old = _upload(factory, "binh", "hong.txt")
    _publish(u, "binh", sp, old, "RESTRICTED")
    u["binh"].post(f"/api/org/spaces/{sp}/sources/{old}/shares", json={"user_id": "chi"})
    PostgresSourceStore(factory, "binh").mark_failed(old, "lỗi cũ")
    new = _publish(u, "binh", sp, _upload(factory, "binh", "hong.txt"), "COMPANY").json()
    assert new["source_id"] != old and new["classification"] == "RESTRICTED"  # giữ mức đã đặt
    assert _sees(u, "chi", sp) == {new["source_id"]}  # lượt chia sẻ đi theo bản mới


def test_same_file_in_two_spaces(env):  # noqa: F811
    factory, u = env
    sp, _, _ = _setup_company(factory, u)
    other = u["an"].post("/api/org/spaces", json={"name": "Công ty XYZ", "departments": ["A"]}).json()["space_id"]
    one = _upload(factory, "an", "chung.txt"); _publish(u, "an", sp, one, "COMPANY")
    two = _upload(factory, "an", "chung.txt"); assert _publish(u, "an", other, two, "COMPANY").status_code == 200
    assert _sees(u, "an", sp) == {one} and _sees(u, "an", other) == {two}


def test_checkpoints_hidden_after_access_is_revoked(env):  # noqa: F811
    factory, u = env
    sp, _, _ = _setup_company(factory, u)
    sid = _upload(factory, "an", "mat.txt"); _publish(u, "an", sp, sid, "SECRET")
    share = u["an"].post(f"/api/org/spaces/{sp}/sources/{sid}/shares", json={"user_id": "chi"}).json()["share_id"]
    commit_task_checkpoint(factory, run_id="r1", owner_user_id="chi", space_id=sp, conversation_id=None, attempt_no=1, task_id="T1",
                           status="COMPLETE", result_dict={"answer": f"42 tỷ [{sid}_c0000]"}, evidence_ids=[f"{sid}_c0000"],
                           llm_calls_used=1, tokens_used=1)
    assert load_run_checkpoints(factory, "r1", "chi", expected_space_id=sp)["verified_tasks"]
    u["an"].delete(f"/api/org/spaces/{sp}/shares/{share}")
    with pytest.raises(PermissionError):
        load_run_checkpoints(factory, "r1", "chi", expected_space_id=sp)


def test_restart_closes_runs_saved_by_the_pipeline(env):  # noqa: F811
    factory, _ = env
    store, now = PostgresRunStore(factory, "chi"), datetime.now(timezone.utc).isoformat()
    base = {"condition": "C", "query": "q", "answer": "", "created_at": now}
    store.save({**base, "run_id": "treo", "status": None, "lifecycle_status": "RUNNING"})  # đúng như pipeline ghi giữa chừng
    store.save({**base, "run_id": "xong", "status": "COMPLETE", "lifecycle_status": "COMPLETED"})
    assert mark_interrupted_runs(factory) == 1
    assert (store.get("treo")["status"], store.get("treo")["lifecycle_status"]) == ("INTERRUPTED", "INTERRUPTED")
    with factory() as db:
        assert db.get(RunRecord, "treo").status == "INTERRUPTED" and db.get(RunRecord, "xong").status == "COMPLETE"


def test_silence_in_documents_is_not_a_no():
    from app.core.answer_checks import unfounded_no
    doc = "Công ty hỗ trợ tiền ăn trưa 35.000 đồng. Không được hút thuốc trong văn phòng."
    q = "Công ty có hỗ trợ tiền gửi xe không?"
    out = unfounded_no(q, "Không, công ty không hỗ trợ tiền gửi xe theo chính sách hiện có.", doc)
    assert "hỗ trợ tiền gửi xe" in out and "chưa thể kết luận" in out
    # phủ định có căn cứ: dẫn nguồn, hoặc tài liệu nhắc đúng việc được hỏi
    smoke = "Nhân viên có được hút thuốc trong văn phòng không?"
    assert unfounded_no(smoke, "Không, nhân viên không được hút thuốc [src_ab_c0000].", doc) is None
    assert unfounded_no(smoke, "Không, nhân viên không được hút thuốc.", doc) is None
    assert unfounded_no(q, "Có, công ty hỗ trợ.", doc) is None
    assert unfounded_no("Nghỉ phép bao nhiêu ngày?", "Không có thông tin.", doc) is None
    # kiến thức chung: chỉ chặn khi hỏi chuyện nội bộ
    assert unfounded_no("Trái Đất có phẳng không?", "Không, Trái Đất hình cầu.", "", general=True) is None
    assert unfounded_no(q, "Không tìm thấy thông tin này. **Theo kiến thức chung** (nên kiểm tra lại):\n\nKhông, công ty không hỗ trợ.", "", general=True)
