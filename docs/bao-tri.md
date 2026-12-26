# Bảo trì AskDocs

Cho người sửa code. Người dùng đọc [README](../README.md) và [hướng dẫn một trang](huong-dan.pdf).

## Cấu trúc

| Thư mục | Nội dung | Được cài vào |
| --- | --- | --- |
| `scripts/kb.py` | Tạo kho, chuyển tài liệu sang Markdown, kiểm tra kho. Không gọi AI | `~/.kb/` |
| `vendor/llm-wiki-lint/` | Script lint của nvk/llm-wiki, chép nguyên văn | `~/.kb/` |
| `skills/kb-ingest/` | Hướng dẫn cho agent biên soạn wiki | `~/.claude/skills/`, `~/.agents/skills/` |
| `template/` | Kho mẫu: quy tắc hỏi đáp, trang Tổng quan, cấu hình Obsidian, plugin Agent Client và plugin AskDocs | `~/.kb/template/` |
| `installer/` | Cài, gỡ, “Tạo kho mới” cho macOS và Windows | Nút trên Desktop |
| `tests/` | Test tự động và bộ tài liệu mẫu | Không cài |
| `docs/` | Hướng dẫn cho người dùng | Không cài |

Cài xong, `~/.kb/manifest.txt` liệt kê mọi thứ bộ cài đã tạo; “Gỡ cài đặt” chỉ xoá những mục đó. Kho của người dùng nằm trong `~/KhoTriThuc/`; bộ cài không đụng tới.

## Chạy test

Từ gốc repo, cần `uv`; test bộ cài cần thêm macOS và Node.js.

```bash
uv run --no-project --with pytest --with "markitdown[docx,pptx,xlsx,xls,pdf]==0.1.7" --with python-docx --with reportlab --with pillow --with xlwt pytest tests/test_kb.py
```

```bash
uv run --no-project --with pytest pytest tests/installer
```

Test bộ cài dùng thư mục nhà giả nên không ghi vào máy thật. Thêm `KB_TEST_REAL_NPM=1` phía trước để tải thử gói kết nối thật (khoảng 80 MB).

Test tự động không kiểm được phần AI. Sau khi đổi skill, `template/AGENTS.md` hoặc phiên bản agent, nạp bộ mẫu trong [tests/samples](../tests/samples/README.md) vào một kho mới, hỏi các câu trong [questions.md](../tests/samples/questions.md) và nạp lại sau khi sửa một file.

## Phát hành bản mới

1. Tăng `KIT` trong `installer/versions.txt` và `version` trong `template/.obsidian/plugins/askdocs/manifest.json`. Hai số phải giống nhau.
2. Chạy test, commit, push lên `main`.
3. Chạy lệnh dưới, mỗi điểm mới một chuỗi. Người dùng đọc các dòng này trước khi bấm “Cập nhật”.

```bash
scripts/release.sh "Điểm mới thứ nhất" "Điểm mới thứ hai"
```

Script đóng gói `AskDocs.zip` từ commit hiện tại, ghi số phiên bản và sha256 vào `version.json`, rồi tạo GitHub Release.

### Nút “Cập nhật” hoạt động thế nào

Plugin `template/.obsidian/plugins/askdocs/` đọc `version.json` của bản phát hành mới nhất khi mở kho và mỗi 6 giờ. Có bản mới thì hiện thông báo và một nút ở thanh dưới cùng. Khi người dùng bấm:

1. Tải `AskDocs.zip`, đối chiếu sha256, giải nén vào thư mục tạm.
2. Chạy bộ cài với `KB_AUTO=1`: không hiện hộp thoại, không cài thêm phần mềm. Lỗi giữa chừng thì bản cũ được trả lại.
3. Chạy `kb.py update <kho>`: thay quy tắc, plugin và cấu hình của **kho đang mở**. Không đụng tới `docs/`, `kb/`, `notes/` và giao diện Obsidian. File AskDocs mà người dùng đã sửa được cất vào `.askdocs/backup/` trong kho.

Kho khác trên cùng máy sẽ hiện nút khi được mở, và chỉ chạy bước 3. Kho tạo trước bản 0.3.0 chưa có plugin này; chạy một lần `uv run --script ~/.kb/kb.py update <kho>` là có.

Ai phát hành được trên repo này thì chạy được code trên máy mọi người dùng bấm “Cập nhật”. Hãy bật xác thực hai bước cho tài khoản GitHub.

## Nâng phiên bản

### MarkItDown

1. Sửa số phiên bản ở ba chỗ: đầu `scripts/kb.py`, đầu `tests/test_kb.py`, và lệnh test trong file này.
2. Chạy `tests/test_kb.py`. `kb.py` có bộ đọc Excel riêng dựa trên `DocumentConverter` và `HtmlConverter` của MarkItDown, nên đây là chỗ dễ hỏng nhất.
3. Nạp bộ mẫu, so báo cáo với bảng trong [tests/samples/README.md](../tests/samples/README.md).

### Plugin Agent Client

Đang dùng 0.13.3, commit `6ba77734ebfeb2eaf76da1da2fb015cbef68e4e5`, giấy phép Apache-2.0. Plugin này cho agent quyền sửa file, nên đọc phần thay đổi trước khi nâng.

1. Tải `main.js`, `manifest.json`, `styles.css` từ [trang phát hành](https://github.com/RAIT-09/obsidian-agent-client/releases), đối chiếu sha256 ghi ở đó.
2. Chép đè vào `template/.obsidian/plugins/agent-client/`. Cập nhật `LICENSE` và `NOTICE` nếu có đổi.
   - Vá lại `main.js`: tìm “Agent Update Available”, thêm `return null;` vào đầu hàm chứa chuỗi đó. Không vá thì khung chat bảo người dùng chạy `npm install -g`, lệnh này không cập nhật bản riêng trong `~/.kb/acp`.
   - Sửa tên hàm và sha256 trong `test_plugin_is_the_release_plus_one_patch`.
3. Giữ `data.json`, và kiểm tra bản mới còn dùng các khoá này:
   - `autoAllowPermissions: false`: luôn hỏi quyền.
   - `autoMentionActiveNote: false`: nếu bật, lệnh `/` có thể bị gửi thành văn bản thường.
   - `presetAgents`, `defaultAgentId`, `nodePath`: bộ cài ghi vào `~/.kb/agents.json`, `kb.py init` trộn vào kho.
4. Tạo kho mới, mở bằng Obsidian, bấm Trust, thử nút “Nạp tài liệu” và hộp xin quyền.
5. Sửa số phiên bản và commit trong mục này.

### Script lint

Theo [vendor/llm-wiki-lint/SOURCE.md](../vendor/llm-wiki-lint/SOURCE.md).

### Phần kết nối agent, Node.js

Sửa `installer/versions.txt`; script macOS và Windows cùng đọc file này.

- `CLAUDE_ACP`, `CODEX_ACP`: phiên bản gói `claude-agent-acp` và `codex-acp`.
- `CLAUDE_MIN`: bản Claude Code thấp nhất mà `CLAUDE_ACP` chạy được. Máy có bản cũ hơn sẽ phải tải kèm bản riêng, khoảng 420 MB. Luôn sửa cùng `CLAUDE_ACP`.
- `CLAUDE_NEW`: bản Claude Code đầu tiên có các model mới nhất. Máy có bản cũ hơn vẫn chạy, bộ cài chỉ nhắc chạy `claude update`. Danh sách model trong khung chat do Claude Code trên máy quyết định.
- `AGY_MIN`: bản Antigravity CLI thấp nhất có `agy acp`.
- `NODE_MIN`, `NODE_LTS`: bản Node.js thấp nhất, và bản sẽ cài khi máy chưa có.

## Sửa hướng dẫn

Sửa `docs/huong-dan.html`, rồi xuất lại PDF và kiểm tra vẫn vừa một trang:

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --user-data-dir="$(mktemp -d)" --no-pdf-header-footer --print-to-pdf="$PWD/docs/huong-dan.pdf" "file://$PWD/docs/huong-dan.html"
```

Ảnh chụp từ kho mẫu với dữ liệu hư cấu. Không chụp kho thật của dự án.

## Điều cần giữ

- Không lưu API key; mỗi agent dùng tài khoản người dùng đã đăng nhập.
- `template/.claude/settings.json` bắt Claude Code hỏi quyền và tắt các connector của tài khoản (Gmail, Drive, Calendar, Notion). Bỏ file này thì phiên chat trong kho chạy lệnh không hỏi và đọc được các nguồn đó.
- Cũng file đó đặt model mặc định là `sonnet`, effort `low`, và chỉ hiện bốn tên tắt `fable`, `opus`, `sonnet`, `haiku`. Tên tắt luôn trỏ tới bản mới nhất, nên đừng thay bằng tên có số phiên bản.
- `template/CLAUDE.md` chỉ có `@AGENTS.md`. Sửa quy tắc ở `AGENTS.md`.
- Không commit tài liệu khách hàng hoặc kho đã tạo vào repo này.

## Giấy phép của phần đi kèm

- `vendor/llm-wiki-lint/`: MIT, nvk/llm-wiki.
- `template/.obsidian/plugins/agent-client/`: Apache-2.0, RAIT-09/obsidian-agent-client.
