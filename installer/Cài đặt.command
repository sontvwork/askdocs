#!/bin/bash
# Cài bộ công cụ kho tri thức cho người dùng đang đăng nhập. Bấm đúp để chạy, chạy lại lúc nào cũng được.
#
# Mọi thứ được chuẩn bị xong trong ~/.kb/.dang-cai rồi mới đổi vào chỗ thật. Mỗi lần đổi đều ghi nhật ký
# trước, nên lỗi giữa chừng (kể cả mất điện) thì bản cài cũ được trả lại nguyên vẹn.
# Chạy bằng bash 3.2 có sẵn của macOS.
#
# KB_AUTO=1: nút “Cập nhật” trong Obsidian dùng. Không hiện hộp thoại, không cài thêm phần mềm, không đụng tới Desktop.
# KB_TEST_ROOT: chỉ để test, là tiền tố cho các thư mục của hệ thống (/Applications, /opt/homebrew...).

set -uo pipefail
export LC_ALL=en_US.UTF-8

SYS="${KB_TEST_ROOT:-}"
ROOT="$HOME/.kb"
MANIFEST="$ROOT/manifest.txt"
STAGE="$ROOT/.dang-cai"
NEW="$STAGE/moi"
JOURNAL="$STAGE/nhat-ky"
TITLE="Cài đặt AskDocs"
TODO=""        # việc người dùng còn phải tự làm, hiện ở cuối
NOTES=""       # điều cần cho người dùng biết, hiện ở cuối
OWNED=""       # 1 khi tiến trình này đang giữ $STAGE
SRC=(); DEST=()

# ---------- nói chuyện với người dùng ----------

say()  { printf '%s\n' "$*"; }
note() { say "  * $*"; NOTES="$NOTES
• $*"; }
todo() { say "  ! $*"; TODO="$TODO
• $*"; }

# dialog <nội dung> <nút phải> [nút trái]: trả về 0 khi bấm nút phải
dialog() {
  if [ -n "${KB_AUTO:-}" ]; then [ $# -lt 3 ]; return; fi   # chế độ tự chạy: câu hỏi nào cũng coi như không đồng ý
  osascript - "$TITLE" "$@" <<'OSA' >/dev/null 2>&1
on run argv
  try
    activate
  end try
  if (count of argv) > 3 then
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {item 4 of argv, item 3 of argv} default button 2 cancel button 1
  else
    display dialog (item 2 of argv) with title (item 1 of argv) buttons {item 3 of argv} default button 1
  end if
end run
OSA
}

fail() {
  say ""
  say "CHƯA CÀI ĐƯỢC: $*"
  local kept="Máy chưa bị thay đổi gì trong ~/.kb."
  [ -f "$MANIFEST" ] && kept="Bản đã cài trước đó vẫn dùng bình thường."
  dialog "Chưa cài được.

$*

$kept" "Đóng"
  exit 1
}

# fail_log <lý do>: kèm chỗ xem chi tiết kỹ thuật
fail_log() {
  say ""; tail -n 8 "$LOG"
  KEEP_LOG=1
  fail "$1

Chi tiết kỹ thuật để gửi người hỗ trợ: $LOG"
}

# ---------- tìm lệnh có trên máy ----------

# Bấm đúp thì PATH có thể thiếu nơi đặt claude, codex, agy, node, uv: thêm các chỗ hay gặp vào cuối.
search_path() {
  local d p="$PATH"
  for d in "$HOME/.local/bin" "$HOME/.claude/local" "$SYS/opt/homebrew/bin" "$SYS/usr/local/bin" \
           "$HOME/.volta/bin" "$HOME/.asdf/shims" "$HOME/.local/share/mise/shims" "$HOME/.bun/bin" \
           "$HOME/.npm-global/bin" "$HOME/Library/pnpm" "$HOME/.cargo/bin" \
           "$HOME/.local/share/fnm/aliases/default/bin" "$HOME/Library/Application Support/fnm/aliases/default/bin"; do
    p="$p:$d"
  done
  while IFS= read -r d; do
    [ -n "$d" ] && p="$p:$d"
  done <<NVM
$(ls -d "$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -rV)
NVM
  printf '%s' "$p"
}

# find_all <lệnh>: mọi đường dẫn tuyệt đối tìm được, theo thứ tự ưu tiên
find_all() {
  local d dirs
  IFS=: read -r -a dirs <<<"$SEARCH"
  for d in ${dirs[@]+"${dirs[@]}"}; do
    case "$d" in /*) [ -f "$d/$1" ] && [ -x "$d/$1" ] && printf '%s\n' "$d/$1" ;; esac
  done
  return 0
}

find_cmd() { find_all "$1" | head -n 1 | grep . ; }

# version_of <lệnh>: số phiên bản x.y.z đầu tiên mà lệnh in ra, rỗng nếu không có
version_of() { PATH="$SEARCH" "$1" --version </dev/null 2>/dev/null | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -n 1; }

# at_least <có> <cần>
at_least() { [ -n "$1" ] && [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -n 1)" = "$2" ]; }

find_node() {
  local n v
  while IFS= read -r n; do
    [ -n "$n" ] || continue
    v="$(version_of "$n")"
    at_least "$v" "$NODE_MIN.0.0" || continue
    # fnm đặt node trong thư mục tạm của từng cửa sổ Terminal: lấy đường dẫn thật
    case "$n" in *fnm_multishells*) n="$("$n" -p process.execPath)" ;; esac
    printf '%s\n' "$n"; return 0
  done <<NODES
$(find_all node)
NODES
  return 1
}

has_app() { [ -d "$SYS/Applications/$1.app" ] || [ -d "$HOME/Applications/$1.app" ]; }

# ---------- phần mềm cần có ----------

need_uv() {
  UV="$(find_cmd uv)" && { say "  Đã có uv: $UV"; return; }
  local brew how="trình cài chính thức từ astral.sh (đặt vào ~/.local/bin, có thêm một dòng vào cấu hình Terminal của bạn)"
  brew="$(find_cmd brew)" && how="Homebrew"
  dialog "Máy chưa có uv, chương trình miễn phí dùng để chuyển tài liệu của bạn sang dạng wiki.

Cài uv bằng $how?" "Cài uv" "Không cài" || fail "Bộ công cụ không chạy được khi thiếu uv. Khi nào sẵn sàng, bạn bấm đúp “Cài đặt” lại."
  say "  Đang cài uv..."
  if [ -n "$brew" ]; then
    "$brew" install uv >>"$LOG" 2>&1 </dev/null
  else
    curl -LsSf https://astral.sh/uv/install.sh -o "$TMP/uv.sh" >>"$LOG" 2>&1 && sh "$TMP/uv.sh" >>"$LOG" 2>&1 </dev/null
  fi || fail_log "Không cài được uv. Kiểm tra mạng rồi thử lại."
  UV="$(find_cmd uv)" || fail_log "Đã cài uv nhưng không tìm thấy."
}

need_node() {
  NODE="$(find_node)" && { say "  Đã có Node.js: $NODE"; return 0; }
  local brew how="trình cài chính thức từ nodejs.org. macOS sẽ hỏi mật khẩu máy trong cửa sổ cài đặt"
  brew="$(find_cmd brew)" && how="Homebrew"
  dialog "Khung chat cần Node.js từ bản $NODE_MIN, máy này chưa có hoặc đang có bản cũ hơn.

Cài Node.js bằng $how?" "Cài Node.js" "Không cài" || return 1
  say "  Đang cài Node.js..."
  if [ -n "$brew" ]; then
    "$brew" install node >>"$LOG" 2>&1 </dev/null || fail_log "Không cài được Node.js. Kiểm tra mạng rồi thử lại."
  else
    node_pkg
  fi
  NODE="$(find_node)" || fail_log "Đã cài Node.js nhưng không tìm thấy bản từ $NODE_MIN."
}

# Tải bộ cài của nodejs.org, đối chiếu sha256, rồi để cửa sổ cài đặt của macOS lo phần còn lại (không dùng sudo)
node_pkg() {
  local base="https://nodejs.org/dist/latest-v$NODE_LTS.x" sum name
  curl -fsSL "$base/SHASUMS256.txt" -o "$TMP/sums" 2>>"$LOG" &&
    read -r sum name <<<"$(grep '\.pkg$' "$TMP/sums")" && [ -n "$name" ] &&
    curl -fsSL "$base/$name" -o "$TMP/$name" 2>>"$LOG" &&
    (cd "$TMP" && printf '%s  %s\n' "$sum" "$name" | shasum -a 256 -c - >>"$LOG" 2>&1) ||
    fail_log "Không tải được Node.js. Kiểm tra mạng rồi thử lại."
  open "$TMP/$name"
  until find_node >/dev/null; do
    dialog "Cửa sổ cài Node.js đang mở. Bạn làm theo cửa sổ đó cho tới khi báo xong, rồi bấm “Đã cài xong” ở đây." \
      "Đã cài xong" "Dừng" || fail "Node.js chưa được cài xong."
  done
}

find_agents() {
  CLAUDE="$(find_cmd claude)"; CODEX="$(find_cmd codex)"; AGY="$(find_cmd agy)"
  [ -n "$CLAUDE" ] && say "  Có Claude Code: $CLAUDE"
  [ -n "$CODEX" ]  && say "  Có Codex: $CODEX"
  [ -n "$AGY" ]    && say "  Có Antigravity: $AGY"
  local app=""
  if [ -z "$AGY" ] && { has_app "Antigravity" || has_app "Antigravity IDE"; }; then
    app="Máy có ứng dụng Antigravity nhưng chưa có lệnh agy, phần mà khung chat cần. Nếu muốn dùng Antigravity: cài thêm Antigravity CLI tại antigravity.google/docs/getting-started?tab=cli, rồi chạy lại “Cài đặt”."
  fi
  if [ -z "$CLAUDE$CODEX$AGY" ]; then
    fail "Máy chưa có trợ lý AI nào mà bộ công cụ dùng được. Hãy cài và đăng nhập một trong ba, rồi chạy lại “Cài đặt”:
• Claude Code: claude.com/claude-code
• Codex: developers.openai.com/codex/cli
• Antigravity CLI: antigravity.google/docs/getting-started?tab=cli${app:+

$app}"
  fi
  [ -n "$app" ] && note "$app"
  if [ -n "$AGY" ] && ! at_least "$(version_of "$AGY")" "$AGY_MIN"; then
    todo "Cập nhật Antigravity CLI lên bản từ $AGY_MIN, nếu không khung chat có thể không chạy với Antigravity."
  fi
  if [ -n "$CLAUDE" ] && ! at_least "$(version_of "$CLAUDE")" "$CLAUDE_NEW"; then
    todo "Cập nhật Claude Code để khung chat có các model mới nhất: mở Terminal, chạy “claude update”."
  fi
  return 0
}

# ---------- chuẩn bị bản mới trong $NEW ----------

# known <đường dẫn>: có trong danh sách của lần cài trước không
known() { [ -f "$MANIFEST" ] && grep -Fxq "path=$1" "$MANIFEST"; }

add() { SRC+=("$1"); DEST+=("$2"); }

copy() { # copy <nguồn> <tên trong $NEW>. -X: bỏ dấu "tải từ mạng" của macOS
  mkdir -p "$(dirname "$NEW/$2")" && cp -RX "$1" "$NEW/$2" && find "$NEW/$2" -name .DS_Store -delete ||
    fail "Không chép được $(basename "$1"). Kiểm tra ổ đĩa còn chỗ trống không."
}

# adapter <id> <gói> <phiên bản> <light|full>: cầu nối giữa khung chat và agent, cài riêng trong ~/.kb/acp
adapter() {
  local id=$1 pkg="@agentclientprotocol/$2" bin=$2 want="@agentclientprotocol/$2@$3 $4" opt=--include=optional
  local cur="$ROOT/acp/$id" dir="$NEW/acp/$id" npm
  if known "$cur" && [ "$(cat "$cur/kieu-cai.txt" 2>/dev/null)" = "$want" ] && [ -x "$cur/node_modules/.bin/$bin" ]; then
    say "  Phần kết nối $bin đã đúng phiên bản, không cài lại."
    return
  fi
  npm="$(dirname "$NODE")/npm"
  [ -x "$npm" ] || npm="$(find_cmd npm)" || fail "Máy có Node.js nhưng thiếu npm. Hãy cài lại Node.js từ nodejs.org."
  [ "$4" = light ] && opt=--omit=optional
  say "  Đang tải phần kết nối $bin, có thể mất vài phút..."
  mkdir -p "$dir" && printf '{"private":true}\n' >"$dir/package.json"
  # Chạy thử --version để chắc bản vừa tải khởi động được, trước khi đụng tới bản cũ
  PATH="$(dirname "$NODE"):$SEARCH" "$npm" install --prefix "$dir" "$opt" --save-exact --no-audit --no-fund \
      "$pkg@$3" >>"$LOG" 2>&1 </dev/null &&
    "$NODE" "$dir/node_modules/.bin/$bin" --version >>"$LOG" 2>&1 </dev/null ||
    fail_log "Không tải được phần kết nối $bin. Kiểm tra mạng rồi thử lại."
  printf '%s\n' "$want" >"$dir/kieu-cai.txt"
  add "$dir" "$cur"
}

quote() { # chuỗi JSON
  local s=$1
  s="${s//\\/\\\\}"; s="${s//\"/\\\"}"
  printf '"%s"' "$s"
}

# preset <lệnh> <args JSON> <env JSON>; không có lệnh thì tắt agent đó
preset() {
  [ -n "$1" ] || { printf '{ "enabled": false }'; return; }
  printf '{ "command": %s, "args": %s, "env": %s, "enabled": true }' "$(quote "$1")" "$2" "$3"
}

write_agents() {
  local claude_cmd="" codex_cmd="" env="[]" default=antigravity-cli
  if [ -n "$CODEX" ]; then
    codex_cmd="$ROOT/acp/codex-acp/node_modules/.bin/codex-acp"; default=codex-acp
  fi
  if [ -n "$CLAUDE" ]; then
    claude_cmd="$ROOT/acp/claude-code-acp/node_modules/.bin/claude-agent-acp"; default=claude-code-acp
    [ "$CLAUDE_MODE" = light ] && env="[{ \"key\": \"CLAUDE_CODE_EXECUTABLE\", \"value\": $(quote "$CLAUDE") }]"
  fi
  cat >"$NEW/agents.json" <<JSON
{
  "nodePath": $(quote "$NODE"),
  "defaultAgentId": "$default",
  "presetAgents": {
    "claude-code-acp": $(preset "$claude_cmd" "[]" "$env"),
    "codex-acp": $(preset "$codex_cmd" "[]" '[{ "key": "INITIAL_AGENT_MODE", "value": "workspace-write" }]'),
    "antigravity-cli": $(preset "$AGY" '["acp"]' "[]")
  }
}
JSON
  plutil -convert json -o /dev/null "$NEW/agents.json" >>"$LOG" 2>&1 || fail_log "Không ghi được cấu hình agent."
}

write_manifest() {
  local i old
  {
    say "# Bộ cài ghi file này. “Gỡ cài đặt” chỉ xoá những dòng path= dưới đây."
    say "version=$KIT_VERSION"
    say "uv=$UV"
    {
      for i in "${!DEST[@]}"; do if [ -n "${SRC[$i]}" ]; then say "path=${DEST[$i]}"; fi; done
      say "path=$MANIFEST"
      # Phần của lần cài trước mà lần này không đụng tới vẫn là của mình
      if [ -f "$MANIFEST" ]; then
        grep '^path=' "$MANIFEST" | while IFS= read -r old; do if [ -e "${old#path=}" ]; then say "$old"; fi; done
      fi
    } | awk '!seen[$0]++'
  } >"$NEW/manifest.txt" || fail "Không ghi được danh sách đã cài."
}

prepare() {
  local f
  if [ -d "$STAGE" ]; then
    f="$(cat "$STAGE/pid" 2>/dev/null)"
    case "$([ -n "$f" ] && ps -o comm= -p "$f" 2>/dev/null)" in
      *bash*) fail "Một cửa sổ cài đặt khác đang chạy. Hãy chờ cửa sổ đó xong." ;;
    esac
    say "  Lần cài trước bị ngắt giữa chừng, đang khôi phục..."
    rollback || fail "Không khôi phục được lần cài bị ngắt. Hãy gửi thư mục $STAGE cho người hỗ trợ, đừng xoá."
  fi
  mkdir -p "$NEW" "$STAGE/cu" && printf '%s\n' "$$" >"$STAGE/pid" || fail "Không ghi được vào thư mục $ROOT."
  OWNED=1

  copy "$KIT/scripts/kb.py" kb.py;                    add "$NEW/kb.py" "$ROOT/kb.py"
  copy "$KIT/template" template;                      add "$NEW/template" "$ROOT/template"
  copy "$KIT/vendor/llm-wiki-lint" llm-wiki-lint;     add "$NEW/llm-wiki-lint" "$ROOT/llm-wiki-lint"
  for f in "$KIT/installer/macos/$LAUNCHER" "$KIT/installer/$REMOVER"; do
    copy "$f" "$(basename "$f")"; chmod +x "$NEW/$(basename "$f")"
    add "$NEW/$(basename "$f")" "$ROOT/$(basename "$f")"
  done

  if [ -n "$CLAUDE" ]; then
    CLAUDE_MODE=light
    if ! at_least "$(version_of "$CLAUDE")" "$CLAUDE_MIN"; then
      CLAUDE_MODE=full
      note "Claude Code trên máy cũ hơn bản $CLAUDE_MIN nên bộ cài tải kèm một bản riêng (khoảng 420 MB). Muốn gọn hơn: cập nhật Claude Code rồi chạy lại “Cài đặt”."
    fi
    adapter claude-code-acp claude-agent-acp "$CLAUDE_ACP" "$CLAUDE_MODE"
    copy "$KIT/skills/kb-ingest" skill-claude;        add "$NEW/skill-claude" "$HOME/.claude/skills/kb-ingest"
  fi
  if [ -n "$CODEX" ]; then
    adapter codex-acp codex-acp "$CODEX_ACP" full
    # Codex gặp hai skill trùng tên thì không nạp bản nào, nên cất bản ở chỗ cũ đi
    f="$HOME/.codex/skills"
    if [ -e "$f/kb-ingest" ] && ! [ "$f" -ef "$HOME/.agents/skills" ]; then add "" "$f/kb-ingest"; fi
  fi
  # Có người nối ~/.agents/skills và ~/.claude/skills làm một: khi đó một bản là đủ
  if [ -n "$CODEX$AGY" ] && ! { [ -n "$CLAUDE" ] && [ "$HOME/.agents/skills" -ef "$HOME/.claude/skills" ]; }; then
    copy "$KIT/skills/kb-ingest" skill-agents;        add "$NEW/skill-agents" "$HOME/.agents/skills/kb-ingest"
  fi

  write_agents;                                       add "$NEW/agents.json" "$ROOT/agents.json"
  say "  Đang chuẩn bị bộ chuyển tài liệu, lần đầu có thể mất vài phút..."
  "$UV" run --script "$NEW/kb.py" --help >>"$LOG" 2>&1 </dev/null ||
    fail_log "Bộ chuyển tài liệu không chạy được. Kiểm tra mạng rồi thử lại."
  write_manifest;                                     add "$NEW/manifest.txt" "$MANIFEST"
}

# ---------- đổi bản mới vào chỗ thật ----------

exists() { [ -e "$1" ] || [ -L "$1" ]; }

# keep_aside <đường dẫn>: chỗ cất cho file không phải của mình
keep_aside() {
  local name="${1#"$HOME"/}"
  name="${name#.}"
  printf '%s/%s' "$BACKUP" "${name//\//_}"
}

commit() {
  local i dest bak
  for i in "${!DEST[@]}"; do
    dest="${DEST[$i]}"; bak=""
    if exists "$dest"; then
      if known "$dest"; then
        bak="$STAGE/cu/$i"
      else
        bak="$(keep_aside "$dest")"
        mkdir -p "$BACKUP" || return 1
        note "Đã có sẵn “${dest/#$HOME/~}” không do bộ cài này tạo. Bản đó được cất ở “${bak/#$HOME/~}”, không bị xoá."
      fi
    fi
    printf '%s\t%s\n' "$dest" "$bak" >>"$JOURNAL" && mkdir -p "$(dirname "$dest")" || return 1
    if [ -n "$bak" ]; then mv "$dest" "$bak" 2>>"$LOG" || return 1; fi
    if [ -n "${SRC[$i]}" ]; then mv "${SRC[$i]}" "$dest" 2>>"$LOG" || return 1; fi
  done
  rm -f "$JOURNAL"   # từ đây bản mới là bản chính thức
}

# Trả lại bản cũ theo nhật ký, đi từ dòng cuối lên, rồi dọn $STAGE
rollback() {
  local dest bak ok=0
  if [ -f "$JOURNAL" ]; then
    while IFS=$'\t' read -r dest bak; do
      [ -n "$dest" ] || continue
      if [ -z "$bak" ]; then
        rm -rf "$dest" || ok=1
      elif exists "$bak"; then
        rm -rf "$dest" && mv "$bak" "$dest" || ok=1
      fi
    done <<<"$(tail -r "$JOURNAL")"
    [ "$ok" = 0 ] || return 1
  fi
  rm -rf "$STAGE"
  rmdir "$ROOT"/backup/* "$ROOT/backup" "$ROOT/acp" "$ROOT" 2>/dev/null
  return 0
}

cleanup() {
  local code=$?
  trap - EXIT INT TERM HUP
  if [ -n "$OWNED" ] && ! rollback; then
    say "Không trả lại được hết bản cũ. Hãy gửi thư mục $STAGE cho người hỗ trợ, đừng xoá."
  fi
  rm -rf "$TMP"
  [ -n "${KEEP_LOG:-}" ] || rm -f "$LOG"
  exit "$code"
}

# Bản trên Desktop chỉ là lối tắt: macOS có thể không cho ghi vào Desktop, khi đó vẫn coi là cài xong
place_launcher() {
  local dest="$HOME/Desktop/$LAUNCHER" bak
  WHERE="trong thư mục ~/.kb"
  [ -z "${KB_AUTO:-}" ] || return 0   # đọc Desktop từ Obsidian làm macOS hỏi quyền
  [ -d "$HOME/Desktop" ] || return 0
  if exists "$dest" && ! grep -Fxq "path=$dest" "$STAGE/manifest-cu" 2>/dev/null; then
    bak="$(keep_aside "$dest")"
    mkdir -p "$BACKUP" && mv "$dest" "$bak" 2>>"$LOG" || { note "Trên Desktop đã có file khác tên “${LAUNCHER}”, bộ cài để nguyên."; return 0; }
    note "Trên Desktop đã có file khác tên “${LAUNCHER}”. File đó được cất ở “${bak/#$HOME/~}”."
  fi
  if cp -X "$ROOT/$LAUNCHER" "$dest" 2>>"$LOG"; then
    WHERE="trên Desktop (màn hình nền)"
    known "$dest" || printf 'path=%s\n' "$dest" >>"$MANIFEST"
  else
    note "macOS không cho ghi vào Desktop, nên “Tạo kho mới” chỉ nằm trong thư mục ~/.kb."
  fi
}

main() {
  local here f old_version="" names=""
  LAUNCHER="Tạo kho mới.command"; REMOVER="Gỡ cài đặt.command"
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"; KIT="$(dirname "$here")"
  TMP="$(mktemp -d)"; LOG="$(mktemp -t cai-dat-kho-tri-thuc)"; KEEP_LOG=""
  BACKUP="$ROOT/backup/$(date +%Y%m%d-%H%M%S)"
  CLAUDE_MODE=""; NODE=""; SEARCH="$(search_path)"
  trap cleanup EXIT
  trap 'exit 130' INT TERM HUP
  cd "$HOME" || fail "Không mở được thư mục nhà."

  [ "$(uname)" = Darwin ] || fail "File này dành cho macOS. Trên Windows, hãy dùng “Cài đặt.bat”."
  [ "$(id -u)" != 0 ] || fail "Hãy chạy bằng tài khoản của bạn, không dùng sudo."
  for f in installer/versions.txt "installer/macos/$LAUNCHER" "installer/$REMOVER" scripts/kb.py \
           template/AGENTS.md template/.obsidian/plugins/agent-client/main.js template/.obsidian/plugins/askdocs/main.js \
           vendor/llm-wiki-lint/llm-wiki skills/kb-ingest/SKILL.md; do
    [ -f "$KIT/$f" ] || fail "Bộ cài thiếu file $f. Hãy tải lại trọn bộ và giải nén hết trước khi chạy."
  done
  version() { sed -n "s/^$1=//p" "$KIT/installer/versions.txt" | tr -d '\r'; }
  KIT_VERSION="$(version KIT)"; NODE_MIN="$(version NODE_MIN)"; NODE_LTS="$(version NODE_LTS)"
  CLAUDE_ACP="$(version CLAUDE_ACP)"; CLAUDE_MIN="$(version CLAUDE_MIN)"; CLAUDE_NEW="$(version CLAUDE_NEW)"
  CODEX_ACP="$(version CODEX_ACP)"; AGY_MIN="$(version AGY_MIN)"
  [ -f "$MANIFEST" ] && old_version="$(sed -n 's/^version=//p' "$MANIFEST")"

  say "AskDocs, bản $KIT_VERSION${old_version:+ (trên máy đang có bản $old_version)}"
  say ""; say "1/3 Kiểm tra máy"
  find_agents
  need_uv
  if [ -n "$CLAUDE$CODEX" ] && ! need_node; then
    [ -n "$AGY" ] || fail "Khung chat không chạy được với Claude Code hoặc Codex khi thiếu Node.js."
    CLAUDE=""; CODEX=""
    note "Chưa có Node.js nên chỉ cài cho Antigravity. Muốn dùng Claude Code hoặc Codex thì chạy lại “Cài đặt” và đồng ý cài Node.js."
  fi
  has_app Obsidian || todo "Cài Obsidian từ obsidian.md/download. Bạn sẽ xem kho và hỏi đáp trong ứng dụng này."

  say ""; say "2/3 Chuẩn bị"
  prepare

  say ""; say "3/3 Cài vào máy"
  [ -f "$MANIFEST" ] && cp "$MANIFEST" "$STAGE/manifest-cu"
  commit || fail_log "Không ghi được vào máy. Nếu Obsidian đang mở, hãy đóng lại rồi thử lại."
  place_launcher
  # uv nhớ môi trường theo đường dẫn script: chạy một lần ở chỗ thật để lần tạo kho đầu tiên không phải chờ
  "$UV" run --script "$ROOT/kb.py" --help >>"$LOG" 2>&1 </dev/null

  [ -n "$CLAUDE" ] && names="$names, Claude Code"
  [ -n "$CODEX" ] && names="$names, Codex"
  [ -n "$AGY" ] && names="$names, Antigravity"
  say ""; say "ĐÃ CÀI XONG cho ${names#, }."
  dialog "Đã cài xong AskDocs $KIT_VERSION cho ${names#, }.

Bước tiếp theo: bấm đúp “Tạo kho mới” $WHERE.${TODO:+

Việc bạn còn phải làm:$TODO}${NOTES:+

Lưu ý:$NOTES}" "Đóng"
  exit 0
}

main "$@"
