from __future__ import annotations

import csv
import hashlib
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

from app.ingestion.page_stats import PageProbe, page_findings
from app.retrieval.text import normalize_text


DOCUMENT_INGESTION_VERSION = "s2-document-ingestion-v1"
MAX_DOCUMENT_BYTES = 20_000_000  # 21/11: nâng từ 2 MB theo yêu cầu chủ dự án; giới hạn giải nén Office giữ 40 MB
SUPPORTED_TEXT_EXTENSIONS = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".sql": "text/plain",  # lược đồ CSDL: giao diện Studio cho phép chọn .sql
    ".csv": "text/csv",  # bảng dữ liệu CSV: hỗ trợ tải trực tiếp vào kho tài liệu
}
SUPPORTED_DOCUMENT_EXTENSIONS = {
    **SUPPORTED_TEXT_EXTENSIONS,
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# Word/Excel là tệp zip chứa XML: chặn tệp nén bom bằng giới hạn số lượng mục và tổng byte giải nén thực tế.
MAX_OFFICE_UNZIPPED_BYTES = 40_000_000
MAX_OFFICE_ZIP_ENTRIES = 2000


class DocumentTypeError(ValueError):
    """Raised when a document is outside the bounded local ingestion scope."""


@dataclass(frozen=True)
class ExtractedDocument:
    source_name: str
    text: str
    source_type: str
    source_format: str
    byte_size: int
    source_hash: str
    provenance: dict[str, Any]


def extract_document(
    data: bytes | str,
    source_name: str,
    *,
    origin: str = "upload",
    content_type: str | None = None,
) -> ExtractedDocument:
    """Extract UTF-8 TXT/MD or selectable text from a PDF.

    The PDF boundary deliberately uses text extraction only.  Scanned-image
    PDFs fail explicitly; OCR is outside the Sprint 2 contract.
    """

    clean_name = str(source_name or "").strip()
    if not clean_name:
        raise ValueError("source_name must not be empty")
    suffix = Path(clean_name).suffix.casefold()
    source_type = SUPPORTED_DOCUMENT_EXTENSIONS.get(suffix)
    if source_type is None:
        supported = ", ".join(sorted(SUPPORTED_DOCUMENT_EXTENSIONS))
        raise DocumentTypeError(
            f"unsupported document type {suffix or '<none>'}; supported: {supported}"
        )

    if suffix == ".pdf":
        if not isinstance(data, bytes):
            raise TypeError("PDF document data must be bytes")
        byte_size = len(data)
        _assert_size(byte_size)
        raw_text, page_count, page_unit, page_notes = _extract_pdf_text(data)
    elif suffix in (".docx", ".xlsx"):
        if not isinstance(data, bytes):
            raise TypeError("Office document data must be bytes")
        byte_size = len(data)
        _assert_size(byte_size)
        raw_text = _extract_docx_text(data) if suffix == ".docx" else _extract_xlsx_text(data)
    elif suffix == ".csv":
        if isinstance(data, bytes):
            byte_size = len(data)
            _assert_size(byte_size)
            try:
                decoded = data.decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise UnicodeError("document must be valid UTF-8") from exc
        elif isinstance(data, str):
            decoded = data.lstrip("\ufeff")
            byte_size = len(data.encode("utf-8"))
            _assert_size(byte_size)
        else:
            raise TypeError("document data must be bytes or text")
        raw_text = _extract_csv_text(decoded)
    elif isinstance(data, bytes):
        byte_size = len(data)
        _assert_size(byte_size)
        try:
            raw_text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnicodeError("document must be valid UTF-8") from exc
    elif isinstance(data, str):
        raw_text = data
        byte_size = len(data.encode("utf-8"))
        _assert_size(byte_size)
    else:
        raise TypeError("document data must be bytes or text")

    text = normalize_text(raw_text)
    if not text:
        raise ValueError("text must not be empty")

    source_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    provenance: dict[str, Any] = {
        "ingestion_version": DOCUMENT_INGESTION_VERSION,
        "source_type": source_type,
        "source_format": suffix.lstrip("."),
        "source_hash": source_hash,
        "byte_size": byte_size,
        "origin": str(origin or "upload").strip() or "upload",
    }
    if isinstance(content_type, str) and content_type.strip():
        provenance["declared_content_type"] = content_type.strip().lower()
    if suffix == ".pdf":
        provenance.update({"page_count": page_count, "page_unit": page_unit, "parser": "pypdf-text-v2-tables", **page_notes})
    elif suffix in (".docx", ".xlsx"):
        provenance["parser"] = f"stdlib-ooxml-{suffix.lstrip('.')}-v1"
    elif suffix == ".csv":
        provenance["parser"] = "stdlib-csv-v1"

    return ExtractedDocument(
        source_name=clean_name,
        text=text,
        source_type=source_type,
        source_format=suffix.lstrip("."),
        byte_size=byte_size,
        source_hash=source_hash,
        provenance=provenance,
    )


def _assert_size(byte_size: int) -> None:
    if byte_size > MAX_DOCUMENT_BYTES:
        raise ValueError(f"document exceeds the {MAX_DOCUMENT_BYTES}-byte size limit")


_GLUED_BULLET_RE = re.compile(r"(?<=[\.\!\?\)\:;])-\s+(?=[A-ZÀ-Ỹ0-9])")


def _clean_glued_bullets(text: str) -> str:
    """Tách các mục danh sách bị dính liền vào cuối câu trước (vd. '...nguyên lương.- Cộng thâm niên:')."""
    return _GLUED_BULLET_RE.sub("\n- ", text)


def _extract_pdf_text(data: bytes) -> tuple[str, int, str, dict[str, list[int]]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - environment-specific
        raise DocumentTypeError("PDF text extraction requires pypdf") from exc

    try:
        reader = PdfReader(BytesIO(data), strict=False)
        raw_pages: list[tuple[str, bool]] = []
        measured: list[tuple[str, PageProbe]] = []
        for page in reader.pages:
            probe = PageProbe(page)
            txt = _clean_glued_bullets(page.extract_text(visitor_operand_before=probe) or "").strip()
            measured.append((txt, probe))
            is_landscape = False
            try:
                mb = page.mediabox
                is_landscape = float(mb.width) > float(mb.height)
            except Exception:
                is_landscape = False
            raw_pages.append((txt, is_landscape))
        # bảng số bị pypdf đọc theo cột: dựng lại theo dòng (chỉ tiêu | năm: số), bỏ mục lục lề lặp lại giữa các trang
        from app.ingestion.pdf_tables import boilerplate_lines, table_aware_page_text
        bp = boilerplate_lines([t for t, _ in raw_pages])
        raw_pages = [(table_aware_page_text(reader.pages[i], t, bp), ls) for i, (t, ls) in enumerate(raw_pages)]
    except Exception as exc:
        raise DocumentTypeError("PDF text extraction failed") from exc

    landscape_count = sum(1 for txt, ls in raw_pages if txt and ls)
    non_empty_count = sum(1 for txt, _ in raw_pages if txt)
    page_unit = "slide" if non_empty_count and landscape_count * 2 >= non_empty_count else "page"
    label = "Slide" if page_unit == "slide" else "Page"

    pages: list[str] = []
    for idx, (pg, _) in enumerate(raw_pages, start=1):
        if not pg:
            continue
        first_line = pg.splitlines()[0].strip()
        if not re.match(rf"^\[(?:Slide|Page|Trang)\s+{idx}\]$", first_line, re.I):
            pg = f"[{label} {idx}]\n{pg}"
        pages.append(pg)

    text = "\n\n".join(pages).strip()
    if not text:
        raise DocumentTypeError(
            "PDF contains no extractable text; scanned-image OCR is not supported"
        )
    return text, len(reader.pages), page_unit, page_findings(measured)


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _read_zip_member(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    budget: list[int],
    kind: str,
) -> bytes:
    """Đọc từng khối từ ZIP và giới hạn theo số byte giải nén THỰC TẾ (tránh giả mạo header file_size)."""
    out = bytearray()
    with archive.open(info, "r") as stream:
        while chunk := stream.read(65536):
            budget[0] -= len(chunk)
            if budget[0] < 0:
                raise DocumentTypeError(f"{kind} file is too large after decompression")
            out.extend(chunk)
    return bytes(out)


def _office_xml(
    archive: zipfile.ZipFile,
    name: str,
    *,
    budget: list[int] | None = None,
    kind: str = "Office",
) -> ElementTree.Element | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if budget is None:
        budget = [MAX_OFFICE_UNZIPPED_BYTES]
    # expat >= 2.4 chặn mở rộng thực thể lồng (billion laughs); ElementTree không tải thực thể ngoài
    return ElementTree.fromstring(_read_zip_member(archive, info, budget, kind))


def _open_office(data: bytes, kind: str) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise DocumentTypeError(f"{kind} file is damaged or not a real {kind} file") from exc
    infos = archive.infolist()
    if len(infos) > MAX_OFFICE_ZIP_ENTRIES:
        archive.close()
        raise DocumentTypeError(f"{kind} file contains too many ZIP entries")
    if sum(info.file_size for info in infos) > MAX_OFFICE_UNZIPPED_BYTES:
        archive.close()
        raise DocumentTypeError(f"{kind} file is too large after decompression")
    return archive


def _roman(n: int) -> str:
    out = ""
    for value, sign in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        out += sign * (n // value)
        n %= value
    return out


def _list_number(n: int, fmt: str) -> str:
    if fmt in ("lowerLetter", "upperLetter"):
        letter = chr(97 + (n - 1) % 26) * ((n - 1) // 26 + 1)
        return letter if fmt == "lowerLetter" else letter.upper()
    if fmt in ("lowerRoman", "upperRoman"):
        return _roman(n) if fmt == "lowerRoman" else _roman(n).upper()
    return f"{n:02d}" if fmt == "decimalZero" else str(n)


class _WordLists:
    """Kiểu chữ và đánh số tự động của Word. Dấu đầu dòng, "1.", "a)", "Điều 3." do Word tự sinh không nằm trong chữ của đoạn;
    bỏ qua thì mất khoản, điểm, bước và mọi công cụ tra theo Điều/khoản đọc sai (13/12)."""

    def __init__(self, styles: ElementTree.Element | None, numbering: ElementTree.Element | None) -> None:
        self.styles = {s.get(f"{_W}styleId"): s for s in (styles.findall(f"{_W}style") if styles is not None else [])}
        abstract, self.levels, self.counts = {}, {}, {}
        for a in numbering.findall(f"{_W}abstractNum") if numbering is not None else []:
            abstract[a.get(f"{_W}abstractNumId")] = {self._int(lv.get(f"{_W}ilvl")): lv for lv in a.findall(f"{_W}lvl")}
        for num in numbering.findall(f"{_W}num") if numbering is not None else []:
            ref = self._val(num, "abstractNumId")
            levels = dict(abstract.get(ref, {}))
            starts = {}
            for over in num.findall(f"{_W}lvlOverride"):
                i = self._int(over.get(f"{_W}ilvl"))
                if (lv := over.find(f"{_W}lvl")) is not None:
                    levels[i] = lv
                if (start := self._val(over, "startOverride")) is not None:
                    starts[i] = self._int(start)
            # các danh sách trỏ chung một khuôn đếm nối tiếp nhau, trừ khi khai số bắt đầu riêng
            self.levels[num.get(f"{_W}numId")] = (f"n{num.get(f'{_W}numId')}" if starts else f"a{ref}", levels, starts)

    @staticmethod
    def _val(el: ElementTree.Element | None, tag: str) -> str | None:
        found = el.find(f"{_W}{tag}") if el is not None else None
        return found.get(f"{_W}val") if found is not None else None

    @staticmethod
    def _int(value: str | None, default: int = 0) -> int:
        return int(value) if (value or "").isdigit() else default

    def _chain(self, p: ElementTree.Element) -> list[tuple[str, ElementTree.Element]]:
        """Kiểu của đoạn rồi tới các kiểu cha (tối đa 10 để tệp hỏng không lặp vô hạn)."""
        out, sid = [], self._val(p.find(f"{_W}pPr"), "pStyle")
        while sid and sid in self.styles and len(out) < 10:
            out.append((sid, self.styles[sid]))
            sid = self._val(self.styles[sid], "basedOn")
        return out

    def heading(self, p: ElementTree.Element) -> str:
        own = self._val(p.find(f"{_W}pPr"), "pStyle") or ""
        # bản Word tiếng Việt đặt mã kiểu là "u1", "Tiu" nhưng tên gốc trong styles.xml vẫn là "heading 1", "Title"
        for name in (own, *(self._val(st, "name") or "" for _, st in self._chain(p))):
            name = name.casefold()
            if m := re.search(r"heading\s*([1-6])", name):
                return "#" * min(int(m.group(1)), 3) + " "
            if name == "title" or ("heading" in name and "toc" not in name):
                return "# "
        return ""

    def label(self, p: ElementTree.Element) -> str:
        """Nhãn đầu dòng Word tự sinh: "- " cho dấu chấm tròn, "1. " / "a) " / "Điều 3. " cho danh sách đánh số; không phải danh sách thì rỗng."""
        num_id = level = None
        for props in (p.find(f"{_W}pPr"), *(st.find(f"{_W}pPr") for _, st in self._chain(p))):
            num = props.find(f"{_W}numPr") if props is not None else None
            if num is None:
                continue
            level = level or self._val(num, "ilvl")
            num_id = num_id or self._val(num, "numId")
            if num_id:
                break
        if not num_id or num_id == "0":  # numId 0: Word tắt danh sách cho riêng đoạn này
            return ""
        key, levels, starts = self.levels.get(num_id, ("", {}, {}))
        i = self._int(level)
        lv = levels.get(i)
        fmt = self._val(lv, "numFmt") or "bullet"
        if lv is None or fmt == "bullet":
            return "- "
        counts = self.counts.setdefault(key, {})
        for deeper in [k for k in counts if k > i]:
            del counts[deeper]
        first = lambda k: starts.get(k, self._int(self._val(levels.get(k), "start"), 1))  # noqa: E731
        counts[i] = counts.get(i, first(i) - 1) + 1
        if fmt == "none":
            return ""
        text = re.sub(r"%(\d)", lambda m: _list_number(counts.get(int(m.group(1)) - 1, first(int(m.group(1)) - 1)),
                                                       self._val(levels.get(int(m.group(1)) - 1), "numFmt") or "decimal"),
                      self._val(lv, "lvlText") or f"%{i + 1}.").strip()
        return f"{text} " if text else ""


def _extract_docx_text(data: bytes) -> str:
    """Đoạn văn theo thứ tự; giữ ngắt dòng mềm (<w:br/>), danh sách (<w:numPr>), tiêu đề '#'; bảng thành dòng 'ô | ô'."""
    with _open_office(data, "DOCX") as archive:
        try:
            budget = [MAX_OFFICE_UNZIPPED_BYTES]
            root = _office_xml(archive, "word/document.xml", budget=budget, kind="DOCX")
            lists = _WordLists(_office_xml(archive, "word/styles.xml", budget=budget, kind="DOCX"),
                               _office_xml(archive, "word/numbering.xml", budget=budget, kind="DOCX"))
        except ElementTree.ParseError as exc:
            raise DocumentTypeError("DOCX text extraction failed") from exc
    body = root.find(f"{_W}body") if root is not None else None
    if body is None:
        raise DocumentTypeError("DOCX file has no document body")

    def para(p: ElementTree.Element) -> str:
        pieces: list[str] = []
        for node in p.iter():
            if node.tag == f"{_W}t":
                pieces.append(node.text or "")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                pieces.append("\n")
            elif node.tag == f"{_W}tab":
                pieces.append(" ")
        raw = "".join(pieces)
        lines = [ln.strip() for ln in raw.split("\n")]
        cleaned = "\n".join(ln for ln in lines if ln)
        return _clean_glued_bullets(cleaned).strip()

    blocks: list[str] = []
    for el in body:
        if el.tag == f"{_W}p":
            text, label = para(el), lists.label(el)  # dòng trống trong danh sách vẫn chiếm một số như Word
            if not text:
                continue
            if label and re.match(r"^(?:[-*•+]|\d+(?:\.\d+)*[.)]|[a-zđ][.)])\s+", text):
                label = ""  # người soạn đã tự gõ số hoặc gạch đầu dòng
            heading = lists.heading(el)
            text = heading + ("" if heading and label == "- " else label) + text
            blocks.append(text)
        elif el.tag == f"{_W}tbl":
            rows = [
                " | ".join(
                    " ".join(filter(None, (para(p).replace("\n", " ") for p in cell.iter(f"{_W}p"))))
                    for cell in row.findall(f"{_W}tc")
                )
                for row in el.findall(f"{_W}tr")
            ]
            if rows := [r for r in rows if r.strip(" |")]:
                blocks.append("\n".join(rows))
    text = "\n\n".join(blocks)
    if not text.strip():
        raise DocumentTypeError("DOCX contains no text")
    return text


def _column_index(ref: str | None, fallback: int) -> int:
    """Chỉ số cột từ địa chỉ ô ("C7" -> 2); Excel bỏ qua ô trống nên không đếm theo thứ tự."""
    letters = "".join(ch for ch in (ref or "") if ch.isalpha()).upper()
    if not letters:
        return fallback
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def xlsx_sheets(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """Các trang tính dưới dạng bảng (hàng x cột, giữ đúng vị trí cột); ô công thức lấy giá trị đã lưu."""
    out: list[tuple[str, list[list[str]]]] = []
    with _open_office(data, "XLSX") as archive:
        try:
            budget = [MAX_OFFICE_UNZIPPED_BYTES]
            shared_root = _office_xml(archive, "xl/sharedStrings.xml", budget=budget, kind="XLSX")
            workbook = _office_xml(archive, "xl/workbook.xml", budget=budget, kind="XLSX")
            rels = _office_xml(archive, "xl/_rels/workbook.xml.rels", budget=budget, kind="XLSX")
            shared = ["".join(t.text or "" for t in si.iter(f"{_S}t")) for si in shared_root.findall(f"{_S}si")] if shared_root is not None else []
            targets = {r.get("Id"): r.get("Target") for r in (rels if rels is not None else [])}
            sheets = workbook.find(f"{_S}sheets") if workbook is not None else None
            for sheet in (list(sheets) if sheets is not None else []):
                target = targets.get(sheet.get(f"{_R}id")) or ""
                path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
                sheet_root = _office_xml(archive, path, budget=budget, kind="XLSX")
                if sheet_root is None:
                    continue
                rows: list[list[str]] = []
                for row in sheet_root.iter(f"{_S}row"):
                    cells: dict[int, str] = {}
                    for position, c in enumerate(row.findall(f"{_S}c")):
                        kind, v = c.get("t"), c.find(f"{_S}v")
                        if kind == "s" and v is not None and (v.text or "").isdigit() and int(v.text) < len(shared):
                            value = shared[int(v.text)]
                        elif kind == "inlineStr":
                            value = "".join(t.text or "" for t in c.iter(f"{_S}t"))
                        else:
                            value = v.text if v is not None and v.text else ""
                        cells[_column_index(c.get("r"), position)] = value.strip()
                    if any(cells.values()):
                        rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
                out.append((sheet.get("name") or "Sheet", rows))
        except ElementTree.ParseError as exc:
            raise DocumentTypeError("XLSX text extraction failed") from exc
    return out


def _extract_xlsx_text(data: bytes) -> str:
    """Mỗi trang tính một phần '## tên trang', mỗi hàng một dòng 'ô | ô'."""
    sections = [f"## {name}\n" + "\n".join(" | ".join(row) for row in rows) for name, rows in xlsx_sheets(data) if rows]
    text = "\n\n".join(sections)
    if not text.strip():
        raise DocumentTypeError("XLSX contains no cell values")
    return text


def _extract_csv_text(text: str) -> str:
    """Đọc bảng CSV (tự nhận dấu phẩy hoặc chấm phẩy) thành các dòng 'ô | ô' nhất quán với XLSX."""
    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    rows = [
        [cell.strip() for cell in row]
        for row in csv.reader(io.StringIO(text), delimiter=delimiter)
        if any(cell.strip() for cell in row)
    ]
    if not rows:
        raise ValueError("text must not be empty")
    return "\n".join(" | ".join(row) for row in rows)


__all__ = [
    "DOCUMENT_INGESTION_VERSION",
    "MAX_DOCUMENT_BYTES",
    "SUPPORTED_TEXT_EXTENSIONS",
    "SUPPORTED_DOCUMENT_EXTENSIONS",
    "DocumentTypeError",
    "ExtractedDocument",
    "extract_document",
    "xlsx_sheets",
]
