"""Tiến trình OCR không import API/DB; đầu vào/đầu ra JSON qua pipe, không ghi nội dung ra log."""
import base64
from dataclasses import asdict
import json
import sys


def main():
    from app.ingestion.ocr import recognize_image, recognize_pdf
    request = json.load(sys.stdin)
    try:
        data = base64.b64decode(request['data'])
        result = (recognize_pdf(data, engine=request.get('engine')) if request['kind'] == 'pdf'
                  else recognize_image(data, request.get('suffix', '.png'), engine=request.get('engine')))
        output = {'result': asdict(result)}
    except Exception as exc:
        code = str(exc).split(':', 1)[0]
        output = {'error': code if code.startswith('OCR_') else 'OCR_FAILED'}
    sys.stdout.write(json.dumps(output, ensure_ascii=True))


if __name__ == '__main__':
    main()
