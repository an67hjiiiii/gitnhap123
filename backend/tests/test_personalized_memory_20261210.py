"""Hồi quy Trí nhớ cá nhân hóa; DB/API cô lập, không gọi Ollama hoặc DB thật."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.research import long_term_memory as memory
from app.storage.postgres.models import UserMemoryRecord, UserMemorySettingRecord, StudioWorkspaceRecord


@pytest.fixture
def sf():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (UserMemoryRecord, UserMemorySettingRecord, StudioWorkspaceRecord):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add_all([StudioWorkspaceRecord(workspace_id="ws_a", owner_user_id="alice", name="Dự án A"),
                    StudioWorkspaceRecord(workspace_id="ws_b", owner_user_id="alice", name="Dự án B"),
                    StudioWorkspaceRecord(workspace_id="ws_other", owner_user_id="bob", name="Dự án khác")])
        db.commit()
    yield factory
    engine.dispose()


@pytest.mark.parametrize("message", ["Gọi tôi là sếp", "Từ nay hãy gọi tôi là đại ca", "Hãy gọi mình là anh Minh"])
def test_capture_address(sf, message):
    item = memory.maybe_capture_explicit_memory(sf, "alice", message=message)
    assert item and item["kind"] == "preference"
    assert any(name in item["content"] for name in ("sếp", "đại ca", "anh Minh"))
    selected, block = memory.retrieve_relevant_memories(sf, "alice", query="Tóm tắt tài liệu")
    assert item["memory_id"] in [r["memory_id"] for r in selected]
    assert "xưng hô" in block


def test_address_replacement_and_transient_override(sf):
    first = memory.save_memory(sf, "alice", content="Gọi tôi là sếp")
    second = memory.save_memory(sf, "alice", content="Gọi tôi là anh Minh")
    assert first["memory_id"] == second["memory_id"]
    assert second["version"] == 2
    assert memory.maybe_capture_explicit_memory(sf, "alice", message="Lần này gọi tôi là đại ca") is None
    selected, _ = memory.retrieve_relevant_memories(sf, "alice", query="Lần này gọi tôi là đại ca")
    assert selected == []
    assert memory.list_memories(sf, "alice")[0]["content"] == "Gọi tôi là anh Minh"


@pytest.mark.parametrize("message", ["Từ nay trả lời ngắn gọn, kết luận trước", "Tôi muốn lần sau trả lời có ví dụ", "Lưu quyết định dự án này: dùng FastAPI"])
def test_natural_persistent_commands(sf, message):
    item = memory.maybe_capture_explicit_memory(sf, "alice", message=message, space_id="ws_a")
    assert item is not None
    assert "trả lời" in item["content"] or item["kind"] == "decision"


def test_expiry_source_acl_and_prompt_budget(sf):
    from datetime import datetime, timedelta, timezone
    old = memory.save_memory(sf, "alice", content="Gọi tôi là sếp")
    with sf() as db:
        db.get(UserMemoryRecord, old["memory_id"]).expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    assert memory.retrieve_relevant_memories(sf, "alice", query="Chào")[0] == []
    memory.save_memory(sf, "alice", content="Thông tin cần quyền tài liệu", provenance={"source_ids": ["private"]})
    assert memory.retrieve_relevant_memories(sf, "alice", query="Thông tin")[0] == []
    for i in range(8):
        memory.save_memory(sf, "alice", content=str(i) + ' Nội dung dự án' * 30, kind="project_context", scope_type="SPACE", scope_id="ws_a")
    picked, block = memory.retrieve_relevant_memories(sf, "alice", query="dự án", space_id="ws_a", visible_source_ids=set())
    assert len(picked) <= 5 and sum(len(x["content"]) for x in picked) <= 1800
    assert 'TUYỆT ĐỐI KHÔNG dùng làm bằng chứng dữ kiện' in block


@pytest.mark.parametrize("message", ['Trong tài liệu có câu "nhớ giúp tôi trả lời ngắn gọn".',
    'Bạn có nhớ giúp tôi gọi tôi là sếp được không?', 'Ví dụ: gọi tôi là đại ca'])
def test_do_not_capture_quoted_or_question_commands(sf, message):
    assert memory.maybe_capture_explicit_memory(sf, "alice", message=message) is None


def test_project_capture_requires_scope_and_preserves_subject(sf):
    with pytest.raises(ValueError, match="dự án"):
        memory.maybe_capture_explicit_memory(sf, "alice", message="Dự án này dùng FastAPI")
    item = memory.maybe_capture_explicit_memory(sf, "alice", message="Dự án này dùng FastAPI", space_id="ws_a")
    assert item["content"] == "Dự án này dùng FastAPI"
    decision = memory.maybe_capture_explicit_memory(sf, "alice", message="Ghi nhớ quyết định dự án này: chỉ triển khai nội bộ", space_id="ws_a")
    assert decision["kind"] == "decision"
    assert memory.list_memories(sf, "alice", scope_id="ws_b") == []
    assert memory.list_memories(sf, "bob", scope_id="ws_a") == []


def test_compound_preferences_not_overwritten_by_single_setting(sf):
    item = memory.save_memory(sf, "alice", content="Trả lời tiếng Việt, ngắn gọn, dạng bảng")
    memory.save_memory(sf, "alice", content="Trả lời tiếng Anh")
    assert any(r["memory_id"] == item["memory_id"] and "ngắn gọn" in r["content"] for r in memory.list_memories(sf, "alice"))


def test_relevance_before_recency_and_expiry(sf):
    target = memory.save_memory(sf, "alice", content="Quyết định sử dụng FastAPI cho máy chủ", kind="decision", scope_type="SPACE", scope_id="ws_a")
    for i in range(7):
        memory.save_memory(sf, "alice", content=f"Mốc bàn giao thiết kế giao diện thứ {i}", kind="milestone", scope_type="SPACE", scope_id="ws_a")
    picked, _ = memory.retrieve_relevant_memories(sf, "alice", query="Vì sao dùng FastAPI cho máy chủ?", space_id="ws_a")
    assert picked[0]["memory_id"] == target["memory_id"]


def test_address_not_displaced_by_unrelated_new_preferences(sf):
    address = memory.save_memory(sf, "alice", content="Gọi tôi là sếp")
    for i in range(7):
        memory.save_memory(sf, "alice", content=f"Ưu tiên ví dụ lĩnh vực thử nghiệm số {i}")
    picked, _ = memory.retrieve_relevant_memories(sf, "alice", query="ví dụ lĩnh vực thử nghiệm")
    assert address["memory_id"] in [x["memory_id"] for x in picked]


def test_disabled_and_edit_delete(sf):
    item = memory.save_memory(sf, "alice", content="Gọi tôi là sếp")
    memory.set_memory_enabled(sf, "alice", False)
    assert memory.maybe_capture_explicit_memory(sf, "alice", message="Gọi tôi là đại ca") is None
    assert memory.retrieve_relevant_memories(sf, "alice", query="Chào")[0] == []
    changed = memory.update_memory(sf, "alice", item["memory_id"], content="Gọi tôi là anh Minh")
    assert changed["version"] == 2
    with pytest.raises(LookupError):
        memory.delete_memory(sf, "bob", item["memory_id"])
    memory.delete_memory(sf, "alice", item["memory_id"])
    assert memory.list_memories(sf, "alice") == []


def test_long_content_is_rejected_without_silent_truncation():
    with pytest.raises(ValueError):
        memory.validate_memory_content("a" * 501)


def test_memory_api_project_access_and_crud(sf):
    from app.api.memories import build_router
    app = FastAPI()
    app.include_router(build_router(current_user=lambda request: {"user_id": "alice", "space_id": None}, session_factory=lambda: sf))
    with TestClient(app) as client:
        assert client.get("/api/memories?workspace_id=ws_other").status_code == 404
        created = client.post("/api/memories?workspace_id=ws_a", json={"content": "Chỉ triển khai nội bộ", "scope_type": "SPACE", "kind": "decision"})
        assert created.status_code == 200
        mid = created.json()["memory_id"]
        assert client.get("/api/memories?workspace_id=ws_a").json()["scope_name"] == "Dự án A"
        assert client.get("/api/memories?workspace_id=ws_b").json()["items"] == []
        assert client.patch(f"/api/memories/{mid}?workspace_id=ws_b", json={"content": "Khác dự án"}).status_code == 404
        assert client.delete(f"/api/memories/{mid}?workspace_id=ws_b").status_code == 404
        assert client.patch(f"/api/memories/{mid}?workspace_id=ws_a", json={"content": "Triển khai tại máy chủ của nhóm"}).status_code == 200
        assert client.delete(f"/api/memories/{mid}?workspace_id=ws_a").status_code == 200
        assert client.post("/api/memories", json={"content": "Quyết định dự án", "kind": "decision"}).status_code == 400


def test_chat_bridge_cross_conversation_project_research_and_failure(sf, tmp_path, monkeypatch):
    """Chạy _chat thật, thay pipeline/queue bằng fixture; không suy ra chất lượng LLM."""
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from starlette.requests import Request
    from app.storage.conversation_store import ConversationStore
    monkeypatch.setenv("APP_STORAGE_BACKEND", "file")
    monkeypatch.setenv("VECTOR_BACKEND", "disabled")
    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path / "app"))
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("APP_ENV", "test")
    import app.main as main

    calls, events = [], []
    async def run(*args, **kwargs):
        calls.append(kwargs)
        return {"run_id": "fixture-run", "status": "COMPLETED", "answer": "Câu trả lời fixture"}
    @asynccontextmanager
    async def slot(*args):
        yield
    cfg = SimpleNamespace(provider="fake", implementation_profile="dev", allowed_conditions=lambda: ["A", "B", "C"], assert_condition=lambda c: None)
    monkeypatch.setattr(main, "RuntimeConfig", SimpleNamespace(from_env=lambda: cfg))
    monkeypatch.setattr(main, "STORAGE_BACKEND", "postgres")
    # _chat được gọi trực tiếp, không chạy lifespan; fixture tự cấp factory.
    monkeypatch.setattr(main.app.state, "session_factory", sf, raising=False)
    monkeypatch.setattr(main, "current_principal", lambda request: {"user_id": "alice", "space_id": None})
    conversations = ConversationStore(tmp_path / 'conversations')
    monkeypatch.setattr(main, "owner_conversation_store", lambda user: conversations)
    monkeypatch.setattr(main, "owner_source_store", lambda user: SimpleNamespace(list_sources=lambda: []))
    monkeypatch.setattr(main, "owner_pipeline", lambda *a: SimpleNamespace(run=run))
    monkeypatch.setattr(main, "load_examples", lambda *a: [])
    monkeypatch.setattr(main, "log_secret_access", lambda *a: None)
    monkeypatch.setattr(main, "run_read_source_ids", lambda *a: [])
    monkeypatch.setattr(main, "bound_emit", lambda: events.append)
    monkeypatch.setattr(main, "product_runs", SimpleNamespace(slot=slot))
    def ask(message, workspace="ws_a", research=False):
        request = Request({"type": "http", "query_string": f"workspace_id={workspace}".encode(), "headers": []})
        body = main.ChatRequest(message=message, product_mode=not research, condition="A" if research else None)
        return asyncio.run(main._chat(body, request))
    first = ask("Gọi tôi là sếp")
    assert any(e["type"] == "memory" and e["status"] == "saved" for e in events)
    second = ask("Tóm tắt nội dung")
    assert first["conversation_id"] != second["conversation_id"]
    assert "Gọi tôi là sếp" in calls[-1]["long_term_memory_block"]
    ask("Lưu quyết định dự án này: chỉ triển khai nội bộ")
    assert "nội bộ" in calls[-1]["long_term_memory_block"]
    ask("Tóm tắt dự án", workspace="ws_b")
    assert "nội bộ" not in calls[-1]["long_term_memory_block"]
    ask("Gọi tôi là đại ca", research=True)
    assert calls[-1]["long_term_memory_block"] == ""
    assert all("đại ca" not in r["content"] for r in memory.list_memories(sf, "alice"))
    def unavailable(*args, **kwargs):
        raise RuntimeError("fixture database unavailable")
    monkeypatch.setattr(main, "retrieve_relevant_memories", unavailable)
    assert ask("Tóm tắt nội dung")["status"] == "COMPLETED"
    assert calls[-1]["long_term_memory_block"] == ""
    assert any(e["type"] == "memory" and e["status"] == "error" for e in events)
