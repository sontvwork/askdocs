#!/bin/bash
# Thử code đang sửa trong một kho riêng, không cần commit hay push. Dành cho người phát triển, chỉ chạy trên macOS.
#
#   scripts/local.sh
#
# Lần đầu: tạo kho “AskDocs LOCAL” kèm tài liệu mẫu. Các lần sau: đưa code mới nhất trong repo vào kho đó.
# Kho này dùng kb.py của repo và skill riêng kb-ingest-local. ~/.kb, skill kb-ingest và các kho khác không bị đụng tới.
#
# Mọi dấu hiệu nhận biết bản local chỉ được thêm vào bản sao tạm của template/. Đừng đưa chúng vào template/ hay skills/:
# hai thư mục đó tới tay người dùng.
set -euo pipefail
export LC_ALL=en_US.UTF-8
cd "$(dirname "${BASH_SOURCE[0]}")/.."

REPO="$PWD"
VAULT="$HOME/KhoTriThuc/AskDocs LOCAL"
MARK="$VAULT/.askdocs/local"   # chỉ kho do script này tạo mới có file này

fail() { echo "CHƯA CHẠY ĐƯỢC: $*" >&2; exit 1; }

[ -f "$HOME/.kb/agents.json" ] || fail "Máy chưa cài bản public. Hãy chạy “Cài đặt” trước, kho thử cần phần kết nối AI của bản đó."
if [ -e "$VAULT" ] && [ ! -f "$MARK" ]; then
  fail "Đã có “${VAULT}” nhưng không phải do script này tạo xong. Hãy xem lại và đổi tên hoặc xoá nó."
fi
UV="$(command -v uv || sed -n 's/^uv=//p' "$HOME/.kb/manifest.txt" 2>/dev/null)"
[ -n "$UV" ] || fail "Không tìm thấy uv."

label="🧪 LOCAL $(sed -n 's/^KIT=//p' installer/versions.txt | tr -d '\r') · $(git rev-parse --short HEAD)"
[ -z "$(git status --porcelain -- template skills vendor scripts/kb.py)" ] || label="$label · đang sửa"
label="$label · $(date +%H:%M)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp -R template "$TMP/template"
mkdir -p "$TMP/template/.claude/skills" "$TMP/template/.obsidian/snippets"
cp -R skills/kb-ingest "$TMP/template/.claude/skills/kb-ingest-local"

python3 -I - "$TMP/template" "$REPO" "$label" <<'PY'
import json, sys
from pathlib import Path

root, repo, label = Path(sys.argv[1]), sys.argv[2], sys.argv[3]


def swap(rel, *pairs):
    text = (root / rel).read_text("utf-8")
    for old, new in pairs:
        if old not in text:
            sys.exit(f"CHƯA CHẠY ĐƯỢC: không còn thấy {old!r} trong {rel}, hãy sửa scripts/local.sh cho khớp.")
        text = text.replace(old, new)
    (root / rel).write_text(text, "utf-8")


def add(rel, extra):
    data = json.loads((root / rel).read_text("utf-8"))
    (root / rel).write_text(json.dumps({**data, **extra}, ensure_ascii=False, indent=2) + "\n", "utf-8")


# Tên skill phải khác bản public: trùng tên thì Claude Code chạy bản trong ~/.claude/skills
swap(".claude/skills/kb-ingest-local/SKILL.md", ("name: kb-ingest\n", "name: kb-ingest-local\n"),
     ("<home>/.kb/kb.py", f"{repo}/scripts/kb.py"), ("`~/.kb/`", f"`{repo}/scripts/`"))
swap("AGENTS.md", ("skill `kb-ingest`", "skill `kb-ingest-local`"))
add(".claude/settings.json", {"skillOverrides": {"kb-ingest": "off"}})
# Bấm “Cập nhật” ở đây sẽ cài bản public vào máy và ghi đè kho thử
swap(".obsidian/plugins/askdocs/main.js", ("  async check(asked = false) {\n", "  async check(asked = false) {\n"
     '    if (asked) new Notice("Đây là bản local. Để cập nhật, chạy scripts/local.sh.");\n    return;\n'),
     ('const tool = () => path.join(root(), "kb.py");', f"const tool = () => {json.dumps(repo + '/scripts/kb.py')};"))
add(".obsidian/appearance.json", {"enabledCssSnippets": ["askdocs-local"]})
(root / ".obsidian/snippets/askdocs-local.css").write_text(f"""/* scripts/local.sh ghi file này */
body::after {{
  content: "";
  position: fixed;
  inset: 0 0 auto 0;
  height: 4px;
  background: #f97316;
  z-index: 9999;
  pointer-events: none;
}}
.status-bar::before {{
  content: {json.dumps(label, ensure_ascii=False)};
  align-self: center;
  padding: 0 8px;
  border-radius: 4px;
  background: #f97316;
  color: #000;
  font-weight: 600;
  white-space: nowrap;
}}
""", "utf-8")
PY

kb() { KB_TEMPLATE="$TMP/template" KB_AGENTS="$HOME/.kb/agents.json" "$UV" run --script scripts/kb.py "$@" >"$TMP/ket-qua.json"; }

next_step() {
  # Chỉ đọc danh sách kho của Obsidian, để biết kho này đã được mở lần nào chưa
  if grep -qF "AskDocs LOCAL" "$HOME/Library/Application Support/obsidian/obsidian.json" 2>/dev/null; then
    echo "Trong Obsidian: Cmd+P, chọn “Reload app without saving”. Nếu đổi skill hoặc quy tắc, mở hội thoại mới."
    return
  fi
  printf '%s' "$VAULT" | pbcopy
  echo "
Mở kho trong Obsidian (chỉ làm một lần). Đường dẫn kho đã được chép sẵn vào clipboard:
  1. Ở dòng “Open folder as vault”, bấm Open.
  2. Khi cửa sổ chọn thư mục hiện ra, bấm Cmd+Shift+G, rồi Cmd+V, rồi Enter.
     Cách khác: kéo thư mục “AskDocs LOCAL” từ Finder thả vào cửa sổ đó.
  3. Bấm Open, rồi bấm Trust."
  open -R "$VAULT"
  open "obsidian://choose-vault" || echo "Không tự mở được Obsidian, bạn hãy mở tay."
}

if [ -f "$MARK" ]; then
  kb update "$VAULT"
  echo "Đã đưa code mới vào kho “AskDocs LOCAL”: $label"
  next_step
  exit
fi

kb init "$VAULT"
touch "$MARK"
if "$UV" run --script tests/samples/make_samples.py "$TMP/mau" >"$TMP/mau.txt" 2>&1; then
  cp -R "$TMP/mau/source-docs/." "$VAULT/source-docs/"
else
  tail -n 3 "$TMP/mau.txt" >&2
  echo "Chưa tạo được tài liệu mẫu. Kho vẫn dùng được, bạn tự chép tài liệu vào source-docs."
fi
echo "Đã tạo kho “AskDocs LOCAL”: $label"
next_step
