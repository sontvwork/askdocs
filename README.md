# 📚 AskDocs

Biến thư mục tài liệu dự án thành wiki, rồi hỏi đáp với AI ngay trong Obsidian. Dành cho BA, Tester và cả team dự án.

- 📥 **Kéo thả tài liệu:** Word, Excel, PowerPoint, PDF, Markdown, CSV.
- 🧭 **AI viết wiki:** tổng quan, khái niệm, quy tắc, chỗ các tài liệu mâu thuẫn.
- 💬 **Hỏi đáp:** câu trả lời ngắn, ghi tên tài liệu gốc.
- 🔒 **Mỗi dự án một kho riêng** trên máy bạn, dùng tài khoản AI bạn đã đăng nhập. Không cần API key.

## 🚀 Cài đặt

Cần có trước: [Obsidian](https://obsidian.md/download) và [Claude Code](https://claude.com/claude-code) đã đăng nhập.

1. Tải [**AskDocs.zip**](https://github.com/sontvwork/askdocs/releases/latest/download/AskDocs.zip) và giải nén.
2. Mở thư mục `installer`, bấm đúp **Cài đặt**.
3. Bấm đúp **Tạo kho mới** trên Desktop và làm theo hướng dẫn.

Xem ảnh từng bước trong [hướng dẫn một trang](docs/huong-dan.pdf).

> [!NOTE]
> **macOS chặn file “Cài đặt”?** Mở System Settings → Privacy & Security, kéo xuống dưới và bấm **Open Anyway**. macOS hỏi vậy vì file được tải từ mạng.

Quen dùng Terminal thì chạy một lệnh là đủ:

```bash
cd ~/Downloads && curl -fLO https://github.com/sontvwork/askdocs/releases/latest/download/AskDocs.zip && tar -xf AskDocs.zip && bash "AskDocs/installer/Cài đặt.command"
```

## ⬆️ Cập nhật

Khi có bản mới, Obsidian hiện nút **Cập nhật AskDocs**. Bấm nút là xong, tài liệu và ghi chú được giữ nguyên.

## 🧪 Tình trạng

| | macOS | Windows |
| --- | --- | --- |
| Claude Code | ✅ Đã chạy thật | ⚠️ Chưa thử |
| Codex, Antigravity | ⚠️ Chưa thử | ⚠️ Chưa thử |

## ⚠️ Trước khi nạp tài liệu

Nội dung tài liệu được gửi tới dịch vụ AI bạn đang đăng nhập. Chỉ nạp tài liệu mà dự án cho phép dùng với AI.

## 🛠️ Dành cho người phát triển

Cấu trúc, test và cách phát hành: [docs/bao-tri.md](docs/bao-tri.md).

Giấy phép [MIT](LICENSE). Đi kèm [Agent Client](https://github.com/RAIT-09/obsidian-agent-client) (Apache-2.0, có một chỗ sửa ghi trong NOTICE) và script lint của [llm-wiki](https://github.com/nvk/llm-wiki) (MIT).
