# Cấu trúc data

Tài liệu này mô tả quy chuẩn định dạng file văn bản đầu vào (input text) dành cho bộ xử lý dữ liệu Luật Đất đai và các văn bản liên quan. Cấu trúc này được thiết kế để chuẩn hóa việc phân tích cú pháp (parsing) theo phân cấp: **Văn bản -> Chương -> [Mục] -> Điều**.

## 1. Tổng quan cấu trúc file

Mỗi file văn bản đại diện cho một văn bản pháp luật duy nhất và tuân thủ thứ tự dòng như sau:

1.  **Header (Metadata):** 2 dòng đầu tiên định danh văn bản.
2.  **Intro (Lời dẫn):** Nội dung giới thiệu (căn cứ pháp lý, cơ quan ban hành...).
3.  **Body (Nội dung chính):** Được phân chia theo hệ thống phân cấp `Chương` -> `Mục` (tùy chọn) -> `Điều`.

## 2. Quy định chi tiết từng thành phần

### A. Phần Header (Bắt buộc)
Phần này luôn nằm ở 2 dòng đầu tiên của file:

*   **Dòng 1 - Loại văn bản:** Chỉ chấp nhận một trong 4 giá trị (viết hoa):
    *   `LUẬT`
    *   `NGHỊ ĐỊNH`
    *   `THÔNG TƯ`
    *   `QUYẾT ĐỊNH`
*   **Dòng 2 - Tên văn bản:** Tên ngắn gọn của văn bản (thường viết hoa). Ví dụ: `ĐẤT ĐAI`, `HƯỚNG DẪN THI HÀNH LUẬT ĐẤT ĐAI`.

### B. Phần Thân (Phân cấp)

Bộ xử lý sẽ quét các từ khóa (keyword) ở đầu dòng để xác định cấu trúc phân cấp.

#### Cấp 1: Chương (Chapter)
*   **Dòng định danh:** Bắt đầu bằng từ khóa `Chương` + [Số La Mã/Số thường].
*   **Dòng tên chương:** Ngay sau dòng định danh là tên Chương (thường viết in hoa).

#### Cấp 2: Mục (Section) - *Tùy chọn*
*   Không phải lúc nào cũng xuất hiện. Luôn nằm trong một `Chương` và chứa các `Điều`.
*   **Cú pháp:** `Mục` + [Số] + `.` + [Tên Mục].
*   Ví dụ: `Mục 3. XỬ LÝ VI PHẠM`

#### Cấp 3: Điều (Article) - *Đơn vị nội dung cơ sở*
*   Đây là cấp thấp nhất chứa nội dung thực tế.
*   **Cú pháp:** `Điều` + [Số] + `.` + [Tên Điều].
*   **Nội dung:** Tất cả các dòng văn bản nằm sau dòng tiêu đề "Điều" (cho đến khi gặp một từ khóa `Chương`, `Mục`, hoặc `Điều` mới) đều được coi là nội dung của Điều đó.

## 3. Ví dụ minh họa

Dưới đây là mẫu một file hợp lệ (`sample_data.txt`):

```text
LUẬT
ĐẤT ĐAI

Căn cứ Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam;
Quốc hội ban hành Luật Đất đai.

Chương I
QUY ĐỊNH CHUNG

Điều 1. Phạm vi điều chỉnh
Luật này quy định về chế độ sở hữu đất đai, quyền hạn và trách nhiệm của Nhà nước...

Điều 2. Đối tượng áp dụng
1. Cơ quan nhà nước thực hiện quyền hạn...
2. Người sử dụng đất.

Chương XI
QUYỀN VÀ NGHĨA VỤ CỦA NGƯỜI SỬ DỤNG ĐẤT

Mục 1. QUY ĐỊNH CHUNG
Điều 166. Quyền chung của người sử dụng đất
1. Được cấp Giấy chứng nhận quyền sử dụng đất...
2. Hưởng thành quả lao động, kết quả đầu tư trên đất.

Điều 167. Quyền chuyển đổi, chuyển nhượng
1. Người sử dụng đất được thực hiện các quyền...
```

## 4. Lưu ý logic cho Bộ xử lý (Processor Logic)

Để đảm bảo trích xuất dữ liệu chính xác, thuật toán xử lý cần tuân thủ các nguyên tắc:

1.  **Tính kế thừa:** Khi gặp một `Điều`, nó sẽ thuộc về `Mục` gần nhất (nếu có) và `Chương` gần nhất bên trên nó.
2.  **Reset ngữ cảnh:**
    *   Khi gặp từ khóa `Chương` mới -> Reset `Mục` hiện tại về null.
    *   Khi gặp từ khóa `Mục` mới -> Các `Điều` tiếp theo thuộc về Mục này.
3.  **Xác định nội dung (Content Block):** Nội dung của một `Điều` là tập hợp các dòng text nằm giữa tiêu đề `Điều` hiện tại và tiêu đề cấu trúc tiếp theo (`Điều`, `Mục`, hoặc `Chương`).
4.  **Xử lý Lời dẫn:** Các dòng text nằm giữa Dòng 2 và `Chương I` được coi là phần giới thiệu (Preamble).

---
*Tài liệu này phục vụ cho việc phát triển Custom Parser của dự án.*