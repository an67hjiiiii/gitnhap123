"""Lập chỉ mục vector lại cho mọi tài liệu READY vào VECTOR_COLLECTION hiện hành (10/12: sang domain_nomic_v2 có tiền tố nomic).
start-backend.ps1 tự chạy một lần trên máy đã có chỉ mục cũ. Qdrant nhúng chỉ cho một tiến trình: backend phải đang tắt.
Trong Docker: docker compose ... run --rm --no-deps -T backend python - < scripts/dev/reindex_vectors.py
Bộ sưu tập cũ giữ nguyên để quay lại. Chỉ in số đếm, không in nội dung."""
import os, sys

sys.path.insert(0, os.getcwd())  # chạy từ thư mục backend
from sqlalchemy import select
import app.main as m
from app.storage.postgres import database_url_from_env, create_postgres_engine, create_session_factory
from app.storage.postgres.models import KnowledgeSourceRecord
from app.storage.postgres.runtime import PostgresSourceStore
from app.retrieval.candidate_index import CandidateIndex


class _NoMark:
    """Không để lỗi lập chỉ mục đánh dấu tài liệu FAILED trong CSDL thật."""
    def __init__(self, inner): self._inner = inner
    def __getattr__(self, name):
        if name == "mark_failed": raise AttributeError(name)
        return getattr(self._inner, name)


sf = create_session_factory(create_postgres_engine(database_url_from_env()))
vs = m._configured_vector_store()
emb = m.make_embedder(int(getattr(vs, "vector_size", 768) or 768))
print("collection", m.VECTOR_COLLECTION, "prefix", os.getenv("EMBEDDING_NOMIC_PREFIX"), flush=True)
with sf() as db:
    rows = db.execute(select(KnowledgeSourceRecord.source_id, KnowledgeSourceRecord.owner_user_id, KnowledgeSourceRecord.space_id)
                      .where(KnowledgeSourceRecord.status == "READY")).all()
ok = chunks = 0; failed = []
for i, (sid, owner, space) in enumerate(rows, 1):
    try:
        r = CandidateIndex(_NoMark(PostgresSourceStore(sf, str(owner), space)), vs, owner_user_id=str(owner), embedder=emb).index_source(sid)
        ok += 1; chunks += r["chunks_indexed"]
    except Exception as e:
        failed.append((sid, type(e).__name__))
    if i % 20 == 0: print(f"{i}/{len(rows)}", flush=True)
print("READY", len(rows), "indexed", ok, "chunks", chunks, "failed", failed, flush=True)
# LookupError: người tải đã rời tổ chức nên không còn đọc được tệp đó; làm lại cũng vậy, không tính là hỏng
sys.exit(1 if any(kind != "LookupError" for _, kind in failed) else 0)
