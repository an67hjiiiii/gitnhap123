"""Mọi thao tác ghi của tổ chức và tài khoản phải có trong nhật ký (đọc mã nguồn: nạp app.main cần CSDL thật)."""
import re
from pathlib import Path

APP = Path(__file__).parents[1] / "app"


def test_thao_tac_to_chuc_va_tai_khoan_deu_duoc_ghi():
    block = (APP / "main.py").read_text(encoding="utf-8").split("_AUDITED = [", 1)[1].split("\n)]", 1)[0]
    rules = [(m, re.compile(p)) for m, p in re.findall(r'\("([A-Z]+)", r"([^"]+)"', block)]
    # đăng ký, đăng nhập: lúc gọi chưa biết tài khoản; ảnh đại diện và đánh dấu đã đọc: không phải thao tác quản trị
    skip = {"/api/auth/register", "/api/auth/login", "/api/auth/avatar", "/api/org/notifications/read"}
    seen, missing = 0, []
    for name in ("org", "auth"):
        src = (APP / f"api/{name}.py").read_text(encoding="utf-8")
        for m, p in re.findall(r'@router\.(post|put|patch|delete)\("([^"]+)"', src):
            url = f"/api/{name}{p}".replace("{decision}", "accept")
            if url in skip:
                continue
            seen += 1
            if not any(a == m.upper() and rx.match(re.sub(r"[{}]", "", url)) for a, rx in rules):
                missing.append(f"{m} {url}")
    assert seen > 20 and not missing, missing
