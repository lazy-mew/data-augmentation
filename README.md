# Data Augmentation Studio

Web REST tăng cường dữ liệu **ảnh** và **văn bản (Anh/Việt)**: tải dữ liệu lên → xem → chọn phương án + tham số → xem thử → chạy job → tải kết quả (.zip / .csv / .json).

- Backend: Python **FastAPI** + SQLite + Pillow/NumPy (Swagger tại `/docs`)
- Frontend: **React + Vite**
- Đăng nhập giả: `demo` / `demo123` (đổi bằng biến môi trường `DA_USER`, `DA_PASS`)

## Chạy local (cách nhanh, 1 server)

Yêu cầu: Python 3.10+. Thư mục `frontend/dist` đã build sẵn nên backend phục vụ luôn giao diện.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```
Mở http://localhost:8000

## Chạy chế độ phát triển (có hot reload)

```bash
# terminal 1
cd backend && python -m uvicorn app.main:app --reload --port 8000
# terminal 2 (cần Node 18+)
cd frontend && npm install && npm run dev      # http://localhost:5173 (proxy /api -> :8000)
```
Build lại giao diện: `cd frontend && npm run build`.

## Kiểm thử
```bash
cd backend && python -m pytest -q
```

## Phương án tăng cường
| Ảnh | Text |
|---|---|
| Lật ngang/dọc, xoay, cắt ngẫu nhiên, đổi kích thước, độ sáng, tương phản, làm mờ, nhiễu Gaussian, đổi màu HSV, ảnh xám | Thay từ đồng nghĩa, xoá từ, đổi chỗ từ, chèn từ đồng nghĩa, đổi hoa/thường, nhiễu ký tự (typo), bỏ dấu (tiếng Việt) |

- **Chuỗi (chain)**: mỗi bản sinh ra áp dụng lần lượt các phép đã chọn, mỗi phép theo xác suất `p`.
- **Tách riêng (separate)**: mỗi phép tạo `copies` bản riêng.
- `seed` cố định → kết quả lặp lại được.

## Dữ liệu đầu vào
- Ảnh: jpg/png/webp/bmp, hoặc 1 file `.zip` chứa nhiều ảnh.
- Text: `.txt` (mỗi dòng 1 mẫu), `.csv` (tự tìm cột `text`/`content`/..., hoặc nhập tên cột), `.json`, `.jsonl`. Mã hoá UTF-8.
- Dữ liệu mẫu: `sample_data/`.

## REST API chính
```
POST /api/auth/login
GET/POST        /api/datasets            GET/DELETE /api/datasets/{id}
POST/GET        /api/datasets/{id}/items         (multipart / ?page&size&q)
GET/DELETE      /api/datasets/{id}/items/{itemId}   (+ /file, /thumb cho ảnh)
GET             /api/augmentations?type=image|text
POST            /api/datasets/{id}/augment/preview
POST/GET        /api/datasets/{id}/jobs
GET/DELETE      /api/jobs/{jobId}        POST /api/jobs/{jobId}/cancel
GET             /api/jobs/{jobId}/results   (+ /results/{rid}/file)
GET             /api/jobs/{jobId}/download?format=csv|json&include_original=
```
Response: `{ "data": ..., "error": null }`; lỗi: `{ "data": null, "error": {code, message} }`.

## Mở rộng
- Thêm phép tăng cường mới: tạo 1 lớp kế thừa `Augmenter` trong `backend/app/augmentation/` và gắn `@register` — API và form tham số trên UI tự nhận.
- Mở rộng từ điển đồng nghĩa: sửa `backend/app/augmentation/data/synonyms_en.json`, `synonyms_vi.json` (mỗi nhóm là 1 mảng các từ đồng nghĩa, hỗ trợ cụm 2 từ).
- Đồng nghĩa tiếng Anh nâng cao: `pip install nltk` rồi `python -m nltk.downloader wordnet` (tự động dùng nếu có).

## Lưu ý
- Dữ liệu lưu ở `backend/storage/` (đổi bằng `DA_STORAGE`). Xoá dataset sẽ xoá cả file.
- Giới hạn: 40MB/ảnh, 1.5GB/file text, 4GB giải nén/zip. Upload đi theo lô để chịu được ~1GB.
- Job chạy nền trong tiến trình server; nếu tắt server khi job đang chạy, job được đánh dấu lỗi khi khởi động lại.
- Chưa có back-translation (cần model/API ngoài); đăng nhập chỉ là giả lập, không dùng cho môi trường thật.
