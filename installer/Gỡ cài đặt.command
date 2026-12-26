#!/bin/bash
# Gỡ bộ công cụ kho tri thức. Chỉ xoá những gì ~/.kb/manifest.txt ghi là do bộ cài tạo ra.
# Không đụng tới các kho, uv, Node.js, Obsidian hay trợ lý AI.

set -uo pipefail
export LC_ALL=en_US.UTF-8

ROOT="$HOME/.kb"
MANIFEST="$ROOT/manifest.txt"

# dialog <nội dung> <nút phải> [nút trái]: trả về 0 khi bấm nút phải
dialog() {
  osascript - "Gỡ cài đặt kho tri thức" "$@" <<'OSA' >/dev/null 2>&1
on run argv
  try
    activate
  end try
  if (count of argv) > 3 then
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {item 3 of argv, item 4 of argv} default button 2 cancel button 2
  else
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {item 3 of argv} default button 1
  end if
end run
OSA
}

# ours <đường dẫn>: chỉ nhận đúng các chỗ mà bộ cài có thể ghi, phòng khi manifest bị sửa hoặc hỏng
ours() {
  case "$1" in *..*) return 1 ;; esac
  case "$1" in
    "$ROOT/kb.py"|"$ROOT/template"|"$ROOT/llm-wiki-lint"|"$ROOT/agents.json") ;;
    "$ROOT/Tạo kho mới.command"|"$ROOT/Gỡ cài đặt.command") ;;
    "$ROOT/acp/claude-code-acp"|"$ROOT/acp/codex-acp") ;;
    "$HOME/.claude/skills/kb-ingest"|"$HOME/.agents/skills/kb-ingest"|"$HOME/Desktop/Tạo kho mới.command") ;;
    *) return 1 ;;
  esac
}

main() {
  local p left="" rest=""
  if [ ! -f "$MANIFEST" ]; then
    echo "Không thấy bản cài nào trên máy này."
    dialog "Không thấy bản cài nào trên máy này, nên không có gì để gỡ." "Đóng"
    exit 0
  fi
  if ! dialog "Gỡ bộ công cụ kho tri thức khỏi máy này?

Sẽ xoá: công cụ trong ~/.kb, skill kb-ingest và nút “Tạo kho mới”.

Giữ nguyên: mọi kho và tài liệu của bạn, Obsidian, uv, Node.js và các trợ lý AI. Bạn vẫn đọc được kho bằng Obsidian, nhưng khung chat trong kho sẽ ngừng chạy cho tới khi cài lại." "Gỡ cài đặt" "Không gỡ"; then
    echo "Không gỡ gì."
    exit 0
  fi

  while IFS= read -r p; do
    p="${p#path=}"
    [ "$p" = "$MANIFEST" ] && continue
    if ours "$p"; then
      rm -rf "$p" || left="$left
• $p"
    else
      echo "Bỏ qua dòng lạ trong danh sách: $p"
    fi
  done <<<"$(grep '^path=' "$MANIFEST")"

  if [ -n "$left" ]; then   # giữ manifest để lần sau gỡ tiếp được
    echo "Chưa xoá được:$left"
    dialog "Chưa xoá được hết. Hãy đóng Obsidian rồi chạy “Gỡ cài đặt” lại.

Còn lại:$left" "Đóng"
    exit 1
  fi
  rm -rf "$MANIFEST" "$ROOT/.DS_Store" "$ROOT/.dang-cai"   # .dang-cai: phần còn sót nếu lần cài cuối bị ngắt
  rmdir "$ROOT/acp" "$ROOT" 2>/dev/null
  [ -d "$ROOT" ] && rest="

Thư mục ~/.kb vẫn còn vì có file không do bộ cài tạo, hoặc file của bạn đã được cất trong ~/.kb/backup."
  echo "Đã gỡ xong."
  dialog "Đã gỡ xong. Các kho của bạn còn nguyên.$rest" "Đóng"
}

main "$@"; exit
