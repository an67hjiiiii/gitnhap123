"""Dựng một trang PDF thành PNG, chạy ở tiến trình riêng (page_render.py gọi). Không import gì của ứng dụng.

PDF là dữ liệu lạ và pdfium là mã máy: có sập hay treo thì chỉ tiến trình này chết.
"""
import struct
import sys
import zlib

MAX_HEIGHT = 2600


def png(width: int, height: int, rgb: bytes, stride: int) -> bytes:
    def part(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + rgb[y * stride:y * stride + width * 3] for y in range(height))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows, 5)) + part(b"IEND", b"")


def main(path: str, page: int, width: int) -> int:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(path)
    if not 1 <= page <= len(doc):
        return 3
    sheet = doc[page - 1]
    w, h = sheet.get_size()
    if w <= 0 or h <= 0:
        return 4
    bitmap = sheet.render(scale=min(width / w, MAX_HEIGHT / h), rev_byteorder=True, prefer_bgrx=False)
    if bitmap.n_channels != 3:
        bitmap = sheet.render(scale=min(width / w, MAX_HEIGHT / h), rev_byteorder=True, force_bitmap_format=pdfium.raw.FPDFBitmap_BGR)
    sys.stdout.buffer.write(png(bitmap.width, bitmap.height, bytes(bitmap.buffer), bitmap.stride))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
