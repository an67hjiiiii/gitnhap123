import os
import tempfile

# test không được ghi tệp gốc vào kho thật của máy phát triển
os.environ["SOURCE_FILES_DIR"] = tempfile.mkdtemp(prefix="oq-test-files-")
