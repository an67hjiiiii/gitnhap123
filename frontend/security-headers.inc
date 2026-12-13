# Header bảo mật dùng chung (include ở server và mọi location có add_header riêng).
# CSP: chỉ cho tải mã từ chính máy chủ và Google Identity (nút chọn tệp Google Drive); style inline cần cho React/three.js.
# HSTS: trình duyệt bỏ qua header này khi truy cập qua http (máy cục bộ), chỉ có hiệu lực qua HTTPS của tên miền.
add_header Strict-Transport-Security "max-age=31536000" always;
add_header X-Content-Type-Options nosniff always;
add_header X-Frame-Options SAMEORIGIN always;
add_header Referrer-Policy strict-origin-when-cross-origin always;
add_header Permissions-Policy "camera=(), geolocation=(), microphone=(self)" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self' https://accounts.google.com; connect-src 'self' https://www.googleapis.com https://accounts.google.com; frame-src https://accounts.google.com; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline' https://accounts.google.com; font-src 'self' data:; media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'" always;
