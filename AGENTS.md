# AskDocs: hướng dẫn cho agent bảo trì

Bộ công cụ biến tài liệu dự án thành wiki hỏi đáp trong Obsidian. Người dùng là BA, Tester không quen dòng lệnh: mọi chữ họ nhìn thấy phải là tiếng Việt đơn giản, ngắn.

Cấu trúc, cách phát hành, cách nâng phiên bản: đọc [docs/bao-tri.md](docs/bao-tri.md) khi cần. Trước khi đổi thiết kế hoặc chọn việc làm tiếp: đọc [docs/thiet-ke.md](docs/thiet-ke.md).

## Dễ nhầm

- File này dành cho repo. `template/AGENTS.md` là quy tắc cho AI hỏi đáp **trong kho của người dùng**.
- Push lên `main` chưa tới người dùng. Chỉ `scripts/release.sh` mới tới, và nó chạy code trên máy mọi người bấm “Cập nhật”.

## Luôn giữ

- **Repo công khai:** không commit tài liệu khách hàng, tên thật, email, đường dẫn máy cá nhân. Commit bằng email noreply của GitHub.
- **Chỉ push hoặc phát hành khi được yêu cầu.**
- **Dữ liệu người dùng:** cài và cập nhật không bao giờ ghi vào `source-docs/` (kho cũ: `docs/`), `kb/`, `notes/` của kho.
- **Quyền:** Claude Code chạy ở chế độ auto. Không nới phần chặn trong `template/.claude/settings.json` (cấm sửa tài liệu gốc, cấm đọc ngoài kho, tắt connector) và `autoAllowPermissions: false`.
- **Code bên thứ ba:** không sửa `vendor/` và `template/.obsidian/plugins/agent-client/main.js`, trừ đoạn vá đã ghi trong `NOTICE`.
- **Bản local tách khỏi bản public:** mọi dấu hiệu của bản local chỉ do `scripts/local.sh` thêm lúc chạy, không đưa vào `template/` hay `skills/`.
- **Hai hệ điều hành:** sửa bộ cài macOS thì sửa cả bản Windows. Script macOS phải chạy được trên bash 3.2.
- **Hai số phiên bản bằng nhau:** `KIT` trong `installer/versions.txt` và `version` trong `template/.obsidian/plugins/askdocs/manifest.json`.

## Test

Chạy trước khi báo xong. Test dùng thư mục nhà giả; đừng thử trên `~/.kb` và `~/KhoTriThuc` thật.

```bash
uv run --no-project --with pytest --with "markitdown[docx,pptx,xlsx,xls,pdf]==0.1.7" --with python-docx --with reportlab --with pillow --with xlwt pytest tests/test_kb.py -q
```

```bash
uv run --no-project --with pytest pytest tests/installer -q
```

Muốn xem trong Obsidian thật: nhờ người dùng chạy `scripts/local.sh`. Lệnh này chỉ ghi vào kho `~/KhoTriThuc/AskDocs LOCAL`.

Đừng ghi việc chưa test vào tài liệu hay báo cáo: chủ repo nhờ người khác test trên máy của họ.
