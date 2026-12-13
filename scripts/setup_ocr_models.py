"""Tải model/cấu hình chính thức một lần, ghi SHA; request OCR không truy cập mạng."""
from pathlib import Path
import hashlib
import json
import urllib.request

ROOT = Path(__file__).resolve().parents[1] / 'backend/models/vietocr'
COMMIT = 'ebd1a86d1d26ca65306e97b72779563e76e00dd8'
URLS = {
    'base.yml': f'https://raw.githubusercontent.com/pbcquoc/vietocr/{COMMIT}/config/base.yml',
    'vgg-seq2seq.yml': f'https://raw.githubusercontent.com/pbcquoc/vietocr/{COMMIT}/config/vgg-seq2seq.yml',
    'vgg_seq2seq.pth': 'https://github.com/pbcquoc/vietocr/releases/download/v0.3.2/vgg-seq2seq.pth',
}


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest = {'source_commit': COMMIT, 'files': {}}
    for name, url in URLS.items():
        path = ROOT / name
        if not path.is_file():
            print(f'Tải {name}', flush=True)
            request = urllib.request.Request(url, headers={'User-Agent': 'OrchestrIQ-OCR-setup'})
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read()
            if name.endswith('.pth') and hashlib.sha256(data).hexdigest() != '0921503a41375a0584268e23ef3d414ea478a8fe8777865c7745d38f2d0bc5db':
                raise RuntimeError('Trọng số tải về khác SHA-256 đã xác minh; chưa cài mô hình.')
            tmp = path.with_suffix('.download')
            tmp.write_bytes(data)
            tmp.replace(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if name.endswith('.pth') and digest != '0921503a41375a0584268e23ef3d414ea478a8fe8777865c7745d38f2d0bc5db':
            raise RuntimeError('Trọng số cục bộ khác SHA-256 đã xác minh; chưa chấp nhận mô hình.')
        manifest['files'][name] = {'url': url, 'sha256': digest, 'bytes': path.stat().st_size}
    (ROOT / 'MANIFEST.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
