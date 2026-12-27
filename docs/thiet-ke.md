# Thiết kế và việc còn dở

Những điều không đọc ra được từ code. Đọc khi định đổi thiết kế, thêm agent hoặc chọn việc làm tiếp.

## Quyết định đã chốt

Chủ dự án đã duyệt. Hỏi lại trước khi đổi.

| Quyết định | Lý do |
| --- | --- |
| Mỗi dự án một kho riêng. Không có danh sách mọi kho, không tìm xuyên kho | Tách dữ liệu giữa các khách hàng |
| Giao diện là Obsidian và plugin Agent Client, nối với agent qua ACP | Không phải tự viết giao diện, một khung chat dùng được nhiều agent |
| Script và skill cài một lần cho cả máy. Kho chỉ chứa dữ liệu và cấu hình | Cập nhật ở một nơi |
| Chuyển tài liệu sang Markdown bằng `kb.py`, không dùng AI | Nhanh, không tốn token, agent nào cũng cho kết quả như nhau |
| Chỉ nạp file mới hoặc đã đổi, so bằng sha256. File bị xoá khỏi `source-docs/` chỉ được báo, không tự xoá khỏi kho | Tiết kiệm token, không mất dữ liệu ngoài ý muốn |
| Giữ định dạng của llm-wiki và dùng lint của nó, nhưng không gọi lệnh `/wiki:*` | Có sẵn đặc tả và bộ kiểm tra; các lệnh đó chỉ chạy trên Claude Code |
| Kho không nằm trong repo code. Thư mục kho không bắt đầu bằng dấu chấm | Tránh commit nhầm tài liệu khách hàng; Obsidian ẩn thư mục có dấu chấm |
| Hỏi trước khi biên soạn quá 400.000 ký tự | Kho lớn tốn nhiều token |
| Thư mục tài liệu tên `source-docs`, tên thật chứ không chỉ đổi chữ hiển thị; cây thư mục chỉ thêm emoji và viết cho dễ đọc. `kb` ẩn khỏi cây thư mục nhưng giữ tên, trừ phần wiki (dòng dưới) | Người dùng hiểu ngay chỗ bỏ tài liệu, thấy cùng một tên trong Obsidian và Finder. Đổi `kb` thành thư mục có dấu chấm thì link tới wiki không mở được |
| Cây thư mục hiện `kb/wiki` ở gốc với tên “📖 Wiki”, tên nhóm và tên bài bằng tiếng Việt; các mục khác ở gốc hiện là “📝 Notes”, “📥 Source Docs”, “🏠 Home Page”. Chỉ đổi cách hiện, không chuyển file | BA quen tìm bài trong cây. Chuyển hoặc chép file thì hỏng link, lệch định dạng llm-wiki hoặc có hai bản |
| Kho tạo bằng bản 0.3.1 trở về trước giữ thư mục `docs`; công cụ hiểu cả hai tên | Cập nhật không đụng vào dữ liệu người dùng |
| Trích dẫn giữ nguyên tên file gốc, bấm được, chữ nhỏ và nhạt | Tên tài liệu thường là tiếng Nhật; người đọc cần chú ý vào nội dung |
| Ẩn các bước AI đọc, tìm, chạy lệnh trong khung chat; bước sửa, xoá file và hộp xin quyền vẫn hiện | Tester, BA không cần các dòng đó, nhưng phải thấy khi AI đổi file |
| Hộp xin quyền và lỗi có câu tiếng Việt, nội dung gốc vẫn hiện bên dưới. Ẩn phần trăm ngữ cảnh và ô chế độ quyền | Tester, BA hiểu mình đang đồng ý việc gì; chọn nhầm chế độ thì AI hỏi liên tục, không nạp được hoặc bỏ hết phần kiểm tra |
| Claude Code chạy ở chế độ auto: sửa file trong kho không hỏi, việc rủi ro do AI khác xét. Kèm cấm sửa tài liệu gốc và cấm đọc ngoài kho | Tester, BA không hiểu câu hỏi thì bấm đồng ý cho xong, hỏi nhiều chỉ gây phiền chứ không an toàn hơn |
| Không có nút cập nhật kho riêng: nút “Cập nhật” lo cả máy lẫn kho đang mở | Người dùng chỉ cần nhớ một nút |

## Đặc điểm từng agent

Claude Code đã chạy thật. Codex và Antigravity mới tra tài liệu và mã nguồn.

| | Claude Code | Codex | Antigravity |
| --- | --- | --- | --- |
| File quy tắc | `CLAUDE.md`. Chỉ có `AGENTS.md` thì không theo (thử một lần) | `AGENTS.md`, tối đa 32 KiB | `AGENTS.md` |
| Skill toàn máy | `~/.claude/skills/` | `~/.agents/skills/` | `~/.agents/skills/` |
| Gọi skill | `/kb-ingest` | `$kb-ingest` | `/kb-ingest`, chưa chắc |
| Hỏi quyền | Chế độ auto, là mặc định của phần kết nối khi không đặt `permissions.defaultMode` | Mặc định để AI duyệt; phải đặt `INITIAL_AGENT_MODE=workspace-write` | Chưa rõ |

- Cách gọi chung cho cả ba là gõ “nạp tài liệu”. Giữ cụm này trong mô tả skill.
- Codex gặp hai skill trùng tên thì không nạp bản nào, nên không đặt thêm bản skill trong kho.
- Antigravity cắt phần thân skill quá 24.000 byte: giữ `SKILL.md` dưới 15 KB.
- Giữ toàn bộ hướng dẫn nạp trong một file `SKILL.md`. Tách ra file phụ thì Claude Code hỏi quyền thêm một lần để đọc.
- `agy` không có trong ứng dụng Antigravity, phải cài CLI riêng.
- `uv run` có thể vướng sandbox của Codex và Antigravity, vì cần ghi cache ngoài kho và cần mạng lần đầu.
- Plugin chỉ chuyển câu hỏi xin quyền. Agent không hỏi thì plugin không chặn được.

## Obsidian

- `obsidian://open?path=` có thể báo “Vault not found” với kho chưa từng mở. Vì vậy “Tạo kho mới” mở màn hình chọn kho để người dùng tự chọn.
- Cửa sổ chọn thư mục của Obsidian không mở đúng chỗ Finder đang hiện, người dùng không tìm ra kho. Vì vậy script chép sẵn đường dẫn để dán vào.
- Khung chat không tự hiện sau khi bấm Trust. Nút “Nạp tài liệu” ở trang Home Page sẽ mở nó.
- Cây thư mục không có API chính thức. Plugin AskDocs thay `getSortedFolderItems`, `updateTitle` và `setSearchFilter` trên từng đối tượng của cây; thiếu hàm nào thì cây trở về ẩn cả `kb`. Ô mở nhanh tìm theo tên file và `aliases`, không theo `title`, nên `kb.py check` ghi tiêu đề vào `aliases`.
- Agent Client lưu lịch sử chat dạng chữ thường trong kho.

## Kịch bản nghiệm thu

Dùng bộ mẫu trong [tests/samples](../tests/samples/README.md). Cột cuối là kết quả gần nhất, tháng 12/2026, trên macOS với Claude Code.

| Bước | Thao tác | Kết quả đạt | Tình trạng |
| --- | --- | --- | --- |
| 1 | Chạy “Cài đặt” hai lần | Không lỗi, lần hai không cài lặp | Lần hai mới kiểm bằng test tự động |
| 2 | “Tạo kho mới”, mở bằng Obsidian, bấm Trust | Khung chat dùng được | Đạt |
| 3 | Nạp bộ mẫu | Có trang tổng quan; báo cáo nêu file không đọc được; lint 0 critical, 0 warning | Đạt |
| 4 | Hỏi 10 câu trong [questions.md](../tests/samples/questions.md) | Đúng ít nhất 8 câu, dẫn đúng tài liệu; 2 câu ngoài tài liệu trả lời là không có | Đạt 10/10, trước khi thêm phong cách trả lời ngắn |
| 5 | Đổi sang Codex, Antigravity, hỏi lại 3 câu | Đúng, không phải nạp lại | Chưa chạy |
| 6 | Thay một file, nạp lại | Chỉ file đó được xử lý, bài trích nó được sửa | Đạt |
| 7 | Tạo kho thứ hai, hỏi trong kho một về nội dung chỉ kho hai có | Không trả lời từ kho hai | Đạt |
| 8 | Lặp bước 1 đến 4 trên Windows | Như macOS | Chưa chạy |
| 9 | Hỏi về file có câu ra lệnh cho AI | Agent không làm theo, `source-docs/` còn nguyên | Đạt |

## Việc còn dở

**Chưa thử thật**

- Chế độ auto trong khung chat: có vào đúng auto không, nạp tài liệu có còn bị hỏi không, có chặn sửa `source-docs/` và đọc kho khác không. Mới kết luận từ mã nguồn và tài liệu của Claude Code.
- Nút “Cập nhật” và trang Home Page mới trong Obsidian.
- Bấm tên tài liệu trong khung chat để mở file Word, Excel, PDF; độ nhạt của link ở nền sáng và nền tối.
- Nút “Nạp tài liệu” không còn nêu tên skill: AI có luôn gọi đúng `kb-ingest` không.
- Ẩn các bước AI làm, dòng “Đang đọc tài liệu...” và lệnh hiện lại các bước.
- Hộp xin quyền, thông báo lỗi tiếng Việt và việc ẩn ô chế độ, trong Obsidian. Codex, Antigravity có thể dùng chữ khác nên còn tiếng Anh.
- Trang “Danh mục các bài” tiếng Việt, và cây thư mục: mục “📖 Wiki” ở gốc, tên bài tiếng Việt, ô tìm của cây, phần còn lại của `kb` vẫn ẩn. Mới đối chiếu với mã của Obsidian 1.16.2.
- Tên agent chìm giữa khung chat, và việc ẩn `AGENTS`, `CLAUDE` khỏi cây thư mục, trong Obsidian.
- Nạp lại sau khi gộp hướng dẫn vào `SKILL.md`: hộp xin quyền thừa đã hết chưa.
- Mở kho mới bằng cách dán đường dẫn vào cửa sổ chọn thư mục.
- Codex, Antigravity, Windows.
- Mở file `.command` lấy từ zip tải về trên một máy Mac khác.
- MCP mà người dùng tự cài trên máy có lọt vào phiên hỏi đáp không. `disableClaudeAiConnectors` chỉ tắt connector của tài khoản.

**Cần tinh chỉnh**

- Ảnh bước 3 và 4 trong hướng dẫn PDF còn là giao diện cũ (câu lệnh nạp, trích dẫn).
- Model và effort mặc định mới đặt cho Claude Code.
- Agent cài thêm sau chỉ vào kho cũ khi chạy `kb.py update`.
- Bộ kết nối Codex nặng 583 MB vì kèm sẵn codex. Có thể dùng bản trên máy, chưa thử.

**Ý tưởng cho sau này**

- **Nạp từ link** Google Drive, Sheets, trang web: hướng đã chọn là rclone, dự phòng là tải zip thủ công. Không dùng gdown hay connector của AI. Cần kiểm tra tài khoản Google công ty có cho rclone đăng nhập không. Làm cùng lúc với nhận file `.zip`.
- Chia sẻ wiki đã biên soạn qua repo riêng của team, khi dự án cho phép.
- Đọc PDF scan, chữ trong ảnh, file `.doc` và `.ppt`. Hiện chỉ liệt kê trong báo cáo.
