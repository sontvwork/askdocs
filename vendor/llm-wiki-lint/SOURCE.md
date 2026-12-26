# Nguồn của llm-wiki-lint

- Repo: https://github.com/nvk/llm-wiki (MIT, xem `LICENSE`)
- Commit: `d60674ff785e5c6d35322657d7839a7c0bdd3ca7` (engine 1.0.0)

| File ở đây | File gốc |
| --- | --- |
| `llm-wiki` | `claude-plugin/bin/llm-wiki` |
| `LICENSE` | `LICENSE` |

Chép nguyên văn, không sửa. `llm-wiki` là một file Python chỉ dùng thư viện chuẩn, nên không tách riêng phần lint. File còn các lệnh khác (`retract`, `archive`, `adapter`...); bộ công cụ này chỉ dùng `lint`.

sha256 của `llm-wiki`: `7ae1d608444d52707edad2082e913bb28463e2e6aeacdb7305d694db0d295706`

## Cách chạy

Thường không gọi trực tiếp: `kb.py check` chạy lint này rồi kiểm thêm phần nguồn. Chạy riêng được trên macOS và Windows, chỉ cần `uv` (hoặc Python từ 3.10):

```
uv run --no-project --python ">=3.10" python -X utf8 llm-wiki lint <workspace>/kb --json --fail-on warning
```

- Luôn truyền đường dẫn `kb/`; nếu không, lệnh sẽ tìm hub ở thư mục home.
- `--fail-on warning`: mã thoát 1 khi có critical hoặc warning. Mặc định thì gợi ý (suggestion) cũng thành mã thoát 1.
- `-X utf8`: cần trên Windows khi in đường dẫn có tiếng Việt hoặc tiếng Nhật.
- Không dùng `--fix`: lệnh này di chuyển file và viết lại index.

## Cách nâng phiên bản

1. Chép hai file trên từ commit mới, đọc phần thay đổi của `run_lint` và các hàm `check_*`.
2. Sửa commit, engine và sha256 trong file này.
3. Chạy lại `tests/test_kb.py`.
