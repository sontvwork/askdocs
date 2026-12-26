#!/bin/bash
# Phát hành bản mới: đóng gói AskDocs.zip và version.json rồi đưa lên GitHub Releases.
# Nút “Cập nhật” trong Obsidian của mọi người đọc đúng hai file này.
#
#   scripts/release.sh "Điểm mới thứ nhất" "Điểm mới thứ hai"
#   scripts/release.sh --pack <thư mục> <commit hoặc tree> "Điểm mới"   chỉ đóng gói, để test
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() { echo "CHƯA PHÁT HÀNH: $*" >&2; exit 1; }

pack() { # pack <thư mục> <commit> <điểm mới...>
  local out=$1 ref=$2 version plugin; shift 2
  version="$(git show "$ref:installer/versions.txt" | sed -n 's/^KIT=//p')"
  plugin="$(git show "$ref:template/.obsidian/plugins/askdocs/manifest.json" | sed -n 's/.*"version": "\(.*\)".*/\1/p')"
  [ "$version" = "$plugin" ] || fail "KIT là $version nhưng plugin askdocs là $plugin. Hai số phải giống nhau."
  mkdir -p "$out"
  git archive --format=zip --prefix=AskDocs/ -o "$out/AskDocs.zip" "$ref"
  python3 -I - "$out" "$version" "$@" <<'PY'
import hashlib, json, sys
out, version, *notes = sys.argv[1:]
sha = hashlib.sha256(open(f"{out}/AskDocs.zip", "rb").read()).hexdigest()
with open(f"{out}/version.json", "w", encoding="utf-8") as f:
    json.dump({"version": version, "sha256": sha, "notes": notes}, f, ensure_ascii=False, indent=2)
PY
  echo "$version"
}

if [ "${1:-}" = --pack ]; then shift; pack "$@"; exit; fi

[ $# -gt 0 ] || fail "Hãy ghi ít nhất một điểm mới, người dùng sẽ đọc nó trước khi bấm Cập nhật."
[ -z "$(git status --porcelain)" ] || fail "Còn thay đổi chưa commit."
git fetch --quiet --tags origin
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || fail "Commit hiện tại chưa phải là main trên GitHub. Hãy push trước."
version="$(pack dist HEAD "$@")"
! git rev-parse -q --verify "refs/tags/v$version" >/dev/null || fail "Đã có bản v$version. Hãy tăng KIT và phiên bản plugin askdocs."
# Tạo bản nháp trước để version.json và AskDocs.zip cùng xuất hiện một lúc
gh release create "v$version" dist/AskDocs.zip dist/version.json --draft --target "$(git rev-parse HEAD)" \
  --title "AskDocs $version" --notes "$(printf -- '- %s\n' "$@")"
gh release edit "v$version" --draft=false --latest
