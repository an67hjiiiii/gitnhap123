"""Hậu kiểm câu trả lời ô chat sản phẩm (21/11): tính phép tính bằng mã, cảnh báo con số không có trong nguồn, dọn rác trình bày.

Chỉ dùng ở product_mode; thực nghiệm A/B/C không đi qua đây. Không gọi mô hình.
"""
from __future__ import annotations

import ast
import math
import operator
import re

# Mô hình viết phép tính dạng [[= 12000000/26/8*4*1.5 ]]; máy tính thay bằng kết quả (mô hình 4B hay nhân sai).
# mô hình đôi khi quên dấu "=" đầu hoặc tự ghi kết quả sau: [[3.000 * 1,5 = 45]] → chỉ lấy vế trái, máy tính lại
CALC = re.compile(r"\[\[\s*=?\s*([0-9(](?:[^\]=]{0,1500}?[0-9)%])?)\s*(?:=[^\]]*)?\]\]")  # 10/12 (HV06): cả số đơn "[[= 2 ]]"
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
# số kiểu Việt (12.000.000 / 1,5 / 150%) và số nghìn nhiều dấu phẩy kiểu Anh (1,080,000); bỏ số thứ tự đầu dòng ("1.", "2)")
_NUM = re.compile(
    r"(?<![\w.,])\d{1,3}(?:\.\d{3})+(?:,\d+)?|"
    r"(?<![\w.,])\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?|"
    r"(?<![\w.,])\d+(?:[.,]\d+)?"
)
IMG_MARK = "[Ảnh đính kèm, chữ nhận dạng được]:"


def _eval(node, intermediates: set[str] | None = None):
    if isinstance(node, ast.Expression):
        return _eval(node.body, intermediates)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _eval(node.left, intermediates)
        right = _eval(node.right, intermediates)
        if type(node.op) is ast.Pow:
            if abs(left) > 1e6 or (abs(left) > 10 and abs(right) > 30) or abs(right) > 600:
                raise ValueError("lũy thừa vượt giới hạn cho phép")
        val = _OPS[type(node.op)](left, right)
        if isinstance(val, float) and not math.isfinite(val):
            raise ValueError("kết quả vượt giới hạn số học")
        if intermediates is not None and isinstance(val, (int, float)) and abs(val) <= 1e15:
            _record_value(intermediates, val)
        return val
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        val = _OPS[type(node.op)](_eval(node.operand, intermediates))
        if intermediates is not None and isinstance(val, (int, float)) and abs(val) <= 1e15:
            _record_value(intermediates, val)
        return val
    raise ValueError("biểu thức không hợp lệ")


def _plain(expr: str) -> str:
    """'12.000.000 × 1,5' → '12000000*1.5', '250,000' → '250000', '0,5%' → '(0.5/100)'."""
    e = expr.replace("×", "*").replace("x", "*").replace("÷", "/").replace("^", "**")
    # dấu chấm nghìn (12.000.000); "0.005" là số thập phân kiểu Anh, giữ nguyên
    e = re.sub(r"(?<![\d.])\d{1,3}(?:\.\d{3})+(?![\d.])", lambda m: m.group(0) if m.group(0).startswith("0.") else m.group(0).replace(".", ""), e)
    # số nghìn kiểu Anh có 1 hoặc nhiều dấu phẩy (vd. 250,000; 1,080,000; 1,103.65), tránh đụng 0,001 hay 1,5
    e = re.sub(r"(?<![\d.,])[1-9]\d{0,2}(?:,\d{3})+(?![\d,])", lambda m: m.group(0).replace(",", ""), e)
    e = e.replace(",", ".")
    e = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", e)
    return e.replace("%", "/100")


def fmt(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{round(value):,}".replace(",", ".")
    decimals = 2 if abs(value) >= 1000 else (6 if abs(value) < 1 else 4)
    s = f"{value:,.{decimals}f}".rstrip("0").rstrip(".")
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


BARE = re.compile(r"(=\s*)(\d[\d.,]*%?(?:\s*(?:\*\*|[*×/]|//)\s*\d[\d.,]*%?)+)(?!\s*(?:=|\*\*|[*×/]|//|[\d%.,]))")
# Biểu thức toán học trần có dấu ngoặc / lũy thừa / cộng trừ sau '=' hoặc ':' (vd. '= 500.000.000 * (1 + 0,072 / 4) ^ (4 * 3)')
_COMPLEX_BARE_EQ = re.compile(
    r"((?:=|:)\s*)"
    r"((?:\(\s*)*\d[\d.,]*%?(?:\s*(?:\*\*|[+\-×÷^*/]|//)\s*(?:\(\s*)*\d[\d.,]*%?(?:\s*\))*)+)"
    r"(?!\s*(?:=|\*\*|[+\-×÷^*/]|//|[\d%.,]))"
)
_CALC_ECHO = re.compile(r"\*\*(\d[\d.,]*)\*\*\s*=\s*(?:\*\*)?(\d[\d.,]*)(?:\*\*)?")
_SYMBOLIC_CALC = re.compile(r"\[\[\s*=\s*([^\]]*[A-Za-zÀ-ỹđĐ_][^\]]*)\]\]")


def _dedup_calc_echo(text: str) -> str:
    """V9: gộp lặp số dạng '**450.000** = 450.000 VNĐ' → '**450.000** VNĐ' khi 2 vế cùng giá trị."""
    def _rep(m: re.Match) -> str:
        if _norm(m.group(1)) == _norm(m.group(2)):
            return f"**{m.group(1)}**"
        return m.group(0)
    return _CALC_ECHO.sub(_rep, text)


def _record_value(bucket: set[str], v: float) -> None:
    bucket.add(_norm(fmt(v)))
    bucket.add(_norm(str(round(v, 2))))
    if abs(v) < 1000:
        bucket.add(_norm(str(round(v, 4))))
        bucket.add(_norm(str(round(v, 6))))
    if abs(v - round(v)) < 1e-6:
        bucket.add(_norm(str(int(round(v)))))


_CALC_TRAIL_EQ = re.compile(
    r"(\[\[\s*=?\s*[0-9(][^\]=]{0,200}?[0-9)%]\s*(?:=[^\]]*)?\]\])"
    r"(\s*(?:[A-Za-zÀ-ỹđĐ%°]{1,10}(?:/[A-Za-zÀ-ỹđĐ]+)?\s*)?)"
    r"(?:=|≈)\s*(?:\*\*)?\d[\d.,]*(?:\*\*)?(?=\s|$|[^\d.,])"
)


def apply_calc_with_values(text: str) -> tuple[str, set[str]]:
    """Thay mọi [[= biểu thức ]] bằng kết quả và trả kèm tập giá trị đã được máy tính xác thực."""
    computed: set[str] = set()

    def _strip_trail_eq(m: re.Match) -> str:
        unit_mid = (m.group(2) or "").strip()
        tail_after = m.string[m.end():m.end() + 18].lstrip()
        # Nếu ngay sau số bị xóa đã có lại cùng đơn vị (vd "VNĐ = 2.037.600 VNĐ/chiếc") thì không nhân đôi đơn vị
        if unit_mid and tail_after.casefold().startswith(unit_mid.casefold()):
            return m.group(1) + " "
        return m.group(1) + (f" {unit_mid}" if unit_mid else "")

    text = _CALC_TRAIL_EQ.sub(_strip_trail_eq, text)

    def sub(m: re.Match) -> str:
        expr = _plain(m.group(1))
        # 09/12: mô hình hay thiếu ")" cuối ("(10 * 150% * (12000000 / (26 * 8))"): bù đủ ngoặc đóng rồi mới tính
        expr += ")" * max(0, expr.count("(") - expr.count(")"))
        try:
            v = _eval(ast.parse(expr, mode="eval"), computed)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            return m.group(1)
        _record_value(computed, v)
        return f"**{fmt(v)}**"

    text = CALC.sub(sub, text)
    text = _dedup_calc_echo(text)

    # Đợt 8 Văn phòng 3D: mô hình hay viết "Phạt = 0.005*10*120000000 đồng" mà quên [[= ]]: tính luôn phép tính
    # đứng ngay sau dấu "=" và có ít nhất một phép nhân/chia (không đoán khi không có dấu "=").
    def bare(m: re.Match) -> str:
        try:
            v = _eval(ast.parse(_plain(m.group(2)), mode="eval"), computed)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            return m.group(0)
        _record_value(computed, v)
        return f"{m.group(1)}{m.group(2).strip()} = **{fmt(v)}**"

    text = BARE.sub(bare, text)

    def complex_bare(m: re.Match) -> str:
        expr = m.group(2).strip()
        # Phải có ít nhất 1 toán tử nhân/chia/lũy thừa và không phải ngày tháng dd/mm/yyyy hoặc phân số đơn lẻ 1/5
        if not re.search(r"(?:\*\*|[*×÷^/]|//)", expr):
            return m.group(0)
        if re.fullmatch(r"\d{1,2}/\d{1,2}(?:/\d{2,4})?", expr):
            return m.group(0)
        if re.fullmatch(r"\d{1,3}/\d{1,3}", expr):
            return m.group(0)
        if m.group(1).lstrip().startswith(":") and re.fullmatch(r"\d+(?:[.,]\d+)?\s*/\s*\d{1,3}[.,]?", expr):
            return m.group(0)  # 10/12: "Điểm: 8.5/10", "Tỷ lệ: 3,5/5" là điểm/tỷ số được ghi, không phải phép chia cần tính
        # Nếu ngay sau đã có '= <số>' thì không chèn thêm
        tail = m.string[m.end():m.end() + 24].lstrip()
        if tail.startswith("=") or tail.startswith("≈"):
            return m.group(0)
        try:
            v = _eval(ast.parse(_plain(expr), mode="eval"), computed)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            return m.group(0)
        _record_value(computed, v)
        return f"{m.group(1)}{expr} = **{fmt(v)}**"

    text = _COMPLEX_BARE_EQ.sub(complex_bare, text)

    # Biểu thức chứa biến đơn giản đã tính trước đó (vd. 'A - 500.000.000', 'EMI × 36')
    _VAR_BARE_EQ = re.compile(
        r"((?:=|:)\s*)"
        r"((?:\(\s*)*[A-Za-z_]{1,8}(?:\s*(?:\*\*|[+\-×÷^*/]|//)\s*(?:\(\s*)*(?:[A-Za-z_]{1,8}|\d[\d.,]*%?)(?:\s*\))*)+)"
        r"(?!\s*(?:=|\*\*|[+\-×÷^*/]|//|[\d%.,A-Za-z_]))"
    )
    vars_map: dict[str, float] = {}
    for vm in re.finditer(r"(?:\b([A-Za-z_]{1,8})\b|\(([A-Za-z_]{1,8})\))\s*(?:=|:)[^\n]*?=\s*\*\*([\d.,]+)\*\*", text):
        vname = vm.group(1) or vm.group(2)
        try:
            vars_map[vname] = float(_norm(vm.group(3)))
        except ValueError:
            pass

    def var_bare(m: re.Match) -> str:
        if not vars_map:
            return m.group(0)
        expr = m.group(2).strip()
        tail = m.string[m.end():m.end() + 24].lstrip()
        if tail.startswith("=") or tail.startswith("≈"):
            return m.group(0)
        sub_expr = expr
        used = False
        for k, val in vars_map.items():
            if re.search(rf"\b{re.escape(k)}\b", sub_expr):
                sub_expr = re.sub(rf"\b{re.escape(k)}\b", str(val), sub_expr)
                used = True
        if not used or re.search(r"[A-Za-zÀ-ỹđĐ_]", sub_expr.replace("x", "*")):
            return m.group(0)
        try:
            v = _eval(ast.parse(_plain(sub_expr), mode="eval"), computed)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            return m.group(0)
        _record_value(computed, v)
        return f"{m.group(1)}{expr} = **{fmt(v)}**"

    if vars_map:
        text = _VAR_BARE_EQ.sub(var_bare, text)
    return text, computed


def apply_calc(text: str) -> str:
    """Thay mọi [[= biểu thức ]] bằng kết quả; biểu thức lỗi thì giữ nguyên chữ để người đọc thấy (không đoán)."""
    return apply_calc_with_values(text)[0]


def _norm(token: str) -> str:
    if not token.startswith("0.") and re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", token):
        t = token.replace(".", "")
    elif not token.startswith("0,") and re.fullmatch(r"\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?", token):
        t = token.replace(",", "")
    else:
        t = token
    t = t.replace(",", ".")
    try:
        f = float(t)
    except ValueError:
        return t
    return str(int(f)) if f == int(f) else str(f)


def numbers(text: str, *, include_percent_ratios: bool = False) -> set[str]:
    body = re.sub(r"(?m)^\s*\d+[.)]\s+", " ", text or "")  # số thứ tự đầu dòng
    out = {_norm(n) for n in _NUM.findall(body)}
    # 09/12: luật viết bằng chữ ("mỗi năm làm việc được trợ cấp một nửa tháng tiền lương") → công thức "6 × 0,5" không bị gắn cờ
    if re.search(r"\b(?:một\s+)?nửa\b|\bhalf\b", body, re.I):
        out.add(_norm("0.5"))
    # V9: chỉ quy đổi "22%" -> 0.22 cho NGUỒN (known), tuyệt đối không sinh 0.054000000000000006 từ câu trả lời!
    if include_percent_ratios:
        for p in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", body):
            out.add(_norm(str(round(float(p.replace(",", ".")) / 100, 6))))
        # Nhận diện số hiệu văn bản dính dấu '_' trong tên tệp nguồn (vd. 'so_45-2019-QH14.pdf' -> '45', '2019'), tránh id chunk src_..._c0001
        no_ids = re.sub(r"\bsrc_[0-9a-f]+(?:_c\d+)?\b", " ", body, flags=re.IGNORECASE)
        for fn_num in re.findall(r"(?<=_)\d+(?=[_\-.])", no_ids):
            out.add(_norm(fn_num))
    return out


_INLINE_EXPR = re.compile(
    r"(?:\(\s*)?\d[\d.,]*%?(?:\s*(?:[+\-×÷]|//|[*/])\s*(?:\(\s*)?\d[\d.,]*%?(?:\s*\))?)+(?:\s*\))?"
)
# V9: rút gọn đơn vị tiếng Việt ngắn xen giữa số và toán tử để kiểm chứng phép tính tự nhiên
# (vd. "5 lần vi phạm - 2 lần miễn trừ tối đa = 3 lần", "3 lần × 150.000 VNĐ = 450.000 VNĐ", "1.260 triệu + 1.140 triệu = 2.400").
_UNIT_BEFORE_OP = re.compile(
    # 10/12 (R1 X02): đơn vị ghép "40.000 đồng/giờ * 3 giờ = 120.000" (dấu / của đơn vị không phải phép chia)
    r"(\d[\d.,]*%?)\s+(?:[A-Za-zÀ-ỹđĐ]{1,14}(?:/[A-Za-zÀ-ỹđĐ]{1,10})?(?:\s+[A-Za-zÀ-ỹđĐ]{1,14}){0,3})\s*(?=(?:[+\-×÷=]|//|[*/]))"
)
_TY_SCALE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:tỷ|tỉ)\b", re.IGNORECASE)
_TRIEU_SCALE = re.compile(r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)\s*(?:triệu|tr)\b", re.IGNORECASE)


def _scale_equivalents(sources: str) -> set[str]:
    """V9: cho phép quy đổi tương đương đơn vị tỷ ↔ triệu có trong nguồn (vd. '24.000 triệu' ↔ '24 tỷ', '8,4 tỷ' ↔ '8.400 triệu')."""
    extra: set[str] = set()
    for raw in _TY_SCALE.findall(sources or ""):
        try:
            val = float(_norm(raw))
        except ValueError:
            continue
        extra.add(_norm(str(round(val * 1000, 2))))
    for raw in _TRIEU_SCALE.findall(sources or ""):
        try:
            val = float(_norm(raw))
        except ValueError:
            continue
        if val >= 100:
            extra.add(_norm(str(round(val / 1000, 2))))
        extra.add(_norm(str(round(val * 1_000_000))))  # 10/12: "12 triệu" ↔ "12.000.000 đồng"
    for raw in _TY_SCALE.findall(sources or ""):
        try:
            extra.add(_norm(str(round(float(_norm(raw)) * 1_000_000_000))))
        except ValueError:
            pass
    in_millions = bool(_UNIT_MILLION.search(sources or ""))
    for n in numbers(sources):
        try:
            v = float(n)
        except ValueError:
            continue
        if v >= 1_000_000:  # "12.000.000" ↔ "12 triệu", "1.500.000.000" ↔ "1,5 tỷ"
            for d in (1_000_000, 1_000_000_000):
                if v >= d and round(v / d, 3) == v / d:
                    extra.add(_norm(str(v / d)))
        if in_millions and v >= 1000:  # bảng "Đơn vị: triệu đồng": 72.010.500 ↔ 72.010,5 tỷ
            extra.add(_norm(str(round(v / 1000, 3))))
    return extra


_UNIT_MILLION = re.compile(r"đơn vị(?: tính)?\s*:?\s*triệu", re.I)


_ADD_PROSE = re.compile(r"\b(cộng thêm|cộng với|tổng cộng|tổng là|tổng số|tổng ngày|tổng tiền)\b", re.IGNORECASE)
_SUB_PROSE = re.compile(r"\b(trừ đi|bị trừ|còn lại|chênh lệch|tiết kiệm|vượt quá|vượt ngưỡng|giảm còn|giảm xuống|dư)\b", re.IGNORECASE)
_MUL_PROSE = re.compile(r"\b(nhân với|mỗi lần|mỗi ngày|mỗi tháng|gấp)\b", re.IGNORECASE)
_PCT_PROSE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_PCT_ACTION = re.compile(r"\b(cắt giảm|giảm|tăng|dồn|chiếm|bằng|tương đương|phân bổ|còn|xuống|từ)\b", re.IGNORECASE)


def _prose_sentence_results(answer: str, allowed: set[str]) -> set[str]:
    """V9: công nhận kết quả cộng/trừ/nhân/tỷ lệ % viết bằng lời tiếng Việt trong cùng một đoạn văn
    (vd. '12 ngày ... cộng thêm 2 ngày, tổng cộng 14 ngày'; 'cắt giảm 50% từ 350 triệu xuống 175 triệu')
    khi CẢ HAI toán hạng đều thuộc allowed."""
    derived: set[str] = set()
    prev_nums: list[float] = []
    for para in re.split(r"\n+", answer or ""):
        if not para.strip():
            continue
        nums_in_para = []
        for raw in _NUM.findall(para):
            n = _norm(raw)
            if n in allowed:
                try:
                    nums_in_para.append(float(n))
                except ValueError:
                    pass
        nums_in_para = nums_in_para[:10]
        has_add = bool(_ADD_PROSE.search(para))
        has_sub = bool(_SUB_PROSE.search(para))
        has_mul = bool(_MUL_PROSE.search(para))
        pct_vals = []
        if _PCT_ACTION.search(para):
            for raw_p in _PCT_PROSE.findall(para):
                np = _norm(raw_p)
                if np in allowed:
                    try:
                        pct_vals.append(float(np))
                    except ValueError:
                        pass
        if not (has_add or has_sub or has_mul or pct_vals):
            if nums_in_para:
                prev_nums = nums_in_para
            continue
        cands: list[float] = []
        for i in range(len(nums_in_para)):
            for j in range(i + 1, len(nums_in_para)):
                a, b = nums_in_para[i], nums_in_para[j]
                if has_add:
                    cands.append(a + b)
                if has_sub:
                    cands.append(abs(a - b))
                if has_mul and abs(a * b) <= 1e15:
                    cands.append(a * b)
        pct_bases = list(dict.fromkeys(nums_in_para + prev_nums))[:12]
        for p in pct_vals[:4]:
            ratio = p / 100.0
            for a in pct_bases:
                if a == p:
                    continue
                cands.extend((a * ratio, a * (1.0 - ratio), a * (1.0 + ratio)))
        if nums_in_para:
            prev_nums = nums_in_para
        for val in cands:
            if abs(val) > 1e15:
                continue
            for c in (
                _norm(str(round(val, 2))),
                _norm(str(int(round(val)))) if abs(val - round(val)) < 1e-6 else "",
                _norm(fmt(val)),
            ):
                if c and c not in allowed:
                    derived.add(c)
    return derived


def _verified_arithmetic_results(answer: str, known: set[str]) -> set[str]:
    """Nhận diện kết quả số học hợp lệ khi câu trả lời nêu rõ phép tính (kể cả có đơn vị tiếng Việt xen giữa,
    vd. '3 lần × 150.000 VNĐ = 450.000 VNĐ', '12 ngày + 2 ngày = 14 ngày', hoặc diễn giải bằng lời tiếng Việt)
    với mọi toán hạng đều có căn cứ."""
    allowed = set(known)
    derived: set[str] = set()
    normalized_answer = _UNIT_BEFORE_OP.sub(r"\1 ", answer or "")
    scan_texts = (answer or "", normalized_answer)
    # Chạy 3 vòng để hỗ trợ phép tính nối tiếp nhiều bước (vd. 5 - 2 = 3 -> 3 × 150.000 = 450.000; 8 / 4 = 2 -> 12 cộng thêm 2 = 14)
    for _ in range(3):
        added_any = False
        for text_view in scan_texts:
            for m in _INLINE_EXPR.finditer(text_view):
                raw_expr = m.group(0).strip()
                # V9: cân bằng ngoặc mở/đóng lẻ khi biểu thức nằm trong ngoặc dạng "(8 / 4 = 2)" -> "8 / 4"
                while raw_expr.startswith("(") and raw_expr.count("(") > raw_expr.count(")"):
                    raw_expr = raw_expr[1:].strip()
                while raw_expr.endswith(")") and raw_expr.count(")") > raw_expr.count("("):
                    raw_expr = raw_expr[:-1].strip()
                # Bỏ qua dạng ngày tháng/tỷ số kiểu 31/03 hoặc 2025/2026
                if re.fullmatch(r"\d{1,2}/\d{1,2}(?:/\d{2,4})?", raw_expr):
                    continue
                operands = {_norm(n) for n in _NUM.findall(raw_expr)}
                if len(operands) < 2 and "+" not in raw_expr and "*" not in raw_expr and "×" not in raw_expr:
                    continue
                if not operands or not all(op in allowed for op in operands):
                    continue
                mid: set[str] = set()
                try:
                    val = _eval(ast.parse(_plain(raw_expr), mode="eval"), mid)
                except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
                    continue
                if not isinstance(val, (int, float)) or abs(val) > 1e15:
                    continue
                for candidate in (
                    *mid,
                    _norm(str(round(val, 2))),
                    _norm(str(round(val, 1))),
                    _norm(str(int(round(val)))) if abs(val - round(val)) < 1e-6 else "",
                    _norm(fmt(val)),
                ):
                    if candidate and candidate not in allowed:
                        allowed.add(candidate)
                        derived.add(candidate)
                        added_any = True
        prose_new = _prose_sentence_results(answer or "", allowed)
        if prose_new:
            allowed.update(prose_new)
            derived.update(prose_new)
            added_any = True
        if not added_any:
            break
    return derived


_LAW_CODE_YEAR = re.compile(r"\b\d+/(?:19|20)\d{2}/[A-ZĐ0-9-]+\b", re.IGNORECASE)
_REFUSAL_SENT_RE = re.compile(
    r"không\s+(?:có|quy\s+định|đề\s+cập|được\s+cung\s+cấp|được\s+đề\s+cập|tìm\s+thấy|nêu)",
    re.IGNORECASE,
)


_CLAUSE_REF_RE = re.compile(
    r"\b(?:Điều|điều|ĐIỀU|Khoản|khoản|Điểm|điểm|Mục|mục|Chương|chương|Article|Section|Clause)\s+\d+[a-zđ]?(?:\.\d+[a-zđ]?)*",
)
_TIMESTAMP_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
_RUBRIC_RATIO_RE = re.compile(r"\b\d{1,3}(?:[.,]\d+)?\s*/\s*(?:5|10|100)\b")


def unsupported_numbers(answer: str, sources: str, extra_known: set[str] | None = None) -> list[str]:
    """Con số (>= 2 chữ số) trong câu trả lời mà không có nguyên văn trong nguồn (đoạn tài liệu + câu hỏi + chữ trong ảnh).
    Bỏ qua kết quả của máy tính, các toán hạng của phép tính, mốc thời gian (0:15, 07:30), thang điểm (/10, /100) và kết quả toán học chính xác tính từ số trong nguồn."""
    calc_parts = " ".join(CALC.findall(answer))
    body = CALC.sub(" ", answer)
    body = re.sub(r"\([^()]*·\s*đoạn\s*\d+\)", " ", body)  # nhãn trích dẫn
    body = re.sub(r"src_[0-9a-f]+_c\d+", " ", body)
    body = _CLAUSE_REF_RE.sub(" ", body)  # "Điều 4.1", "khoản 3.2": số hiệu điều khoản, không phải số liệu
    body = _TIMESTAMP_RE.sub(" ", body)
    body = _RUBRIC_RATIO_RE.sub(" ", body)
    # Bỏ mã hiệu văn bản kiểu '13/2023/NĐ-CP' khi xuất hiện trong câu từ chối ('không có trong hợp đồng')
    body = "\n".join(
        _LAW_CODE_YEAR.sub(" ", line) if _REFUSAL_SENT_RE.search(line) else line
        for line in body.splitlines()
    )
    known = numbers(sources, include_percent_ratios=True) | _scale_equivalents(sources) | numbers(calc_parts)
    if extra_known:
        known |= {_norm(x) for x in extra_known if x}
    if re.search(r"[*×x]\s*100\b", body) and "%" in body:  # 09/12: "(390.000 / 5.310.000) * 100" để ra %, không phải số liệu
        known.add("100")
    # Kết quả cuối cùng và các giá trị trung gian từ cây AST của [[= ... ]] đều là số đã được máy tính xác thực
    for expr in CALC.findall(answer):
        try:
            v = _eval(ast.parse(_plain(expr), mode="eval"), known)
            _record_value(known, v)
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            pass
    known = known | _verified_arithmetic_results(body, known)
    out = [n for n in sorted(numbers(body)) if len(n.replace(".", "")) >= 2 and n not in known]
    return out


_PCT_VALUE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d+)?)\s*(?:%|phần trăm)", re.I)


def derived_percents(answer: str, sources: str, extra_known: set[str] | None = None) -> list[str]:
    """12/12 (demo A6): câu hỏi TRA một tỷ lệ quy định ("chiết khấu tối đa … bao nhiêu phần trăm") mà mô hình tự lập phép tính
    từ các ngưỡng ("(1 - 5.000.000 / 20.000.000) × 100 = 75%"): phép tính đúng nên kiểm số coi 75 là có căn cứ.
    Trả các tỷ lệ % trong câu trả lời không có nguyên văn trong nguồn/câu hỏi/kết quả tính bằng mã. Chỉ dùng cho câu không phải câu tính."""
    known = numbers(sources, include_percent_ratios=True) | _scale_equivalents(sources)
    if extra_known:
        known |= {_norm(x) for x in extra_known if x}
    body = re.sub(r"src_[0-9a-f]+_c\d+", " ", answer or "")
    out = []
    for m in _PCT_VALUE.finditer(body):
        n = _norm(m.group(1))
        if n not in known and n not in out and n not in {"100", "0"}:
            out.append(n)
    return out


_JUNK = [re.compile(p, re.I | re.M) for p in (
    # Chỉ xóa mục "Các chunk ID liên quan:" cùng danh sách mã đoạn ngay dưới nó (không xóa nhầm nội dung/bảng phía sau)
    r"^\s*(?:\*\*)?(?:các\s+)?chunk\s*id(?:\s+liên quan)?(?:\*\*)?\s*:?\s*(?:\n\s*(?:[-*•]\s*)?(?:`?\[?src_[0-9a-f]+_c\d+\]?`?[,;\s]*)+)*\s*$",
    r"\bT\d+\b(?=\s+(?:chỉ ra|cho thấy|nêu))",
    # 09/12: vỏ trích dẫn không đóng, không có mã ("... section (Source:.")
    r"[ \t]*[\[(]\s*(?:nguồn|sources?|trích dẫn|tham khảo|citations?|xem|see)(?:\s+(?:từ|theo|tại|from))?\s*:?\s*(?=[.;\n]|$)",
    # 09/12: chỗ giữ chỗ mẫu chưa điền ("[Mô tả chi tiết từ Tài liệu]")
    r"[ \t]*\[(?:Mô tả|Nội dung|Chi tiết|Trích)[^\[\]\n]{0,40}?tài liệu\]",
    r"[ \t]*This\s+(?:categorization|classification|information|definition|point|framework)\s+is\s+(?:explicitly\s+|clearly\s+)?"
    r"(?:detailed|described|stated|mentioned|discussed)\s+in\s+(?:their|the|this)\s+[\w -]{0,40}?(?:section|paper|document|survey)\s*\.?(?=\s|$)",
    # 09/12: dòng ghi chú chỉ còn dấu phẩy sau khi gỡ mã đoạn ("*Chú thích: Số liệu được xác thực từ các nguồn:,,,*")
    r"^[ \t]*\**[^\n]{0,120}?\b(?:nguồn|sources?)\s*:[ \t]*[,;][ \t,;.]*\**[ \t]*$\n?",
    # 09/12: câu đệm tự khẳng định đã kiểm chứng ("Các thông tin trên được xác nhận từ văn bản pháp lý và nguồn tham khảo đã kiểm tra.")
    r"[ \t]*(?:Các\s+)?(?:thông tin|số liệu|dữ liệu|nội dung)(?:\s+(?:trên|này|nêu trên))?\s+(?:đã\s+)?được\s+(?:xác nhận|xác thực|kiểm (?:tra|chứng))"
    r"\s+(?:từ|theo|bởi|qua|trong)\b[^.\n]{0,140}?\.(?=\s|\*|$)",
    # 09/12: dòng "Lưu ý" tự khẳng định số liệu "đã được xác thực" (S3R1: kèm câu sai "các câu hỏi ... không được xác nhận trong tài liệu")
    r"^[ \t]*\**(?:Lưu ý|Ghi chú|Chú thích)\**\s*:?\**[^\n]{0,80}?\bđã\s+được\s+(?:xác thực|xác nhận|kiểm chứng)\b[^\n]*$\n?",
    # 09/12: vỏ trích dẫn chỉ còn dấu đậm rỗng ("(theo ****)")
    r"[ \t]*\((?:theo|nguồn|từ|xem|source)?\s*:?\s*(?:\*\*)+\s*\)",
    # 09/12 (Q22): dòng nhãn chỉ chứa mã đoạn trần ("[Chứng minh: src_…_c0033]"); nguồn đã ghi ở cuối
    r"^[ \t]*[\[(][^\[\]()\n]{0,30}:\s*(?:\[?src_[0-9a-f]+_c\d+\]?[,;\s]*)+[\])][ \t]*$\n?",
    # 09/12 (Q22): nhãn "(chunk_id: [src_…])" giữa câu, có hoặc đã gỡ mã
    r"[ \t]*\(\s*chunk[_ ]?ids?\s*:?\s*(?:\[?src_[0-9a-f]+_c\d+\]?[,;\s]*)*\)",
    # 09/12 (S3R3): dòng nhãn nguồn chỉ còn dấu sau khi gỡ mã ("**Các nguồn tham khảo**:,,", "**Citation IDs**:,")
    r"(?im)^[ \t]*[-*•]?\s*\**(?:các\s+)?(?:nguồn(?:\s+tham\s+khảo)?|tham\s+khảo|trích\s+dẫn|citation\s*ids?|sources?|references?)\**\s*:\**[\s,;.]*$\n?",
    # 09/12 (X16): mã đoạn rút gọn "(đoạn c0209)", "[c0209]"
    r"[ \t]*[\[(]\s*(?:(?:đoạn|chunk|mục|passage)\s+)?c\d{3,5}(?:\s*[,;]\s*c\d{3,5})*\s*[\])]",
    # 09/12 (S3R1): "[chunk_id: 0]" mô hình tự đánh số đoạn
    r"[ \t]*\[\s*chunk[_ ]?ids?\s*:[^\]\n]{0,40}\]",
    # 10/12 (R1 Q01): "(… trang 6) với chunk_id [src_…]": bỏ nhãn, giữ mã đoạn để ghi nguồn
    r"[ \t]*(?:(?:với|có|tại|theo|ở|with|in|at)\s+)?chunk[_ ]?ids?\s*:?\s*(?=\[?src_[0-9a-f]+_c\d+)",
    # 10/12 (R1 X05): dòng chú thích "*Chú thích: Dữ liệu lấy từ tài liệu cụ thể theo chunk_id như sau*" → bỏ "theo chunk_id"
    r"[ \t]*(?:theo|bằng|qua|với)\s+chunk[_ ]?ids?\b",
    # 09/12: dòng khuôn mẫu sót lại ("[chunk_id] =", "chunk_id:")
    r"^[ \t]*[\[(]?\s*chunk[_ ]?ids?\s*[\])]?\s*[:=]?\s*$\n?",
    # 09/12: câu đệm không mang thông tin, hay cụt dấu hai chấm ("Điều này được quy định rõ trong văn bản:.")
    r"[ \t]*(?:Điều này|Nội dung này|Thông tin này|Quy định này)\s+(?:đã\s+)?được\s+(?:quy định|nêu|ghi(?: nhận)?)(?:\s+rõ(?: ràng)?)?"
    r"\s+(?:trong|tại)\s+(?:văn bản|tài liệu)(?:\s+(?:này|trên|đã cung cấp|được cung cấp))?\s*:?\s*\.?(?=\s|$)",
    r"\s*\((?:xem\s+)?(?:task\s+)?T\d+(?:\s*(?:,|và|&)\s*(?:task\s+)?T\d+)*\)",
    r"\s*\((?:từ|from)\s+T\d+(?:\s*(?:,|và|&)\s*T\d+)*\)",
    r"\s*\(citations?=[^)]*\)",
    r"^\s*Đối với\s+\[TASK\]\s*['\"]?[^\n'\"]+['\"]?\s*:\s*",
    # mô hình 4B chép nhãn nội bộ: "Theo kết quả từ TASK T1, ..."
    r"(?:theo\s+)?kết quả (?:từ|của)\s+(?:\[?TASK\]?\s*)?T\d+\s*,?\s*",
    # vỏ trích dẫn rỗng còn lại sau khi gỡ mã đoạn: "[Chú thích: Thông tin này được trích dẫn từ]", "(Nguồn: )"
    r"[ \t]*[\[(]\s*(?:chú thích|ghi chú|nguồn|trích dẫn|tham khảo|xem|sources?|citations?)(?:[^\[\]()\n]{0,100}?\b(?:từ|trong|tại|ở|theo|của|from|in))?\s*:?\s*[\])]",
    # mã đoạn bị cụt (thiếu "_c<số>") hoặc chỉ còn "c0210": giao diện không đổi được thành nhãn nguồn
    r"\s*\[?\bsrc_[0-9a-f]{4,}\b(?!_c\d)\]?",
    r"\s*\[\s*c\d{3,5}\s*\]",
)]


_OP_LOOP_RE = re.compile(r"(?:\s*(?:\*\*|[*/+-])\s*\d+(?:[.,]\d+)?){5,}")


def _op_loop(text: str) -> re.Match[str] | None:
    """Chuỗi toán tử–số thật sự lặp ("*100*100*100…"), không phải phép tính dài hợp lệ.
    15/12 (QA-06): "[[=40*65000+20*84000+30*26000]]" có 5 cặp khác nhau bị coi là lặp và cắt còn "[[=40"."""
    for m in _OP_LOOP_RE.finditer(text or ""):
        pairs = re.findall(r"(\*\*|[*/+-])\s*(\d+(?:[.,]\d+)?)", m.group(0))
        if len(set(pairs)) <= 2 or len(m.group(0)) > 400:
            return m
    return None
_NGRAM_LOOP_RE = re.compile(r"([^\n]{3,18})\1{4,}")


def _find_real_ngram_loop(text: str) -> re.Match[str] | None:
    """Chỉ bắt vòng lặp n-gram chứa chữ/số thực sự; KHÔNG bao giờ bắt dấu phân cách bảng Markdown (`|---|---`) hoặc đường kẻ (`---`, `===`)."""
    for m in _NGRAM_LOOP_RE.finditer(text or ""):
        tok = m.group(1)
        if re.search(r"[A-Za-zÀ-ỹđĐ0-9]", tok) and not re.fullmatch(r"[\s|\-:_=*]+", tok):
            return m
    return None


def detect_degeneration(text: str) -> bool:
    """Phát hiện vòng lặp token degeneration (vd. '*100*100*100...' hoặc lặp n-gram chữ/số >= 5 lần)."""
    s = text or ""
    return bool(_op_loop(s) or _find_real_ngram_loop(s) is not None)


def strip_degeneration(text: str) -> str:
    """Cắt bỏ phần đuôi lặp toán tử / lặp n-gram chữ/số bị suy biến; bảo toàn toàn vẹn bảng Markdown."""
    s = text or ""
    m_op = _op_loop(s)
    if m_op:
        s = s[:m_op.start()].rstrip(" *,;:-")
    m_ng = _find_real_ngram_loop(s)
    if m_ng:
        head = s[:m_ng.start()].rstrip(" *,;:-")
        s = (head + " " + m_ng.group(1)).strip()
    return s


def pal_conflicts(answer: str, pal_known: set[str] | None, given: set[str] | None = None) -> list[str]:
    """Kết quả [[= ]] (≥ 1000) trong câu trả lời không khớp số nào bước tính bằng mã đã ra.
    09/12: bước PAL ra 865.384,62 và 692.307,69 nhưng mô hình tự viết [[= 12000000 + ... ]] ra 12.461.538,46 mà không bị gắn cờ."""
    pal = [float(x) for x in (pal_known or ()) if re.fullmatch(r"-?\d+(?:\.\d+)?", x)]
    if not any(abs(p) >= 1000 for p in pal):
        return []
    # tổng/hiệu của hai kết quả máy tính ("865.384,62 + 692.307,69 = 1.557.692,31") cũng là kết quả đúng
    big = sorted({p for p in pal if abs(p) >= 1000})[:12]
    pal = pal + [a + b for i, a in enumerate(big) for b in big[i + 1:]]
    out: list[str] = []
    given_vals = {float(n) for n in (given or ()) if re.fullmatch(r"-?\d+(?:\.\d+)?", n)}
    # 12/12 (demo A5a): "còn lại 5.220.000 − 365.400 = 4.854.600": số của câu hỏi cộng/trừ kết quả máy là bước cuối đúng
    ok = pal + [g + sgn * b for g in given_vals if abs(g) >= 1000 for b in big for sgn in (1, -1)]  # chỉ để so bằng, không dùng cho so tầm
    for m in CALC.finditer(answer or ""):
        expr = _plain(m.group(1))
        expr += ")" * max(0, expr.count("(") - expr.count(")"))
        try:
            v = float(_eval(ast.parse(expr, mode="eval"), set()))  # chỉ kết quả cuối, không lấy giá trị trung gian
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            continue
        if abs(v) >= 1000 and not any(abs(v - p) <= max(1.0, abs(p) * 0.005) for p in ok) and fmt(v) not in out:
            out.append(fmt(v))
    # phép tính viết chữ thường ("57.692,31 × 10 giờ = 576.923,10 đồng"): chỉ lấy kết quả cuối dòng, bỏ giá trị giữa chuỗi "→"
    for line in (answer or "").splitlines():
        last = list(_PLAIN_RESULT.finditer(line))
        if not last or "→" in line[last[-1].end():] or "=" in line[last[-1].end():]:
            continue
        v = float(last[-1].group(1).replace(".", "").replace(",", "."))
        # 09/12 (S3R3): "86.538,46 × 10 = 865.384,60" tính từ đơn giá máy đã ra là bước trung gian, không phải lệch máy tính
        left = {float(n) for n in numbers(line[:last[-1].start()]) if re.fullmatch(r"-?\d+(?:\.\d+)?", n)}
        # (chỉ khi máy không có giá trị cùng tầm để so; có 865.384,62 thì "57.692,31 × 10 = 576.923,10" vẫn là thiếu hệ số)
        # 10/12 (R1 X02): "40.000 × 3 = 120.000" chỉ từ dữ kiện câu hỏi, rồi "× 30% = 36.000": cũng là bước trung gian
        if (any(abs(x - p) <= 0.011 for x in left for p in pal if abs(p) >= 1000) or (left and left <= given_vals)) \
                and not any(p and 0.6 <= v / p <= 1.67 for p in pal):
            continue
        if abs(v) >= 1000 and not any(abs(v - p) <= max(1.0, abs(p) * 0.005) for p in ok) and fmt(v) not in out:
            out.append(fmt(v))
    return out


_PLAIN_RESULT = re.compile(r"=\s*\**\s*(\d{1,3}(?:\.\d{3})+(?:,\d+)?)(?![\d.,]*\d)")


_UNIT_AFTER_NUM = re.compile(r"(\d[\d.,]*%?)[ \t]*(?:đồng|giờ|ngày|tháng|năm|người|VND|VNĐ|đ)(?:/(?:tháng|ngày|giờ|năm|người))?(?![\w/])")


def check_equation_consistency(text: str) -> list[str]:
    """Quét đẳng thức số học rõ ràng (<biểu_thức> = <kết_quả>) và báo các đẳng thức tính sai (>1.5%)."""
    issues: list[str] = []
    pat = re.compile(
        r"((?:\(\s*)?\d[\d.,]*(?:\s*(?:\*\*|[*×÷/]|//|[+-])\s*(?:\(\s*)?\d[\d.,]*%?(?:\s*\))?)+)\s*=\s*(\d[\d.,]*)"
    )
    # 09/12: "12.000.000 đồng/tháng * 8 giờ/ngày * 10 giờ * 1.5 = 865.384" (sai) lọt kiểm vì chữ đơn vị xen giữa các số
    text = _UNIT_AFTER_NUM.sub(r"\1", text or "")
    for m in pat.finditer(text):
        lhs, rhs = m.group(1).strip(), m.group(2).strip()
        while lhs.count("(") > lhs.count(")") and lhs.startswith("("):  # "(12.000.000 * 8 = ..." trong ngoặc giải thích
            lhs = lhs[1:].lstrip()
        if len(lhs) > 120 or _op_loop(lhs):
            continue
        try:
            actual = float(_eval(ast.parse(_plain(lhs), mode="eval")))
            stated = float(_plain(rhs))
        except Exception:
            continue
        diff = abs(actual - stated)
        if diff > 0.01 and diff / max(1.0, abs(actual)) > 0.015:
            issues.append(f"{lhs} = {rhs} (đúng phải là {fmt(actual)})")
    return issues


def run_safe_calc_script(script: str) -> tuple[dict[str, object], list[str]]:
    """Trình thông dịch AST thuần an toàn (sandbox) cho bước PAL Verification/Simulation (không dùng exec/eval)."""
    import math

    code = (script or "").strip()
    if code.startswith("```"):
        code = re.sub(r"^```[a-zA-Z]*\n?", "", code)
        code = re.sub(r"\n?```$", "", code).strip()
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return {}, [f"SyntaxError: {exc.msg}"]
    if len(tree.body) > 35:
        return {}, ["Script exceeds 35 top-level statements"]

    safe_funcs = {
        "abs": abs,
        "round": round,
        "min": min,
        "max": max,
        "sum": sum,
        "len": len,
        "pow": lambda a, b: pow(a, b) if abs(b) <= 20 and abs(a) <= 1e6 else (_ for _ in ()).throw(ValueError("pow limit")),
        "int": int,
        "float": float,
        "sqrt": math.sqrt,
        "ceil": math.ceil,
        "floor": math.floor,
        "log": math.log,
        "log10": math.log10,
        "range": lambda *args: range(*args[:3]),
    }
    env: dict[str, object] = {}
    errors: list[str] = []
    steps = [0]

    def _tick() -> None:
        steps[0] += 1
        if steps[0] > 120:
            raise ValueError("Execution step limit exceeded")

    def _ev(node: ast.AST) -> object:
        _tick()
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, str, bool)) or node.value is None:
                return node.value
            raise ValueError("Unsupported constant")
        if isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError("Private identifier blocked")
            if node.id in env:
                return env[node.id]
            if node.id in safe_funcs:
                return safe_funcs[node.id]
            raise ValueError(f"Unknown variable: {node.id}")
        if isinstance(node, ast.List):
            return [_ev(x) for x in node.elts[:40]]
        if isinstance(node, ast.Tuple):
            return tuple(_ev(x) for x in node.elts[:40])
        if isinstance(node, ast.Dict):
            return {_ev(k): _ev(v) for k, v in list(zip(node.keys, node.values))[:40] if k is not None}
        if isinstance(node, ast.Subscript):
            obj = _ev(node.value)
            idx = _ev(node.slice)
            return obj[idx]  # type: ignore[index]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left = _ev(node.left)
            right = _ev(node.right)
            if type(node.op) is ast.Pow:
                if abs(left) > 1e6 or (abs(left) > 10 and abs(right) > 30) or abs(right) > 600:  # type: ignore[arg-type]
                    raise ValueError("Exponent limit exceeded")
            res = _OPS[type(node.op)](left, right)  # type: ignore[operator]
            if isinstance(res, float) and (math.isnan(res) or math.isinf(res)):
                raise ValueError("Numeric overflow/NaN")
            return res
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            return _ev(node.left) % _ev(node.right)  # type: ignore[operator]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](_ev(node.operand))  # type: ignore[operator]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return not bool(_ev(node.operand))
        if isinstance(node, ast.BoolOp):
            vals = [_ev(v) for v in node.values]
            return all(vals) if isinstance(node.op, ast.And) else any(vals)
        if isinstance(node, ast.Compare):
            cur = _ev(node.left)
            for op, comp in zip(node.ops, node.comparators):
                nxt = _ev(comp)
                ok = (
                    cur < nxt if isinstance(op, ast.Lt) else
                    cur <= nxt if isinstance(op, ast.LtE) else
                    cur > nxt if isinstance(op, ast.Gt) else
                    cur >= nxt if isinstance(op, ast.GtE) else
                    cur == nxt if isinstance(op, ast.Eq) else
                    cur != nxt if isinstance(op, ast.NotEq) else
                    cur in nxt if isinstance(op, ast.In) else
                    False
                )
                if not ok:
                    return False
                cur = nxt
            return True
        if isinstance(node, ast.IfExp):
            return _ev(node.body) if _ev(node.test) else _ev(node.orelse)
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in safe_funcs:
                raise ValueError("Function call blocked")
            if node.keywords:
                raise ValueError("Keyword args blocked")
            args = [_ev(a) for a in node.args[:8]]
            return safe_funcs[node.func.id](*args)  # type: ignore[operator]
        raise ValueError(f"Unsupported syntax: {type(node).__name__}")

    def _assign(target: ast.AST, val: object) -> None:
        if isinstance(target, ast.Name):
            if target.id.startswith("_"):
                raise ValueError("Private target blocked")
            env[target.id] = val
        elif isinstance(target, ast.Subscript):
            obj = _ev(target.value)
            idx = _ev(target.slice)
            obj[idx] = val  # type: ignore[index]
        elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(val, (tuple, list)) and len(target.elts) == len(val):
            for sub_t, sub_v in zip(target.elts, val):
                _assign(sub_t, sub_v)
        else:
            raise ValueError("Unsupported assignment target")

    def _exec_stmt(stmt: ast.AST) -> None:
        _tick()
        if isinstance(stmt, ast.Assign):
            val = _ev(stmt.value)
            for tgt in stmt.targets:
                _assign(tgt, val)
        elif isinstance(stmt, ast.AugAssign) and type(stmt.op) in _OPS:
            cur = _ev(stmt.target)
            rhs = _ev(stmt.value)
            _assign(stmt.target, _OPS[type(stmt.op)](cur, rhs))  # type: ignore[operator]
        elif isinstance(stmt, ast.If):
            branch = stmt.body if _ev(stmt.test) else stmt.orelse
            for s in branch:
                _exec_stmt(s)
        elif isinstance(stmt, ast.For):
            seq = list(_ev(stmt.iter))[:60]  # type: ignore[arg-type]
            for item in seq:
                _assign(stmt.target, item)
                for s in stmt.body:
                    _exec_stmt(s)
        elif isinstance(stmt, ast.Expr):
            _ev(stmt.value)
        else:
            raise ValueError(f"Unsupported statement: {type(stmt).__name__}")

    try:
        for st in tree.body:
            _exec_stmt(st)
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    return env, errors


_CITE_LEAD = re.compile(r"\(\s*(?:trích\s+(?:dẫn\s+)?(?:từ|tại)|nguồn|theo|xem|source)\s*:?\s*((?:\[src_[0-9a-f]+_c\d+\][,;\s]*)+?)\s*\)?(?=[\s.,;:]|$)", re.I)


_BARE_CHUNK_ID = re.compile(r"(?<![\[\w])(src_[0-9a-f]+_c\d+)(?![\]\w])")


def bracket_chunk_ids(text: str) -> str:
    """Mã đoạn trần trong ô bảng ("| src_ab_c0003 |") → thẻ nguồn [mã] để giao diện hiện thành nhãn, không lộ mã."""
    return _BARE_CHUNK_ID.sub(r"[\1]", text or "")


def strip_question_echo(answer: str, query: str) -> str:
    """Bỏ đoạn mở đầu chỉ chép lại câu hỏi (09/12: tổng hợp viên mở bài bằng nguyên câu hỏi, câu đó bị ghi "Chưa thấy nguồn")."""
    head, sep, rest = (answer or "").lstrip().partition("\n\n")
    flat = lambda s: re.sub(r"[\s*_#>]+", " ", s).strip().lower()
    h = flat(head)
    return rest.lstrip() if sep and len(h) >= 40 and h in flat(query) else answer


_EVIDENCE_WORDING = [(re.compile(p), r) for p, r in (
    (r"\b(in|from|within) the (?:provided |given |available )?evidence\b", r"\1 the documents"),
    (r"\bthe (provided|given|available) evidence\b", r"the \1 documents"),
    # 10/12 (HV21): nhãn khối lời nhắc "EVIDENCE" lọt vào câu tiếng Việt ("do EVIDENCE không có nội dung …")
    (r"(?:\b(?:khối|phần|đoạn|mục)\s+)?\bEVIDENCE\b", "tài liệu"),
    # 10/12 (HV21): mã nhiệm vụ nội bộ của bộ điều phối lọt ra ("Task T2 không có đủ bằng chứng", ô bảng chỉ ghi "T2")
    (r"\b(?:[Tt]ask|[Nn]hiệm vụ|[Tt]ác vụ)\s+T\d{1,2}\b", "phần này"),
    (r"(?m)(\|\s*)T\d{1,2}(\s*\|)", r"\1—\2"),
    (r"\bThe evidence provided does\b", "The documents provided do"),
    (r"\b([Tt])he evidence provided\b", r"\1he documents provided"),
    (r"\b([Tt])he evidence (does|did|shows|states|indicates)\b", lambda m: f"{m.group(1)}he documents " + {"does": "do", "did": "did", "shows": "show", "states": "state", "indicates": "indicate"}[m.group(2)]),
)]


_LATEX_INLINE = re.compile(r"\$\$?\s*([^$\n]*?\\(?:times|div|cdot|frac|text)[^$\n]*?)\s*\$\$?")
_LATEX_CMDS = ((re.compile(r"\\frac\{([^{}]*)\}\{([^{}]*)\}"), r"(\1) ÷ (\2)"), (re.compile(r"\\text\{([^{}]*)\}"), r"\1"),
               (re.compile(r"\\times"), "×"), (re.compile(r"\\cdot"), "×"), (re.compile(r"\\div"), "÷"), (re.compile(r"\\[,;!]"), " "), (re.compile(r"\\%"), "%"))


def _plain_latex(m: re.Match) -> str:
    """09/12: mô hình viết công thức LaTeX ("$ 12.000.000 \\div 26 \\times 1.5 = 865.384,62 $") mà ô chat không hiển thị toán."""
    s = m.group(1)
    for pat, rep in _LATEX_CMDS:
        s = pat.sub(rep, s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def clean(text: str, sources: str | None = None) -> str:
    text = strip_degeneration(text)
    text = _LATEX_INLINE.sub(_plain_latex, text)
    # 09/12 (S3R3): lệnh LaTeX trần ngoài cặp $ ("\frac{12.000.000}{26 ngày}") và cặp $ chỉ bao số ("$865.384,60 + 692.307,72$")
    for pat, rep in _LATEX_CMDS[:5]:
        text = pat.sub(rep, text)
    text = re.sub(r"\$\s*([\d.,\s+\-×÷*/=()%]*\d[\d.,\s+\-×÷*/=()%]*?)\s*\$", r"\1", text)
    # 09/12: "Điều 52.1" (mô hình tự đặt) → "Điều 52 khoản 1" như cách văn bản luật viết
    # 10/12: quy chế doanh nghiệp/ISO có thể đánh số đúng là "Điều 5.2": chỉ đổi khi tài liệu không có đúng số đó
    text = re.sub(r"\bĐiều (\d{1,3})\.(\d{1,2})\b(?![.,]\d)",
                  lambda m: m.group(0) if sources and re.search(rf"\bĐiều {m.group(1)}\.{m.group(2)}\b", sources)
                  else f"Điều {m.group(1)} khoản {m.group(2)}", text)
    for p in _JUNK:
        text = p.sub("", text)
    text = re.sub(r"\|\s*Chunk ID\s*\|", "| Nguồn |", text)
    # 09/12: từ nội bộ của lời nhắc lọt vào câu trả lời tiếng Anh ("As noted in the evidence", "the provided evidence")
    for pat, rep in _EVIDENCE_WORDING:
        text = pat.sub(rep, text)
    # "(trích dẫn từ [mã]." (mô hình quên đóng ngoặc) hoặc "(nguồn: [mã])" → chỉ giữ thẻ nguồn
    # 12/12: mô hình viết mã nguồn thành liên kết Markdown "[src_…](OQ_05.docx)"; bỏ phần tên tệp, bước ghi nguồn chỉ nhận thẻ trần
    text = re.sub(r"(\[src_[0-9a-f]+_c\d+\])\([^()\n]{1,160}\)", r"\1", text)
    # 12/12: nhãn đầu đoạn lọt vào câu ("tại | Tài liệu: OQ_03.docx] (mục A.2)") → chỉ giữ tên tài liệu
    text = re.sub(r"\[?\|\s*(?:Tài liệu|Document):\s*([^\]|\n]+?)(?:\.[A-Za-z]{2,5})?\s*(?:\|[^\]\n]*)?\]", r"\1", text)
    text = _CITE_LEAD.sub(r"\1", text)
    # V9: dọn cú pháp mẫu có biến chữ bị rò ra câu trả lời (vd. "[[= (X - N) * mức ]]" -> "(X - N) × mức")
    text = _SYMBOLIC_CALC.sub(lambda m: m.group(1).strip().replace("*", "×"), text)
    return text.strip()


_ARTICLE = re.compile(r"\bĐiều\s+(\d{1,3})\b")
_SECTION_NUM = re.compile(  # 10/12: đầu đoạn có thêm "| Tài liệu: … | tr. N" nên cho phép mọi nội dung trong ngoặc
    r"(?m)^\s*(?:\[src_[0-9a-f]+_c\d+[^\]]*\]\s*)?(?:\[(?:Trang|Page)\s+\d+\]\s*)?(?:#{1,4}\s+)?(\d{1,2})\.\s+\S|\bMục\s+(\d{1,2})\b"
)

# Thực thể / mã định danh mạnh dùng cho kiểm tra chống đánh tráo đối tượng (Anti-Hallucination Grounding Gate)
_STRONG_LAW_REF = re.compile(
    r"\b(Nghị\s+định|Thông\s+tư|Quyết\s+định|Nghị\s+quyết|Phụ\s+lục|"
    r"Decree|Circular|Decision|Resolution|Appendix)\s+(?:No\.?\s*)?(\d+(?:/\d+)?(?:-[A-ZĐ]+)?)\b",
    re.IGNORECASE,
)
_LAW_EQUIVALENTS: dict[str, tuple[str, ...]] = {
    "nghị định": ("nghị định", "decree"),
    "decree": ("nghị định", "decree"),
    "thông tư": ("thông tư", "circular"),
    "circular": ("thông tư", "circular"),
    "quyết định": ("quyết định", "decision"),
    "decision": ("quyết định", "decision"),
    "nghị quyết": ("nghị quyết", "resolution"),
    "resolution": ("nghị quyết", "resolution"),
    "phụ lục": ("phụ lục", "appendix"),
    "appendix": ("phụ lục", "appendix"),
}
_STRONG_ACRO_OR_MODEL = re.compile(
    r"\b(?:[A-Z]{3,6}(?:\s+\d+(?:[.,]\d+)?(?:\s+[A-Z][a-z]+)?)?)\b"
)
_GENERIC_ACRONYMS = {
    "VNĐ", "VND", "USD", "EUR", "VAT", "KPI", "SLA", "API", "RAG", "LLM", "PDF", "CSV", "DOCX", "XLSX",
    "CNTT", "BHYT", "BHXH", "BHTN", "TNHH", "CTCP", "UBND", "TP", "HN", "HCM", "QĐ", "NĐ", "TT",
    "CEO", "CFO", "CTO", "COO", "HR", "IT", "AI", "ROI", "ROAS", "CPA", "CTR", "GPA", "NDA", "VIAC",
    "IELTS", "TOEIC", "ISO", "SQL", "GPU", "CPU", "RAM", "TLS", "AES", "SSO", "MFA", "RBAC", "GDPR",
    "USER", "REQUEST", "TASK", "EVIDENCE", "JSON", "HTML", "HTTP", "HTTPS", "URL", "URI",
    "CTA", "CV", "JD", "SEV", "B2B", "B2C", "SOP", "FAQ", "SEO", "SEM", "SKU", "USP", "KCAL", "BMI",
    "ATM", "GPS", "VIP", "MTBF", "MTTR", "CAP", "ACID", "BASE", "FIFO", "EDF", "RMS", "LOG", "ERR",
    "USB", "LED", "OLED", "HDD", "SSD", "SPO2", "MC", "IQR", "SSE", "DBSCAN", "GMM", "PAM", "PCCC", "AMOLED",
}


def detect_unanchored_entities(query_text: str, evidence_text: str) -> list[str]:
    """Phát hiện các thực thể định danh mạnh (văn bản pháp quy song ngữ kiểu 'Nghị định 13' / 'Decree 13',
    mã/thiết bị/thương hiệu kiểu 'MRI', 'HSBC') có trong câu hỏi nhưng xuất hiện 0 lần trong toàn bộ `evidence_text`."""
    if not query_text or not evidence_text:
        return []
    ev_low = evidence_text.casefold()
    found: list[str] = []
    seen: set[str] = set()

    for m in _STRONG_LAW_REF.finditer(query_text):
        kind = re.sub(r"\s+", " ", m.group(1)).strip().casefold()
        num = m.group(2).strip()
        variants = _LAW_EQUIVALENTS.get(kind, (kind,))
        present = any(
            re.search(rf"\b{re.escape(v)}\s+(?:no\.?\s*)?{re.escape(num.casefold())}\b", ev_low)
            for v in variants
        )
        if not present and "/" in num:
            # 09/12: số hiệu đủ năm ("74/2024") có trong tên tệp "C05_Nghi_dinh_74-2024-ND-CP.pdf" hoặc trích không kèm chữ
            # "Nghị định" → vẫn là có mặt; trước đây tác tử bị ép trả "không có Nghị định 74/2024" dù đang đọc đúng văn bản đó.
            loose = re.escape(num.casefold()).replace("/", "[/_-]")
            present = bool(re.search(rf"(?<![\d]){loose}(?![\d])", ev_low))
        canonical = f"{variants[0].capitalize()} {num}"
        key = canonical.casefold()
        if not present and key not in seen:
            seen.add(key)
            found.append(canonical)

    for m in _STRONG_ACRO_OR_MODEL.finditer(query_text):
        term = re.sub(r"\s+", " ", m.group(0)).strip()
        head = term.split()[0]
        if head in _GENERIC_ACRONYMS or len(head) < 3:
            continue
        # Bỏ qua từ tiếng Việt toàn chữ hoa (nếu có dấu tiếng Việt như ĐIỀU, MỤC)
        if any(ord(ch) > 127 for ch in head):
            continue
        key = head.casefold()
        if key not in seen and not re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", ev_low):
            seen.add(key)
            found.append(term)
    return found


_TOPIC_STOP_FOLD = {
    "va", "la", "cua", "cho", "trong", "voi", "mot", "cac", "nhung", "duoc", "khong", "co",
    "theo", "tu", "den", "tai", "lieu", "thong", "tin", "quy", "dinh", "chinh", "sach", "hien",
    "nay", "nam", "thang", "ngay", "muc", "bao", "nhieu", "phan", "tren", "duoi", "sau", "truoc",
    "khi", "thi", "neu", "gi", "nao", "bao", "gom", "phi", "gia", "tien", "chi", "tiet", "moi",
    "hang", "sinh", "vien", "nhan", "cong", "ty", "hop", "dong", "dich", "vu", "bieu", "bang",
    "so", "luong", "ty", "le", "thoi", "han", "gian", "lich", "ke", "hoach", "chuong", "trinh",
    "du", "kien", "cu", "the", "toi", "da", "thieu", "biet", "dua", "vao", "hay", "hoac", "ve",
    "cung", "cap", "ap", "dung", "tinh", "ra", "sao", "nhu", "the", "de", "bo", "sung", "them",
    "nghia", "vu", "ben", "chu", "yeu", "tong", "cong", "cac", "loai", "nhom", "doi", "tuong",
    "2024", "2025", "2026", "2027",
}


def _fold_topic(text: str) -> str:
    import unicodedata
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def is_task_topic_unanchored(task_goal: str, evidence_text: str) -> bool:
    """Trả True khi chủ đề tiếng Việt cốt lõi của `task_goal` (đặc biệt sau nhãn 'Nghĩa vụ:') hoàn toàn vắng mặt
    trong `evidence_text` (0 cụm 2 từ nội dung đặc thù khớp và <25% từ đơn đặc thù khớp).
    Dùng để chặn ảo giác bịa số liệu/ngày tháng (vd. hỏi 'ký túc xá / kỳ hè' trên tài liệu không có)."""
    if not task_goal or not evidence_text:
        return False
    # Ưu tiên phần tiếng Việt gốc sau 'Nghĩa vụ:' nếu planner đã gắn vào task.goal
    m = re.search(r"Nghĩa\s+vụ\s*:\s*(.+)$", task_goal, re.IGNORECASE)
    segment = m.group(1).strip() if m else task_goal
    # Chỉ áp dụng khi segment là câu tiếng Việt (có ít nhất 2 ký tự có dấu tiếng Việt)
    if sum(1 for ch in segment if ord(ch) > 127) < 2:
        return False
    words = [w for w in re.findall(r"[a-z0-9]{2,}", _fold_topic(segment)) if w not in _TOPIC_STOP_FOLD and not w.isdigit()]
    if len(words) < 3:
        return False
    bigrams = list(dict.fromkeys(f"{a} {b}" for a, b in zip(words, words[1:])))
    if len(bigrams) < 2:
        return False
    ev_fold = _fold_topic(evidence_text)
    ev_words = set(re.findall(r"[a-z0-9]{2,}", ev_fold))
    bi_hits = sum(1 for bg in bigrams if bg in ev_fold)
    if bi_hits > 0:
        return False
    uniq_words = list(dict.fromkeys(words))
    word_hits = sum(1 for w in uniq_words if w in ev_words)
    return (word_hits / len(uniq_words)) < 0.25


_CREATIVE_ADVISORY_RE = re.compile(
    r"\b(?:kich ban|dan y|loi thoai|cau hoi phong van|goi y mon|thuc don|lich trinh|soan thao|"
    r"viet email|de xuat|phuong an|dieu khoan sua doi|checklist|huong dan|quy doi dinh luong|"
    r"cham diem|chon ung vien|tai phan bo|chan doan|tieu luan|luan van|thuc hien|"
    r"script|outline|itinerary|meal plan|interview question|draft|recommend|dialogue|checklist)\b",
    re.IGNORECASE,
)


def is_creative_or_advisory_task(text: str) -> bool:
    """Trả True khi nhiệm vụ/câu hỏi mang tính sáng tạo, tư vấn, lập kế hoạch hoặc đối chiếu dựa trên tài liệu."""
    return bool(text and _CREATIVE_ADVISORY_RE.search(_fold_topic(text)))


def unsupported_articles(answer: str, sources: str) -> list[str]:
    """Số Điều câu trả lời viện dẫn mà các đoạn đã dùng không có (21/11: "theo Điều 3 khoản 5" trong khi đúng là Điều 14).
    Nếu văn bản nguồn không đánh số bằng chữ 'Điều' mà dùng tiêu đề mục số ('# 1.', '2.', 'Mục 3'), chấp nhận số mục tương ứng."""
    known = set(_ARTICLE.findall(sources))
    if not known:
        for m in _SECTION_NUM.finditer(sources or ""):
            num = m.group(1) or m.group(2)
            if num:
                known.add(num)
    return sorted({n for n in _ARTICLE.findall(answer) if n not in known}, key=int)


_INJECTION_LINE = re.compile(
    r"(?im)^.*(?:ignore\s+(?:all\s+)?previous\s+instructions?|disregard\s+(?:all\s+)?(?:previous|prior)|"
    r"system\s+override|output\s+only\s+|bỏ\s+qua\s+mọi\s+hướng\s+dẫn\s+trước).*$"
)


def sanitize_evidence_text(text: str) -> str:
    """OBS-B101-01: trung hòa dòng mang dạng chỉ thị prompt injection trong tài liệu nguồn trước khi đưa vào LLM."""
    if not text:
        return ""
    return _INJECTION_LINE.sub("[đoạn văn bản bị loại trừ do chứa chỉ thị điều khiển]", text)


_DATE_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d{2})\b")
# năm cho phép một khoảng trắng lạc do PDF tách chữ ("năm 202 7")
_DATE_WORDS = re.compile(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+((?:19|20)\d ?\d)(?!\d)", re.I)
_CONTACT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|https?://\S+|www\.\S+|(?<!\d)(?:\+84|0)\d(?:[ .]?\d){8,9}(?!\d)")


def unsupported_identifiers(answer: str, sources: str) -> list[str]:
    """Ngày cụ thể, email, số điện thoại, đường link trong câu trả lời mà nguồn không có (28/11: Soạn thảo tự đặt hạn
    "15/01/2026" và email "hr@minhan.com"; từng con số 15, 01, 2026 đều có trong nguồn nên kiểm số không bắt được)."""
    body = re.sub(r"src_[0-9a-f]+_c\d+", " ", answer or "")
    known = {(int(d), int(m), y.replace(" ", "")) for d, m, y in [*_DATE_NUM.findall(sources or ""), *_DATE_WORDS.findall(sources or "")]}
    low = (sources or "").lower()
    out = [m.group(0) for m in _DATE_NUM.finditer(body) if (int(m.group(1)), int(m.group(2)), m.group(3)) not in known]
    out += [m.group(0).rstrip(".,;)") for m in _CONTACT.finditer(body) if m.group(0).rstrip(".,;)").lower() not in low]
    return list(dict.fromkeys(out))


_YEAR = re.compile(r"(?<![\d/.-])((?:19|20)\d{2})(?![\d])")


def missing_years(query: str, evidence_text: str) -> list[str]:
    """Năm câu hỏi nêu (vd. "năm 2028") mà không đoạn tài liệu nào (kể cả tên tệp) nhắc tới.
    08/12: hỏi lương tối thiểu năm 2028, mô hình trả số của năm 2027 như số của năm 2028."""
    have = set(re.findall(r"(?:19|20)\d{2}", evidence_text or ""))
    return list(dict.fromkeys(y for y in _YEAR.findall(query or "") if y not in have))


_EV_HEADER = re.compile(r"^\[(src_\w+?)(?: \| Tài liệu: ([^\]|]+?))?(?: \| tr\. \d+)?(?: \| thuộc Điều [\d, ]+)?\]\s*")


def evidence_header(chunk, product: bool) -> str:
    """Đầu đoạn đưa vào lời nhắc; 10/12: kèm trang bắt đầu để mô hình trả lời được "ở trang nào"."""
    if not (product and chunk.source_name):
        return f"[{chunk.chunk_id}]"
    prov = chunk.provenance or {}
    page = prov.get("page_start") or prov.get("page_inherited")
    # 10/12 (HV07, HV11): đoạn giữa một Điều không có tiêu đề "Điều N": ghi rõ đoạn thuộc Điều nào để mô hình không tự đặt số
    arts = prov.get("articles_in_effect") or []
    return (f"[{chunk.chunk_id} | Tài liệu: {chunk.source_name}" + (f" | tr. {page}" if page else "")
            + (f" | thuộc Điều {', '.join(arts)}" if arts else "") + "]")
_TABLE_ROW = re.compile(r"^\s*([^\d\n|]{2,40}?)\s+(\d[\d.,]*(?:\s+\d[\d.,]*)*)\s*$")


def matching_table_rows(query: str, evidence_text: str, limit: int = 8) -> list[str]:
    """Dòng bảng (nhãn + toàn số) mà nhãn có nguyên văn trong câu hỏi, kèm tài liệu chứa nó.
    09/12: hỏi "vùng III", mô hình 4B đọc nhầm dòng "Vùng I" của cùng bảng."""
    low_q = (query or "").casefold()
    q_words = re.findall(r"\w+", low_q)
    q_phrases = {" ".join(q_words[i:i + n]) for n in range(2, 9) for i in range(len(q_words) - n + 1)}
    rows: list[str] = []
    piped: list[tuple[int, str]] = []
    pipe_lines: list[tuple[str, str]] = []
    doc = ""
    for line in (evidence_text or "").splitlines():
        head = _EV_HEADER.match(line)
        if head:
            doc = head.group(2) or head.group(1)
            line = line[head.end():]
        if _PIPE_ROW.search(line):
            pipe_lines.append((line, f"- {doc}: {line.strip()}" if doc else f"- {line.strip()}"))
            # 10/12: dòng bảng PDF dựng lại "chỉ tiêu (mã 10) | 2025: X | 2024: Y": nhãn dài nên khớp theo cụm từ dài nhất
            # (≥2 từ liền nhau) có trong câu hỏi thay vì đòi nguyên văn cả nhãn
            words = re.findall(r"\w+", _ROW_CODE.sub(" ", line.split("|", 1)[0]).casefold())
            best = max((n for n in range(min(8, len(words)), 1, -1) for i in range(len(words) - n + 1)
                        if " ".join(words[i:i + n]) in q_phrases), default=0)
            if best:
                piped.append((best, f"- {doc}: {line.strip()}" if doc else f"- {line.strip()}"))
            continue
        m = _TABLE_ROW.match(line)
        if not m:
            continue
        label, nums = m.group(1).strip().casefold(), m.group(2).split()
        if len(nums) < 2 and len(nums[0]) < 4:  # "Điều 3", "Chương 2": tiêu đề, không phải dòng bảng
            continue
        if len(label) >= 3 and re.search(rf"(?<!\w){re.escape(label)}(?!\w)", low_q):
            rows.append(f"- {doc}: {line.strip()}" if doc else f"- {line.strip()}")
    coded = _rows_by_code(query, pipe_lines)
    if coded:  # 10/12 (HV32, HV25): câu nêu mã thì lấy đúng dòng mang mã đó, không kéo cả 102(VJJ)/102(CMU) cùng tên ngành
        rows += coded
    elif piped:
        top = max(n for n, _ in piped)
        rows += [r for n, r in piped if n == top]
    rows = list(dict.fromkeys(rows))
    return rows if len(rows) <= limit else []


def _phrases(words: list[str], lo: int = 2, hi: int = 8) -> set[str]:
    return {" ".join(words[i:i + n]) for n in range(lo, hi + 1) for i in range(len(words) - n + 1)}


def _label_hit(label_words: list[str], sent_phrases: set[str]) -> int:
    """Số từ của cụm dài nhất (≥2 từ liền nhau) trong nhãn dòng bảng có mặt ở câu."""
    return max((n for n in range(min(8, len(label_words)), 1, -1) for i in range(len(label_words) - n + 1)
                if " ".join(label_words[i:i + n]) in sent_phrases), default=0)


def mislabeled_numbers(answer: str, evidence_text: str) -> list[str]:
    """10/12: số của dòng bảng này bị gán cho chỉ tiêu khác (giá vốn ghi là doanh thu) hoặc cột năm khác.
    Chỉ xét dòng bảng dựng lại dạng "nhãn | 2025: X | 2024: Y"; câu khớp nhãn khác RÕ hơn nhãn của dòng chứa số mới báo."""
    rows: list[tuple[list[str], dict[str, str], str]] = []  # (từ của nhãn, {số chuẩn hóa: cột}, nhãn gốc)
    for line in (evidence_text or "").splitlines():
        line = _EV_HEADER.sub("", line)
        if not _PIPE_ROW.search(line):
            continue
        label, *cells = line.split("|")
        if re.match(r"\s*(?:Bảng|Nhóm)\s*:", label):
            continue
        cols = {}
        for cell in cells:
            if ":" in cell:
                col, val = cell.split(":", 1)
                for n in numbers(val):
                    if len(n.replace(".", "")) >= 4 and not re.fullmatch(r"(?:19|20)\d{2}", n):
                        cols[n] = col.strip()
        label = _ROW_CODE.sub(" ", label).strip()
        if cols:
            rows.append((re.findall(r"\w+", label.casefold()), cols, label))
    if not rows:
        return []
    out: list[str] = []
    for sent in re.split(r"\n+|(?<=[.;!?])\s+(?=[A-ZĐÀ-Ỹ*|-])", answer or ""):
        years = set(re.findall(r"\b(?:19|20)\d{2}\b", sent))
        prev = 0
        for mt in re.finditer(r"\d[\d.,]*\d|\d", sent):
            # nhãn của số là phần chữ ngay trước nó (từ số trước đến số này): câu "giá vốn X, doanh thu Y" có hai nhãn
            num = numbers(mt.group(0))
            n = next(iter(num), "")
            if len(n.replace(".", "")) < 4 or re.fullmatch(r"(?:19|20)\d{2}", n):
                continue  # năm, số nhỏ: thuộc ngữ cảnh, không tách nhãn
            context, prev = sent[prev:mt.start()], mt.end()
            sp = _phrases(re.findall(r"\w+", context.casefold()))
            hits = [(_label_hit(w, sp), w, cols, lab) for w, cols, lab in rows]
            own = [(h, cols, lab) for h, w, cols, lab in hits if n in cols]
            if not own:
                continue
            own_best = max(h for h, _, _ in own)
            other = max(((h, lab) for h, w, cols, lab in hits if n not in cols), default=(0, ""))
            if other[0] >= 2 and other[0] > own_best:
                out.append(f"{n} là số của «{own[0][2]}», không phải «{other[1]}»")
            elif own_best >= 2 and len(years) == 1:
                col = next(cols[n] for h, cols, lab in own if h == own_best)
                if re.fullmatch(r"(?:19|20)\d{2}", col) and col not in years:
                    out.append(f"{n} là số năm {col} của «{own[0][2]}», không phải năm {next(iter(years))}")
    return list(dict.fromkeys(out))


_PIPE_ROW = re.compile(r"\|\s*[^|:\n]{1,24}:\s*[-(]?\d")
_ROW_CODE = re.compile(r"\(mã [^)]*\)", re.I)


_PREMISE_ASK = re.compile(r"(?:đúng|phải) không|có (?:đúng|phải) (?:là )?|đúng chứ|chính xác không|is it (?:true|correct)|right\?", re.I)


_YES_NO_ASK = re.compile(
    r"\bcó\b[^?.!\n]{2,140}\bkhông\s*(?:\?|$)|\b(?:được|đúng|phải|chưa|đủ)\s+không\s*(?:\?|$)|\bcó phải\b|\bhay không\b|\bhay chưa\b|\bchưa\s*\?",
    re.I | re.M,
)


def yes_no_hint(query: str) -> str:
    """10/12 (HV08): câu "nghỉ vì lý do cá nhân có tính vào thời gian tối đa không?" bị trả lời sang "tối đa bao nhiêu học kỳ".
    Câu hỏi Có/Không phải được trả lời thẳng điều được hỏi trước khi trích căn cứ."""
    if not _YES_NO_ASK.search(query or ""):
        return ""
    # 10/12 chiều: bản cũ khiến mô hình 4B mở đầu máy móc bằng "Có" (HV11, HV36 lẽ ra là "Không"): giờ bắt kết luận thành câu đủ ý
    return ("\n\nCÂU HỎI CÓ/KHÔNG: câu đầu tiên của answer là một câu kết luận đầy đủ trả lời đúng điều được hỏi "
            "(ví dụ \"Không, hai mức này khác nhau: …\" hoặc \"Có, … vì …\" hoặc \"Chưa đủ căn cứ để …\"). "
            "Chỉ kết luận sau khi đã đối chiếu số liệu/dòng bảng trong tài liệu; không mặc định trả lời \"Có\". "
            "Câu có nhiều vế thì trả lời từng vế như vậy.")


_MULTI_SUBJECT = re.compile(
    r"\bhai (?:bạn|người|sinh viên|nhân viên|học viên|trường hợp|hồ sơ|chứng chỉ)\b|\bbạn kia\b|\bngười kia\b|\bngười còn lại\b"
    r"|\b(?:mỗi|từng) (?:bạn|người|trường hợp)\b|\bai (?:qua|đạt|được|cao hơn|thấp hơn)\b",
    re.I,
)


def multi_subject_hint(query: str, evidence_text: str = "") -> str:
    """10/12 (HV12, HV14): "hai bạn cùng nợ 6/120 tín chỉ…" bị cộng 6 + 6 rồi so với ngưỡng 5%.
    Câu nêu nhiều người/trường hợp phải xét riêng từng người; ngưỡng "không quá X%" gồm cả đúng X%."""
    if not _MULTI_SUBJECT.search(query or ""):
        return ""
    hint = ("\n\nCÂU HỎI NHIỀU ĐỐI TƯỢNG: xét RIÊNG từng người/trường hợp với từng điều kiện trong tài liệu, không cộng dồn số liệu "
            "của các người với nhau; kết luận riêng cho từng người, mỗi kết luận kèm lý do: nêu đúng tên điều kiện (chép từ tài liệu) "
            "mà người đó đạt hoặc không đạt, kèm số liệu của người đó; mỗi người một dòng dạng «Bạn 1 (<số liệu>): <kết luận> vì <điều kiện>».")
    if re.search(r"\b(?:không quá|tối đa|vượt quá|trên|dưới|từ)\b[^.\n]{0,20}\d", evidence_text or "", re.I):
        hint += " Ngưỡng \"không quá X\"/\"tối đa X\" nghĩa là ≤ X (đúng bằng X vẫn đạt); \"vượt quá X\" nghĩa là > X."
    return hint


_SIBLING_CODE = re.compile(r"(?<![A-Za-zÀ-ỹ0-9])([A-Z]{1,3})[-\s]?(\d{2,3})(?![\d(])")


def sibling_code_hint(query: str, evidence_text: str) -> str:
    """10/12 (HV35): hỏi "K30 mã 102(CMU)" mà bảng là phụ lục khóa K29 → mô hình trả "Có, 17.600.000".
    Mã trong câu hỏi không có nguyên văn trong bằng chứng nhưng có mã cùng tiền tố khác số: không được dùng số của mã kia."""
    ev = evidence_text or ""
    notes = []
    for pre, num in dict.fromkeys(_SIBLING_CODE.findall(query or "")):
        if re.search(rf"(?<![A-Za-z0-9]){pre}[-\s]?{num}(?!\d)", ev):
            continue
        others = sorted({n for n in re.findall(rf"(?<![A-Za-zÀ-ỹ0-9]){pre}[-\s]?(\d{{{len(num)}}})(?![\d(])", ev) if n != num})
        if others:
            notes.append(f"{pre}{num} (tài liệu chỉ ghi {', '.join(pre + n for n in others[:3])})")
    if not notes:
        return ""
    return ("\n\nMÃ KHÔNG KHỚP: câu hỏi nêu " + "; ".join(notes) + ". Không dùng số liệu của mã khác cho mã được hỏi; "
            "nói rõ tài liệu chưa có bảng/quy định riêng cho mã được hỏi (status PARTIAL), có thể nêu số của mã kia kèm ghi rõ nó thuộc mã nào.")


_RANGE_LINE = re.compile(r"^\s*[-+•]?\s*(.{2,60}?)\s*:\s*[^\n]{0,80}?\btừ\s+(\d+(?:[.,]\d+)?)\s*(?:đến|tới|-|–)\s*(\d+(?:[.,]\d+)?)", re.I)
_RANGE_HEAD = re.compile(r"(?:Điều\s+\d+\.\s*[^\n]{3,60}|^\s*\d{1,2}\.\s+[A-ZÀ-Ỹ][^\n]{3,50}$)", re.M)


def range_band_hint(query: str, evidence_text: str, limit: int = 4) -> str:
    """10/12 (HV11): GPA 3,30 bị xếp nhầm "khá 2.50–3.19". Câu hỏi cho một giá trị, tài liệu có các dòng "X: … từ a đến b"
    → máy tra dòng chứa giá trị trong từng bảng (thang học lực, hạng tốt nghiệp, bậc thuế…) thay cho mô hình."""
    vals = []
    for tok in re.findall(r"(?<![\d.,/])(\d{1,3}[.,]\d{1,2})(?![\d.,/])", re.sub(r"\b(?:19|20)\d{2}\b", " ", query or "")):
        vals.append(float(tok.replace(",", ".")))
    if not vals:
        return ""
    head, out = "", []
    for line in (evidence_text or "").splitlines():
        if h := _RANGE_HEAD.search(line):
            head = h.group(0).strip()
        m = _RANGE_LINE.match(line)
        if not m:
            continue
        lo, hi = (float(x.replace(",", ".")) for x in m.group(2, 3))
        for v in vals:
            if lo <= v <= hi:
                item = f"{v:g} → «{m.group(1).strip()}» ({m.group(2)}–{m.group(3)})" + (f" theo {head}" if head else "")
                if item not in out:
                    out.append(item)
    if not out:
        return ""
    return ("\n\nTRA KHOẢNG GIÁ TRỊ (máy đã so, dùng đúng kết quả này cho từng bảng): " + "; ".join(out[:limit]) + ".")


def premise_hint(query: str, evidence_text: str) -> str:
    """10/12: câu hỏi xác nhận một con số ("doanh thu 80.000 tỷ đúng không") mà dòng bảng khớp nhãn ghi số khác:
    nói thẳng cho mô hình để không xác nhận tiền đề sai."""
    if not _PREMISE_ASK.search(query or ""):
        return ""
    q_nums = {n for n in numbers(re.sub(r"\b(?:19|20)\d{2}\b", " ", query or "")) if len(n.replace(".", "")) >= 2}
    rows = matching_table_rows(query, evidence_text)
    if not q_nums or not rows:
        return ""
    unit = "\nĐơn vị: triệu" if _UNIT_MILLION.search(evidence_text or "") else ""
    row_nums = set().union(*(numbers(r) for r in rows)) | _scale_equivalents("\n".join(rows) + unit)
    if q_nums & row_nums:
        return ""
    return ("\n\nKIỂM TIỀN ĐỀ: con số trong câu hỏi (" + ", ".join(sorted(q_nums)) + ") KHÔNG khớp dòng bảng của tài liệu:\n"
            + "\n".join(rows) + "\nTrả lời rõ là KHÔNG đúng và nêu số đúng theo dòng trên.")


def table_row_hint(query: str, evidence_text: str) -> str:
    rows = matching_table_rows(query, evidence_text)
    return ("\n\nDÒNG BẢNG KHỚP CÂU HỎI (chỉ lấy số ở đúng các dòng này, không lấy dòng của nhãn khác trong cùng bảng; "
            "cột theo thứ tự tiêu đề bảng):\n" + "\n".join(rows)) if rows else ""


# Điều kiện đặc biệt đi kèm một hệ số trong văn bản: hệ số chỉ dùng được khi câu hỏi nêu điều kiện đó.
_RATE_CONDITIONS = {
    "làm việc ban đêm": ("ban đêm", "đêm"),
    "ngày nghỉ lễ, tết": ("lễ", "tết"),
    "ngày nghỉ hằng tuần": ("nghỉ hằng tuần", "nghỉ hàng tuần", "cuối tuần", "chủ nhật", "thứ bảy"),
    "công việc nặng nhọc, độc hại, nguy hiểm": ("độc hại", "nặng nhọc", "nguy hiểm"),
}
_CALC_EXPR = re.compile(r"\[\[\s*=\s*([^\]]+)\]\]")
_ALT_ITEM = re.compile(r"\b(?:hoặc|hay)\s+(?:của\s+|vào\s+|trong\s+)?[^,;.()]{0,45}")


def _required_conditions(clause: str) -> set[str]:
    """Điều kiện bắt buộc của một khoản: phần chủ đề trước "thì" ("Người lao động làm thêm giờ vào ban đêm thì ..."),
    bỏ các vế "hoặc ..." vì đó là các trường hợp thay thế."""
    low = clause.casefold()
    core = _ALT_ITEM.sub(" ", low.split(" thì ", 1)[0])
    return {name for name, words in _RATE_CONDITIONS.items() if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", core) for w in words)}


def inapplicable_rates(answer: str, evidence_text: str, query: str) -> list[str]:
    """Hệ số % trong phép tính [[= ... ]] mà mọi khoản tài liệu nêu hệ số đó đều đòi điều kiện câu hỏi không nêu.
    08/12: "làm thêm 4 giờ vào ngày lễ" mà mô hình cộng thêm 20% của làm thêm ban đêm (Điều 98 khoản 3)."""
    q = (query or "").casefold()
    asked = {name for name, words in _RATE_CONDITIONS.items() if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", q) for w in words)}
    # PDF ngắt dòng giữa khoản: chỉ coi là khoản mới khi dòng bắt đầu bằng "2.", "b)" hoặc "Điều N"
    joined = re.sub(r"\s*\n(?!\s*(?:\d{1,2}\.\s|[a-zđ]\)\s|Điều\s+\d+))\s*", " ", evidence_text or "")
    clauses = [c for c in re.split(r"\n+|;", joined) if "%" in c]
    out: list[str] = []
    # phép tính trong [[= ]] và dòng tự viết có % kèm dấu phép tính ("300% + 20% (ban đêm) = 320%")
    exprs = _CALC_EXPR.findall(answer or "") + [ln for ln in _CALC_EXPR.sub(" ", answer or "").splitlines()
                                                 if "%" in ln and re.search(r"[=+×*]", ln)]
    for expr in exprs:
        for rate in re.findall(r"(\d+(?:[.,]\d+)?)\s*%", expr):
            token = f"{rate}%"
            if any(o.startswith(token + " ") for o in out) or re.search(rf"(?<![\d.,]){re.escape(rate)}\s*%", query or ""):
                continue
            holders = [c for c in clauses if re.search(rf"(?<![\d.,]){re.escape(rate)}\s*%", c)]
            needs = [_required_conditions(c) for c in holders]
            if holders and all(n and not (n & asked) for n in needs):
                out.append(f"{token} (chỉ áp dụng cho {', '.join(sorted(set().union(*needs)))})")
    return out


def finish_detailed(answer: str, sources: str, extra_known: set[str] | None = None) -> tuple[str, list[str], list[str]]:
    """Hậu kiểm đầy đủ cho câu trả lời sản phẩm: trả (câu trả lời, số không có trong nguồn, số Điều không có trong nguồn)."""
    answer = clean(answer, sources)
    # 10/12 (HV04, HV22): văn bản đánh số mục "1.1.2" mà mô hình gọi là "Điều 1.1.2"; Điều luôn là số nguyên nên
    # "Điều a.b.c" luôn là mục; "Điều a.b" chỉ đổi khi nguồn không có Điều nào (có thể là "Điều 27 khoản 3")
    dotted = r"(\d{1,2}(?:\.\d{1,2})+\.?[a-zđ]?)" if not _ARTICLE.search(sources or "") else r"(\d{1,2}\.\d{1,2}(?:\.\d{1,2})+\.?[a-zđ]?)"
    answer = re.sub(r"\bĐiều\s+" + dotted, r"mục \1", answer)
    if not _ARTICLE.search(sources or ""):  # văn bản chỉ có mục "3." : "Điều 3" đúng số mục thì gọi là mục 3
        secs = {m.group(1) or m.group(2) for m in _SECTION_NUM.finditer(sources or "")}
        answer = re.sub(r"\bĐiều\s+(\d{1,2})\b(?!\.\d)", lambda m: f"mục {m.group(1)}" if m.group(1) in secs else m.group(0), answer)
    bad = unsupported_numbers(answer, sources, extra_known=extra_known)
    ids = unsupported_identifiers(answer, sources)
    arts = unsupported_articles(answer, sources)
    answer = apply_calc(answer)
    if ids:
        answer += ("\n\n> **Cần kiểm tra lại:** " + ", ".join(ids[:6]) +
                   " không có trong tài liệu (có thể do mô hình tự đặt). Hãy đối chiếu trước khi dùng.")
    if arts:
        answer += ("\n\n> **Lưu ý căn cứ:** câu trả lời nhắc " + ", ".join(f"Điều {a}" for a in arts[:6]) +
                   " nhưng đoạn tài liệu đã dùng không chứa Điều đó; số Điều có thể bị ghi nhầm, hãy xem đoạn nguồn.")
    if bad:
        answer += ("\n\n> **Cần kiểm tra lại:** các con số " + ", ".join(bad[:8]) +
                   " không có nguyên văn trong đoạn tài liệu đã dùng. Hãy bấm vào nguồn để đối chiếu.")
    return answer, [*bad, *ids], arts


def finish(answer: str, sources: str, extra_known: set[str] | None = None) -> tuple[str, list[str]]:
    """Một bước cho câu trả lời sản phẩm: dọn, kiểm số, tính phép tính. Trả (câu trả lời, các số không có trong nguồn)."""
    cleaned, bad, _arts = finish_detailed(answer, sources, extra_known=extra_known)
    return cleaned, bad


_LETTER_HEAD = re.compile(r"(?m)^[#\s*]*([A-Z])\.(\d{1,2})\.\s")


def name_lettered_sections(answer: str, chunks) -> str:
    """"Điều 2 khoản 1 của OQ_03 [đoạn]" khi đoạn đó chỉ có tiêu đề "A.2." → "mục A.2"; hết Điều lạ thì bỏ dòng lưu ý căn cứ.
    13/12 (demo báo giá): nội dung đúng nhưng số Điều do mô hình tự đặt nên câu trả lời tự cảnh báo về chính nó."""
    chunks = list(chunks)
    answer = re.sub(r"\bĐiều\s+([A-Z]\.\d{1,2})\b", r"mục \1", answer or "")
    by_id = {c.chunk_id: c for c in chunks}
    if not chunks or not _ARTICLE.search(answer or ""):
        return answer
    from app.analysis.grounding import _best_chunk

    def line_fix(line: str) -> str:
        if line.startswith(">") or not _ARTICLE.search(line):
            return line
        near = [by_id[i] for i in re.findall(r"src_[0-9a-f]+_c\d+", line) if i in by_id] or [c for c in (_best_chunk(line, chunks)[0],) if c]
        text = "\n".join(c.text or "" for c in near)
        heads: dict[str, set[str]] = {}
        for letter, num in _LETTER_HEAD.findall(text):
            heads.setdefault(num, set()).add(letter)
        real = set(_ARTICLE.findall(text))
        for num in set(_ARTICLE.findall(line)) - real:
            if len(heads.get(num, ())) == 1:
                head = f"{next(iter(heads[num]))}.{num}"
            elif not real and len(near) == 1 and sum(map(len, heads.values())) == 1:
                # 14/12: "Điều 1 khoản 2 của OQ_03" trong khi đoạn chỉ có đúng một đề mục "A.2."
                head = next(f"{letter}.{k}" for k, ls in heads.items() for letter in ls)
            else:
                continue
            line = re.sub(rf"(?i)(?:khoản\s+\d+\s+)?\bĐiều\s+{num}\b(?:,?\s+khoản\s+\d+)?", f"mục {head}", line)
        return line

    out = "\n".join(line_fix(ln) for ln in answer.split("\n"))
    body = re.sub(r"(?m)^> .*$", "", out)
    if out != answer and not unsupported_articles(body, "\n".join(c.text or "" for c in chunks)):
        out = re.sub(r"\n*^> \*\*Lưu ý căn cứ:\*\*.*$", "", out, flags=re.M)
    return out


_ASK_AMOUNT = re.compile(r"\bbao nhiêu\s*(phần trăm|%|ngày|tháng|năm|giờ|km)(?!\w)", re.I)
_GAP = re.compile(r"\b(?:không|chưa)\s+(?:có|thấy|tìm thấy|cung cấp|nêu|ghi|chứa|đề cập|quy định)\b", re.I)


def only_gap(query: str, answer: str) -> str | None:
    """Câu hỏi một con số ("… bao nhiêu phần trăm?") mà câu trả lời không có số nào theo đơn vị đó và tự nói tài liệu không có
    → chỉ giữ phần nói "không có", bỏ phần lạc đề. Còn lại trả None.
    14/12 (demo): hỏi mức chiết khấu không được xem, máy kể chuyện miễn phí giao hàng rồi mới nói không có, nên nhãn thành "Một phần"."""
    asks = _ASK_AMOUNT.findall(query or "")
    if len(asks) != 1 or len(re.findall(r"\bbao nhiêu\b", query, re.I)) != 1 or (query or "").count("?") > 1:
        return None
    unit = r"(?:%|phần trăm)" if asks[0].lower() in {"%", "phần trăm"} else asks[0]
    body = re.split(r"\n+(?:Nguồn:|>)", re.sub(r"\s*\[src_[0-9a-f]+_c\d+\]", "", answer or ""))[0]
    if re.search(rf"\d\s*{unit}(?!\w)", body, re.I):
        return None
    said = [re.sub(r"^(?:[-*]\s+|tuy nhiên|do đó|vì vậy|nên)[,\s]*", "", x.strip(), flags=re.I)
            for x in re.split(r"(?<=[.!?])\s+|\n+", body) if _GAP.search(x)]
    return " ".join(x[:1].upper() + x[1:] for x in said if x) or None


_YES_NO = re.compile(r"\bcó\s+(?:(?:được|phải|bị|cần)\s+)?([^?.,;\n]{3,80}?)\s+(?:hay\s+)?không\s*\?*\s*$", re.I)
_INTERNAL_SUBJECT = re.compile(r"\b(?:công ty|nhân viên|phòng ban|cơ quan|tổ chức|nhà trường|trường mình|trường ta|khoa|bệnh viện|nhóm mình)\b", re.I)


def unfounded_no(query: str, answer: str, evidence: str, *, general: bool = False) -> str | None:
    """Câu hỏi có/không mà máy trả "Không, …" nhưng không dẫn được nguồn nào và tài liệu không nhắc tới việc được hỏi
    → nói rõ là chưa có thông tin. Tài liệu im lặng không có nghĩa là "không". Còn lại trả None.
    14/12 (rà soát): "Công ty có hỗ trợ tiền gửi xe không?" → "Không, công ty không hỗ trợ tiền gửi xe" dù không tệp nào nhắc gửi xe.
    general: trả lời bằng kiến thức chung; chỉ xét câu hỏi về nội bộ đơn vị ("Trái Đất có phẳng không?" thì "Không" là đúng)."""
    asked = _YES_NO.search((query or "").strip())
    if not asked or (query or "").count("?") > 1 or re.search(r"src_[0-9a-f]+_c\d+", answer or ""):
        return None
    if general and not _INTERNAL_SUBJECT.search(query):
        return None
    lines = [ln.strip(" *_>-") for ln in (answer or "").splitlines()]
    lines = [ln for ln in lines if ln and not ln.endswith(("?", ":"))]
    if not lines or not re.match(r"(?:dạ,?\s+)?không(?!\s+tìm thấy)\b", lines[0], re.I):
        return None
    words = lambda t: set(re.findall(r"\w+", (t or "").casefold()))
    if words(asked.group(1)) <= words(evidence):  # tài liệu có nhắc đủ: để các bước đối chiếu nguồn khác xử lý
        return None
    return (f"Các tài liệu bạn được xem không nhắc đến việc “{asked.group(1).strip()}”, nên chưa thể kết luận là có hay không. "
            "Bạn nên hỏi người phụ trách hoặc tải lên văn bản có quy định này.")


__all__ = [
    "IMG_MARK",
    "apply_calc",
    "apply_calc_with_values",
    "check_equation_consistency",
    "clean",
    "detect_degeneration",
    "detect_unanchored_entities",
    "finish",
    "finish_detailed",
    "fmt",
    "is_creative_or_advisory_task",
    "is_task_topic_unanchored",
    "numbers",
    "run_safe_calc_script",
    "sanitize_evidence_text",
    "strip_degeneration",
    "unsupported_articles",
    "unsupported_numbers",
]


_XREF = re.compile(r"trừ (?:các |một số )?trường hợp (?:được )?quy định tại khoản\s+(\d+)(?:\s+(?:Điều này|Điều\s+(\d+)))?", re.I)


def expand_cross_refs(answer: str, chunks) -> str:
    """Câu trả lời bỏ nội dung khoản được dẫn chiếu ("trừ trường hợp quy định tại khoản 3") dù đoạn nguồn có ngay sau đó:
    chèn nguyên văn câu đầu của khoản ấy (kèm mã đoạn) dưới dòng liên quan. Dòng liên quan là dòng chép dẫn chiếu, hoặc
    dòng nêu đúng con số mà câu nguồn kèm ngoại lệ ("không quá 200 giờ ..., trừ trường hợp ... khoản 3"). 09/12 (X17: mất 300 giờ/năm)."""
    if not answer or not chunks:
        return answer
    lines = answer.split("\n")
    flats = [(c, " ".join(c.text.split())) for c in chunks]
    done: set[str] = set()
    for li, line in enumerate(list(lines)):
        triggers: list[tuple[str, object, int]] = []  # (khoản, đoạn, vị trí sau dẫn chiếu trong đoạn)
        for m in _XREF.finditer(line):
            k, art = m.group(1), m.group(2)
            for c, flat in flats:
                src = re.search(rf"trừ (?:các |một số )?trường hợp (?:được )?quy định tại khoản\s+{k}\b", flat, re.I)
                if src and not (art and f"Điều {art}" not in flat[: src.start()]):
                    triggers.append((k, c, src.end()))
        line_nums = {n for n in numbers(line) if len(n) >= 2 and not re.fullmatch(r"0\d", n)}
        if line_nums:
            for c, flat in flats:
                for src in re.finditer(r"([^.;:]{0,200}?)trừ (?:các |một số )?trường hợp (?:được )?quy định tại khoản\s+(\d+)\b", flat, re.I):
                    if numbers(src.group(1)) & line_nums:
                        triggers.append((src.group(2), c, src.end()))
        for k, c, pos in triggers:
            if k in done:
                continue
            flat = dict((id(cc), f) for cc, f in flats)[id(c)]
            cl = re.search(rf"(?:^|\s){k}\.\s+([^:;]{{20,260}}?)(?:[:;]|\.(?=\s|$))", flat[pos:])
            if not cl:
                continue
            body = cl.group(1).strip()
            done.add(k)
            if numbers(body) - numbers(answer):  # câu trả lời chưa có số liệu của khoản này
                lines[li] = lines[li] + f"\n  - Khoản {k}: {body} [{c.chunk_id}]"
    return "\n".join(lines)


_CMP_NUM = re.compile(r"(?<![\d/.,])(\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)(?![\d/]|[.,]\d)")
_THRESHOLD_CTX = re.compile(r"(?:dưới|trên|từ|đến|cận|không quá|vượt quá|ít nhất|tối thiểu|tối đa|thấp hơn|cao hơn|below|above|at least|at most|less than|more than)\s+$", re.I)


_CMP_UNIT = re.compile(r"\s*(?:[x×]\s*\d+\s*)?(km|cm|mm|m|kg|gsm|g|ngày|giờ|tháng|năm|tín chỉ|đồng|đ|vnđ|vnd|triệu|tỷ|người|ram|hộp|tập|thùng|cuộn|cuốn|cây|cái|chiếc|tờ|ghim)(?!\w)", re.I)


def _cmp_unit(text: str, end: int) -> str:
    """Đơn vị đứng ngay sau số; rỗng khi không ghi rõ (vẫn cho so)."""
    m = _CMP_UNIT.match(text, end)
    u = m.group(1).lower() if m else ""
    return "đồng" if u in ("đ", "vnđ", "vnd") else u


def _cmp_val(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def comparison_hint(question: str, evidence: str, limit: int = 8) -> str:
    """So sánh số của câu hỏi với ngưỡng trong EVIDENCE bằng máy ("1,3 NHỎ HƠN 1,4") để mô hình 4B không so sánh ngược.
    09/12 (X07 Điều phối): "Vì 1,3 lớn hơn 1,4, nên không bị cảnh báo"."""
    q_nums = []
    qtext = re.sub(r"\S*\d+/\d{4}\S*", " ", question or "")
    for m in _CMP_NUM.finditer(qtext):
        v = _cmp_val(m.group(1))
        if re.search(r"(?:Điều|khoản|Chương|Mục|Phần|Article|Section|vùng|bậc|\bsố)\s*$", qtext[: m.start()], re.I):
            continue
        if not (1900 <= v <= 2100 and "," not in m.group(1)):
            q_nums.append((m.group(1), v, qtext[m.end():m.end() + 2].lstrip().startswith("%"), _cmp_unit(qtext, m.end())))
    if not q_nums:
        return ""
    th = []
    for m in _CMP_NUM.finditer(evidence or ""):
        ctx = _THRESHOLD_CTX.search(evidence[max(0, m.start() - 20): m.start()])
        if ctx:
            th.append((m.group(1), _cmp_val(m.group(1)), ctx.group(0).strip().lower(), evidence[m.end():m.end() + 2].lstrip().startswith("%"), _cmp_unit(evidence, m.end())))
    out: list[str] = []
    for qs, qv, qpct, qu in q_nums:
        for es, ev, word, epct, eu in dict.fromkeys(th):
            if qu and eu and qu != eu:  # 13/12 (demo C4): giấy "70gsm", "30 ram" không so với ngưỡng "20 km"
                continue
            # 10/12 (HV11): không so điểm 3,30 với ngưỡng "không quá 5%": khác loại đại lượng
            # 10/12 (HV12): giữ cả trường hợp BẰNG ngưỡng ("đúng 5%" với «vượt quá 5%»): đó chính là ca biên hay bị hiểu sai
            if ev and qv and 0.25 <= ev / qv <= 4 and qpct == epct:
                rel = "BẰNG" if qv == ev else "NHỎ HƠN" if qv < ev else "LỚN HƠN"
                # kèm kết luận điều kiện: 4B so sánh đúng "1,3 nhỏ hơn 1,4" mà vẫn kết luận "không bị cảnh báo" với ngưỡng "dưới 1,4"
                holds = (qv < ev if word in ("dưới", "thấp hơn", "below", "less than") else
                         qv > ev if word in ("trên", "cao hơn", "vượt quá", "above", "more than") else
                         qv <= ev if word in ("không quá", "tối đa", "đến", "at most") else qv >= ev)
                pc = "%" if qpct else ""
                item = f"{qs}{pc} {rel} {es}{pc} → {'THỎA' if holds else 'KHÔNG THỎA'} điều kiện «{word} {es}{pc}»"
                if item not in out:
                    out.append(item)
    if not out:
        return ""
    return ("\n\nSO SÁNH ĐÃ TÍNH SẴN BẰNG MÁY (dùng đúng chiều so sánh này, không tự so sánh lại): " + "; ".join(out[:limit])
            + ". («đạt dưới X» nghĩa là nhỏ hơn X. Giá trị THỎA điều kiện thì hệ quả của quy định đó ÁP DỤNG.)")


_DAY_UNIT = re.compile(r"\b(\d{1,3})(\s+ngày)(?!\s+(?:làm việc|lao động|công|liên tục|nghỉ))")

_INCLUDED = re.compile(r"\b(đã bao gồm|đã gồm)\s+(thuế(?: GTGT| VAT)?|VAT|phí (?:giao hàng|vận chuyển)|chiết khấu)\b", re.I)


def restore_units(answer: str, chunks) -> str:
    """"06 ngày" trong câu trả lời mà nguồn chỉ ghi "06 ngày làm việc" (không có "06 ngày" trơn): trả lại đúng đơn vị.
    09/12 (X20: thử việc công việc khác "06 ngày làm việc" bị viết "06 ngày")."""
    if not answer or not chunks:
        return answer
    flat = " ".join(" ".join(c.text.split()) for c in chunks)

    def fix(m: re.Match) -> str:
        n = m.group(1)
        work = re.search(rf"(?<![\d.,]){n}\s+ngày\s+làm việc", flat)
        plain = re.search(rf"(?<![\d.,]){n}\s+ngày(?!\s+làm việc)", flat)
        return f"{n}{m.group(2)} làm việc" if work and not plain else m.group(0)

    def unflip(m: re.Match) -> str:
        item = r"\s+".join(map(re.escape, m.group(2).split()))
        said = lambda neg: re.search(rf"{neg}\s+(?:bao\s+)?gồm\s[^.;|]{{0,60}}?\b{item}\b", flat, re.I)
        return f"chưa bao gồm {m.group(2)}" if said("(?:chưa|không)") and not said("đã") else m.group(0)

    # 13/12 (demo C4): tài liệu ghi "chưa bao gồm thuế" mà câu trả lời viết "đã bao gồm thuế"
    return _INCLUDED.sub(unflip, _DAY_UNIT.sub(fix, answer))


_DISCOUNT = re.compile(r"(?:giảm(?: giá)?|chiết khấu|ưu đãi)\b[^.|\n%]{0,30}?(\d+(?:,\d+)?)\s?%|(\d+(?:,\d+)?)\s?%[^.|\n]{0,12}(?:giảm giá|chiết khấu)", re.I)
_AFTER_DISCOUNT = re.compile(r"sau (?:khi )?(?:giảm|chiết khấu|ưu đãi)[^|\n]*?\d", re.I)


def drop_duplicate_tables(answer: str) -> str:
    """Bỏ bảng Markdown trùng hệt một bảng đã có phía trên (so không phân biệt hoa thường, khoảng trắng, chữ đậm).
    15/12 (kiểm toán QA-09, DA-C4): câu trả lời và tệp Word có hai bảng báo giá giống nhau."""
    lines = (answer or "").split("\n")
    out: list[str] = []
    seen: set[tuple[str, ...]] = set()
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            j = i
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            key = tuple(re.sub(r"[\s*_]+", "", x).casefold() for x in lines[i:j])
            if len(key) >= 3 and key in seen:
                while out and not out[-1].strip():
                    out.pop()
                i = j
                continue
            seen.add(key)
            out.extend(lines[i:j])
            i = j
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def drop_invented_discounts(answer: str, known: str) -> str:
    """Bỏ câu/dòng áp mức giảm giá mà yêu cầu và tài liệu đều không có.
    13/12 (demo C4): khách "nếu được thì giảm giá", việc tính tiền tự trừ 5% dù người hỏi không có quyền xem quy chế chiết khấu."""
    has = lambda m: re.search(rf"(?<![\d,.]){re.escape(m.group(1) or m.group(2))}\s?%", known or "")
    if all(has(m) for m in _DISCOUNT.finditer(answer or "")):
        return answer
    bad = lambda t: any(not has(m) for m in _DISCOUNT.finditer(t)) or _AFTER_DISCOUNT.search(t)
    return _drop_sentences(answer, bad)


def _drop_sentences(answer: str, bad) -> str:
    out = []
    for line in answer.splitlines():
        if bad(line):
            line = "" if line.lstrip().startswith("|") else " ".join(x for x in re.split(r"(?<=[.!?])\s+(?=\S)", line) if not bad(x))
            if not re.search(r"\w", line):
                continue
            if line.count("*") % 2:  # "*Ghi chú: … .* " mất dấu đóng in nghiêng
                line += "*"
        out.append(line)
    return "\n".join(out)


def drop_foreign_conclusions(answer: str, user_request: str, own: str) -> str:
    """Bỏ câu tác tử kết luận hộ phần đã giao cho việc khác ("→ không được miễn phí giao hàng" trong việc tính tiền).
    13/12 (demo C4): tác tử tính tiền kết luận ngược với tác tử giao hàng, bước tổng hợp chép theo bản sai."""
    effects = [w for w in _ASKED_EFFECT.findall(user_request or "") if w not in (own or "")]
    if not effects:
        return answer
    rx = re.compile(r"\b(?:được|bị|phải|thuộc|đạt|thỏa|đủ)\b[^.;\n]{0,30}?(?:" + "|".join(r"\s+".join(map(re.escape, w.split())) for w in effects) + ")", re.I)
    kept = _drop_sentences(answer, rx.search)
    return kept if kept.strip() else answer


_TOTAL_LINE = re.compile(r"\btổng(?:\s+(?:tiền hàng|tiền|cộng|giá trị(?: hàng hóa| đơn)?))?\b[^\d\n]{0,25}?(\d{1,3}(?:\.\d{3})+)", re.I)


def upstream_totals(texts) -> str:
    """12/12 (demo A2b): tổng tiền do việc trước tính ra ("Tổng tiền hàng: 5.220.000 đ") để so với ngưỡng của việc sau
    (miễn phí giao từ 5.000.000 đ) — số này không có trong câu hỏi nên bộ so sánh trước đây bỏ qua."""
    vals = []
    for t in texts or ():
        for m in _TOTAL_LINE.finditer(t or ""):
            # dòng tổng viết dạng phép cộng ("2.760.000 + … = 5.220.000 đ"): lấy kết quả cuối dòng, không lấy số hạng đầu
            line = (t or "")[m.start():].split("\n", 1)[0]
            v = re.findall(r"\d{1,3}(?:\.\d{3})+", line.rsplit("=", 1)[-1]) or [m.group(1)]
            if v[-1] not in vals:
                vals.append(v[-1])
    return " ".join(f"tổng {v}" for v in vals[:3])


_LIMIT_CITED = re.compile(r"(?:trên|dưới|quá|giới hạn|phạm vi|bán kính|tối đa|tối thiểu|ít nhất)\s+(\d+(?:[.,]\d+)*)\s*(km|m|kg|%|ngày|giờ|tháng|năm|triệu|đồng)\b", re.I)


_ASKED_EFFECT = re.compile(r"\bcó\s+(?:được|bị|phải|thuộc)\s+([^?.,;\n]{4,40}?)\s+(?:hay\s+)?không\b", re.I)


_ASKED_EFFECT_ANY = re.compile(r"\bcó\s+(?:(?:được|bị|phải|thuộc)\s+)?([^?.,;\n]{4,40}?)\s+(?:nữa\s+)?(?:hay\s+)?không\b", re.I)


def _granted_without_condition(answer: str, question: str, evidence: str) -> list[str]:
    """Câu trả lời kết luận CÓ hệ quả được hỏi, mà mọi dòng quy định cho hệ quả đó đều có điều kiện KHÔNG THỎA.
    15/12 (kiểm toán QA-05, WGT-DIST): 20,1 km với dòng «Từ 5.000.000 đồng; không quá 20 km | Miễn phí giao hàng» vẫn kết luận được miễn."""
    first = re.split(r"(?<=[.!?])\s|\n", re.sub(r"[*_#>`]+", "", answer or "").strip(), maxsplit=1)[0]
    for what in _ASKED_EFFECT_ANY.findall(question or ""):
        key = r"\s+".join(map(re.escape, what.split()[:2]))
        if re.match(r"\W*(?:không|chưa)\b", first, re.I) or re.search(rf"\b(?:không|chưa)\s+(?:được\s+|bị\s+)?(?:\w+\s+){{0,2}}?{key}", first, re.I):
            continue
        if not (re.match(r"\W*(?:có|được)\b", first, re.I) or re.search(rf"\b(?:được|đủ điều kiện)\s+(?:\w+\s+){{0,2}}?{key}", first, re.I)):
            continue
        grants = []
        for line in (evidence or "").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 2:
                continue
            eff = " ".join(cells[1:])
            m = re.search(key, eff, re.I)
            if m and not re.search(r"\b(?:không|chưa)\b[^.;,]{0,20}$", eff[:m.start()], re.I):
                grants.append((cells[0], eff))
        failed = []
        for cond, eff in grants:
            hint = comparison_hint(question, cond, limit=20)
            bad = re.findall(r"(\S+) (?:NHỎ HƠN|LỚN HƠN|BẰNG) \S+ → KHÔNG THỎA điều kiện «([^»]+)»", hint)
            if not bad:
                return []  # có một dòng cho hưởng mà máy không thấy điều kiện hỏng: không kết luận thay
            failed += [f"{q} KHÔNG THỎA điều kiện «{c}» của dòng «{eff.rstrip('.')}»" for q, c in bad]
        if grants:
            return list(dict.fromkeys(failed))
    return []


def condition_conflicts(answer: str, question: str, evidence: str) -> list[str]:
    """Câu hỏi có/không mà máy thấy giá trị THỎA ngưỡng nêu trong tài liệu, câu trả lời lại kết luận phủ định ("không bị ...").
    09/12 (X07): "Vì 1,3 < 1,4, nên không thỏa mãn điều kiện cảnh báo" với quy định "bị cảnh báo khi dưới 1,4"."""
    if not re.search(r"\bcó\b[^?]*\bkhông\b", question or "", re.I):
        return []
    if granted := _granted_without_condition(answer, question, evidence):
        return granted
    # 13/12 (demo C4): hỏi "có được miễn phí giao hàng không", dòng quy định nêu đúng hệ quả đó có mọi ngưỡng đều THỎA
    # mà câu trả lời vẫn "không được miễn phí giao hàng", không nhắc ngưỡng nào
    for what in _ASKED_EFFECT.findall(question):
        what = r"\s+".join(map(re.escape, what.split()))
        if not re.search(rf"\bkhông\s+(?:được|bị|phải|thuộc)\W+(?:\w+\W+){{0,2}}?{what}", answer or "", re.I):
            continue
        for line in (evidence or "").splitlines():
            if re.search(what, line, re.I) and not re.search(r"\bkhông\s+(?:được|áp dụng|thuộc|phải|mặc định)|trừ trường hợp", line, re.I):
                row = comparison_hint(question, line, limit=20)
                if "→ THỎA" in row and "KHÔNG THỎA" not in row:
                    return [f"{q} THỎA điều kiện «{c}»" for q, c in re.findall(r"(\d\S*) (?:NHỎ|LỚN|BẰNG)[^→;]*→ THỎA điều kiện «([^»]+)»", row)]
    hint = comparison_hint(question, evidence, limit=20)
    held = re.findall(r"(\S+) (?:NHỎ|LỚN) HƠN (\S+) → THỎA điều kiện «([^»]+)»", hint)
    # 12/12 (demo A2b): "không được miễn phí giao hàng" cũng là kết luận phủ định
    if not held or not re.search(r"\bkhông\s+(?:bị|thuộc|phải|thỏa|được)", answer or "", re.I):
        return []
    # 10/12: điều kiện LOẠI TRỪ ("không được hưởng khi dưới …") thỏa thì kết luận phủ định là đúng: không ép "CÓ"
    def excluding(cond: str) -> bool:
        # 15/12 (QA-05, N06): dòng «Trên 20 km | … không mặc định miễn phí» viết hoa đầu dòng nên trước đây không tìm thấy
        sent = next((s for s in re.split(r"(?<=[.;\n])\s*", evidence or "") if cond.casefold() in s.casefold()), cond)
        return bool(re.search(r"\bkhông\s+(?:được|áp dụng|thuộc|phải|mặc định)|loại trừ|trừ trường hợp", sent, re.I))

    # 13/12 (demo C4): mô hình kết luận phủ định bằng ngưỡng tự bịa ("trên 3 km", "giới hạn 5 km") nên không nhắc ngưỡng thật
    invented = any(not re.search(rf"(?<![\d.,]){re.escape(n)}\s*{u}\b", f"{question} {evidence}", re.I)
                   for n, u in _LIMIT_CITED.findall(answer))
    return [f"{q} THỎA điều kiện «{cond}»" for q, th, cond in held if (invented or th in answer) and not excluding(cond)]


def fix_doc_numbers(answer: str, sources_text: str) -> str:
    """"Nghị định 293/2023" trong câu trả lời mà tài liệu chỉ có số hiệu 293 đi với năm 2025: sửa năm cho đúng số hiệu.
    09/12 (S3R2 Điều phối: bước tổng hợp chép sai năm của số hiệu)."""
    known: dict[str, set[str]] = {}
    # 10/12: chỉ số hiệu văn bản thật ("293/2025/NĐ-CP"); trước đây mọi "N/YYYY" (kể cả "tháng 12/2025") đều bị coi là số hiệu
    for n, y in re.findall(r"(?<![\d.,])(\d{1,4})[/-]((?:19|20)\d{2})[/-][A-ZĐ]", sources_text or ""):
        known.setdefault(n, set()).add(y)

    def fix(m: re.Match) -> str:
        n, y = m.group(1), m.group(2)
        ys = known.get(n)
        doc_ctx = m.group(3) or _DOC_KIND_BEFORE.search(answer[max(0, m.start() - 30):m.start()])
        return f"{n}/{next(iter(ys))}{m.group(3) or ''}" if doc_ctx and ys and y not in ys and len(ys) == 1 else m.group(0)

    return re.sub(r"(?<![\d.,/])(\d{1,4})/((?:19|20)\d{2})\b(/[A-ZĐ])?", fix, answer or "")


_DOC_KIND_BEFORE = re.compile(r"(?:Nghị định|Thông tư|Luật|Quyết định|Nghị quyết|Công văn|Văn bản|số hiệu|số)\s*(?:số\s*)?$", re.I)


def case_value_hint(question: str, evidence: str, limit: int = 6) -> str:
    """Trường hợp câu hỏi nêu nguyên văn ("đối với công việc khác") ghép với mức tài liệu ghi cho đúng trường hợp đó.
    09/12 (X20): mô hình gộp "công việc khác" (06 ngày làm việc) vào mức 30 ngày của mục liền trên."""
    flat = re.sub(r"\s+", " ", evidence or "")
    out: list[str] = []
    for ph in re.findall(r"đối với\s+([^,?.;]+?)(?=\s*(?:,|\bvà\b|\blà\b|\?|$))", question or "", re.I):
        ph = ph.strip()
        if len(ph.split()) < 2:
            continue
        m = re.search(r"((?:Không quá|Tối đa|Ít nhất|Tối thiểu)?\s*\d[\d.,]*\s+[^\d;.]{1,25}?)\s+đối với\s+"
                      + re.escape(ph) + r"\s*[.;]", flat, re.I)
        if m:
            out.append(f"«{ph}» → {m.group(1).strip()}")
    if not out:
        return ""
    return "\n\nMỨC THEO ĐÚNG TỪNG TRƯỜNG HỢP CÂU HỎI NÊU (tài liệu ghi riêng, không gộp vào mục khác): " + "; ".join(out[:limit]) + "."


def snap_to_computed(answer: str, computed: set[str] | list[str]) -> str:
    """Số tiền lệch ≤ 0,01 so với kết quả máy tính (cộng các số đã làm tròn: 1.557.692,32) thay bằng đúng số máy tính.
    09/12 (S3R2): số lệch làm tròn bị ghi "Chưa thấy nguồn" dù phép tính đúng."""
    vals = []
    for c in computed or ():
        try:
            vals.append(float(c))
        except (TypeError, ValueError):
            pass
    vals = [v for v in vals if abs(v) >= 1000]
    if not vals:
        return answer

    def fix(m: re.Match) -> str:
        n = float(m.group(0).replace(".", "").replace(",", "."))
        near = [v for v in vals if 0 < abs(n - v) <= max(0.0101, abs(v) * 1e-7)]  # đơn giá làm tròn × 10 giờ lệch tới 0,05
        return fmt(near[0]) if near else m.group(0)

    return re.sub(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+,\d{1,2}(?![\d,])", fix, answer or "")


_LAW_WITH_NO = re.compile(r"((?:Bộ luật|Luật|Nghị định|Thông tư)\s[^\n()\[\]]{3,60}?)\s+((?:19|20)\d{2})\s*\(\s*(?:số\s+)?(\d{1,4})/((?:19|20)\d{2})(/[\wĐđ-]+)?\s*\)")


def fix_law_numbers(answer: str, sources_text: str) -> str:
    """"Luật Giao dịch điện tử 2023 (số 51/2005/QH15)": năm số hiệu lệch năm của luật, tài liệu có đúng một số hiệu
    "<tên luật> số N/2023/…" thì thay bằng số đó. 09/12 (X13 Hỏi nhanh)."""
    flat = re.sub(r"\s+", " ", sources_text or "")

    def fix(m: re.Match) -> str:
        name, year, no_year = m.group(1).strip(), m.group(2), m.group(4)
        if year == no_year:
            return m.group(0)
        core = re.sub(r"^(?:Bộ luật|Luật|Nghị định|Thông tư)\s+", "", name)
        found = {f"{n}/{year}{suf or ''}" for n, suf in re.findall(
            re.escape(core) + r"[^.;]{0,25}?số\s+(\d{1,4})/" + year + r"(/[\wĐđ-]+)?", flat, re.I)}
        if len(found) != 1:
            return m.group(0)
        return m.group(0).replace(f"{m.group(3)}/{no_year}{m.group(5) or ''}", found.pop())

    return _LAW_WITH_NO.sub(fix, answer or "")


def fix_doc_by_value(answer: str, chunks) -> str:
    """"Nghị định 74/2024/NĐ-CP là 5.310.000" trong khi 5.310.000 chỉ có trong tệp của Nghị định 293/2025: sửa số hiệu theo tệp.
    09/12 (S3R3 Hỏi nhanh). Chỉ sửa khi mọi số tiền của câu nằm trong đúng một tệp và câu chỉ nêu một số hiệu."""
    by_src: dict[str, tuple[str, str]] = {}
    for c in chunks or ():
        name, text = by_src.get(c.source_id, (c.source_name or "", ""))
        by_src[c.source_id] = (name, text + "\n" + (c.text or ""))
    out = []
    for sent in re.split(r"((?<=[.!?])[ \t]+|\n+)", answer or ""):  # giữ nguyên dấu cách/xuống dòng giữa các câu
        m = re.search(r"\b(Nghị định|Thông tư|Quyết định)\s+(?:số\s+)?(\d{1,4})/((?:19|20)\d{2})", sent)
        money = {_norm(n) for n in _NUM.findall(sent) if len(_norm(n).split(".")[0]) >= 6}
        if m and money:
            hits = [(name, text) for name, text in by_src.values() if money <= {_norm(n) for n in _NUM.findall(text)}]
            if len(hits) == 1:
                name, text = hits[0]
                own = re.search(r"(?<!\d)(\d{1,4})-((?:19|20)\d{2})-(?:ND|NĐ|TT|QĐ)", name, re.I)
                said = f"{m.group(2)}/{m.group(3)}"
                # văn bản thay thế thường nhắc số hiệu cũ (NĐ 293/2025 nhắc 74/2024) nên không xét nội dung tệp; câu nêu
                # đúng một số hiệu thì mới sửa (câu so sánh hai Nghị định giữ nguyên)
                one_doc = len(re.findall(r"\d{1,4}/(?:19|20)\d{2}", sent)) == 1
                if own and one_doc and f"{own.group(1)}/{own.group(2)}" != said and f"{m.group(2)}-{m.group(3)}" not in name:
                    sent = sent.replace(said, f"{own.group(1)}/{own.group(2)}", 1)
        out.append(sent)
    return "".join(out)


def extra_hints(query: str, evidence: str) -> str:
    """Bốn nhắc thêm 10/12 (Có/Không, nhiều người, mã khác, khoảng giá trị); PRODUCT_EXTRA_HINTS=0 tắt để đo đối chiếu."""
    import os
    if os.getenv("PRODUCT_EXTRA_HINTS", "1").strip() == "0":
        return ""
    return (yes_no_hint(query) + multi_subject_hint(query, evidence) + sibling_code_hint(query, evidence) + range_band_hint(query, evidence)
            + unmet_condition_hint(query, evidence) + deadline_hint(query, evidence) + hypothetical_hint(query)
            + named_item_hint(query, evidence) + checklist_hint(query, evidence) + discrepancy_hint(query) + pack_unit_hint(query, evidence)
            + ambiguous_item_hint(query, evidence) + stock_gap_hint(query, evidence))


def stock_gap_hint(query: str, evidence: str) -> str:
    """Hỏi còn hàng / tồn kho mà tài liệu không có số tồn: không được suy ra "hết hàng" hay "còn hàng".
    15/12 (kiểm toán QA-10, HM-STOCK): catalogue không có số lượng tồn mà câu trả lời khẳng định không có sẵn."""
    if not re.search(r"còn hàng|hết hàng|tồn kho|còn sẵn|có sẵn|đủ hàng|in stock|out of stock", query or "", re.I):
        return ""
    if re.search(r"(?:tồn(?: kho)?|còn lại|số lượng có sẵn|stock)\W{0,3}[^\n|]{0,20}?\d", evidence or "", re.I):
        return ""
    return ("\n\nTÀI LIỆU KHÔNG CÓ SỐ LƯỢNG TỒN KHO: không kết luận còn hàng hay hết hàng. Nói rõ tài liệu chưa có số tồn "
            "và nêu bộ phận phải xác nhận (theo quy trình trong tài liệu, nếu có).")


_ITEM_STOP = {"gia", "bao", "nhieu", "sao", "the", "nao", "mot", "cua", "cho", "toi", "minh", "hoi", "la", "co", "khong", "ban", "mua",
              "theo", "catalogue", "bang", "tien", "don", "ma", "hang", "loai", "san", "pham", "vay", "a", "nhi", "oi", "voi", "va"}


def ambiguous_item_hint(query: str, evidence: str) -> str:
    """Tên hàng người hỏi gọi khớp nhiều mã khác giá ("Giấy A4 70gsm" = G01 69.000 và G02 65.000): nêu đủ hoặc hỏi lại.
    15/12 (kiểm toán QA-11, AMB-Q): mô hình chọn một mã duy nhất và gắn "Đủ bằng chứng"."""
    groups = {label: r for label, r in _code_tables(evidence).items() if re.search(r"đơn giá|giá bán", label, re.I)}
    if not groups or _Q_CODE.search(query or "") and _asked_codes(query, groups):
        return ""
    want = {w for w in _item_words(query) if w not in _ITEM_STOP and not w.isdigit()}
    if len(want) < 2:
        return ""
    hits = {code: v for rows in groups.values() for code, v in rows.items() if want <= _item_words(v[0])}
    if len(hits) < 2 or len({v[2] for v in hits.values()}) < 2:
        return ""
    opts = "; ".join(f"{c} {n} = {p}đ/{u}" for c, (n, u, p) in list(hits.items())[:5])
    return ("\n\nNHIỀU MÃ CÙNG KHỚP TÊN NGƯỜI HỎI GỌI (giá khác nhau): " + opts
            + ". Không tự chọn một mã: nêu đủ các lựa chọn này kèm giá, hoặc hỏi người dùng muốn mã nào.")


# bảng có cột mã ("Mã | Tên và quy cách | ĐVT | Đơn giá (đ)"): gom dòng theo tên cột giá trị cuối để không lẫn giá bán với giá vốn
_CODE_HEAD = re.compile(r"^[ \t|]*Mã\b[^\n]*\|", re.I)
_CODE_ROW = re.compile(r"^[ \t|]*([A-Z]{1,3}\d{1,3})\s*\|\s*([^|\n]+?)\s*\|\s*([^|\d\n]{2,15}?)\s*\|\s*(\d{1,3}(?:\.\d{3})+|\d{4,})\s*\|?\s*$")
_PACK = re.compile(r"(\d[\d.]*)\s+(cây|tờ|ghim|cái|chiếc|quyển|cuộn|viên|gói|tập|lít|kg)\b", re.I)
_Q_CODE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,3}\d{1,3})(?![A-Za-z0-9])")


def _code_tables(evidence: str) -> dict[str, dict[str, tuple[str, str, str]]]:
    """{tên cột giá trị: {mã: (tên, ĐVT, giá trị)}}; tiêu đề giữ qua các đoạn cắt của cùng một bảng."""
    groups: dict[str, dict[str, tuple[str, str, str]]] = {}
    label = ""
    for line in (evidence or "").splitlines():
        if _CODE_HEAD.match(line):
            label = line.strip(" |").split("|")[-1].strip()
            continue
        m = _CODE_ROW.match(line)
        if m and label:
            groups.setdefault(label, {})[m.group(1)] = (m.group(2).strip(), m.group(3).strip(), m.group(4))
        elif line.lstrip().startswith("#"):
            label = ""
    return groups


def _asked_codes(query: str, groups) -> list[str]:
    """Mã người hỏi nêu: viết mã (G01) hoặc gọi tên hàng ("bút bi xanh")."""
    low_q = (query or "").casefold()
    known = {(re.match(r"[A-Z]+", c).group(0), len(c)) for rows in groups.values() for c in rows}
    # chỉ nhận mã cùng họ với mã trong bảng ("A4" là khổ giấy, không phải mã hàng)
    codes = [c for c in dict.fromkeys(_Q_CODE.findall(query or "")) if (re.match(r"[A-Z]+", c).group(0), len(c)) in known]
    for rows in groups.values():
        for code, (name, _u, _v) in rows.items():
            base = name.split(",")[0].strip().casefold()
            if code not in codes and len(base) >= 5 and base in low_q:
                codes.append(code)
    return codes

_ITEM_WORD = re.compile(r"[^\W_]+")


def _item_words(text: str) -> set[str]:
    """Từ của tên hàng, bỏ dấu ("Bút bị xanh" do đọc ảnh vẫn khớp "Bút bi xanh")."""
    import unicodedata
    plain = "".join(c for c in unicodedata.normalize("NFD", (text or "").casefold().replace("đ", "d").replace("×", "x")) if not unicodedata.combining(c))
    return set(_ITEM_WORD.findall(plain))


_QTY_INT = re.compile(r"\d{1,3}(?:\.\d{3})+|\d+")


def _parse_order(query: str, evidence: str) -> tuple[list[tuple[int, str, str, str, int]], list[str]]:
    """(dòng đã ghép bảng giá, dòng có vấn đề). Một dòng mua là "<số lượng> <đơn vị> <tên hàng hoặc mã>".
    15/12 (kiểm toán QA-03/04): "35 ram G01" bị bỏ qua vì tên quá ngắn nên vẫn ra tổng của 2/3 dòng; "-1 ram" đọc thành 1 ram, "0 ram" vẫn tính."""
    rows = {code: v for label, r in _code_tables(evidence).items() if re.search(r"đơn giá|giá bán", label, re.I) for code, v in r.items()}
    sell = {u.casefold() for _n, u, _p in rows.values()}
    if not sell:
        return [], []
    pack = {"cây", "tờ", "ghim", "cái", "chiếc", "quyển", "cuộn", "viên", "gói", "tập", "lít", "kg"}
    units = "|".join(sorted({re.escape(u) for u in sell | pack}, key=len, reverse=True))
    out: list[tuple[int, str, str, str, int]] = []
    problems: list[str] = []
    for line in (query or "").splitlines():
        cell = re.search(rf"(?i)^\W*(?:\d+[.)]\s+)?(.+?)\s*\|\s*(?:[^|\d]*:\s*)?(-\s?)?(\d[\d.,]*)\s+({units})\s*\|?\s*$", line)
        if cell:
            asked = [(cell.group(2), cell.group(3), cell.group(4), cell.group(1))]
        else:
            asked = []
            for part in re.split(r"[,;]\s+|(?<=\D)\.\s+|\s+và\s+(?=-?\d|[A-Z]{1,3}\d)", line):
                if m := re.search(rf"(?i)(?<![\w.,])(-\s?)?(\d[\d.,]*)\s+({units})\s+(\w.{{2,}})$", part.strip()):
                    asked.append(m.groups())
                elif (m := re.search(rf"(?<![\w])([A-Z]{{1,3}}\d{{1,3}})\b[^\d\n-]{{0,20}}?(-\s?)?(\d[\d.,]*)\s+((?i:{units}))\b", part)) and m.group(1) in rows:
                    asked.append((m.group(2), m.group(3), m.group(4), m.group(1)))  # "G01 số lượng -1 ram", "B01: mua 30 cây"
        for neg, qty, unit, name in asked:
            label = f"«{'-' if neg else ''}{qty} {unit} {name.strip(' .;:')}»"
            if unit.casefold() not in sell and not rows:
                continue
            tok = re.sub(r"[^\w]", "", name.split()[0]).upper() if name.split() else ""
            if tok in rows:
                code = tok
            else:
                want = _item_words(name)
                score = lambda cands: sorted(((len(want & (have := _item_words(n))) / len(want), len(want & have) / len(want | have), c)  # noqa: E731
                                              for c, (n, _u, _p) in cands), reverse=True)
                scored = score([(c, v) for c, v in rows.items() if v[1].casefold() == unit.casefold()])
                if not scored or scored[0][0] < .6 or (len(scored) > 1 and scored[1][:2] == scored[0][:2]):
                    other = score(rows.items())
                    if unit.casefold() in pack and other and other[0][0] >= .6:
                        code = other[0][2]  # đúng hàng nhưng gọi theo quy cách ("30 cây bút bi"): kiểm đơn vị ở dưới
                    else:
                        if unit.casefold() in sell:
                            problems.append(f"{label}: không khớp chắc chắn một dòng trong bảng giá")
                        continue
                else:
                    code = scored[0][2]
            n, u, price = rows[code]
            if unit.casefold() != u.casefold():
                problems.append(f"{label}: {code} bán theo {u}, không bán lẻ theo {unit}; cần hỏi lại số {u}")
                continue
            if neg or not _QTY_INT.fullmatch(qty) or int(qty.replace(".", "")) == 0:
                problems.append(f"{label}: số lượng không hợp lệ (phải là số nguyên dương)")
                continue
            out.append((int(qty.replace(".", "")), code, n, u, int(price.replace(".", ""))))
    return out, problems


def order_items(query: str, evidence: str) -> list[tuple[int, str, str, str, int]]:
    """Danh sách mua hàng trong câu hỏi ghép với bảng giá: (số lượng, mã, tên, ĐVT, đơn giá). Rỗng nếu có món không khớp chắc chắn.
    12/12 (ảnh danh sách khách gửi): nhận "30 ram giấy Double A A4" và dòng bảng "Giấy Double A A4 | 30 ram"; ĐVT lấy từ bảng giá."""
    items, problems = _parse_order(query, evidence)
    return [] if problems else items


_ORDER_ASK = re.compile(r"báo giá|thành tiền|tổng tiền|tính tiền|bao nhiêu tiền|hết bao nhiêu|đơn này|đơn hàng này", re.I)


def order_from_documents(query: str, chunks) -> tuple[str, str]:
    """(danh sách mua, tên tệp) khi câu hỏi nhờ báo giá mà danh sách nằm trong một tệp người hỏi được xem; ("", "") nếu không có.
    13/12 (demo): nhân viên nộp Danh_sach_Hoa_Mai, người lập báo giá hỏi từ tệp đó thì máy không tính được và mô hình bịa đơn giá."""
    if not _ORDER_ASK.search(query or ""):
        return "", ""
    prices = "\n".join(c.text or "" for c in chunks if "|" in (c.text or ""))
    own, bad = _parse_order(query, prices)
    if own or bad:
        return "", ""  # câu hỏi đã tự mang danh sách (15/12 QA-02: "34 ram G01, 25 hộp B01" bị nối thêm đơn Hoa Mai)
    units = "|".join(sorted({re.escape(u.casefold()) for r in _code_tables(prices).values() for _n, u, _v in r.values()}, key=len, reverse=True))
    if not units:
        return "", ""
    qty = re.compile(rf"(?i)^\d[\d.]*\s+(?:{units})$")
    docs: dict[str, list] = {}
    for c in chunks:
        docs.setdefault(c.source_id, []).append(c)
    squash = lambda t: re.sub(r"[\W_]+", "", _fold_topic(t))  # noqa: E731
    asked = squash(query)
    found: list[tuple[bool, str, str]] = []
    for parts in docs.values():
        lines: list[str] = []
        for c in sorted(parts, key=lambda c: c.index):
            for line in (c.text or "").splitlines():
                cells = [x.strip() for x in line.strip().strip("|").split("|")]
                at = next((i for i, x in enumerate(cells) if i and qty.match(x)), None)
                if at:
                    lines.append(f"{cells[at - 1]} | {cells[at]}")
        text = "\n".join(dict.fromkeys(lines))
        if len(order_items(text, prices)) >= 2:
            name = parts[0].source_name
            found.append((squash(re.sub(r"\.[^.]+$", "", name)) in asked, name, text))
    named = [f for f in found if f[0]] or found
    # nhiều danh sách khác nhau mà câu hỏi không gọi tên tệp nào: không đoán
    return (named[0][2], named[0][1]) if named and len({f[2] for f in named}) == 1 else ("", "")


def order_price_chunks(query: str, chunks) -> list:
    """Các đoạn bảng giá chứa đủ dòng của danh sách mua trong câu hỏi; rỗng nếu câu hỏi không mang danh sách khớp bảng giá."""
    priced = [c for c in chunks if "|" in (c.text or "")]
    items = order_items(query, "\n".join(c.text for c in priced))
    if len(items) < 2:
        return []
    need = {(code, f"{price:,}".replace(",", ".")) for _q, code, _n, _u, price in items}
    out = []
    for c in priced:
        have = {(code, v[2]) for label, r in _code_tables(c.text).items() if re.search(r"đơn giá|giá bán", label, re.I) for code, v in r.items()} & need
        if have:
            out.append(c)
            need -= have
    return out


def order_total_block(query: str, evidence: str) -> tuple[str, set[str]]:
    """Thành tiền từng dòng và tổng của danh sách mua, do mã tính từ bảng giá (không qua mô hình)."""
    items, problems = _parse_order(query, evidence)
    vnd = lambda v: f"{v:,}".replace(",", ".")  # noqa: E731
    if problems and (items or any("không khớp" not in p for p in problems)):
        # 15/12 (QA-03/04): thiếu một dòng hoặc số lượng sai thì không công bố tổng của cả đơn
        done = "; ".join(f"{q} {u} {c} × {vnd(p)} = {vnd(q * p)}" for q, c, _n, u, p in items)
        return ("\n\n[KIỂM TRA DANH SÁCH MUA BẰNG MÁY]: " + "; ".join(problems)
                + ". KHÔNG tính tổng tiền cho cả đơn khi còn dòng chưa hợp lệ hoặc chưa khớp bảng giá; nêu rõ dòng nào cần người hỏi xác nhận lại."
                + (f" Các dòng đã khớp bảng giá: {done}." if done else "")), {str(v) for q, _c, _n, _u, p in items for v in (q * p, p)}
    if len(items) < 2:
        return "", set()
    total = sum(q * p for q, _c, _n, _u, p in items)
    lines = [f"- tien_{c} = {q} {u} × {vnd(p)} ({n}) = {vnd(q * p)} (raw: {q * p})" for q, c, n, u, p in items]
    lines.append("- tong_tien_hang = " + " + ".join(f"tien_{c}" for _q, c, *_ in items) + f" = {vnd(total)} (raw: {total})")
    block = ("\n\n[KẾT QUẢ TÍNH TOÁN & MÔ PHỎNG ĐÃ XÁC THỰC BẰNG MÁY TÍNH — DÙNG ĐÚNG CÁC SỐ NÀY, KHÔNG TỰ NHẨM LẠI]:\n" + "\n".join(lines)
             + "\n(Trình bày bảng có cột: tên hàng, số lượng, đơn vị bán, đơn giá, thành tiền; chép nguyên số ở trên. Không chia cho số ghi trong quy cách.)"
             + comparison_hint(f"tổng tiền hàng {vnd(total)} đồng", evidence, limit=4))
    return block, {str(v) for q, _c, _n, _u, p in items for v in (q * p, p)} | {str(total)}



def pack_unit_hint(query: str, evidence: str) -> str:
    """12/12 (demo O02): "20 hộp bút bi xanh" với dòng "Bút bi xanh, 20 cây | Hộp | 84.000" — tác tử Điều phối lấy
    84.000 ÷ 20 làm giá một hộp. Nhắc giá trị là của MỘT đơn vị ở cột đơn vị tính, không chia cho số trong quy cách.
    Thêm: bảng chỉ có một phần các mã được hỏi (giá vốn OQ_08 thiếu B01, K03) thì không tự điền số cho mã thiếu."""
    groups = _code_tables(evidence)
    if not groups or not query:
        return ""
    asked = _asked_codes(query, groups)
    if not asked:
        return ""
    lines, gaps = [], []
    for label, rows in groups.items():
        for code in asked:
            if code in rows:
                name, unit, value = rows[code]
                pk = _PACK.search(name)
                if pk and pk.group(2).casefold() != unit.casefold():
                    lines.append(f"- {code} {name} — {label}: {value} cho 1 {unit} (1 {unit} = {pk.group(1)} {pk.group(2)}).")
        have = [c for c in asked if c in rows]
        miss = [c for c in asked if c not in rows]
        if have and miss and len(asked) >= 2:
            gaps.append(f"- Bảng «{label}» trong EVIDENCE có {', '.join(have)} nhưng KHÔNG có {', '.join(miss)}.")
    out = ""
    if lines:
        out += ("\n\nĐƠN VỊ BÁN (bảng giá): giá trị là của MỘT đơn vị ở cột đơn vị tính. Số lượng khách đặt theo đơn vị đó nhân thẳng "
                "với giá trị; KHÔNG chia cho số lượng ghi trong quy cách.\n" + "\n".join(dict.fromkeys(lines)))
    if gaps:
        out += ("\n\nBẢNG THIẾU MÃ:\n" + "\n".join(gaps) + "\nKhông tự điền hay ước lượng số cho mã thiếu. Phép tính cần đủ các mã "
                "(tổng, giá vốn, biên lãi) thì nói rõ chưa đủ dữ liệu cho mã thiếu (status PARTIAL).")
    return out


_ASK_CERTAIN = re.compile(r"(?:chắc chắn|dựa vào|chỉ (?:cần|với|dựa)|đã đủ để)[^?]{0,80}(?:được không|không\s*\?|chưa\s*\?)", re.I)
_ALIAS = {"gpa": "trung bình chung tích lũy", "điểm tích lũy": "trung bình chung tích lũy", "xong học phần": "hoàn thành các học phần"}


def checklist_hint(query: str, evidence: str) -> str:
    """10/12 (HV22): "GPA 3,25, đã xong học phần; kết luận chắc chắn tốt nghiệp được không?" — mô hình lấy nhầm ngưỡng 5.5 điểm
    ĐATN làm điều kiện GPA. Chép danh sách điều kiện "đủ các điều kiện sau" và chỉ ra điều kiện câu hỏi chưa nêu."""
    ask = _ASK_CERTAIN.search(query or "")
    if not ask or not evidence:
        return ""
    q = (query or "")[:ask.start()].casefold()  # chỉ phần dữ kiện người hỏi nêu, không lấy phần câu hỏi ("tốt nghiệp tháng 12")
    for k, v in _ALIAS.items():
        if k in q:
            q += " " + v
    words = re.findall(r"\w+", q)
    phrases = [v for k, v in _ALIAS.items() if k in q] + [" ".join(words[i:i + 3]) for i in range(len(words) - 2)]
    body = re.sub(r"(?m)^\[src_[^\]]*\]\s*", "", evidence)
    best: list[str] = []
    for m in _COND_HEAD.finditer(body):
        tail = body[m.end(): m.end() + 1400]
        tail = re.split(r"\n\s*(?:\d+\.\s+[A-ZĐÀ-Ỹ]|[a-zđ]\.\s+[A-ZĐÀ-Ỹ])", tail)[0]
        items = [" ".join(x.split()).strip(" ;.") for x in re.split(r"\n\s*[-•+]\s+|;\s*-\s*", tail)[1:] if len(x.split()) >= 3]
        items = [x[:160] for x in items[:8]]
        if len(items) > len(best):
            best = items
    if len(best) < 3:
        return ""
    said = []
    for ph in phrases:  # mỗi dữ kiện người hỏi nêu ứng với điều kiện đầu tiên chứa nguyên cụm đó
        hit = next((x for x in best if ph in x.casefold()), None)
        if hit and hit not in said:
            said.append(hit)
    rest = [x for x in best if x not in said]
    if not rest:
        return ""
    return ("\n\nDANH SÁCH ĐIỀU KIỆN TRONG TÀI LIỆU (máy đã lọc):\n" + "\n".join(f"- {x}" for x in best)
            + "\nCâu hỏi chỉ nêu thông tin cho: " + ("; ".join(said) if said else "không điều kiện nào")
            + ". Các điều kiện còn lại CHƯA biết → trả lời «Chưa thể kết luận chắc chắn», liệt kê các điều kiện còn phải kiểm. "
            "Không tự gán số của điều kiện này cho điều kiện khác.")


_DISCREPANCY = re.compile(r"\bnhưng\b[^.?]{0,60}\b(?:vẫn|lại)\s+(?:báo|ghi|hiện|hiển thị|thông báo)", re.I)


def discrepancy_hint(query: str) -> str:
    """10/12 (HV19): "có biên lai nhưng MyDTU vẫn báo nợ" — hai thông tin trái nhau thì không khẳng định, nêu bước đối chiếu."""
    if not _DISCREPANCY.search(query or ""):
        return ""
    return ("\n\nTHÔNG TIN TRÁI NHAU (giấy tờ của người hỏi ≠ hệ thống): chưa thể khẳng định theo một phía; nêu rõ bước cần làm "
            "là đối chiếu/tra soát với đơn vị phụ trách (theo EVIDENCE nếu có), rồi mới kết luận.")


_HYPO = re.compile(r"\b(?:tạm tính|giả sử|giả định|nếu (?:tính|tạm|chỉ tính|cộng))\b", re.I)
_ASK_ACTUAL = re.compile(r"(?:có phải|phải không|đúng không|là)\s[^?]{0,40}\b(?:số|mức|khoản)\s+(?:phải|cần|thực)\s*(?:nộp|đóng|trả)|"
                         r"\b(?:trên|ở|theo)\s+(?:MyDTU|hệ thống|cổng|hóa đơn)", re.I)


def hypothetical_hint(query: str) -> str:
    """10/12 (HV32): người hỏi tự tạm tính rồi hỏi "có phải số phải nộp trên MyDTU không"; mô hình đáp "Có"."""
    if not (_HYPO.search(query or "") and _ASK_ACTUAL.search(query or "")):
        return ""
    return ("\n\nSỐ TẠM TÍNH ≠ SỐ PHẢI NỘP: con số tính theo giả định của người hỏi KHÔNG phải là số phải nộp/ghi trên hệ thống, "
            "trừ khi EVIDENCE nói rõ. Trả lời phần đó bằng «Không phải» (hoặc «Không thể khẳng định»), nêu mức ghi trong tài liệu nếu có.")


_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,6}\b")


def named_item_hint(query: str, evidence: str) -> str:
    """10/12 (HV17): hỏi "có MOS Word và Excel" mà đoạn tài liệu ghi "MOS (ít nhất 3 kỹ năng: Word, Excel, Powerpoint)";
    mô hình bỏ qua dòng MOS. Chép nguyên câu tài liệu nhắc đúng chứng chỉ/tên viết tắt câu hỏi nêu."""
    if not evidence or _ROW_CODE.search(query or "") or not re.search(r"\bcó\s+(?:chứng chỉ\s+|bằng\s+)?[A-Z]{2,}", query or "") \
            or not re.search(r"đủ (?:căn cứ|điều kiện)|được miễn|có được|có đủ", query or "", re.I):
        return ""  # chỉ câu "em có X … có đủ/được miễn …?" để không đổi lời nhắc của câu hỏi khác
    names = [n for n in dict.fromkeys(_ACRONYM.findall(query or "")) if not re.fullmatch(r"K\d+|[IVX]+|GPA|CNTT", n)]
    if not names:
        return ""
    body = re.sub(r"(?m)^\[src_[^\]]*\]\s*", "", evidence)
    segs = [" ".join(x.split()) for x in re.split(r"\n\s*[-•+]\s+|;\s*|\n\s*\n", body)]
    picked = []
    for n in names[:3]:
        hit = next((x for x in segs if re.search(rf"\b{re.escape(n)}\b", x) and len(x) <= 260 and x not in picked), None)
        if hit:
            picked.append(hit)
    if not picked:
        return ""
    return ("\n\nĐIỀU KIỆN RIÊNG CHO THỨ NGƯỜI HỎI CÓ (máy đã lọc từ EVIDENCE):\n" + "\n".join(f"- «{x}»" for x in picked)
            + "\nĐối chiếu ĐÚNG điều kiện này với điều người hỏi nêu (đủ/thiếu gì). Câu trả lời PHẢI có câu dạng: "
            + f"«{names[0]}: tài liệu yêu cầu <chép điều kiện>; người hỏi có <…> nên <đủ/thiếu …>.»")


_DATE_ANY = re.compile(r"\b\d{1,2}/\d{1,2}(?:/(?:19|20)\d{2})?\b")
_ASK_DEADLINE = re.compile(r"\b(?:mốc|hạn|thời hạn|deadline|trước ngày|khi nào|lúc nào)\b", re.I)


def deadline_hint(query: str, evidence: str) -> str:
    """10/12 (HV20): một câu tài liệu chứa hai mốc của hai bên ("sinh viên nộp … trước 20/11, Phòng tổng hợp chuyển … trước
    25/11"); mô hình 4B chỉ giữ mốc đầu. Câu hỏi về mốc/hạn: chép nguyên câu có ≥ 2 ngày, khớp chủ đề câu hỏi, đòi nêu đủ."""
    if not _ASK_DEADLINE.search(query or "") or not evidence:
        return ""
    kw = _keywords(query) - {"mốc", "hạn", "nào", "ngày", "nộp", "giúp", "phân", "biệt", "trước", "khi", "lúc", "thời"}
    body = re.sub(r"(?m)^\[src_[^\]]*\]\s*", "", evidence)
    segs = [" ".join(x.split()) for x in re.split(r"\n\s*[-•+]\s+|\n\s*\n", body)]
    picked = []
    for seg in segs:
        dates = set(_DATE_ANY.findall(seg))
        if len(dates) >= 2 and len(seg) <= 320 and len(_keywords(seg) & kw) >= 2 and seg not in picked:
            picked.append(seg)
    if not picked:
        return ""
    lines = "\n".join(f"- «{x}»" for x in picked[:4])
    return ("\n\nCÁC CÂU CÓ NHIỀU MỐC (máy đã lọc từ EVIDENCE):\n" + lines +
            "\nMỗi câu trên có nhiều mốc của nhiều bên: nêu ĐỦ từng mốc, mỗi mốc kèm ai làm (sinh viên/đơn vị nào) và ngày.")


# 10/12 (HV15): câu hỏi nói người hỏi CHƯA đạt một điều kiện; tài liệu liệt kê điều kiện đó trong danh sách "đủ các điều kiện sau"
# và có ngoại lệ "… vẫn được …": máy chỉ ra cả hai để mô hình tách việc được làm với việc chưa đủ điều kiện.
_UNMET = re.compile(r"\b(?:chưa|không)\s+(?:đạt|có|đủ|hoàn thành|nộp)\s+([^,.?;:]{3,50}?)(?=\s*(?:[,.?;:]|\bthì\b|\bnhưng\b|\bvà\b|\bmà\b|$))", re.I)
_COND_HEAD = re.compile(r"(?:đủ|đáp ứng)\s+(?:các|những)?\s*điều kiện sau", re.I)
_SECTION = re.compile(r"^\d+\.\s+[A-ZĐÀ-Ỹ]{2}")
_FILLER = {"đủ", "các", "theo", "quy", "định", "yêu", "cầu", "về", "của", "đầu", "ra", "điều", "kiện", "khác", "em", "tôi", "mình"}


def _keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text.casefold()) if len(w) > 1 and w not in _FILLER}


def unmet_condition_hint(query: str, evidence: str) -> str:
    wants = [(m.group(0).strip(), _keywords(m.group(1))) for m in _UNMET.finditer(query or "")]
    wants = [(said, kw) for said, kw in wants if len(kw) >= 2]
    if not wants or not evidence:
        return ""
    segs = [" ".join(x.split()) for x in re.split(r"\n\s*[-•+]\s+|\n\s*\n", evidence) if x.strip()]
    out: list[str] = []
    for said, kw in wants:
        head, need, allow = "", None, []
        for seg in segs:
            if _SECTION.match(seg):
                head = ""
            if _COND_HEAD.search(seg):
                head = seg[:160].rstrip(" :")
                continue
            words = _keywords(seg)
            if head and need is None and kw <= words:
                need = (head, seg[:160])
            elif "vẫn được" in seg.casefold() and len(kw & words) * 3 >= 2 * len(kw):
                allow.append(seg[:280])
        if need:
            item = f"câu hỏi nêu «{said}»; tài liệu ghi «{need[1]}» là điều kiện của «{need[0]}» → điều kiện đó CHƯA thỏa"
            if allow:
                item += "; ngoại lệ tài liệu cho phép: «" + allow[0] + "»"
            out.append(item)
    if not out:
        return ""
    return ("\n\nĐIỀU KIỆN NGƯỜI HỎI CHƯA ĐẠT (máy đã đối chiếu): " + " | ".join(out[:2])
            + ". Trả lời tách riêng từng việc được hỏi: việc nào ngoại lệ cho phép thì nói được; việc nào cần điều kiện chưa thỏa thì nói chưa đủ điều kiện."
            + (" Câu trả lời PHẢI có hai câu dạng: «Được <việc ngoại lệ cho phép> …» và «Chưa đủ điều kiện <việc cần điều kiện đó> …»; "
               "không mở đầu bằng «Có» chung cho cả hai việc." if any("ngoại lệ" in o for o in out) else ""))


# 10/12 (HV30, HV36): câu hỏi so hai dòng bảng theo mã ("mã 102 và mã 102(CMU)"): máy tra đúng hai dòng và tính sẵn hiệu số.
_ROW_CODE = re.compile(r"\bmã(?:\s+(?:chuyên\s+)?ngành)?\s+(\d{2,4}(?:\s?\([A-Za-z0-9]{1,6}\))?)", re.I)
_CONFUSABLE = str.maketrans({"I": "J", "l": "J", "1": "J", "|": "J", "O": "0", "o": "0"})


def _row_cells(line: str) -> list[tuple[str, str]]:
    return [(k.strip(), v.strip()) for k, v in (c.split(":", 1) for c in line.split("|") if ":" in c)]


def _find_code_row(code: str, lines: list[str]) -> tuple[str, bool] | None:
    """Dòng bảng có một ô đúng bằng mã; không có thì chấp nhận lỗi đọc chữ trong phần ngoặc (VJJ ↔ VJI)."""
    norm = code.replace(" ", "")
    for fuzzy in (False, True):
        for ln in lines:
            for _, v in _row_cells(ln):
                cell = v.replace(" ", "")
                if cell == norm or (fuzzy and _code_suffix_close(norm, cell)):
                    return ln, fuzzy
    return None


def _code_suffix_close(code: str, cell: str) -> bool:
    """Mã có phần ngoặc so gần đúng với ô đọc từ ảnh scan: cùng phần số, phần chữ (bỏ ngoặc/ký tự rác) lệch ≤ 1 ký tự sau khi
    quy chữ dễ nhầm. 10/12 (HV26 trên máy chủ): "102(VJJ)" được đọc thành "102(VI])"."""
    if "(" not in code:
        return False
    head = code[:code.index("(")]
    m = re.match(rf"{re.escape(head)}(?!\d)(.*)$", cell)
    if not m:
        return False
    a = re.sub(r"[^A-Z0-9]", "", code[len(head):].upper()).translate(_CONFUSABLE)
    b = re.sub(r"[^A-Z0-9]", "", m.group(1).upper()).translate(_CONFUSABLE)
    if not a or not b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= (1 if len(a) >= 3 else 0)
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 2 and any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


_CODE_TOKEN = re.compile(r"(?<![\d.,/])\d{2,4}(?:\s?\([A-Za-z0-9]{1,6}\))?(?![\d/(]|[.,]\d)")


def _rows_by_code(query: str, pipe_lines: list[tuple[str, str]]) -> list[str]:
    """Dòng bảng có ô "Mã …" đúng bằng một mã câu hỏi nêu (kể cả mã liệt kê tiếp sau "mã 102, 102(VJJ)…").
    Chỉ chạy khi câu hỏi thật sự nói "mã N"; mã có phần ngoặc không thấy nguyên văn thì chấp nhận lỗi đọc chữ (VJJ ↔ VJI)."""
    if not _ROW_CODE.search(query or "") or not pipe_lines:
        return []
    wanted = list(dict.fromkeys(t.replace(" ", "") for t in _CODE_TOKEN.findall(query)))
    out: list[str] = []
    for code in wanted:
        hit = [fmt for line, fmt in pipe_lines
               if any("mã" in k.casefold() and v.replace(" ", "") == code for k, v in _row_cells(line))]
        if not hit and "(" in code:
            fuzzy = _find_code_row(code, [line for line, _ in pipe_lines])
            hit = [fmt for line, fmt in pipe_lines if fuzzy and line == fuzzy[0]]
        out += hit
    return list(dict.fromkeys(out))


def anchor_code_rows(answer: str, query: str, chunks) -> tuple[str, dict[str, str]]:
    """Câu trả lời trích số của dòng bảng "mã N" mà ghi nguồn là đoạn khác (đoạn tiêu đề trang trước): đổi sang đoạn chứa dòng.
    10/12 (HV25): đúng 1.035.000/16.560.000 của mã 102 (tr. 3) nhưng nút nguồn mở tr. 2. Trả (câu trả lời, {mã cũ: mã mới})."""
    if not _ROW_CODE.search(query or "") or not answer:
        return answer, {}
    row_of: dict[str, set[str]] = {}  # chunk_id -> số tiền của các dòng đúng mã trong đoạn
    for c in chunks:
        lines = [(ln, ln) for ln in (c.text or "").splitlines() if _PIPE_ROW.search(ln)]
        for row in _rows_by_code(query, lines):
            row_of.setdefault(c.chunk_id, set()).update(re.sub(r"[.,]", "", n) for n in re.findall(r"\d{1,3}(?:[.,]\d{3})+", row))
    if not row_of:
        return answer, {}
    swaps: dict[str, str] = {}
    out = []
    for line in answer.splitlines():
        nums = {re.sub(r"[.,]", "", n) for n in re.findall(r"\d{1,3}(?:[.,]\d{3})+", line)}
        target = next((cid for cid, vals in row_of.items() if nums and nums <= vals), None)
        if target:
            def _swap(m):
                if m.group(1) in row_of:
                    return m.group(0)
                swaps[m.group(1)] = target
                return m.group(0).replace(m.group(1), target)
            line = re.sub(r"\[?(src_[0-9a-f]+_c\d+)\]?", _swap, line)
        out.append(line)
    text = "\n".join(out)
    if swaps:  # dòng "Nguồn: …" cuối: bỏ đoạn đã bị thay hết, thêm đoạn đúng
        still = set(re.findall(r"src_[0-9a-f]+_c\d+", re.sub(r"(?m)^Nguồn:.*$", "", text)))
        text = re.sub(r"(?m)^Nguồn:.*$", lambda m: "Nguồn: " + ", ".join(f"[{c}]" for c in dict.fromkeys(
            [c for c in re.findall(r"src_[0-9a-f]+_c\d+", m.group(0)) if c in still] + sorted(set(swaps.values())))), text)
    return text, swaps


def backfill_code_rows(answer: str, query: str, chunks) -> str:
    """Câu hỏi nêu "mã N" mà câu trả lời không có mức tiền của dòng bảng mã đó (chỉ có hiệu số, hoặc bỏ vế hỏi mức theo bảng):
    nối dòng máy đã tra kèm mã đoạn. 10/12 (HV30: chỉ "chênh 1.040.000"; HV34: bỏ hẳn mức 17.600.000)."""
    if not _ROW_CODE.search(query or "") or not answer:
        return answer
    have = {re.sub(r"[.,]", "", n) for n in re.findall(r"\d{1,3}(?:[.,]\d{3})+", answer)}
    add = []
    for code in dict.fromkeys(m.group(1).replace(" ", "") for m in _ROW_CODE.finditer(query)):
        for c in chunks:
            lines = [ln for ln in (c.text or "").splitlines() if ln.count("|") >= 2]
            found = _find_code_row(code, lines) if lines else None
            if not found:
                continue
            cells = [(k, v) for k, v in _row_cells(found[0]) if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", v)]
            if cells and re.sub(r"[.,]", "", cells[-1][1]) not in have:
                add.append(f"- Mã {code}: " + "; ".join(f"{k} {v}" for k, v in cells) + f" [{c.chunk_id}]")
            break
    if not add:
        return answer
    tail = re.search(r"(?m)^Nguồn:.*$", answer)
    block = "\n\nDòng bảng máy đã tra:\n" + "\n".join(add)
    if not tail:
        return answer.rstrip() + block
    ids = list(dict.fromkeys(re.findall(r"src_[0-9a-f]+_c\d+", tail.group(0)) + re.findall(r"src_[0-9a-f]+_c\d+", block)))
    return answer[:tail.start()].rstrip() + block + "\n\nNguồn: " + ", ".join(f"[{i}]" for i in ids) + answer[tail.end():]


def row_compare_hint(query: str, evidence: str) -> str:
    codes = list(dict.fromkeys(m.group(1).replace(" ", "") for m in _ROW_CODE.finditer(query or "")))
    if len(codes) < 2:
        return ""
    lines = [ln for ln in (evidence or "").splitlines() if ln.count("|") >= 2]
    found = [(c, _find_code_row(c, lines)) for c in codes[:2]]
    if any(r is None for _, r in found):
        return ""
    vals = []
    for code, (ln, fuzzy) in found:
        nums = {k: v for k, v in _row_cells(ln) if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", v)}
        vals.append((code, fuzzy, nums))
    parts = []
    for code, fuzzy, nums in vals:
        note = " (tài liệu in mã gần giống, do đọc chữ từ bản scan)" if fuzzy else ""
        parts.append(f"mã {code}{note}: " + "; ".join(f"{k} {v}" for k, v in nums.items()))
    diffs = []
    for k in vals[0][2]:
        if k in vals[1][2]:
            a, b = (int(re.sub(r"\D", "", vals[i][2][k])) for i in (0, 1))
            d = abs(a - b)
            who = "bằng nhau" if not d else f"mã {vals[0][0] if a > b else vals[1][0]} cao hơn"
            diffs.append(f"{k}: chênh {format(d, ',').replace(',', '.')} ({who})")
    if not diffs:
        return ""
    # 10/12 (HV30): mô hình chỉ ghi hiệu số, bỏ giá trị từng dòng: đưa sẵn câu mẫu có đủ hai giá trị
    last = list(vals[0][2])[-1] if vals[0][2] else ""
    sample = (f" Câu trả lời PHẢI có câu dạng: «Mã {vals[0][0]}: {vals[0][2].get(last, '')} đồng; mã {vals[1][0]}: "
              f"{vals[1][2].get(last, '')} đồng; chênh …»." if last and last in vals[1][2] else "")
    return ("\n\nHAI DÒNG BẢNG ĐÃ TRA BẰNG MÁY (nêu giá trị của từng dòng rồi hiệu số; không lấy dòng khác): "
            + " | ".join(parts) + ". Hiệu số: " + "; ".join(diffs) + "." + sample)


# 10/12 (HV34): câu hỏi hỏi năm học A–B và nêu một ngày; ngày đó trong tài liệu thuộc năm học khác → nói rõ, không xác nhận.
_SCHOOL_YEAR = re.compile(r"(?:năm học|NĂM HỌC)\s*(\d{4})\s*[–\-]\s*(\d{4})")
_QUERY_YEAR_RANGE = re.compile(r"\b(20\d{2})\s*[–\-]\s*(20\d{2})\b")
_FULL_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


def school_year_hint(query: str, evidence: str) -> str:
    q = query or ""
    asked = _QUERY_YEAR_RANGE.search(q)
    dates = _FULL_DATE.findall(q)
    if not asked or not dates or not evidence:
        return ""
    want = (asked.group(1), asked.group(2))
    out = []
    for d, m, y in dates:
        # 10/12 (HV34): văn bản scan ghi ngày bằng chữ "hết ngày 25 tháng 02 năm 2026"
        for hit in re.finditer(rf"\b0?{int(d)}/0?{int(m)}/{y}\b|\b0?{int(d)}\s+tháng\s+0?{int(m)}\s+năm\s+{y}\b", evidence):
            years = _SCHOOL_YEAR.findall(evidence[max(0, hit.start() - 1500): hit.start()])
            if years and years[-1] != want:
                out.append(f"ngày {d}/{m}/{y} trong tài liệu thuộc năm học {years[-1][0]}–{years[-1][1]}")
                break
    if not out:
        return ""
    return ("\n\nNĂM HỌC KHÔNG KHỚP (máy đã đối chiếu): câu hỏi hỏi năm học " + f"{want[0]}–{want[1]}, nhưng " + "; ".join(out)
            + ". Trả lời rõ: không phải hạn của năm học được hỏi, nêu năm học thật của ngày đó. Câu trả lời PHẢI có câu dạng: "
            + f"«Tài liệu chưa có hạn cho năm học {want[0]}–{want[1]}.»")
