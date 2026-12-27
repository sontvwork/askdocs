# Bảo trì AskDocs

Cho người sửa code. Người dùng đọc [README](../README.md) và [hướng dẫn cài đặt](cai-dat.pdf), [hướng dẫn sử dụng](su-dung.pdf).

## Cấu trúc

| Thư mục | Nội dung | Được cài vào |
| --- | --- | --- |
| `scripts/kb.py` | Tạo kho, chuyển tài liệu sang Markdown, kiểm tra kho. Không gọi AI | `~/.kb/` |
| `vendor/llm-wiki-lint/` | Script lint của nvk/llm-wiki, chép nguyên văn | `~/.kb/` |
| `skills/kb-ingest/` | Hướng dẫn cho agent biên soạn wiki | `~/.claude/skills/`, `~/.agents/skills/` |
| `template/` | Kho mẫu: quy tắc hỏi đáp, trang Home Page, cấu hình Obsidian, plugin Agent Client và plugin AskDocs | `~/.kb/template/` |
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

Test tự động không kiểm được phần AI. Sau khi đổi skill, `template/AGENTS.md` hoặc phiên bản agent, chạy tay bước 3, 4, 6, 7, 9 của [kịch bản nghiệm thu](thiet-ke.md#kịch-bản-nghiệm-thu).

## Thử bản đang sửa trong Obsidian

```bash
scripts/local.sh
```

Lần đầu, lệnh tạo kho `~/KhoTriThuc/AskDocs LOCAL` kèm tài liệu mẫu. Các lần sau, lệnh đưa code đang sửa vào kho đó; tải lại Obsidian là thấy. Không cần commit hay push. Máy phải cài sẵn bản public.

- **Nhận biết:** tên kho, dải cam trên cửa sổ, và nhãn `🧪 LOCAL <phiên bản> · <commit> · đang sửa · <giờ chạy lệnh>` ở thanh dưới cùng.
- **Tách khỏi bản public:** kho dùng `kb.py` của repo và skill `kb-ingest-local`. `~/.kb`, skill `kb-ingest` và các kho khác giữ nguyên. Nút “Cập nhật” bị tắt trong kho này.
- **Người dùng cuối không thấy bản local:** mọi dấu hiệu trên do script thêm lúc chạy. Đừng đưa chúng vào `template/` hay `skills/`; `test_release_has_no_trace_of_the_local_build` kiểm điều này.
- **Không thử được ở đây:** bộ cài, nút “Cập nhật”, Codex, Antigravity và Windows.

Muốn làm lại từ đầu: xoá thư mục kho rồi chạy lại lệnh.

## Tên thư mục tài liệu

Kho mới dùng `source-docs/`. Kho tạo bằng bản 0.3.1 trở về trước dùng `docs/`: `kb.py` tự nhận ra, và `kb.py update` ghi đúng tên đó vào `AGENTS.md`, `Home Page.md` của kho. Muốn chuyển kho cũ sang tên mới: đổi tên thư mục `docs` thành `source-docs`, rồi chạy `kb.py update`. Không phải nạp lại.

## Đổi tên file trong kho mẫu

Trang chính trước đây tên `Tổng quan.md`, nay là `Home Page.md`. `kb.py update` đổi tên file đó trong kho cũ một lần; người dùng đã sửa trang thì bản của họ được cất vào `.askdocs/backup/`. Đổi tên file khác của kho mẫu: thêm một dòng vào `RENAMED` trong `kb.py`.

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
3. Chạy `kb.py update <kho>`: thay quy tắc, plugin và cấu hình của **kho đang mở**. Không đụng tới `source-docs/`, `kb/`, `notes/` và giao diện Obsidian. File AskDocs mà người dùng đã sửa được cất vào `.askdocs/backup/` trong kho.

Kho khác trên cùng máy sẽ hiện nút khi được mở, và chỉ chạy bước 3. Kho tạo trước bản 0.3.0 chưa có plugin này; chạy một lần `uv run --script ~/.kb/kb.py update <kho>` là có.

Ai phát hành được trên repo này thì chạy được code trên máy mọi người dùng bấm “Cập nhật”. Hãy bật xác thực hai bước cho tài khoản GitHub.

## Nâng phiên bản

### MarkItDown

1. Sửa số phiên bản ở bốn chỗ: đầu `scripts/kb.py`, đầu `tests/test_kb.py`, lệnh test trong file này và trong `AGENTS.md`.
2. Chạy `tests/test_kb.py`. `kb.py` có bộ đọc Excel riêng dựa trên `DocumentConverter` và `HtmlConverter` của MarkItDown, nên đây là chỗ dễ hỏng nhất.
3. Nạp bộ mẫu, so báo cáo với bảng trong [tests/samples/README.md](../tests/samples/README.md).

### Plugin Agent Client

Đang dùng 0.13.3, commit `6ba77734ebfeb2eaf76da1da2fb015cbef68e4e5`, giấy phép Apache-2.0. Plugin này cho agent quyền sửa file, nên đọc phần thay đổi trước khi nâng.

1. Tải `main.js`, `manifest.json`, `styles.css` từ [trang phát hành](https://github.com/RAIT-09/obsidian-agent-client/releases), đối chiếu sha256 ghi ở đó.
2. Chép đè vào `template/.obsidian/plugins/agent-client/`. Cập nhật `LICENSE` và `NOTICE` nếu có đổi.
   - Vá lại `main.js`: tìm “Agent Update Available”, thêm `return null;` vào đầu hàm chứa chuỗi đó. Không vá thì khung chat bảo người dùng chạy `npm install -g`, lệnh này không cập nhật bản riêng trong `~/.kb/acp`.
   - Cũng trong `main.js`: tìm “Start a conversation with”, thay cả câu bằng tên agent, thêm class `askdocs-agent-name` và thuộc tính `data-agent`. Đoạn vá đầy đủ nằm trong test ở dòng dưới; phần trình bày nằm trong `styles.css` của plugin AskDocs.
   - Sửa tên hàm, hai đoạn vá và sha256 trong `test_plugin_is_the_release_plus_our_patches`.
   - Phần ẩn các bước AI làm và dòng “Đang đọc tài liệu...” trong `styles.css` của plugin AskDocs dựa vào tên class và icon của `main.js`. `test_hidden_steps_match_the_chat_plugin` báo khi các tên này đổi. Tin nhắn bị ẩn phải cao hơn 0 (đang để `0.05px`): hàm `measureElement` của khung chat coi 0 là chưa đo được và chừa khoảng trống. Muốn xem lại các bước để tìm lỗi: Cmd+P, “Hiện/ẩn các bước AI làm”; lệnh này cũng hiện lại phần trăm ngữ cảnh và ô chế độ quyền.
   - Hộp xin quyền và lỗi được dịch trong `main.js` của plugin AskDocs (`OPTIONS`, `ERRORS`, `explainRequest`). Chữ lạ thì giữ tiếng Anh. Chữ trên nút do phần kết nối `claude-agent-acp` đặt, nên nâng phần đó cũng cần xem lại `dist/permissions/options/`. Câu giải thích chỉ gọi tên lệnh khi khớp đúng hai lệnh của AskDocs trên đúng kho đang mở; đừng nới chỗ này, vì người dùng bấm đồng ý theo câu đó.
3. Giữ `data.json`, và kiểm tra bản mới còn dùng các khoá này:
   - `autoAllowPermissions: false`: AI xin quyền thì để người dùng trả lời.
   - `autoMentionActiveNote: false`: nếu bật, lệnh `/` có thể bị gửi thành văn bản thường.
   - `presetAgents`, `defaultAgentId`, `nodePath`: bộ cài ghi vào `~/.kb/agents.json`, `kb.py init` trộn vào kho.
4. Tạo kho mới, mở bằng Obsidian, bấm Trust, thử nút “Nạp tài liệu” và hộp xin quyền.
5. Sửa số phiên bản và commit trong mục này.

### Font tên agent

Tên agent giữa khung chat dùng Space Grotesk 500, nhúng thẳng trong `styles.css` của plugin AskDocs để máy nào cũng thấy giống nhau mà không cần mạng. Tạo lại: tải `SpaceGrotesk[wght].ttf` và `OFL.txt` từ [google/fonts](https://github.com/google/fonts/tree/main/ofl/spacegrotesk), đổi tên file font thành `sg.ttf`, chạy hai lệnh dưới, rồi thay phần base64 bằng nội dung `sg.woff2` đã mã hoá.

```bash
uvx --from fonttools fonttools varLib.instancer sg.ttf wght=500 -o sg-500.ttf
```

```bash
uvx --from fonttools --with brotli fonttools subset sg-500.ttf --unicodes=20-7E --flavor=woff2 --no-hinting --output-file=sg.woff2
```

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

Có hai bản, mỗi bản vừa một trang: `docs/cai-dat.html` và `docs/su-dung.html`. Chỉ ghi việc người dùng phải tự làm; việc đã tự động thì không ghi. Bản sử dụng còn được chép vào kho mẫu, để mở từ trang Home Page. Sửa xong, xuất lại PDF:

```bash
for n in cai-dat su-dung; do "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --user-data-dir="$(mktemp -d)" --no-pdf-header-footer --print-to-pdf="$PWD/docs/$n.pdf" "file://$PWD/docs/$n.html"; done; cp docs/su-dung.pdf "template/Hướng dẫn sử dụng.pdf"
```

Ảnh chụp từ kho mẫu với dữ liệu hư cấu. Không chụp kho thật của dự án.

## Điều cần giữ

- Không lưu API key; mỗi agent dùng tài khoản người dùng đã đăng nhập.
- `template/.claude/settings.json` giữ ba lớp chặn cho Claude Code: cấm sửa tài liệu gốc, cấm đọc ngoài kho, tắt các connector của tài khoản (Gmail, Drive, Calendar, Notion). Lệnh chạy trên máy vẫn có thể lọt qua hai lớp đầu, phần đó do chế độ auto xét.
- Chế độ auto: Claude Code bỏ qua `"defaultMode": "auto"` ghi trong kho, vì không cho một thư mục tự nới quyền. Để trống `defaultMode` thì phần kết nối `claude-agent-acp` tự vào auto (`resolveInitialPermissionMode` trong `dist/session-mode.js`); nâng phần đó thì xem lại hàm này. Máy đã đặt `defaultMode` trong `~/.claude/settings.json`, hoặc công ty tắt auto, thì theo máy. Mở lại cuộc trò chuyện cũ thì giữ chế độ cũ.
- Cũng file đó đặt model mặc định là `sonnet`, effort `low`, và chỉ hiện bốn tên tắt `fable`, `opus`, `sonnet`, `haiku`. Tên tắt luôn trỏ tới bản mới nhất, nên đừng thay bằng tên có số phiên bản.
- `template/CLAUDE.md` chỉ có `@AGENTS.md`. Sửa quy tắc ở `AGENTS.md`.
- Không commit tài liệu khách hàng hoặc kho đã tạo vào repo này.

## Giấy phép của phần đi kèm

- `vendor/llm-wiki-lint/`: MIT, nvk/llm-wiki.
- `template/.obsidian/plugins/agent-client/`: Apache-2.0, RAIT-09/obsidian-agent-client.
- `template/.obsidian/plugins/askdocs/LICENSE-SpaceGrotesk.txt`: OFL 1.1, font Space Grotesk nhúng trong `styles.css`.
- `template/.obsidian/plugins/askdocs/LICENSE-Lucide.txt`: ISC, icon ngôi sao cho agent chưa có icon riêng, nhúng trong `styles.css`.
- Icon Claude Code, Codex, Antigravity trong `styles.css` của plugin AskDocs: vẽ lại một màu theo logo của Anthropic, OpenAI, Google. Logo là nhãn hiệu của các hãng đó, không thuộc giấy phép của repo; chỉ dùng để người dùng biết đang chat với AI nào.
