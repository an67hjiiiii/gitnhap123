"""Thư, đơn cá nhân của trang Soạn thảo AI (15/12): CV + tin tuyển dụng → thư ứng tuyển, đơn xin thực tập.

Vì sao cần riêng: luồng chung coi mọi tài liệu như nhau nên lấy YÊU CẦU của công ty viết thành KINH NGHIỆM của người viết
("em đã viết RESTful API" trong khi CV không có) mà vẫn báo "Đủ căn cứ". Ở đây mỗi tài liệu có vai: hồ sơ người viết hay
bên nhận. Câu nói về người viết chỉ được tính là có căn cứ khi hồ sơ (hoặc chính người dùng) có nói.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

from app.core.types import SourceChunk

PERSONAL_TEMPLATES = frozenset({"application", "petition"})
PROFILE, TARGET = "profile", "target"

_PROFILE_CUES = re.compile(
    r"học vấn|kinh nghiệm làm việc|mục tiêu nghề nghiệp|sở thích|chứng chỉ|kỹ năng|người tham chiếu|danh hiệu|hoạt động|gpa|sinh viên năm|"
    r"\beducation\b|work experience|\bobjective\b|\bskills\b|\breferences\b|\bcertifications?\b|\bhobbies\b|curriculum vitae|\bresume\b|sơ yếu lý lịch", re.I)
_TARGET_CUES = re.compile(
    r"tuyển dụng|tuyển\s+(?:thực tập|nhân viên)|mô tả công việc|yêu cầu(?: ứng viên| công việc)?\s*:?$|quyền lợi|cách (?:thức )?ứng tuyển|ứng viên|hạn nộp|"
    r"job description|requirements?|responsibilities|benefits|we are (?:looking|hiring)|about us|về chúng tôi|giới thiệu công ty|thành lập|"
    r"khách hàng|đối tác|tầm nhìn|sứ mệnh|công ty (?:tnhh|cổ phần|cp)", re.I | re.M)
_PROFILE_NAME = re.compile(r"(?:^|[\W_])(?:cv|resume|so ?yeu|ly ?lich|ho ?so ?ca ?nhan|topcv)(?:[\W_]|$)", re.I)
_TARGET_NAME = re.compile(r"tuyen ?dung|(?:^|[\W_])(?:jd|job|recruit\w*|hiring|intern\w*|company|cong ?ty|gioi ?thieu)(?:[\W_]|$)", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){8,10}(?!\d)")


def fold(text: str) -> str:
    """Bỏ dấu, chữ thường, chỉ còn chữ và số: so khớp tên người, tên công ty giữa các bản có dấu và không dấu."""
    plain = unicodedata.normalize("NFD", (text or "").casefold().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9+#]+", "".join(c for c in plain if not unicodedata.combining(c))))


def source_roles(chunks: list[SourceChunk]) -> dict[str, str]:
    """source_id → "profile" (CV, hồ sơ người viết) hoặc "target" (bên nhận và mọi tài liệu còn lại)."""
    texts: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for c in chunks:
        texts.setdefault(c.source_id, []).append(c.text)
        names[c.source_id] = c.source_name
    roles = {}
    for sid, parts in texts.items():
        body, name = "\n".join(parts), fold(names[sid])
        me = len({m.casefold() for m in _PROFILE_CUES.findall(body)}) + (4 if _PROFILE_NAME.search(name) else 0)
        them = len({m.casefold() for m in _TARGET_CUES.findall(body)}) + (4 if _TARGET_NAME.search(name) else 0)
        # CV có email, điện thoại ở ngay đầu
        me += 1 if _EMAIL.search(body[:900]) and _PHONE.search(body[:900]) else 0
        roles[sid] = PROFILE if me >= 2 and me > them else TARGET
    return roles


def role_text(chunks: list[SourceChunk], roles: dict[str, str], role: str) -> str:
    return "\n\n".join(c.text for c in sorted(chunks, key=lambda c: (c.source_id, c.index)) if roles.get(c.source_id) == role)


_S = {"type": "string"}
FACTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"person": {"type": "object", "properties": {k: _S for k in ("name", "birthday", "school", "major", "class_year", "student_id", "city")},
                              "required": ["name", "birthday", "school", "major", "class_year", "student_id", "city"], "additionalProperties": False},
                   "target": {"type": "object", "properties": {k: _S for k in ("company", "position", "recipient", "contact_person", "deadline", "submit_to", "email_subject")},
                              "required": ["company", "position", "recipient", "contact_person", "deadline", "submit_to", "email_subject"], "additionalProperties": False}},
    "required": ["person", "target"], "additionalProperties": False,
}
FACTS_SYSTEM = (
    "Bạn trích thông tin, không suy đoán. PERSON lấy từ HỒ SƠ NGƯỜI VIẾT, TARGET lấy từ TÀI LIỆU BÊN NHẬN hoặc YÊU CẦU. "
    "Chép đúng chữ trong tài liệu; không có thì để chuỗi rỗng \"\". "
    "name: họ tên người viết. class_year: năm học (ví dụ \"năm 4\"). city: tỉnh, thành phố nơi người viết ở. company: tên đầy đủ của công ty, cơ quan nhận. position: tên vị trí tuyển, ngắn gọn, không kèm đợt tuyển. "
    "recipient: phòng ban nhận hồ sơ. contact_person: người liên hệ của bên nhận. deadline: hạn nộp. submit_to: email hoặc địa chỉ nhận hồ sơ. email_subject: cách đặt tiêu đề email được yêu cầu."
)


_GENERIC = frozenset("truong dai hoc cao dang hoc vien university college institute of school the".split())


def _known(value: str, source: str) -> bool:
    """Giá trị mô hình trích phải có thật trong tài liệu; cho phép đổi thứ tự họ tên ("Chung, Kieu Duc" ↔ "Kieu Duc Chung")."""
    v, s = fold(value), fold(source)
    if not v:
        return False
    if f" {v} " in f" {s} ":
        return True
    # "Đại học Duy Tân" ↔ "Duy Tan University": tên riêng phải có thật, chữ "đại học" chỉ là bản dịch
    if set(v.split()) & _GENERIC and (own := " ".join(w for w in v.split() if w not in _GENERIC)) and f" {own} " in f" {s} ":
        return True
    words = v.split()
    return len(words) >= 2 and not re.search(r"\d", v) and any(set(words) <= set(fold(line).split()) for line in source.splitlines())


_POSITION = re.compile(r"(?im)\b(?:tuyển(?: dụng)?|vị trí(?: tuyển dụng)?\s*:|hiring|position\s*:)\s*((?:thực tập sinh|nhân viên|chuyên viên|lập trình viên|kỹ sư|trợ lý|cộng tác viên|trưởng|intern|junior|senior)\b[^\n–—|:;,.]{2,70})")
_ACRONYM = frozenset("IT QA QC AI HR BA UI UX PR SEO TTS CNTT SQL R&D".split())


def soft_case(text: str) -> str:
    """Chữ in hoa toàn bộ trên tin tuyển dụng thành chữ thường dùng trong câu, giữ từ viết tắt."""
    return " ".join(w if w in _ACRONYM else w.lower() for w in text.split()) if text.isupper() else text


def clean_facts(raw: dict[str, Any] | None, profile: str, target: str, request: str) -> dict[str, dict[str, str]]:
    """Chỉ giữ giá trị có trong tài liệu hoặc trong lời người dùng. Email, điện thoại lấy bằng mã, không hỏi mô hình."""
    raw = raw or {}
    out: dict[str, dict[str, str]] = {"person": {}, "target": {}}
    for part, source in (("person", f"{profile}\n{request}"), ("target", f"{target}\n{request}")):
        for k, v in (raw.get(part) or {}).items():
            v = re.sub(r"\s+", " ", str(v or "")).strip(" .,;:-–•")
            if v and len(v) <= 160 and _known(v, source):
                out[part][k] = v
    if m := _EMAIL.search(profile):
        out["person"]["email"] = m.group(0)
    if m := _PHONE.search(profile):
        out["person"]["phone"] = re.sub(r"\s+", " ", m.group(0))
    if m := re.search(r'(?i)(?:tiêu đề|subject)[^\n“”"]{0,30}[“"]([^“”"\n]{3,80})[”"]', target):
        out["target"]["email_subject"] = m.group(1).strip()
    if not out["target"].get("position") and (m := _POSITION.search(target)):
        out["target"]["position"] = m.group(1).strip()
    if out["target"].get("position"):
        out["target"]["position"] = soft_case(out["target"]["position"])
    # tên viết kiểu "Chung, Kieu Duc"
    if "," in out["person"].get("name", ""):
        last, first = [x.strip() for x in out["person"]["name"].split(",", 1)]
        out["person"]["name"] = f"{first} {last}".strip()
    return out


MATCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"items": {"type": "array", "maxItems": 9, "items": {
        "type": "object",
        "properties": {"need": _S, "has": {"type": "string", "enum": ["yes", "no", "unknown"]}, "proof": _S},
        "required": ["need", "has", "proof"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}
MATCH_SYSTEM = (
    "Bạn đối chiếu YÊU CẦU ỨNG VIÊN của bên nhận với HỒ SƠ của người viết. Với mỗi yêu cầu (tối đa 9, gồm cả kỹ năng, bằng cấp, ngoại ngữ, số ngày làm): "
    "need = chép ngắn gọn yêu cầu; has = \"yes\" nếu hồ sơ nói rõ là có, \"no\" nếu hồ sơ cho thấy chưa đạt, \"unknown\" nếu hồ sơ không nhắc tới; "
    "proof = chép nguyên văn dòng trong HỒ SƠ chứng minh, không có thì \"\". Không suy đoán, không lấy chữ của bên nhận làm proof. Không liệt kê quyền lợi, cách nộp hồ sơ."
)
_LEVEL = re.compile(r"\b(toeic|ielts|toefl|gpa|jlpt|điểm)\b\D{0,20}(\d+(?:[.,]\d+)?)", re.I)


def clean_match(raw: dict[str, Any] | None, profile: str, target: str) -> list[dict[str, str]]:
    """Kết quả đối chiếu đã kiểm: proof phải là chữ của hồ sơ; điểm số thấp hơn mức yêu cầu thì là chưa đạt dù mô hình nói đạt."""
    me, them, out, seen = set(fold(profile).split()), set(fold(target).split()), [], set()
    for item in (raw or {}).get("items") or []:
        need, proof, has = (str(item.get(k) or "").strip(" .;-•*") for k in ("need", "proof", "has"))
        nw, pw = fold(need).split(), fold(proof).split()
        if not nw or fold(need) in seen or sum(w in them for w in nw) < .6 * len(nw):
            continue
        seen.add(fold(need))
        if has == "yes" and (not pw or sum(w in me for w in pw) < .8 * len(pw)):
            has, proof = "unknown", ""
        for name, level in _LEVEL.findall(need):
            mine = next((float(v.replace(",", ".")) for n, v in _LEVEL.findall(profile) if n.casefold() == name.casefold()), None)
            if mine is not None:
                has = "yes" if mine >= float(level.replace(",", ".")) else "no"
                proof = next((ln.strip() for ln in profile.splitlines() if name.casefold() in ln.casefold()), proof)
        if has not in ("yes", "no") or (has == "no" and not pw and not proof):
            has, proof = "unknown", ""  # "chưa đạt" mà không chỉ ra được dòng nào thì chỉ là hồ sơ chưa nhắc tới
        out.append({"need": need[:200], "has": has, "proof": proof[:240]})
    return out


# ---- Người viết nhận vơ điều chỉ có ở tài liệu bên nhận
_NOT_TERM = frozenset("cv gpa em toi quy".split())
_HAVE_SKILL = re.compile(r"(?i)\bmy (?:\w+ )?(?:skills?|experience|knowledge|background)\b|(?<!học )(?<!học hỏi )(?:kỹ năng|kinh nghiệm|kiến thức)\b")
_TERM = re.compile(r"(?<![\w.])(?:[A-Z][\w+#]*(?:[./][A-Za-z][\w+#]*)*|[a-z]+[A-Z]\w*)")
_SELF = re.compile(r"(?i)\b(?:em|tôi|i|my)\b")
_WISH = re.compile(
    r"(?i)\bmong\b|\bmuốn\b|nguyện vọng|hy vọng|đóng góp|góp (?:phần|sức)|học hỏi|được học|được tham gia|được góp|sẽ|sẵn sàng|xin (?:được|phép|ứng|vào|trân|chân|cam|gửi)|ứng tuyển|"
    r"tìm hiểu|yêu cầu|quý công ty (?:cần|đang|tuyển)|tin tuyển|biết (?:đến|tới)|vị trí|chưa|\b(?:hope|wish|would like|look forward|eager|apply|applying|learn|your (?:company|team)|position|role|keen|interest(?:ed)?|contribute|opportunity|excited|motivated)\b")
_THEIRS = re.compile(r"(?i)^\W*(?:(?:hiện|theo em (?:được )?biết|em (?:được )?biết|được biết)\W+)?(?:quý (?:công ty|trường|cơ quan|đơn vị|anh|vị)|công ty|(?:your|the) (?:company|team)|[\w ]{2,40}(?:'s|’s) )")


def borrowed_terms(sentence: str, profile: str, target: str, given: str = "") -> list[str]:
    """Tên công nghệ, chứng chỉ trong câu tự nói về mình mà hồ sơ không có, chỉ bên nhận có."""
    if not _SELF.search(sentence):
        return []
    me, them = f" {fold(profile)} {fold(given)} ", f" {fold(target)} "
    claims, theirs = [], False
    for p in re.split(r"[,;]|\bđể\b|\bso that\b|\bto\b", sentence):
        theirs = bool(_THEIRS.search(p)) or (theirs and not _SELF.search(p))  # "Quý công ty làm A, theo mô hình B": vế sau vẫn nói về bên nhận
        # vế mong muốn/học hỏi không phải lời khẳng định đã có, trừ khi nói "đóng góp kỹ năng React của em"
        if not theirs and (not _WISH.search(p) or _HAVE_SKILL.search(p)):
            claims.append(p)
    return list(dict.fromkeys(t for t in _TERM.findall(" ".join(claims)) if t.isascii() and fold(t) not in _NOT_TERM and len(fold(t)) >= 2
                              and fold(t).replace(" ", "") not in me.replace(" ", "") and f" {fold(t)} " in them))


def terms_covered(sentence: str, chunks: list[Any]) -> str | None:
    """Câu gom nhiều dòng của hồ sơ ("React, Spring Boot và MySQL cho dự án A, B"): từ ba tên riêng trở lên, tên nào và số nào cũng có trong hồ sơ
    thì trỏ về đoạn chứa nhiều tên nhất. Dùng khi mô hình đối chiếu bỏ sót, nhất là thư tiếng Anh viết từ hồ sơ tiếng Việt."""
    squash = {c.chunk_id: fold(c.text).replace(" ", "") for c in chunks}
    every = "".join(squash.values())
    terms = {fold(t).replace(" ", "").rstrip("s") for t in _TERM.findall(sentence.strip().partition(" ")[2]) if fold(t) not in _NOT_TERM and len(fold(t)) >= 2}
    if len(terms) < 3 or not all(t in every for t in terms) or set(re.findall(r"\d+", sentence)) - set(re.findall(r"\d+", " ".join(c.text for c in chunks))):
        return None
    return max(squash, key=lambda i: sum(t in squash[i] for t in terms))


_PETITION_KIND = re.compile(
    r"(?i)\b(?:đơn|giấy)\s+((?:xin|đề nghị|đăng ký|khiếu nại|xác nhận|cam kết|trình bày|yêu cầu|tường trình)\s+[^,.;:\n]{2,70}|xin\b)")
_KIND_STOP = re.compile(r"(?i)\s+(?:\d|ngày|trong|gửi|dựa|theo|cho (?:em|tôi|mình)|từ ngày|vì|của em|của tôi|tại|ở|để|kèm|trên|tới|đến|giúp|với|bằng|và)\b.*$")


def is_job(template_id: str, instruction: str) -> bool:
    return template_id == "application" or bool(re.search(r"(?i)thực tập|xin việc|ứng tuyển|tuyển dụng|\bintern", instruction or ""))


_PLAIN_PETITION = [
    {"title": "Nội dung xin", "guidance": "Một đến hai câu: xin việc gì, trong thời gian nào, theo đúng lời người dùng."},
    {"title": "Lý do", "guidance": "Hai đến ba câu: lý do theo lời người dùng; có tài liệu quy định thì nêu điều kiện, quy định liên quan. Nghỉ phép thì nói việc bàn giao nếu người dùng có nêu."},
    {"title": "Cam kết và cảm ơn", "guidance": "Hai câu: cam kết đúng với việc xin, chịu trách nhiệm về thông tin trong đơn; mong được xem xét và cảm ơn."},
]


def default_sections(template: dict[str, Any], instruction: str) -> list[dict[str, str]]:
    """Dàn ý của thư, đơn là thể thức cố định, không để mô hình tự chia."""
    return _PLAIN_PETITION if template["id"] == "petition" and not is_job("petition", instruction) else template["sections"]


def petition_title(instruction: str, facts: dict[str, dict[str, str]] | None = None) -> str:
    """Tên đơn theo đúng việc người dùng nhờ: không để mô hình tự đặt (từng ra "Đơn xin thực tập tại Công ty ABC")."""
    if m := _PETITION_KIND.search(instruction or ""):
        kind = _KIND_STOP.sub("", m.group(1)).strip()
        if len(kind.split()) >= 2:
            return f"Đơn {kind[0].lower()}{kind[1:]}"
    about = f"{instruction} {(facts or {}).get('target', {}).get('position', '')}".casefold()
    if "thực tập" in about or "intern" in about:
        return "Đơn xin thực tập"
    if re.search(r"xin việc|ứng tuyển|tuyển dụng", about):
        return "Đơn xin việc"
    return "Đơn đề nghị"


def application_title(facts: dict[str, dict[str, str]], lang: str = "vi", instruction: str = "", template_id: str = "application") -> str:
    position = facts.get("target", {}).get("position", "")
    if lang == "en":
        return f"Application for {position}" if position and position.isascii() and not re.search(r"(?i)thuc tap", position) else \
            "Internship Application" if re.search(r"(?i)thực tập|intern", f"{position} {instruction}") else "Job Application" if is_job(template_id, instruction) else "Letter of Request"
    position = position[:1].lower() + position[1:] if position[1:2].islower() else position
    return f"Thư ứng tuyển vị trí {position}" if position else "Thư ứng tuyển"


def recipient_of(target: dict[str, str]) -> str:
    """"Phòng Nhân sự, Công ty TNHH Phần mềm Sông Hàn"."""
    dept, company = target.get("recipient", ""), nice_case(target.get("company", ""))
    if dept and company and fold(company) in fold(dept):
        return dept
    return ", ".join(x for x in (dept, company) if x)


def nice_case(name: str) -> str:
    """Tên công ty viết hoa toàn bộ trên đầu tin: đổi về kiểu viết trong thư, giữ TNHH, CP, MTV."""
    if not name or not name.isupper():
        return name
    words = name.split()
    out = [w if w in {"TNHH", "CP", "MTV", "JSC", "LLC", "FPT", "IT", "VN", "XNK", "TM", "DV"} or (w.isascii() and len(w) <= 3 and not re.search(r"[AEIOUY]", w)) else w.capitalize() for w in words]
    text = " ".join(out)
    return re.sub(r"\b(Ty|Phần|Mềm|Trách|Nhiệm|Hữu|Hạn|Thương|Mại|Dịch|Vụ|Học|Tư)\b", lambda m: m.group(0).lower() if m.start() and text[m.start() - 1] == " " and m.group(0) in {"Ty", "Mềm", "Nhiệm", "Hữu", "Hạn", "Mại", "Vụ"} else m.group(0), text)


def pronoun_of(instruction: str, profile: str, chosen: str = "") -> str:
    """"Em" cho sinh viên, "Tôi" cho người đi làm; người dùng chọn thì theo người dùng."""
    if fold(chosen) in {"em", "toi"}:
        return "em" if fold(chosen) == "em" else "tôi"
    if re.search(r"(?i)\bem\b", instruction):
        return "em"
    return "em" if re.search(r"(?i)sinh viên|học sinh|\bstudent\b|\bintern\b", profile) else "tôi"


# ---- Viết và kiểm từng câu
def fit_by_role(chunks: list[SourceChunk], roles: dict[str, str], budget: int, rank) -> list[SourceChunk]:
    """Đưa TRỌN hồ sơ và tin tuyển dụng cho mô hình khi vừa khung; tài liệu bên nhận quá dài thì lấy các đoạn liên quan nhất."""
    order = sorted(chunks, key=lambda c: (roles.get(c.source_id) != PROFILE, c.source_id, c.index))
    size = lambda c: len(c.text) + 60  # noqa: E731
    if sum(map(size, order)) <= budget:
        return order
    kept, used = [], 0
    for c in (c for c in order if roles.get(c.source_id) == PROFILE):
        if used + size(c) > budget * .55:
            break
        kept.append(c)
        used += size(c)
    rest = [c for c in order if roles.get(c.source_id) != PROFILE]
    chosen = []
    for c in rank(rest):
        if used + size(c) <= budget:
            chosen.append(c)
            used += size(c)
    return kept + sorted(chosen, key=lambda c: (c.source_id, c.index))


def labelled_block(chunks: list[SourceChunk], roles: dict[str, str]) -> str:
    me = [c.text for c in chunks if roles.get(c.source_id) == PROFILE]
    them = [c.text for c in chunks if roles.get(c.source_id) != PROFILE]
    return "\n\n".join(x for x in (
        "HỒ SƠ CỦA NGƯỜI VIẾT (chỉ những điều ở phần này là của người viết):\n" + "\n".join(me) if me else "",
        "TÀI LIỆU CỦA BÊN NHẬN (yêu cầu, giới thiệu, quy định; KHÔNG phải kinh nghiệm hay kỹ năng của người viết):\n" + "\n".join(them) if them else "") if x)


def match_block(match: list[dict[str, str]]) -> str:
    yes = [f"- {m['need']} ← hồ sơ ghi: {m['proof']}" for m in match if m["has"] == "yes"]
    no = [f"- {m['need']}" for m in match if m["has"] != "yes"]
    return "\n".join(x for x in (
        "ĐIỂM NGƯỜI VIẾT ĐÁP ỨNG (ưu tiên nêu):\n" + "\n".join(yes) if yes else "",
        "HỒ SƠ CHƯA CÓ HOẶC CHƯA ĐẠT (không nhắc tới trong thư, không hứa, không nói là đã có):\n" + "\n".join(no) if no else "") if x)


_THANKS = re.compile(r"(?i)cảm ơn|trân trọng|kính (?:mong|chúc|đề nghị)|\bmong\b[^.]{0,60}(?:xem xét|chấp thuận|phê duyệt|tạo điều kiện|giải quyết|đồng ý|phản hồi)|\b(?:thank|sincerely|regards)\b|cam (?:kết|đoan)")


_ATTACHED = re.compile(r"(?i)\b(?:attached|enclosed)\b|đính kèm|gửi kèm|kèm theo")


def is_courtesy(sentence: str) -> bool:
    return bool(_THANKS.search(sentence) or _ATTACHED.search(sentence))


def no_vietnamese(text: str) -> bool:
    return not re.search(r"[À-ỹĐđ]", text)


def sentence_kind(sentence: str) -> str:
    """"wish": lời chào, lời cảm ơn, nguyện vọng của người viết: không có gì để đối chiếu."""
    if re.search(r"\d", sentence):
        return "fact"
    if (_THANKS.search(sentence) or _ATTACHED.search(sentence)) and len(sentence.split()) <= 40:
        return "wish"
    return "wish" if _SELF.search(sentence) and _WISH.search(sentence) and not re.search(
        r"(?i)đã (?!xin|nêu|gửi|dành|xem)|từng |(?<!tích lũy )(?<!học hỏi )(?<!thêm )kinh nghiệm|(?<!phát triển )(?<!rèn luyện )(?<!trau dồi )(?<!nâng cao )(?<!hoàn thiện )(?<!thêm )(?<!các )kỹ năng|thành thạo|tốt nghiệp|sinh viên|\bhave\b|\bexperience\b|\bskills\b", sentence) else "fact"


# chữ thường gặp của văn thư, không mang sự việc mới
_FORMAL = frozenset(("thong bao cong van don thu email nay nham ve viec cua cac nhung toan bo the nhan vien cong ty chung toi quy khach hang doi tac anh chi ban vi trong duoc "
                     "cho va hoac la se co khong den tu voi tai vao ngay thang nam luc theo dung de neu thi khi nguoi minh em xin kinh gui moi nghi tran cam on chan thanh mong su duoc the hay "
                     "the a an to of and in on my i you your we our is are would be will that this it with at by from as if can could may please dear time consideration request "
                     "requesting writing am not any so me or ask asking would like additional regarding about let know need needed best possible which am"
                     "noi dung thoi gian dia diem thanh phan ap chinh thuc thong tin lai duoi day sau nhu cung dong ngoai ra lam ho so mot hai cam ket phep vay do ly muc dich").split())
_ASKING = re.compile(r"(?i)vui lòng|xin lỗi|kính mời|trân trọng|\bmong\b|đề nghị|\bchúc\b|thông cảm|cảm ơn|cam kết|chịu trách nhiệm|\b(?:please|thank|sorry|apologi[sz]e|hope|look forward|regards)\b")
_NEW_CLAIM = re.compile(r"(?i)\b(?:do|nhờ|nguyên nhân|quy định|chủ đề|bắt buộc|yêu cầu|nhu cầu|chuyên|lĩnh vực|nổi tiếng|nổi bật|hàng đầu|uy tín|thành thạo|kinh nghiệm|dự án|experience|known|renowned|leading|has|have|because|due to)\b")


_CAPS_OK = frozenset(("quy ban giam doc phong nha truong cong ty thay co anh chi em toi ong ba thu hai tu nam sau bay chu nhat tet duong am lich viet cv email i english vietnamese vietnam internet "
                      "monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december mr ms mrs dr sir madam "
                      "don thu thong bao bien quyet dinh hoi dong bo phan nhan su").split())


def said_kind(sentence: str, said: str) -> str:
    """Không có tài liệu: câu chỉ được nói lại lời người dùng hoặc là câu lịch sự. Nêu số lạ, nguyên nhân, quy định, chủ đề mới thì là "none"."""
    sentence = re.sub(r"…+|\.{4,}", " ", sentence)
    # người dùng gõ có dấu thì so cả dấu: "đảm bảo" không phải "đám cưới"
    norm = fold if no_vietnamese(said) else lambda t: " ".join(re.findall(r"\w+", t.casefold().replace("_", " ")))
    known, words = set(norm(said).split()), norm(sentence).split()
    if not words:
        return "user"
    this_year = {str(datetime.now().year), str(datetime.now().year + 1)}
    if {n.lstrip("0") for n in re.findall(r"\d+", sentence)} - {n.lstrip("0") for n in re.findall(r"\d+", said)} - this_year:  # kể cả "17h"
        return "none"
    told = set(fold(said).split())  # tên riêng giữa câu mà người dùng chưa nói ("Nguyễn Văn A", "Đại học X", "React") là tự đặt
    if any(w[0].isupper() and fold(w) and not set(fold(w).split()) <= told | _CAPS_OK for w in re.findall(r"(?<=[\w,;:] )[^\W\d_][\w.]*", sentence)):
        return "none"
    if no_vietnamese(sentence) and not no_vietnamese(said):  # nhờ bằng tiếng Việt, viết tiếng Anh: chỉ so được con số
        return "user"
    new = [w for w in words if w not in known and fold(w) not in _FORMAL and not w.isdigit()]
    asking = bool(_ASKING.search(sentence))
    claims = [m.group(0) for m in _NEW_CLAIM.finditer(sentence) if f" {norm(m.group(0))} " not in f" {norm(said)} "]
    if re.search(r"(?i)\bxong\b|\brồi\b|hoàn thành", said):
        known |= {norm(w) for w in ("hoàn", "thành", "xong")}
    done = re.search(r"(?i)(?<!như )\bđã (?:được |bị )?(\w+)", sentence)  # "đã khắc phục": việc đã làm mà người dùng chưa nói
    if done and norm(done.group(1)) not in known and not _THANKS.search(sentence):
        return "none"
    run = f" {norm(said)} "
    quoted = any(f" {' '.join(words[i:i + 3])} " in run for i in range(len(words) - 2))  # câu dựng quanh đúng cụm chữ của người dùng
    if len(new) > (.15 if claims else .6 if quoted else .5 if asking else .34) * len(words):
        return "none"
    return "wish" if asking or len([w for w in words if w in known]) < 3 else "user"


def trim_to_said(text: str, said: str) -> str:
    """Câu đúng ở vế đầu rồi mới thêm thắt ("Máy cũ chạy chậm, ảnh hưởng hiệu suất"): cắt phần thêm, giữ vế đúng."""
    def one(m: re.Match) -> str:
        s = m.group(0)
        if said_kind(s, said) != "none":
            return s
        cuts = sorted([i for i, c in enumerate(s) if c == "," and s[i + 1:i + 2] == " "]
                      + [x.start() for x in re.finditer(r"(?i) (?:để đảm bảo|để đáp ứng|nhằm|giúp) ", s)])
        for i in reversed(cuts):
            head = s[:i].strip(" -*•")
            if len(head.split()) >= 4 and said_kind(head, said) != "none" and not re.match(r"(?i)(?:nếu|khi|để|do|vì|tuy|mặc dù|nhằm|với|theo|trong|trước|sau|tại|qua|if|when|as|because|to|during|after|in)\b", head):
                return s[:i] + "."
        if cuts and (tail := s[cuts[0] + 1:].strip()) and re.match(r"(?i)\s*(?:với|nhờ|bằng|là một)\b", s) and len(tail.split()) >= 5 and said_kind(tail, said) != "none":  # "Với kinh nghiệm …, tôi mong …": giữ vế sau
            return re.match(r"\s*", s).group(0) + tail[:1].upper() + tail[1:]
        return s
    known = set(re.findall(r"\d{4}", said)) | {str(datetime.now().year), str(datetime.now().year + 1)}
    text = re.sub(r"(?i)(tháng \d{1,2}) năm (\d\.?\d{3})\b|\b(\d{1,2}/\d{1,2})/(\d{4})\b",  # năm mô hình tự thêm: bỏ năm, giữ ngày
                  lambda m: m.group(0) if (m.group(2) or m.group(4)).replace(".", "") in known else m.group(1) or m.group(3), text)
    return re.sub(r"[^.!?\n]+(?:\.(?=\d)[^.!?\n]+)*[.!?]?", one, text)


def with_accents(name: str, text: str) -> str:
    """Hồ sơ có hai bản: lấy cách viết tên có dấu ("Kieu Duc Chung" thành "Kiều Đức Chung")."""
    if not name.strip() or not no_vietnamese(name):
        return name
    n = len(name.split())
    for line in text.splitlines():
        words = line.split()
        for i in range(len(words) - n + 1):
            got = " ".join(words[i:i + n]).strip(" ,.;:|")
            if not no_vietnamese(got) and fold(got) == fold(name):
                return got.title() if got.isupper() else got
    return name


def is_self_claim(sentence: str) -> bool:
    """Câu khẳng định về bản thân (đã làm, biết, có), khác với mong muốn hoặc câu nói về bên nhận."""
    return bool(_SELF.search(sentence)) and any(
        re.search(r"(?i)\b(?:đã|từng|thành thạo|nắm vững|nắm|có (?:kinh nghiệm|kỹ năng|khả năng|nền tảng|kiến thức)|kinh nghiệm|biết (?:dùng|sử dụng)|have|worked|built|developed|experienced?)\b", p)
        and not re.search(r"(?i)mong|hy vọng|học hỏi|được biết|biết (?:đến|tới)|đọc|hope|would like|learned that", p) for p in re.split(r"[,;]", sentence))


def best_quote(sentence: str, text: str, limit: int = 260) -> str:
    """Dòng trong đoạn gốc gần với câu nhất, để người đọc thấy ngay căn cứ; khác ngôn ngữ thì lấy phần đầu đoạn."""
    need = {w: 1 for w in fold(sentence).split() if len(w) > 1}
    # con số, chữ viết tắt, tên riêng chỉ đúng dòng hơn chữ thường: "TOEIC 800" phải trỏ về dòng có TOEIC
    for w in re.findall(r"(?<!^)(?<![.!?] )\b[A-ZĐ][\w+#.]*|\d[\d.,]*", sentence):
        need.update({f: 5 if re.search(r"\d|^[A-Z]{2,}", w) else 3 for f in fold(w).split()})
    lines = [ln.strip() for ln in re.split(r"\n+", re.sub(r"^\[Trang \d+\]\s*", "", text)) if len(ln.strip()) > 3]
    if not lines:
        return text.strip()[:limit]
    score = [sum(need.get(w, 0) for w in set(fold(ln).split())) / (1 + .02 * len(ln.split())) for ln in lines]
    top = max(range(len(lines)), key=score.__getitem__)
    if score[top] < 1.5:
        return " ".join(lines)[:limit]
    out = lines[top]
    for k in range(top + 1, len(lines)):  # câu gốc bị ngắt dòng trong PDF: nối thêm phần sau
        if len(out) >= 110 or len(out) + len(lines[k]) > limit or out.endswith((".", ":")) or lines[k][:1] in "•-*":
            break
        out += " " + lines[k]
    return out[:limit]


def fix_pronoun(text: str, pronoun: str) -> str:
    if pronoun == "em":
        return re.sub(r"\b([Tt])ôi\b", lambda m: "Em" if m[1] == "T" else "em", text)
    return re.sub(r"(?<!anh )(?<!chị )(?<!trẻ )\b([Ee])m\b", lambda m: "Tôi" if m[1] == "E" else "tôi", text)


def drop_sentences(content: str, bad: list[str]) -> str:
    """Bỏ đúng câu không có căn cứ; câu đứng đầu còn lại không mở bằng "Em cũng", "Ngoài ra"."""
    out = content
    for s in bad:
        out = out.replace(s, "", 1)
    out = re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", out)).strip()
    out = re.sub(r"(?i)\A(?:ngoài ra|bên cạnh đó|đồng thời|đặc biệt|additionally|moreover|furthermore)\s*,\s*", "", out)
    out = re.sub(r"\A(Em|Tôi) cũng\b", r"\1", out)
    return out[:1].upper() + out[1:]


_FILE_TALK = re.compile(r"(?im)(^|(?<=[.!?] ))(?:theo|trong|dựa (?:trên|vào)) (?:hồ sơ|cv|sơ yếu lý lịch)(?: (?:của (?:em|tôi|mình)|cá nhân))?\s*,\s*(\w)")


def natural(text: str) -> str:
    """Người viết thư về chính mình thì không nói "Theo hồ sơ, em là…"."""
    return _FILE_TALK.sub(lambda m: m.group(1) + m.group(2).upper(), text)


_TIME_CLAIM = re.compile(r"(?i)\b(?:từ|bắt đầu|start(?:ing)?|from|available|có thể (?:đi làm|làm việc|thực tập|bắt đầu))\b")


def must_drop(sentence: str, known: str) -> bool:
    """Câu không dò được căn cứ mà lại khẳng định về bản thân, nêu con số lạ hoặc hứa thời gian: bỏ, không để lọt vào hồ sơ gửi đi."""
    have = set(re.findall(r"\d+", known))
    return is_self_claim(sentence) or any(n not in have for n in re.findall(r"\d+", sentence)) \
        or bool(re.search(r"(?i)\bnăm (?:nhất|hai|ba|tư|cuối|\d)\b|\b(?:first|second|third|fourth|final)[- ]year\b", sentence)) \
        or (bool(_SELF.search(sentence)) and bool(_TIME_CLAIM.search(sentence)) and bool(re.search(r"\d|tháng|tuần|week|month|january|february|march|april|may|june|july|august|september|october|november|december", sentence, re.I)))


def intro_sentence(details: dict[str, str], pronoun: str, lang: str) -> str:
    name, study = details.get("signer", "").strip(), details.get("study", "").strip()
    if not name:
        return ""
    if lang == "en":
        return f"My name is {name}." + (f" My background is in {study.replace(', ', ' at ', 1)}." if study.isascii() and study else "")
    me = pronoun[:1].upper() + pronoun[1:]
    return f"{me} là {name}" + (f", {study[:1].lower()}{study[1:]}" if study else "") + "."


def fallback_paragraph(index: int, total: int, details: dict[str, str], pronoun: str, lang: str, petition: bool) -> str:
    """Đoạn mở và đoạn kết tối thiểu, chỉ dùng thông tin đã có, khi bản mô hình viết không câu nào dùng được."""
    position = details.get("position", "").strip()
    me = pronoun[:1].upper() + pronoun[1:]
    if index == 0:
        if lang == "en":
            return "I am writing to apply for this position at your company."
        return f"{me} xin ứng tuyển vị trí {position} tại Quý công ty." if position else f"{me} xin gửi {'đơn' if petition else 'thư'} này tới Quý vị."
    if index == total - 1:
        if lang == "en":
            return "Please find my CV attached. I would welcome the opportunity to discuss my application in an interview. Thank you for your time and consideration."
        if petition:
            return f"{me} cam kết chấp hành nội quy và chịu trách nhiệm về thông tin trong đơn. Kính mong được xem xét. {me} xin chân thành cảm ơn."
        return f"{me} xin gửi kèm CV và mong có cơ hội trao đổi với Quý công ty trong một buổi phỏng vấn. {me} xin chân thành cảm ơn."
    return ""


def plain_request(instruction: str, pronoun: str) -> str:
    """Câu xin tối thiểu, lấy thẳng lời người dùng, khi bản mô hình viết không câu nào dùng được."""
    m = re.search(r"(?i)\b(xin|đề nghị|đăng ký|khiếu nại|xác nhận)\b[^.,;\n]{3,200}", instruction or "")
    return f"{pronoun[:1].upper()}{pronoun[1:]} làm đơn này để {m.group(0)[0].lower()}{m.group(0)[1:].strip()}." if m else ""


_IN_ENGLISH = re.compile(r"(?i)\b(?:bằng|sang|viết|soạn|thư|đơn|email|mail|bài|bản này)\s+(?:bằng\s+)?tiếng anh\b|\bin english\b")


def language_of(instruction: str) -> str:
    """Viết tiếng Anh khi người dùng nhờ rõ, hoặc khi chính lời nhờ là tiếng Anh. "CV tiếng Anh" không phải lời nhờ viết tiếng Anh."""
    text = re.sub(r"(?i)\b(?:cv|hồ sơ|tệp|file|tài liệu)\s+(?:bằng\s+)?tiếng anh", "", instruction or "")
    words = re.findall(r"[a-z]+", text.casefold())
    return "en" if _IN_ENGLISH.search(text) or (text.isascii() and len(set(words) & {"the", "a", "for", "my", "write", "letter", "please", "to", "this", "and", "based", "on"}) >= 3) else "vi"
