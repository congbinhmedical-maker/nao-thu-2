# Não thứ 2: hướng dẫn sử dụng

Kho kiến thức chạy ngay trên máy. **Mọi thứ nằm trong 1 thư mục `F:\NaoThu2`**, không lưu rải rác chỗ khác.

```
F:\NaoThu2\
├── NaoThu2.exe        ← nhấp đúp để mở
├── DuLieu\            ← KIẾN THỨC CỦA ANH (file Markdown, chia theo PARA)
├── Xuat\              ← file xuất .zip
├── KetNoiAI\          ← cấu hình nối Claude, Cursor, VS Code + bản sao lưu
├── HeThong\           ← Basic Memory, mô hình AI, chỉ mục tìm kiếm
├── PhanMem\           ← phần mềm + Python riêng
└── GoCaiDat.exe       ← gỡ phần mềm (dữ liệu vẫn giữ nguyên)
```

## 1. Cài đặt

1. Chạy `NaoThu2-CaiDat-x.y.z.exe`. **Không cần mạng, không cần cài Python.**
2. Bản cài **chỉ cho chọn ổ F**. Ổ F chưa cắm thì bản cài báo lỗi và dừng.
3. Chọn các phần cần cài:
   - **Não thứ 2** (bắt buộc).
   - **Kết nối AI:** Basic Memory, tìm theo ý nghĩa 5 ngôn ngữ, tự đổi Word/PDF/Excel sang Markdown. *Nên chọn.*
   - **Tự nối Claude Desktop:** sửa 1 file cấu hình của Claude (file này Claude luôn để ở ổ C), có sao lưu bản cũ vào `F:\NaoThu2\KetNoiAI\ban-sao`.
   - **Lối tắt Desktop:** mặc định *không chọn*, vì lối tắt nằm ở ổ C.
4. Bấm "Mở Não thứ 2 ngay". Trình duyệt mở `http://localhost:8765`, sẽ có một cửa sổ đen thu nhỏ ở thanh tác vụ. **Đóng cửa sổ đen đó là tắt Não thứ 2.**

## 2. Dùng hằng ngày

| Việc | Cách làm |
|---|---|
| Ghi kiến thức | **+ Ghi chú mới** → chọn loại, thư mục, gõ nội dung |
| Nối ghi chú với nhau | Gõ `[[Tên ghi chú khác]]` trong nội dung. Bấm vào để nhảy sang. Mỗi ghi chú có mục "Được nhắc tới ở" |
| Nạp tài liệu | **Nạp / Xuất** → chọn file hoặc **cả thư mục**. Word, PDF, Excel, PowerPoint, web, CSV, EPUB tự chuyển sang Markdown. File gốc giữ ở `DuLieu\_Tep-goc` |
| Nạp DNA | File có chữ "DNA" trong tên tự vào `3-Tham-khao\DNA`. Hoặc chọn thư mục đích là DNA |
| Nạp Skill | Chọn cả thư mục skill (có `SKILL.md`). Giữ nguyên toàn bộ, kể cả script và tài liệu kèm, lưu ở `3-Tham-khao\Skill-AI` |
| Ôn tập | Tab **Ôn tập**, lịch 1 → 3 → 7 → 18 ngày |
| Xuất toàn bộ | **Xuất TẤT CẢ (.zip)**, file nằm ở `F:\NaoThu2\Xuat` |

**Bộ não 3D:** mỗi chấm bay quanh là 1 ghi chú. Đường sáng nối các ghi chú có liên kết. Nạp càng nhiều thì não càng dày. Rê chuột để xem tên, bấm để mở.

## 3. Phân loại (PARA)

| Thư mục | Để gì |
|---|---|
| `0-Hop-thu` | Chưa biết để đâu, cuối tuần phân loại |
| `1-Du-an` | Việc đang làm, có hạn chót |
| `2-Mang-phu-trach` | Sales, Marketing, Kỹ thuật – Bảo hành, Nhân sự, Tài chính |
| `3-Tham-khao` | Sản phẩm, Quy trình SOP, Bài học, Prompt AI, Kiến thức, Ý tưởng, **DNA**, **Skill-AI** |
| `4-Luu-tru` | Đã xong. Ghi chú đã xóa nằm ở `4-Luu-tru\_Da-xoa` |

Có 7 loại ghi chú: kiến thức · quy trình · bài học · prompt · ý tưởng · DNA · skill.

## 4. Kết nối AI

- **Claude Desktop:** bản cài đã tự nối. Mở Claude và hỏi: *"Tìm trong Não thứ 2 quy trình xử lý báo lỗi ghế"*, hoặc *"Lưu bài học này vào Não thứ 2"*.
- **Cursor, VS Code, Claude Code:** dùng file cấu hình có sẵn trong `F:\NaoThu2\KetNoiAI`.
- **ChatGPT, Gemini:** **Nạp / Xuất** → **Gói nạp cho AI**, rồi dán vào Project hoặc Gem.
- **Tìm theo ý nghĩa đa ngôn ngữ:** hỏi bằng tiếng Việt vẫn ra ghi chú tiếng Anh, Trung, Hàn, Nhật, và ngược lại.

## 5. Dùng chung với Obsidian và các wiki

- **Obsidian:** mở Obsidian → "Open folder as vault" → chọn `F:\NaoThu2\DuLieu`. Liên kết `[[...]]`, thẻ và cấu trúc thư mục dùng chung 100%. Mỗi ghi chú trong Não thứ 2 có nút **"Mở trong Obsidian"**.
  *Lưu ý:* Obsidian tự cài vào ổ C và nhớ danh sách vault ở ổ C. Kiến thức vẫn nằm trên ổ F.
- **Notion, Confluence, Wiki.js, GitHub Wiki:** xuất từ các wiki đó ra Markdown hoặc HTML, rồi nạp cả thư mục vào Não thứ 2. Chiều ngược lại: thư mục `DuLieu` chính là Markdown chuẩn, các wiki đó nạp vào được.

## 6. Chuyển sang máy khác

Chép nguyên thư mục `F:\NaoThu2` sang ổ F của máy mới, rồi chạy lại bản cài (dữ liệu cũ không bị ghi đè) để nối lại Claude Desktop. Hoặc tải bản cài mới nhất từ GitHub (mục Releases) và cài như bình thường.

## 7. Những gì vẫn nằm ngoài ổ F (không tránh được)

- Windows, trình duyệt, Claude Desktop, Obsidian: phần mềm hệ thống, tự cài vào ổ C.
- File cấu hình của Claude Desktop: chỉ ghi lệnh mở Não thứ 2, không chứa kiến thức.
- Lối tắt Desktop, nếu anh chọn.

## 8. Bảo mật

- Chỉ mở cổng trên chính máy (127.0.0.1). Máy khác trong mạng không vào được.
- Không gửi dữ liệu ra Internet. Chỉ phần ghi chú anh cho AI đọc mới được gửi tới AI đó.
- Không lưu mật khẩu, số tài khoản hay thông tin cá nhân khách hàng.

## 9. Khi có lỗi

- Phần Kết nối AI lỗi: gửi file `F:\NaoThu2\HeThong\cai-dat-ai.log` cho người hỗ trợ.
- Mở không lên: chạy lại bản cài (dữ liệu không mất).
