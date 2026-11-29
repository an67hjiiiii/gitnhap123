"""Nạp tài liệu từ Đường dẫn Web (URL) và liên kết chia sẻ Google Drive vào kho cục bộ.

Bảo mật mức production:
- Chống SSRF đa lớp: chỉ cho phép http/https, cấm nhúng user:pass@, phân giải DNS kiểm tra mọi IPv4/IPv6
  đều là địa chỉ công khai (chặn loopback, mạng nội bộ RFC1918, link-local, metadata cloud 169.254.169.254).
- Không bật follow_redirects mặc định của httpx: tự đi từng hop tối đa 5 bước và kiểm tra lại SSRF mỗi hop.
- Đọc luồng có giới hạn dung lượng cứng MAX_DOCUMENT_BYTES (20 MB), không tốn RAM vô hạn.
- Nhận diện & chuyển đổi 4 dạng liên kết Google Drive:
  + Google Docs -> .docx
  + Google Sheets -> .xlsx
  + Google Slides -> .pdf
  + Google Drive File -> tệp gốc (xử lý trang xác nhận tải file lớn + phát hiện chưa mở chia sẻ).
- Bóc tách HTML -> Markdown sạch bằng html.parser chuẩn Python (bỏ script/style/nav/footer, giữ tiêu đề & bảng).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import os
from pathlib import Path
import re
import socket
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse

import httpx

from app.ingestion.documents import (
    DOCUMENT_INGESTION_VERSION,
    MAX_DOCUMENT_BYTES,
    SUPPORTED_DOCUMENT_EXTENSIONS,
)
from app.retrieval.text import normalize_text

MAX_REDIRECT_HOPS = 5
CONNECT_TIMEOUT_SECONDS = 10.0
READ_TIMEOUT_SECONDS = 25.0
USER_AGENT = "OrchestrIQ-Studio/1.0 (+local-knowledge-importer)"

_BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "instance-data",
})

_CONTENT_TYPE_TO_EXT: dict[str, str] = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "text/csv": ".csv",
    "application/csv": ".csv",
    "text/markdown": ".md",
    "text/x-markdown": ".md",
    "text/plain": ".txt",
    "application/sql": ".sql",
    "text/x-sql": ".sql",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}

_DOCS_RE = re.compile(r"^/document/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})", re.IGNORECASE)
_SHEETS_RE = re.compile(r"^/spreadsheets/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})", re.IGNORECASE)
_SLIDES_RE = re.compile(r"^/presentation/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})", re.IGNORECASE)
_DRIVE_FILE_RE = re.compile(r"^/file/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})", re.IGNORECASE)
_GOOGLE_LOGIN_HOSTS = frozenset({"accounts.google.com", "accounts.youtube.com"})


class RemoteImportError(Exception):
    """Lỗi có mã rõ ràng và thông điệp tiếng Việt để hiển thị trực tiếp cho người dùng."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class DriveResolution:
    kind: str  # "google_docs" | "google_sheets" | "google_slides" | "google_drive_file"
    file_id: str
    download_url: str
    default_ext: str
    label_vi: str


@dataclass(frozen=True)
class RemoteFetchResult:
    kind: str  # "html" | "binary"
    source_name: str
    content_type: str
    origin: str  # "web_url" | "google_drive"
    original_url: str
    final_url: str
    data: bytes
    text: str | None = None
    provenance: dict[str, Any] | None = None


def is_remote_import_enabled() -> bool:
    """Cho phép tắt hoàn toàn nạp URL/Drive khi triển khai mạng kín (Air-Gap)."""
    raw = os.getenv("ALLOW_REMOTE_IMPORT", "true").strip().lower()
    return raw not in {"0", "false", "no", "off", "disabled"}


def _is_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Chỉ chấp nhận địa chỉ IP công khai thật sự; chặn mọi IP nội bộ/loopback/link-local/metadata."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return False
    return bool(ip_obj.is_global)


def validate_public_url(url: str, *, resolve_dns: bool = True) -> str:
    """Kiểm tra an toàn URL chống SSRF trước khi gửi yêu cầu mạng."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise RemoteImportError("URL_REQUIRED", "Vui lòng nhập đường dẫn web hoặc liên kết Google Drive.", 400)
    if len(cleaned) > 2048:
        raise RemoteImportError("URL_TOO_LONG", "Đường dẫn quá dài (tối đa 2.048 ký tự).", 400)

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise RemoteImportError(
            "URL_SCHEME_INVALID",
            "Chỉ hỗ trợ đường dẫn bắt đầu bằng http:// hoặc https://.",
            400,
        )
    if parsed.username or parsed.password:
        raise RemoteImportError(
            "URL_CREDENTIALS_FORBIDDEN",
            "Không chấp nhận đường dẫn chứa thông tin đăng nhập (user:pass@).",
            400,
        )

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise RemoteImportError("URL_HOST_INVALID", "Đường dẫn không có tên miền hợp lệ.", 400)

    if (
        host in _BLOCKED_HOSTNAMES
        or host.endswith(".localhost")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        raise RemoteImportError(
            "SSRF_BLOCKED",
            "Không cho phép truy cập địa chỉ nội bộ hoặc máy cục bộ vì lý do bảo mật.",
            400,
        )

    # Nếu hostname là IP literal, kiểm tra ngay kể cả khi không gọi DNS.
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None

    if literal_ip is not None:
        if not _is_public_ip(literal_ip):
            raise RemoteImportError(
                "SSRF_BLOCKED",
                "Không cho phép nạp tài liệu từ địa chỉ IP nội bộ hoặc địa chỉ riêng tư.",
                400,
            )
        return cleaned

    if resolve_dns:
        port = parsed.port or (443 if scheme == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise RemoteImportError(
                "DNS_LOOKUP_FAILED",
                f"Không thể phân giải tên miền '{host}'. Hãy kiểm tra lại đường dẫn hoặc kết nối mạng.",
                422,
            ) from exc
        if not infos:
            raise RemoteImportError(
                "DNS_LOOKUP_FAILED",
                f"Không tìm thấy địa chỉ máy chủ cho tên miền '{host}'.",
                422,
            )
        for info in infos:
            addr_raw = info[4][0]
            try:
                ip_obj = ipaddress.ip_address(addr_raw.split("%")[0])
            except ValueError as exc:
                raise RemoteImportError("SSRF_BLOCKED", "Địa chỉ máy chủ đích không hợp lệ.", 400) from exc
            if not _is_public_ip(ip_obj):
                raise RemoteImportError(
                    "SSRF_BLOCKED",
                    "Tên miền đích trỏ về địa chỉ mạng nội bộ và đã bị chặn để bảo vệ hệ thống.",
                    400,
                )

    return cleaned


def resolve_google_drive_url(url: str) -> DriveResolution | None:
    """Nhận diện 4 dạng liên kết Google Docs / Sheets / Slides / Drive File và chuyển sang URL tải trực tiếp."""
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""

    if host == "docs.google.com":
        if m := _DOCS_RE.match(path):
            fid = m.group(1)
            return DriveResolution(
                kind="google_docs",
                file_id=fid,
                download_url=f"https://docs.google.com/document/d/{fid}/export?format=docx",
                default_ext=".docx",
                label_vi="Google Docs (.docx)",
            )
        if m := _SHEETS_RE.match(path):
            fid = m.group(1)
            return DriveResolution(
                kind="google_sheets",
                file_id=fid,
                download_url=f"https://docs.google.com/spreadsheets/d/{fid}/export?format=xlsx",
                default_ext=".xlsx",
                label_vi="Google Sheets (.xlsx)",
            )
        if m := _SLIDES_RE.match(path):
            fid = m.group(1)
            return DriveResolution(
                kind="google_slides",
                file_id=fid,
                download_url=f"https://docs.google.com/presentation/d/{fid}/export/pdf",
                default_ext=".pdf",
                label_vi="Google Slides (.pdf)",
            )

    if host in {"drive.google.com", "drive.usercontent.google.com"}:
        fid: str | None = None
        if m := _DRIVE_FILE_RE.match(path):
            fid = m.group(1)
        else:
            qs = parse_qs(parsed.query)
            if "id" in qs and qs["id"]:
                cand = qs["id"][0].strip()
                if re.fullmatch(r"[A-Za-z0-9_-]{10,}", cand):
                    fid = cand
        if fid:
            return DriveResolution(
                kind="google_drive_file",
                file_id=fid,
                download_url=f"https://drive.google.com/uc?export=download&id={fid}",
                default_ext="",
                label_vi="Tệp Google Drive",
            )

    return None


def parse_content_disposition_filename(header_value: str | None) -> str | None:
    """Bóc tên tệp từ header Content-Disposition, hỗ trợ chuẩn RFC 5987 (filename*=UTF-8''...) cho tiếng Việt có dấu."""
    if not header_value:
        return None
    # Ưu tiên filename*=UTF-8''...
    m_star = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", header_value)
    if m_star:
        decoded = unquote(m_star.group(1).strip().strip('"'))
        if decoded:
            return _sanitize_filename(decoded)
    m_plain = re.search(r'filename\s*=\s*"([^"]+)"', header_value)
    if not m_plain:
        m_plain = re.search(r"filename\s*=\s*([^;\s]+)", header_value)
    if m_plain:
        raw = m_plain.group(1).strip().strip('"')
        # Thử giải mã UTF-8 nếu header bị encode latin-1
        try:
            raw = raw.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        decoded = unquote(raw)
        if decoded:
            return _sanitize_filename(decoded)
    return None


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if len(cleaned) > 160:
        stem, dot, ext = cleaned.rpartition(".")
        if dot and len(ext) <= 10:
            cleaned = stem[: 150 - len(ext)].rstrip() + "." + ext
        else:
            cleaned = cleaned[:160].rstrip()
    return cleaned or "tai-lieu"


def _looks_like_google_login(html_text: str, final_url: str) -> bool:
    host = (urlparse(final_url).hostname or "").lower()
    if host in _GOOGLE_LOGIN_HOSTS:
        return True
    low = (html_text or "")[:12000].lower()
    markers = (
        "accounts.google.com/servicelogin",
        "accounts.google.com/v3/signin",
        "you need access",
        "request access",
        "yêu cầu quyền truy cập",
        "bạn cần có quyền truy cập",
        "<title>sign in - google accounts</title>",
        "<title>đăng nhập - tài khoản google</title>",
    )
    return any(m in low for m in markers)


def _extract_drive_confirm_url(html_text: str, base_url: str) -> str | None:
    """Trích URL xác nhận tải tệp lớn của Google Drive (form download-form hoặc link confirm=)."""
    # Dạng mới: <form id="download-form" action="https://drive.usercontent.google.com/download" method="get">
    form_match = re.search(
        r'<form[^>]+id=["\']download-form["\'][^>]*action=["\']([^"\']+)["\'][^>]*>(.*?)</form>',
        html_text,
        re.IGNORECASE | re.DOTALL,
    )
    if form_match:
        action = urljoin(base_url, form_match.group(1).replace("&amp;", "&"))
        body = form_match.group(2)
        params: dict[str, str] = {}
        for inp in re.finditer(r"<input[^>]+>", body, re.IGNORECASE):
            tag = inp.group(0)
            n = re.search(r'name=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            v = re.search(r'value=["\']([^"\']*)["\']', tag, re.IGNORECASE)
            if n:
                params[n.group(1)] = (v.group(1) if v else "").replace("&amp;", "&")
        if params:
            sep = "&" if "?" in action else "?"
            return f"{action}{sep}{urlencode(params)}"

    # Dạng cũ: href="/uc?export=download&amp;confirm=t&amp;id=..."
    link_match = re.search(
        r'href=["\']([^"\']*export=download[^"\']*confirm=[^"\']+)["\']',
        html_text,
        re.IGNORECASE,
    )
    if link_match:
        return urljoin(base_url, link_match.group(1).replace("&amp;", "&"))
    return None


class _CleanHtmlToMarkdown(HTMLParser):
    """Chuyển trang HTML thành Markdown sạch: bỏ quảng cáo/menu/script/footer, giữ heading, danh sách và bảng."""

    _SKIP_TAGS = frozenset({
        "script", "style", "noscript", "iframe", "svg", "canvas",
        "nav", "footer", "header", "aside", "form", "button", "template", "select",
    })
    _HEADING_MAP = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "#### ", "h6": "#### "}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str = ""
        self._in_title = False
        self._skip_depth = 0
        self._parts: list[str] = []
        self._in_table = False
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None
        self._table_rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "title" and self._skip_depth == 0:
            self._in_title = True
            return
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_MAP:
            self._parts.append(f"\n\n{self._HEADING_MAP[t]}")
        elif t in {"p", "article", "section", "blockquote"}:
            self._parts.append("\n\n")
        elif t == "br":
            if self._current_cell is not None:
                self._current_cell.append(" ")
            else:
                self._parts.append("\n")
        elif t == "li":
            self._parts.append("\n- ")
        elif t == "table":
            self._in_table = True
            self._table_rows = []
        elif t == "tr" and self._in_table:
            self._current_row = []
        elif t in {"td", "th"} and self._current_row is not None:
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
            return
        if t in self._SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in self._HEADING_MAP or t in {"p", "article", "section", "blockquote"}:
            self._parts.append("\n\n")
        elif t in {"td", "th"} and self._current_cell is not None and self._current_row is not None:
            cell_text = re.sub(r"\s+", " ", "".join(self._current_cell)).strip().replace("|", "\\|")
            self._current_row.append(cell_text)
            self._current_cell = None
        elif t == "tr" and self._current_row is not None:
            if any(c for c in self._current_row):
                self._table_rows.append(self._current_row)
            self._current_row = None
        elif t == "table" and self._in_table:
            self._in_table = False
            if self._table_rows:
                cols = max(len(r) for r in self._table_rows)
                lines = []
                for idx, row in enumerate(self._table_rows):
                    padded = row + [""] * (cols - len(row))
                    lines.append("| " + " | ".join(padded) + " |")
                    if idx == 0:
                        lines.append("| " + " | ".join(["---"] * cols) + " |")
                self._parts.append("\n\n" + "\n".join(lines) + "\n\n")
            self._table_rows = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._skip_depth > 0:
            return
        if self._current_cell is not None:
            self._current_cell.append(data)
        else:
            self._parts.append(data)

    def markdown(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        collapsed: list[str] = []
        blank_run = 0
        for line in lines:
            if not line:
                blank_run += 1
                if blank_run <= 1 and collapsed:
                    collapsed.append("")
            else:
                blank_run = 0
                collapsed.append(line)
        return "\n".join(collapsed).strip()


def _decode_html(data: bytes, content_type: str | None) -> str:
    if content_type:
        m = re.search(r"charset\s*=\s*['\"]?([A-Za-z0-9._-]+)", content_type, re.IGNORECASE)
        if m:
            try:
                return data.decode(m.group(1), errors="replace")
            except LookupError:
                pass
    head = data[:2048].decode("ascii", errors="ignore")
    m_meta = re.search(r"charset\s*=\s*['\"]?([A-Za-z0-9._-]+)", head, re.IGNORECASE)
    if m_meta:
        try:
            return data.decode(m_meta.group(1), errors="replace")
        except LookupError:
            pass
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace")


def extract_html_document(
    html_bytes: bytes,
    *,
    url: str,
    title: str | None = None,
    content_type: str | None = None,
) -> tuple[str, str]:
    """Bóc tách nội dung sạch từ trang HTML -> (tên_tài_liệu.md, nội_dung_markdown)."""
    html_text = _decode_html(html_bytes, content_type)
    parser = _CleanHtmlToMarkdown()
    parser.feed(html_text)
    parser.close()

    md_body = normalize_text(parser.markdown())
    if not md_body or len(md_body) < 20:
        raise RemoteImportError(
            "WEB_EMPTY_CONTENT",
            "Trang web không có nội dung văn bản đọc được (có thể trang yêu cầu đăng nhập hoặc chạy hoàn toàn bằng JavaScript).",
            422,
        )

    page_title = re.sub(r"\s+", " ", parser.title or "").strip()
    parsed = urlparse(url)
    fallback_stem = parsed.hostname or "trang-web"
    chosen_title = (title or "").strip() or page_title or fallback_stem
    safe_name = _sanitize_filename(chosen_title)
    if not safe_name.lower().endswith(".md"):
        safe_name = f"{safe_name}.md"

    header = f"# {chosen_title}\n\nNguồn: {url}\n\n"
    return safe_name, normalize_text(header + md_body)


def _pinned(url: str) -> tuple[str, dict[str, str], dict[str, str]]:
    """29/11 (SSRF, khe DNS rebinding): kết nối thẳng tới IP công khai vừa kiểm tra thay vì để httpx phân giải tên miền lần nữa.
    Giữ Host và SNI là tên miền gốc nên chứng chỉ TLS vẫn được xác thực theo tên miền."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    try:
        ipaddress.ip_address(host)
        return url, {}, {}  # đã là IP (validate_public_url đã kiểm)
    except ValueError:
        pass
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise RemoteImportError("DNS_LOOKUP_FAILED", f"Không thể phân giải tên miền '{host}'.", 422) from exc
    ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not ips or not all(_is_public_ip(ip) for ip in ips):
        raise RemoteImportError("SSRF_BLOCKED", "Tên miền đích trỏ về địa chỉ mạng nội bộ và đã bị chặn để bảo vệ hệ thống.", 400)
    ip = sorted(ips, key=lambda x: x.version)[0]  # ưu tiên IPv4: nhiều mạng nội bộ chưa có IPv6
    ip_host = f"[{ip}]" if ip.version == 6 else str(ip)
    netloc = ip_host + (f":{parsed.port}" if parsed.port else "")
    host_header = host + (f":{parsed.port}" if parsed.port else "")
    extensions = {"sni_hostname": host} if parsed.scheme == "https" else {}
    return parsed._replace(netloc=netloc).geturl(), {"Host": host_header}, extensions


async def _download_with_ssrf_guard(
    url: str,
    *,
    resolve_dns: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str, int, httpx.Headers, bytes]:
    """Tải dữ liệu qua từng bước redirect có kiểm tra SSRF ở MỌI hop và giới hạn dung lượng cứng 20 MB."""
    current = validate_public_url(url, resolve_dns=resolve_dns)
    timeout = httpx.Timeout(connect=CONNECT_TIMEOUT_SECONDS, read=READ_TIMEOUT_SECONDS, write=10.0, pool=10.0)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/plain,*/*;q=0.8",
        "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
    }

    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=timeout,
        headers=headers,
        transport=transport,
    ) as client:
        for _hop in range(MAX_REDIRECT_HOPS + 1):
            try:
                target, extra_headers, extensions = _pinned(current) if resolve_dns else (current, {}, {})
                async with client.stream("GET", target, headers=extra_headers, extensions=extensions) as resp:
                    if resp.status_code in {301, 302, 303, 307, 308}:
                        location = resp.headers.get("location")
                        if not location:
                            raise RemoteImportError("REMOTE_REDIRECT_BROKEN", "Máy chủ chuyển hướng thiếu địa chỉ đích.", 502)
                        next_url = urljoin(current, location)
                        current = validate_public_url(next_url, resolve_dns=resolve_dns)
                        continue

                    cl_raw = resp.headers.get("content-length")
                    if cl_raw and cl_raw.isdigit() and int(cl_raw) > MAX_DOCUMENT_BYTES:
                        raise RemoteImportError(
                            "FILE_TOO_LARGE",
                            "Tài liệu vượt quá giới hạn tối đa 20 MB.",
                            413,
                        )

                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in resp.aiter_bytes(chunk_size=65536):
                        total += len(chunk)
                        if total > MAX_DOCUMENT_BYTES:
                            raise RemoteImportError(
                                "FILE_TOO_LARGE",
                                "Tài liệu vượt quá giới hạn tối đa 20 MB.",
                                413,
                            )
                        chunks.append(chunk)
                    return current, resp.status_code, resp.headers, b"".join(chunks)
            except RemoteImportError:
                raise
            except httpx.TimeoutException as exc:
                raise RemoteImportError(
                    "REMOTE_TIMEOUT",
                    "Hết thời gian chờ khi tải tài liệu từ đường dẫn này. Vui lòng thử lại sau.",
                    504,
                ) from exc
            except httpx.HTTPError as exc:
                raise RemoteImportError(
                    "REMOTE_FETCH_FAILED",
                    f"Không thể kết nối tới đường dẫn: {type(exc).__name__}.",
                    502,
                ) from exc

    raise RemoteImportError(
        "TOO_MANY_REDIRECTS",
        "Đường dẫn chuyển hướng quá nhiều lần (tối đa 5 bước).",
        422,
    )


def _infer_filename(
    *,
    custom_title: str | None,
    headers: httpx.Headers,
    final_url: str,
    content_type: str,
    drive: DriveResolution | None,
) -> str:
    cd_name = parse_content_disposition_filename(headers.get("content-disposition"))
    mime = content_type.split(";", 1)[0].strip().lower()
    inferred_ext = _CONTENT_TYPE_TO_EXT.get(mime) or (drive.default_ext if drive else "")

    url_path_name = unquote(Path(urlparse(final_url).path).name)
    url_ext = Path(url_path_name).suffix.lower() if url_path_name else ""
    cd_ext = Path(cd_name).suffix.lower() if cd_name else ""

    ext = cd_ext or inferred_ext or url_ext or ".txt"
    if ext not in SUPPORTED_DOCUMENT_EXTENSIONS and ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}:
        if inferred_ext:
            ext = inferred_ext

    if custom_title and custom_title.strip():
        base = _sanitize_filename(custom_title)
        if Path(base).suffix.lower() != ext:
            base = f"{base}{ext}"
        return base

    if cd_name:
        if not Path(cd_name).suffix and ext:
            return f"{cd_name}{ext}"
        return cd_name

    if url_path_name and Path(url_path_name).suffix:
        return _sanitize_filename(url_path_name)

    if drive:
        return f"{drive.kind}-{drive.file_id[:8]}{ext}"

    host = urlparse(final_url).hostname or "tai-lieu-web"
    return _sanitize_filename(f"{host}{ext}")


async def fetch_remote_document(
    url: str,
    *,
    title: str | None = None,
    resolve_dns: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
) -> RemoteFetchResult:
    """Tải và chuẩn hóa tài liệu từ URL web công khai hoặc liên kết chia sẻ Google Drive."""
    original_url = validate_public_url(url, resolve_dns=resolve_dns)
    drive = resolve_google_drive_url(original_url)
    target_url = drive.download_url if drive else original_url
    origin = "google_drive" if drive else "web_url"

    final_url, status_code, headers, data = await _download_with_ssrf_guard(
        target_url,
        resolve_dns=resolve_dns,
        transport=transport,
    )

    if drive is not None:
        if status_code in {401, 403}:
            raise RemoteImportError(
                "DRIVE_ACCESS_DENIED",
                "Không thể tải tệp Google Drive này vì chưa bật quyền xem công khai. "
                "Hãy mở tệp trên Google Drive -> bấm Chia sẻ -> chọn 'Bất kỳ ai có đường liên kết đều xem được' rồi thử lại.",
                422,
            )
        if status_code == 404:
            raise RemoteImportError(
                "DRIVE_NOT_FOUND",
                "Không tìm thấy tệp Google Drive (liên kết sai hoặc tệp đã bị xóa).",
                404,
            )
        content_type = headers.get("content-type", "")
        mime = content_type.split(";", 1)[0].strip().lower()
        if "text/html" in mime or (urlparse(final_url).hostname or "").lower() in _GOOGLE_LOGIN_HOSTS:
            html_text = _decode_html(data, content_type)
            if _looks_like_google_login(html_text, final_url):
                raise RemoteImportError(
                    "DRIVE_ACCESS_DENIED",
                    "Tệp Google Drive đang yêu cầu đăng nhập. "
                    "Hãy mở tệp trên Google Drive -> bấm Chia sẻ -> chọn 'Bất kỳ ai có đường liên kết đều xem được' rồi thử lại.",
                    422,
                )
            confirm_url = _extract_drive_confirm_url(html_text, final_url)
            if confirm_url:
                final_url, status_code, headers, data = await _download_with_ssrf_guard(
                    confirm_url,
                    resolve_dns=resolve_dns,
                    transport=transport,
                )
                content_type = headers.get("content-type", "")
                mime = content_type.split(";", 1)[0].strip().lower()
                if status_code in {401, 403} or "text/html" in mime:
                    raise RemoteImportError(
                        "DRIVE_ACCESS_DENIED",
                        "Không thể tải tệp Google Drive. Hãy kiểm tra tệp đã bật 'Bất kỳ ai có đường liên kết đều xem được'.",
                        422,
                    )
            else:
                raise RemoteImportError(
                    "DRIVE_ACCESS_DENIED",
                    "Google Drive không trả về tệp tải xuống (tệp có thể chưa bật chia sẻ công khai hoặc là thư mục).",
                    422,
                )

    if status_code == 404:
        raise RemoteImportError("REMOTE_NOT_FOUND", "Không tìm thấy tài liệu tại đường dẫn này (HTTP 404).", 404)
    if status_code in {401, 403}:
        raise RemoteImportError(
            "REMOTE_ACCESS_DENIED",
            f"Trang nguồn từ chối truy cập (HTTP {status_code}). Chỉ hỗ trợ tài liệu công khai.",
            422,
        )
    if status_code >= 400:
        raise RemoteImportError(
            "REMOTE_HTTP_ERROR",
            f"Máy chủ nguồn trả về lỗi HTTP {status_code}.",
            502,
        )
    if not data:
        raise RemoteImportError("REMOTE_EMPTY", "Đường dẫn không trả về dữ liệu nào.", 422)

    content_type = headers.get("content-type", "")
    mime = content_type.split(";", 1)[0].strip().lower()
    fetched_at = datetime.now(timezone.utc).isoformat()
    base_prov: dict[str, Any] = {
        "ingestion_version": DOCUMENT_INGESTION_VERSION,
        "origin": origin,
        "source_url": original_url,
        "final_url": final_url,
        "fetched_at": fetched_at,
    }
    if drive is not None:
        base_prov["drive_kind"] = drive.kind
        base_prov["drive_file_id"] = drive.file_id

    if mime in {"text/html", "application/xhtml+xml"} or (not mime and data.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html"))):
        doc_name, md_text = extract_html_document(data, url=original_url, title=title, content_type=content_type)
        return RemoteFetchResult(
            kind="html",
            source_name=doc_name,
            content_type="text/markdown",
            origin=origin,
            original_url=original_url,
            final_url=final_url,
            data=md_text.encode("utf-8"),
            text=md_text,
            provenance={**base_prov, "source_type": "text/html", "source_format": "web_html"},
        )

    filename = _infer_filename(
        custom_title=title,
        headers=headers,
        final_url=final_url,
        content_type=content_type,
        drive=drive,
    )
    return RemoteFetchResult(
        kind="binary",
        source_name=filename,
        content_type=mime or "application/octet-stream",
        origin=origin,
        original_url=original_url,
        final_url=final_url,
        data=data,
        text=None,
        provenance=base_prov,
    )


__all__ = [
    "DriveResolution",
    "RemoteFetchResult",
    "RemoteImportError",
    "extract_html_document",
    "fetch_remote_document",
    "is_remote_import_enabled",
    "parse_content_disposition_filename",
    "resolve_google_drive_url",
    "validate_public_url",
]
