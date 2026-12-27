# 📚 AskDocs

Biến thư mục tài liệu dự án thành wiki, rồi hỏi đáp với AI ngay trong Obsidian. Dành cho BA, Tester và cả team dự án.

- 📥 **Kéo thả tài liệu:** Word, Excel, PowerPoint, PDF, Markdown, CSV.
- 🧭 **AI viết wiki:** tổng quan, khái niệm, quy tắc, chỗ các tài liệu mâu thuẫn.
- 💬 **Hỏi đáp:** câu trả lời ngắn, ghi tên tài liệu gốc.
- 🔒 **Mỗi dự án một kho riêng** trên máy bạn, dùng tài khoản AI bạn đã đăng nhập. Không cần API key.

## 🚀 Cài đặt

Cần có trước:

- [Obsidian](https://obsidian.md/download)
- Một trong ba, đã đăng nhập: [Claude Code](https://claude.com/claude-code), [Codex](https://developers.openai.com/codex/cli) hoặc [Antigravity CLI](https://antigravity.google/docs/getting-started?tab=cli)

Các bước:

1. Tải [**AskDocs.zip**](https://github.com/sontvwork/askdocs/releases/latest/download/AskDocs.zip) và giải nén.
2. Mở thư mục `installer`, bấm đúp **Cài đặt** (macOS: `Cài đặt.command`, Windows: `Cài đặt.bat`).
3. Bấm đúp **Tạo kho mới** trên Desktop.

Có ảnh từng bước: [Hướng dẫn cài đặt](docs/cai-dat.pdf) · [Hướng dẫn sử dụng](docs/su-dung.pdf)

> [!NOTE]
> **macOS chặn file “Cài đặt”?** Mở System Settings → Privacy & Security, kéo xuống dưới và bấm **Open Anyway**. macOS hỏi vậy vì file được tải từ mạng.

Quen dùng dòng lệnh thì thay bước 1 và 2 bằng một lệnh.

macOS (Terminal):

```bash
cd ~/Downloads && curl -fLO https://github.com/sontvwork/askdocs/releases/latest/download/AskDocs.zip && tar -xf AskDocs.zip && bash "AskDocs/installer/Cài đặt.command"
```

Windows (PowerShell, chưa chạy thử trên máy thật):

```powershell
cd $HOME\Downloads; curl.exe -fLO https://github.com/sontvwork/askdocs/releases/latest/download/AskDocs.zip; Expand-Archive -Force AskDocs.zip .; & ".\AskDocs\installer\Cài đặt.bat"
```

## 🧪 Tình trạng

| | macOS | Windows |
| --- | --- | --- |
| Claude Code | ✅ Đã chạy thật | ⚠️ Chưa thử |
| Codex, Antigravity | ⚠️ Chưa thử | ⚠️ Chưa thử |

---

Giấy phép [MIT](https://github.com/sontvwork/askdocs/blob/main/LICENSE). Đi kèm [Agent Client](https://github.com/RAIT-09/obsidian-agent-client) và [llm-wiki](https://github.com/nvk/llm-wiki) với giấy phép riêng.
