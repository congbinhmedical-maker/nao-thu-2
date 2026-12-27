# Não thứ 2

Kho kiến thức cá nhân ("bộ não thứ hai") chạy trên máy Windows. Mọi thứ nằm trong **1 thư mục trên ổ F** (`F:\NaoThu2`). AI nối vào qua MCP. Dữ liệu là Markdown chuẩn, dùng chung được với Obsidian.

- **Người dùng:** đọc [HUONG-DAN.md](HUONG-DAN.md). Bản cài `.exe` nằm ở mục **Releases**.
- **Người phát triển:** đọc phần dưới.

## Tính năng

- Giao diện bộ não 3D: mỗi ghi chú là 1 chấm sáng, các ghi chú có liên kết được nối bằng đường sáng, não dày lên theo lượng dữ liệu.
- Phân loại theo PARA, 7 loại ghi chú (kiến thức, quy trình, bài học, prompt, ý tưởng, DNA, skill), thẻ, liên kết `[[...]]` và liên kết ngược.
- Nạp file và cả thư mục. Word, PDF, Excel, PowerPoint, HTML, CSV, EPUB tự chuyển sang Markdown (MarkItDown). Skill giữ nguyên thư mục.
- Tìm không dấu. Qua AI thì tìm được theo ý nghĩa bằng tiếng Việt, Anh, Trung, Hàn, Nhật (mô hình `paraphrase-multilingual-MiniLM-L12-v2`).
- Ôn tập ngắt quãng. Xuất toàn bộ ra .zip, xuất "gói nạp cho AI".
- Basic Memory MCP: 1 nút nối Claude Desktop, ChatGPT Desktop, Claude Code, Codex, Gemini CLI, Cursor, Windsurf, VS Code, LM Studio.
- Tự cập nhật từ GitHub Releases (gói nhỏ `NaoThu2-CapNhat-*.zip` + `capnhat.json` có SHA-256). Sao lưu dữ liệu trước mỗi lần cập nhật, giữ 3 bản. Đổi thành phần lớn thì tăng `installer/BAN-DAY-DU-TOI-THIEU` để bắt cài lại bản đầy đủ.
- GitHub chỉ giữ 3 bản phát hành mới nhất.
- Chỉ cho lưu trên ổ F (đổi bằng biến `BONAO_DRIVE`).

## Cấu trúc kho mã

```
app/bonao.py            máy chủ cục bộ (chỉ dùng thư viện chuẩn Python)
app/web/index.html      giao diện
app/mau-thu-muc/        mẫu thư mục PARA
installer/NaoThu2.nsi   bản cài (NSIS)
installer/launcher.nsi  NaoThu2.exe
installer/cai-dat-ai.cmd   cài Basic Memory + MarkItDown offline khi cài đặt
installer/cau_hinh_ai.py   cấu hình Basic Memory, nối Claude Desktop
installer/requirements.in  gói Python đi kèm
build.sh                đóng gói (Linux / GitHub Actions)
.github/workflows/build.yml  tự đóng gói khi đẩy lên main
VERSION                 số phiên bản
```

## Chạy thử khi phát triển

```bash
python3 app/bonao.py --root ./du-lieu-thu --port 8765
```

## Đóng gói

```bash
sudo apt-get install -y nsis
./build.sh 1.0.0        # -> dist/NaoThu2-CaiDat-1.0.0.exe
```

Ra bản mới trên GitHub: sửa mã, tăng số trong file `VERSION` (ví dụ `1.0.1`), rồi đẩy lên `main`. GitHub Actions tự đóng gói và đăng file `.exe` lên Releases (khoảng 10 phút).

Script kiểm tra đủ 100% gói Python cho Windows, kiểm tra mô hình chạy được không cần mạng, kiểm tra không còn symlink. Thiếu thứ gì là dừng, không ra bản cài lỗi.

## Giấy phép thành phần

Basic Memory (AGPL-3.0), MarkItDown (MIT), Python (PSF), uv (MIT/Apache-2.0), mô hình paraphrase-multilingual-MiniLM-L12-v2 (Apache-2.0). Dùng nội bộ thoải mái. Phân phối lại có sửa đổi Basic Memory thì phải công bố mã nguồn phần đó.
