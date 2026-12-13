"""Biên nhập tài liệu phục vụ: PDF chọn text/OCR từng trang, parser Office giữ nguyên."""
import hashlib
from pathlib import Path

from app.ingestion.documents import extract_document as extract_text_document, ExtractedDocument, MAX_DOCUMENT_BYTES, DocumentTypeError
from app.ingestion.ocr_bounded import recognize_pdf


def extract_document(data, source_name, *, origin='upload', content_type=None, ocr_engine=None):
    if Path(source_name).suffix.lower() != '.pdf':
        return extract_text_document(data, source_name, origin=origin, content_type=content_type)
    if not isinstance(data, bytes) or len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError('document exceeds size limit or is not bytes')
    try:
        result = recognize_pdf(data, engine=ocr_engine)
    except RuntimeError:
        raise
    except Exception as exc:
        raise DocumentTypeError('PDF text extraction failed') from exc
    if not result.text.strip():
        raise RuntimeError('OCR_NO_TEXT')
    digest = hashlib.sha256(result.text.encode('utf-8')).hexdigest()
    provenance = {**result.provenance(), 'origin': origin, 'source_hash': digest,
                  'source_format': 'pdf', 'source_type': 'application/pdf', 'byte_size': len(data),
                  'page_unit': 'page', 'parser': 'pdf-hybrid-v3'}
    return ExtractedDocument(source_name, result.text, 'application/pdf', 'pdf', len(data), digest, provenance)
