#!/bin/bash
# Tạo một kho tri thức mới trong ~/KhoTriThuc rồi chỉ người dùng mở nó bằng Obsidian. Bấm đúp để chạy.
# Không sửa cấu hình của Obsidian: người dùng tự chọn thư mục và tự bấm Trust.

set -uo pipefail
export LC_ALL=en_US.UTF-8

ROOT="$HOME/.kb"
BASE="$HOME/KhoTriThuc"   # không đặt trong Documents hay Desktop, vì iCloud có thể đồng bộ tài liệu khách hàng lên mạng
TITLE="Tạo kho mới"

message() {
  osascript - "$TITLE" "$1" <<'OSA' >/dev/null 2>&1
on run argv
  try
    activate
  end try
  display dialog (item 2 of argv) with title (item 1 of argv) buttons {"Đóng"} default button 1
end run
OSA
}

stop() { printf '%s\n' "$1"; message "$1"; exit 1; }

# ask_name <lời nhắc> <tên điền sẵn>: in tên đã nhập; trả về khác 0 khi bấm Huỷ
ask_name() {
  osascript - "$TITLE" "$1" "$2" <<'OSA' 2>/dev/null
on run argv
  try
    activate
  end try
  set r to display dialog (item 2 of argv) with title (item 1 of argv) default answer (item 3 of argv) buttons {"Huỷ", "Tạo kho"} default button 2 cancel button 1
  return text returned of r
end run
OSA
}

# name_problem <tên>: in lý do không dùng được, không in gì nếu tên dùng được
name_problem() {
  case "$1" in
    "")   echo "Bạn chưa nhập tên." ;;
    .*)   echo "Tên không được bắt đầu bằng dấu chấm, vì Obsidian ẩn các thư mục như vậy." ;;
    *.)   echo "Tên không được kết thúc bằng dấu chấm." ;;
    */*|*\\*|*:*|*\**|*\?*|*\"*|*\<*|*\>*|*\|*|*[[:cntrl:]]*)
          echo "Tên không được chứa các ký tự / \\ : * ? \" < > |" ;;
    *)    if [ "${#1}" -gt 80 ]; then echo "Tên dài quá 80 ký tự."
          elif [ -e "$BASE/$1" ] || [ -L "$BASE/$1" ]; then echo "Đã có kho tên “$1”. Hãy chọn tên khác."; fi ;;
  esac
}

main() {
  local uv name problem prompt dest warn pick i=0 extra="" opened="Obsidian đang mở màn hình chọn kho."
  local first="Đặt tên cho kho, ví dụ: Dự án A

Kho được tạo trong thư mục KhoTriThuc ở thư mục nhà của bạn. Mỗi dự án nên có một kho riêng."

  uv="$(sed -n 's/^uv=//p' "$ROOT/manifest.txt" 2>/dev/null)"
  if [ -z "$uv" ] || [ ! -x "$uv" ]; then   # uv được cài lại ở chỗ khác
    uv="$(PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin" command -v uv)"
  fi
  if [ -z "$uv" ] || [ ! -f "$ROOT/kb.py" ]; then
    stop "Máy này chưa cài bộ công cụ kho tri thức, hoặc bản cài bị thiếu. Hãy bấm đúp “Cài đặt” trong bộ cài rồi thử lại."
  fi

  name=""; prompt="$first"
  while :; do
    name="$(ask_name "$prompt" "$name")" || { echo "Đã huỷ, không tạo gì."; exit 0; }
    name="$(printf '%s' "$name" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    problem="$(name_problem "$name")"
    [ -n "$problem" ] || break
    prompt="$problem

$first"
  done

  dest="$BASE/$name"
  echo "Đang tạo kho “${name}”..."
  OUT="$(mktemp -d)"
  trap 'rm -rf "$OUT"' EXIT
  cd "$HOME" && mkdir -p "$BASE" || stop "Không tạo được thư mục $BASE."
  if ! "$uv" run --script "$ROOT/kb.py" init "$dest" >"$OUT/ket-qua.json" 2>"$OUT/loi.txt" </dev/null; then
    rm -rf "$dest"   # vừa kiểm tra ở trên là chưa có, nên đây chỉ là phần tạo dở
    stop "Chưa tạo được kho “${name}”.

$(grep '^kb: ' "$OUT/loi.txt" | sed 's/^kb: //' | tail -n 1 | grep . || tail -n 3 "$OUT/loi.txt")"
  fi
  while warn="$(plutil -extract "warnings.$i" raw -o - "$OUT/ket-qua.json" 2>/dev/null)"; do
    extra="$extra

Lưu ý: $warn"
    i=$((i + 1))
  done

  open -R "$dest"
  # Cửa sổ chọn thư mục của Obsidian không biết Finder đang ở đâu, nên chép sẵn đường dẫn để người dùng dán vào
  if printf '%s' "$dest" | pbcopy 2>/dev/null; then
    pick="bấm Cmd+Shift+G, rồi Cmd+V, rồi Enter. Đường dẫn kho đã được chép sẵn.
    Cách khác: kéo thư mục “${name}” từ Finder thả vào cửa sổ đó."
  else
    pick="kéo thư mục “${name}” từ Finder thả vào cửa sổ đó."
  fi
  # Kho chưa từng mở thì obsidian://open?path= có thể báo "Vault not found", nên mở màn hình chọn kho
  open "obsidian://choose-vault" 2>/dev/null ||
    opened="Không mở được Obsidian. Hãy cài Obsidian từ obsidian.md/download rồi mở lên."
  echo "Đã tạo kho: $dest"
  message "Đã tạo kho “${name}”.

$opened Bạn làm tiếp bốn bước:

1. Ở dòng “Open folder as vault”, bấm Open.
2. Khi cửa sổ chọn thư mục hiện ra, $pick
3. Bấm Open.
4. Khi Obsidian hỏi có tin tưởng kho này không, bấm “Trust”.

Bạn chỉ làm việc này một lần cho mỗi kho.$extra"
}

main "$@"; exit
