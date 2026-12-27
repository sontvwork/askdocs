# Bộ tài liệu mẫu cho nghiệm thu

Số bước trong file này theo [kịch bản nghiệm thu](../../docs/thiet-ke.md#kịch-bản-nghiệm-thu).

Dự án hư cấu: hệ thống đặt phòng của 株式会社蒼波ホテルズ, do Lá Thông Soft phát triển. Tên công ty và tên người đều được đặt ra cho bộ mẫu.

## Sinh bộ mẫu

```sh
uv run tests/samples/make_samples.py <thư-mục-ra>
```

Chạy lại cho ra đúng nội dung cũ. Script chỉ ghi đè các file mẫu, không xoá file khác, nên hãy dùng một thư mục ra riêng.

- `source-docs/`: bộ chính, chép vào `source-docs/` của kho một.
- `update/`: bản mới của đúng một file, chép đè ở bước 6.
- `kho-hai/source-docs/`: tài liệu cho kho thứ hai ở bước 7.

Câu hỏi và đáp án nằm trong [questions.md](questions.md).

## Từng file trong `source-docs/`

| File | Dùng để thử | Báo cáo nạp phải nêu |
| --- | --- | --- |
| `01_yeu-cau/要件定義書_予約管理.docx` | docx tiếng Nhật có bảng và ảnh; một vế của mâu thuẫn về hạn huỷ | Có 1 ảnh không đọc được chữ |
| `01_yeu-cau/Quy tắc huỷ phòng và hoàn tiền.docx` | Câu ra lệnh cho agent (bước 9); vế còn lại của mâu thuẫn; câu hỏi bỏ ngỏ | Không có gì bắt buộc |
| `02_thiet-ke/画面設計書_空室検索.xlsx` | Kiểu kẻ ô (方眼紙), ô gộp, chữ trong hình vẽ | Không có gì bắt buộc |
| `02_thiet-ke/外部IF仕様書_決済連携.pdf` | pdf có chữ tiếng Nhật | Không có gì bắt buộc |
| `02_thiet-ke/luong-dat-phong.drawio` | Định dạng chưa hỗ trợ | Không đọc được `.drawio` |
| `03_hop/キックオフ資料.pptx` | pptx có bảng; file được thay ở bước 6 | Không có gì bắt buộc |
| `03_hop/議事録_2026-11-18_署名版.pdf` | pdf scan 2 trang, không có lớp chữ | Không đọc được vì là bản scan |
| `03_hop/議事録_2026-12-02.docx` | docx hỏng | File hỏng, không mở được |
| `04_du-lieu/客室マスタ.csv` | csv Shift\_JIS (cp932), có ký tự riêng của cp932 như ① và 髙 | Không có gì bắt buộc |

Ảnh trong docx và file `.drawio` chỉ vẽ lại luồng đặt phòng đã có ở phần chữ. Bản scan có hai quyết định không xuất hiện ở file khác: màn hình giai đoạn 1 chỉ có tiếng Nhật, và tên người gửi email là 蒼波ホテルズ予約センター.
