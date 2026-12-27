"""Test bộ cài trên macOS. Chạy từ gốc repo:

    uv run --no-project --with pytest pytest tests/installer

HOME luôn là thư mục tạm; claude, codex, agy, npm, open, osascript là lệnh giả, nên không có hộp thoại nào hiện ra
và thư mục nhà thật không bị ghi. node và uv là bản thật (lần đầu cần mạng để uv tải MarkItDown vào cache riêng của test).

Thêm KB_TEST_REAL_NPM=1 để chạy cả bài tải gói claude-agent-acp thật (khoảng 80 MB).
Script Windows chỉ được kiểm bảng mã, xuống dòng và dấu nháy; không chạy ở đây.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
INSTALL, REMOVE, CREATE = "Cài đặt.command", "Gỡ cài đặt.command", "Tạo kho mới.command"
VERSIONS = dict(line.split("=", 1) for line in (REPO / "installer/versions.txt").read_text("utf-8").splitlines()
                if "=" in line and not line.startswith("#"))
NODE, NPM, UV = (shutil.which(c) for c in ("node", "npm", "uv"))

pytestmark = pytest.mark.skipif(sys.platform != "darwin" or not (NODE and UV), reason="cần macOS, node và uv")

# Ghi lại nội dung hộp thoại; trả lời theo từng dòng trong $STUB/answers, hết dòng thì bấm nút phải
OSASCRIPT = r"""#!/bin/bash
cat >/dev/null
shift
printf '%s\n' "$@" "=====" >>"$STUB/dialogs"
read -r answer <"$STUB/answers"
sed -i '' 1d "$STUB/answers"
[ "$answer" = "<huỷ>" ] && exit 1
if [ "$1" = "Tạo kho mới" ] && [ $# = 3 ]; then
  [ -n "$answer" ] || exit 1
  printf '%s\n' "${answer/<trống>/}"
fi
exit 0
"""
# Tạo gói giả ở đúng chỗ npm sẽ đặt
FAKE_NPM = r"""#!/bin/bash
printf '%s\n' "$*" >>"$STUB/npm"
[ -f "$STUB/npm-fail" ] && { echo "npm error network" >&2; exit 1; }
while [ $# -gt 0 ]; do case "$1" in --prefix) dir=$2; shift ;; @*) spec=$1 ;; esac; shift; done
name="${spec%@*}"; bin="${name##*/}"
mkdir -p "$dir/node_modules/.bin" "$dir/node_modules/$name"
echo "console.log('${spec##*@}')" >"$dir/node_modules/$name/index.js"
ln -s "../$name/index.js" "$dir/node_modules/.bin/$bin"
chmod +x "$dir/node_modules/$name/index.js"
"""


class Mac:
    """Một máy Mac giả: thư mục nhà, thư mục hệ thống và các lệnh."""

    def __init__(self, tmp: Path, cache: Path):
        self.home, self.sys, self.bin, self.stub = (tmp / n for n in ("nhà của Bảo", "sys", "bin", "stub"))
        self.kit = tmp / "Bộ cài kho"
        for d in (self.home / "Desktop", self.sys / "Applications/Obsidian.app", self.bin, self.stub):
            d.mkdir(parents=True)
        for part in ("scripts", "template", "skills", "vendor", "installer"):
            shutil.copytree(REPO / part, self.kit / part, ignore=shutil.ignore_patterns("__pycache__"))
        (self.stub / "answers").touch()
        self.command("osascript", OSASCRIPT)
        self.command("npm", FAKE_NPM)
        self.command("open", '#!/bin/bash\nprintf "%s\\n" "$*" >>"$STUB/open"\n')
        self.command("pbcopy", '#!/bin/bash\n[ -f "$STUB/pbcopy-fail" ] && exit 1\ncat >"$STUB/clipboard"\n')
        self.command("curl", "#!/bin/bash\nexit 7\n")  # không test nào được tự tải trình cài từ mạng
        (self.bin / "node").symlink_to(NODE)
        (self.bin / "uv").symlink_to(UV)
        self.env = {"HOME": str(self.home), "STUB": str(self.stub), "KB_TEST_ROOT": str(self.sys),
                    "PATH": f"{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin", "TMPDIR": str(tmp),
                    "UV_CACHE_DIR": str(cache), "UV_PYTHON": str(Path(sys.base_prefix) / "bin/python3")}

    def command(self, name: str, text: str, where: Path | None = None):
        f = (where or self.bin) / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.unlink(missing_ok=True)
        f.write_text(text, "utf-8")
        f.chmod(0o755)

    def agent(self, name: str, version: str = "9.9.9", where: Path | None = None):
        self.command(name, f"#!/bin/bash\necho '{version} ({name})'\n", where)

    def run(self, script: Path, *answers: str, **env) -> subprocess.CompletedProcess:
        assert self.home != Path.home() and self.home.is_relative_to(self.kit.parent)
        (self.stub / "dialogs").unlink(missing_ok=True)
        (self.stub / "answers").write_text("".join(a + "\n" for a in answers), "utf-8")
        r = subprocess.run([str(script)], env={**self.env, **env}, cwd="/", capture_output=True, text=True, timeout=600)
        print(r.stdout, r.stderr)
        assert "unbound variable" not in r.stderr and "command not found" not in r.stderr
        return r

    def install(self, *answers: str, **env):
        return self.run(self.kit / "installer" / INSTALL, *answers, **env)

    def create(self, *answers: str):
        return self.run(self.home / ".kb" / CREATE, *answers)

    def log(self, name: str) -> str:
        f = self.stub / name
        return f.read_text("utf-8") if f.exists() else ""

    @property
    def agents(self) -> dict:
        return json.loads((self.home / ".kb/agents.json").read_text("utf-8"))

    def snapshot(self) -> dict:
        """Nội dung mọi file trong thư mục nhà."""
        out = {}
        for f in sorted(self.home.rglob("*")):
            rel = f.relative_to(self.home).as_posix()
            if f.is_symlink():
                out[rel] = os.readlink(f)
            elif f.name == "manifest.txt":  # thứ tự các dòng không quan trọng
                out[rel] = sorted(f.read_text("utf-8").splitlines())
            elif f.is_file():
                out[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
        return out

    def set_version(self, **new):
        f = self.kit / "installer/versions.txt"
        f.write_text("".join(f"{k}={v}\n" for k, v in {**VERSIONS, **new}.items()), "utf-8")


@pytest.fixture(scope="session")
def cache(tmp_path_factory):
    return Path(os.environ.get("UV_CACHE_DIR") or tmp_path_factory.getbasetemp().parent / "kb-installer-uv-cache")


@pytest.fixture
def mac(tmp_path, cache):
    return Mac(tmp_path, cache)


@pytest.fixture
def installed(mac):
    mac.agent("claude")
    assert mac.install().returncode == 0
    return mac


# ---------- cài ----------

def test_first_install(mac):
    mac.agent("claude", where=mac.home / ".local/bin")  # không có trong PATH
    r = mac.install()
    assert r.returncode == 0
    kb = mac.home / ".kb"
    for f in ("kb.py", "template/AGENTS.md", "llm-wiki-lint/llm-wiki", "agents.json", "manifest.txt"):
        assert (kb / f).is_file(), f
    for f in (kb / CREATE, kb / REMOVE, mac.home / "Desktop" / CREATE):
        assert os.access(f, os.X_OK), f
    assert (mac.home / ".claude/skills/kb-ingest/SKILL.md").is_file()
    assert not (mac.home / ".agents").exists()
    assert not (kb / ".dang-cai").exists() and not (kb / "backup").exists()
    assert "--omit=optional" in mac.log("npm") and f"claude-agent-acp@{VERSIONS['CLAUDE_ACP']}" in mac.log("npm")

    a = mac.agents
    claude = a["presetAgents"]["claude-code-acp"]
    assert a["defaultAgentId"] == "claude-code-acp" and a["nodePath"] == str(mac.bin / "node")
    assert claude["enabled"] and claude["args"] == [] and os.access(claude["command"], os.X_OK)
    assert claude["env"] == [{"key": "CLAUDE_CODE_EXECUTABLE", "value": str(mac.home / ".local/bin/claude")}]
    assert a["presetAgents"]["codex-acp"] == a["presetAgents"]["antigravity-cli"] == {"enabled": False}
    assert "Đã cài xong" in mac.log("dialogs")


def test_second_install_changes_nothing(installed):
    before, inode = installed.snapshot(), (installed.home / ".kb/acp/claude-code-acp").stat().st_ino
    r = installed.install()
    assert r.returncode == 0 and "không cài lại" in r.stdout
    assert installed.snapshot() == before
    assert (installed.home / ".kb/acp/claude-code-acp").stat().st_ino == inode
    assert len(installed.log("npm").splitlines()) == 1


def test_update_replaces_old_files(installed):
    (installed.kit / "template/Mới.md").write_text("mới", "utf-8")
    (installed.kit / "template/CLAUDE.md").unlink()
    installed.set_version(KIT="9.0.0", CLAUDE_ACP="0.200.0")
    r = installed.install()
    assert r.returncode == 0 and f"đang có bản {VERSIONS['KIT']}" in r.stdout
    kb = installed.home / ".kb"
    assert (kb / "template/Mới.md").is_file() and not (kb / "template/CLAUDE.md").exists()
    assert "version=9.0.0" in (kb / "manifest.txt").read_text("utf-8")
    assert "claude-agent-acp@0.200.0 light" in (kb / "acp/claude-code-acp/kieu-cai.txt").read_text("utf-8")


def test_only_codex(mac):
    mac.agent("codex")
    old = mac.home / ".codex/skills/kb-ingest"  # Codex không nạp skill nào nếu trùng tên với bản ở ~/.agents
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("cũ", "utf-8")
    assert mac.install().returncode == 0
    assert (mac.home / ".agents/skills/kb-ingest/SKILL.md").is_file()
    assert not (mac.home / ".claude").exists() and not old.exists()
    assert [f.read_text("utf-8") for f in mac.home.glob(".kb/backup/*/codex_skills_kb-ingest/SKILL.md")] == ["cũ"]
    a = mac.agents
    assert a["defaultAgentId"] == "codex-acp" and not a["presetAgents"]["claude-code-acp"]["enabled"]
    assert a["presetAgents"]["codex-acp"]["env"] == [{"key": "INITIAL_AGENT_MODE", "value": "workspace-write"}]
    assert "--include=optional" in mac.log("npm")


def test_only_antigravity_needs_no_node(mac):
    mac.agent("agy", "1.5.30")
    (mac.bin / "node").unlink()
    assert mac.install().returncode == 0
    assert mac.log("npm") == "" and mac.agents["nodePath"] == ""
    assert mac.agents["presetAgents"]["antigravity-cli"] == {
        "command": str(mac.bin / "agy"), "args": ["acp"], "env": [], "enabled": True}
    assert "Cập nhật Antigravity" not in mac.log("dialogs")


def test_no_agent_stops_before_touching_anything(mac):
    (mac.sys / "Applications/Antigravity.app").mkdir()
    (mac.bin / "uv").unlink()  # cũng không được mời cài uv khi chưa có agent
    r = mac.install()
    assert r.returncode == 1 and mac.snapshot() == {} and not (mac.home / ".kb").exists()
    assert "chưa có trợ lý AI" in mac.log("dialogs") and "chưa có lệnh agy" in mac.log("dialogs")


def test_old_claude_gets_full_package_then_light_after_update(mac):
    mac.agent("claude", "2.1.300")
    assert mac.install().returncode == 0
    assert "--include=optional" in mac.log("npm") and mac.agents["presetAgents"]["claude-code-acp"]["env"] == []
    assert "cũ hơn bản" in mac.log("dialogs")
    mac.agent("claude", "2.1.327")
    assert mac.install().returncode == 0
    assert "claude update" in mac.log("dialogs")  # đủ để chạy, nhưng chưa có model mới
    assert mac.agents["presetAgents"]["claude-code-acp"]["env"] and len(mac.log("npm").splitlines()) == 2


def test_claude_and_codex_with_shared_skill_folder(mac):
    mac.agent("claude"), mac.agent("codex")
    (mac.home / ".claude/skills").mkdir(parents=True)
    (mac.home / ".agents").mkdir()
    (mac.home / ".agents/skills").symlink_to(mac.home / ".claude/skills")
    for _ in range(2):
        assert mac.install().returncode == 0
        assert (mac.home / ".agents/skills/kb-ingest/SKILL.md").is_file()
        assert not (mac.home / ".kb/backup").exists()
    assert mac.agents["defaultAgentId"] == "claude-code-acp"


def test_missing_obsidian_is_a_reminder(mac):
    mac.agent("claude")
    (mac.sys / "Applications/Obsidian.app").rmdir()
    assert mac.install().returncode == 0
    assert "Cài Obsidian" in mac.log("dialogs")


def test_uv_and_node_are_installed_only_after_consent(mac):
    mac.agent("claude")
    (mac.bin / "uv").unlink(), (mac.bin / "node").unlink()
    mac.command("brew", f'#!/bin/bash\necho "$*" >>"$STUB/brew"\ncase $2 in uv) ln -s "{UV}" "{mac.bin}/uv" ;; node) ln -s "{NODE}" "{mac.bin}/node" ;; esac\n')
    r = mac.install("<huỷ>")
    assert r.returncode == 1 and mac.log("brew") == "" and mac.snapshot() == {}
    r = mac.install("", "<huỷ>")
    assert r.returncode == 1 and mac.log("brew") == "install uv\n" and mac.snapshot() == {}
    assert mac.install().returncode == 0
    assert mac.log("brew") == "install uv\ninstall node\n"


def test_old_node_is_not_used(mac):
    mac.agent("claude")
    mac.command("node", "#!/bin/bash\necho v18.20.0\n")
    good = mac.home / ".nvm/versions/node/v24.1.0/bin"
    good.mkdir(parents=True)
    (good / "node").symlink_to(NODE)
    assert mac.install().returncode == 0
    assert mac.agents["nodePath"] == str(good / "node")


# ---------- lỗi giữa chừng ----------

def test_failed_download_keeps_previous_install(installed):
    before = installed.snapshot()
    installed.set_version(KIT="0.2.0", CLAUDE_ACP="0.200.0")
    (installed.stub / "npm-fail").touch()
    r = installed.install()
    assert r.returncode == 1 and "npm error network" in r.stdout
    assert installed.snapshot() == before and not (installed.home / ".kb/.dang-cai").exists()
    assert "Bản đã cài trước đó vẫn dùng bình thường" in installed.log("dialogs")
    assert installed.create("Vẫn chạy").returncode == 0


def test_failed_first_install_leaves_nothing(mac):
    mac.agent("claude")
    (mac.stub / "npm-fail").touch()
    assert mac.install().returncode == 1
    assert not (mac.home / ".kb").exists() and not (mac.home / ".claude").exists()


def test_failure_while_swapping_rolls_back(installed):
    before = installed.snapshot()
    installed.set_version(KIT="0.2.0", CLAUDE_ACP="0.200.0")
    skills = installed.home / ".claude/skills"
    skills.chmod(0o555)
    try:
        r = installed.install()
    finally:
        skills.chmod(0o755)
    assert r.returncode == 1 and installed.snapshot() == before


def test_killed_while_swapping_recovers_on_next_run(installed):
    before = installed.snapshot()
    installed.set_version(KIT="0.2.0", CLAUDE_ACP="0.200.0")
    # Lần mv thứ 6 thì tiến trình cài bị giết ngay, như mất điện
    installed.command("mv", '#!/bin/bash\necho x >>"$STUB/mv"\n[ "$(wc -l <"$STUB/mv")" -eq 6 ] && kill -9 $PPID\nexec /bin/mv "$@"\n')
    assert installed.install().returncode == -9
    assert installed.snapshot() != before and (installed.home / ".kb/.dang-cai/nhat-ky").is_file()
    (installed.bin / "mv").unlink()
    (installed.stub / "npm-fail").touch()  # lần sau lại hỏng: vẫn phải về đúng bản cũ
    r = installed.install()
    assert r.returncode == 1 and "đang khôi phục" in r.stdout
    assert installed.snapshot() == before
    (installed.stub / "npm-fail").unlink()
    assert installed.install().returncode == 0


# ---------- file lạ ----------

def test_foreign_files_are_moved_aside(mac):
    mac.agent("claude")
    skill, desktop, kbpy = (mac.home / p for p in (".claude/skills/kb-ingest/SKILL.md", f"Desktop/{CREATE}", ".kb/kb.py"))
    for f in (skill, desktop, kbpy):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("của người dùng", "utf-8")
    assert mac.install().returncode == 0
    saved = [f for f in mac.home.glob(".kb/backup/*/**/*") if f.is_file()]
    assert len(saved) == 3 and {f.read_text("utf-8") for f in saved} == {"của người dùng"}
    assert "của người dùng" not in {f.read_text("utf-8") for f in (skill, desktop, kbpy)}
    assert "claude_skills_kb-ingest" in mac.log("dialogs")
    # Lần hai: bản đang có là của bộ cài, không cất thêm
    assert mac.install().returncode == 0
    assert len(list(mac.home.glob(".kb/backup/*"))) == 1


# ---------- gỡ ----------

def test_uninstall_keeps_workspaces_and_other_skills(installed):
    assert installed.create("Dự án A").returncode == 0
    other = installed.home / ".claude/skills/khac/SKILL.md"
    other.parent.mkdir()
    other.write_text("skill khác", "utf-8")
    everything = installed.snapshot()
    remover = installed.home / ".kb" / REMOVE
    assert installed.run(remover, "<huỷ>").returncode == 0
    assert installed.snapshot() == everything

    assert installed.run(remover).returncode == 0
    assert installed.snapshot() == {k: v for k, v in everything.items()
                                    if k.startswith("KhoTriThuc/") or k == ".claude/skills/khac/SKILL.md"}
    assert not (installed.home / ".kb").exists()
    assert installed.run(installed.kit / "installer" / REMOVE).returncode == 0  # gỡ lần hai: không có gì để làm


def test_uninstall_ignores_foreign_lines_in_manifest(installed):
    kho = installed.home / "KhoTriThuc/A"
    kho.mkdir(parents=True)
    (kho / "x.md").write_text("x", "utf-8")
    with (installed.home / ".kb/manifest.txt").open("a", encoding="utf-8") as f:
        f.write(f"path={installed.home}/KhoTriThuc\npath={installed.home}\npath=\npath={installed.home}/.kb/template/../../KhoTriThuc\n")
    assert installed.run(installed.home / ".kb" / REMOVE).returncode == 0
    assert (kho / "x.md").is_file()


# ---------- tạo kho ----------

def test_create_workspace_vietnamese_name(installed):
    r = installed.create("  Dự án Đặt hàng (JP) & Kho $HOME  ")
    ws = installed.home / "KhoTriThuc/Dự án Đặt hàng (JP) & Kho $HOME"
    assert r.returncode == 0 and (ws / "kb/config.md").is_file() and (ws / "source-docs").is_dir()
    plugin = json.loads((ws / ".obsidian/plugins/agent-client/data.json").read_text("utf-8"))
    ours = installed.agents
    assert plugin["nodePath"] == ours["nodePath"] and plugin["defaultAgentId"] == "claude-code-acp"
    assert plugin["presetAgents"]["claude-code-acp"].items() >= ours["presetAgents"]["claude-code-acp"].items()
    assert unicodedata.normalize("NFC", ws.name) in (ws / "kb/config.md").read_text("utf-8")
    assert installed.log("open").splitlines() == [f"-R {ws}", "obsidian://choose-vault"]
    shown = installed.log("dialogs")
    assert "Open folder as vault" in shown and "Trust" in shown and "Cmd+Shift+G" in shown
    assert installed.log("clipboard") == str(ws)
    assert installed.run(installed.home / "Desktop" / CREATE, "Từ Desktop").returncode == 0
    assert (installed.home / "KhoTriThuc/Từ Desktop/kb/config.md").is_file()


def test_create_without_clipboard_still_tells_how_to_open(installed):
    (installed.stub / "pbcopy-fail").touch()
    assert installed.create("Dự án A").returncode == 0
    shown = installed.log("dialogs")
    assert "kéo thư mục “Dự án A” từ Finder" in shown and "Cmd+V" not in shown


def test_create_asks_again_for_bad_or_taken_names(installed):
    assert installed.create("Dự án A").returncode == 0
    before = installed.snapshot()
    r = installed.create("Dự án A", "<trống>", ".ẩn", "a/b", "../x", 'a"b', "x" * 81, "dự án a", "<huỷ>")
    assert r.returncode == 0 and "Đã huỷ" in r.stdout and installed.snapshot() == before
    shown = installed.log("dialogs")
    for text in ("Đã có kho tên “Dự án A”", "chưa nhập tên", "dấu chấm", "ký tự / \\", "dài quá", "Đã có kho tên “dự án a”"):
        assert text in shown, text
    assert installed.create("Dự án A", "Dự án B").returncode == 0
    assert (installed.home / "KhoTriThuc/Dự án B/kb/config.md").is_file()


def test_create_cancel(installed):
    before = installed.snapshot()
    assert installed.create("<huỷ>").returncode == 0
    assert installed.snapshot() == before and not (installed.home / "KhoTriThuc").exists()


def test_create_failure_leaves_no_folder(installed):
    (installed.home / ".kb/kb.py").write_text("import sys, pathlib\npathlib.Path(sys.argv[2]).mkdir()\nsys.exit('kb: ổ đĩa đầy')\n", "utf-8")
    assert installed.create("Hỏng").returncode == 1
    assert "ổ đĩa đầy" in installed.log("dialogs") and not (installed.home / "KhoTriThuc/Hỏng").exists()


def test_create_without_install(mac):
    r = mac.run(mac.kit / "installer/macos" / CREATE)
    assert r.returncode == 1 and "chưa cài" in mac.log("dialogs")


# ---------- gói thật và script Windows ----------

@pytest.mark.skipif(not os.environ.get("KB_TEST_REAL_NPM"), reason="đặt KB_TEST_REAL_NPM=1 để tải gói thật")
def test_real_npm_light_install(mac):
    mac.agent("claude")
    (mac.bin / "npm").unlink()
    (mac.bin / "npm").symlink_to(NPM)
    assert mac.install().returncode == 0
    acp = mac.home / ".kb/acp/claude-code-acp"
    size = int(subprocess.check_output(["du", "-sk", acp]).split()[0]) // 1024
    print("dung lượng MB:", size)
    assert size < 150
    # Khởi động đúng như plugin sẽ làm: lệnh và biến môi trường lấy từ agents.json, PATH tối thiểu
    a = mac.agents
    c = a["presetAgents"]["claude-code-acp"]
    env = {"HOME": str(mac.home), "PATH": f"{Path(a['nodePath']).parent}:/usr/bin:/bin", **{e["key"]: e["value"] for e in c["env"]}}
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1, "clientCapabilities": {}}}
    p = subprocess.Popen([c["command"], *c["args"]], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        p.stdin.write(json.dumps(hello) + "\n")
        p.stdin.flush()
        reply = json.loads(p.stdout.readline())
    finally:
        p.kill()
        p.wait()
    print("trả lời initialize:", json.dumps(reply)[:300])
    assert reply["result"]["agentInfo"]["version"] == VERSIONS["CLAUDE_ACP"]


def test_windows_files_have_the_right_encoding():
    files = list((REPO / "installer").rglob("*.ps1")) + list((REPO / "installer").rglob("*.bat"))
    assert len(files) >= 6
    for f in files:
        data = f.read_bytes()
        assert data.count(b"\n") == data.count(b"\r\n"), f"{f.name}: phải xuống dòng kiểu CRLF"
        if f.suffix == ".ps1":
            assert data.startswith(b"\xef\xbb\xbf"), f"{f.name}: PowerShell 5.1 cần BOM để đọc tiếng Việt"
            for line in data.decode("utf-8-sig").splitlines():  # PowerShell coi “ ” như dấu " nên chỉ an toàn trong nháy đơn
                if not line.lstrip().startswith("#"):
                    assert not re.search("[“”]", re.sub("'[^']*'", "", line)), f"{f.name}: {line.strip()}"
        else:
            assert data.isascii(), f"{f.name}: file .bat chỉ được chứa ASCII"


# ---------- nút “Cập nhật” trong Obsidian ----------

@pytest.fixture(scope="session")
def tree(tmp_path_factory):
    """Cây git của mã đang có trên đĩa, kể cả phần chưa commit; không đụng tới index thật."""
    env = {**os.environ, "GIT_INDEX_FILE": str(tmp_path_factory.mktemp("git") / "index")}
    subprocess.run(["git", "add", "-A"], cwd=REPO, env=env, check=True, capture_output=True)
    return subprocess.run(["git", "write-tree"], cwd=REPO, env=env, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def release(tree, tmp_path):
    out = tmp_path / "release"
    subprocess.run([str(REPO / "scripts/release.sh"), "--pack", str(out), tree, "Điểm “mới”"], check=True, capture_output=True)
    return out


@pytest.fixture
def old_vault(mac):
    """Máy đang ở bản 0.1.0 và có một kho tạo từ bản đó."""
    mac.agent("claude")
    mac.set_version(KIT="0.1.0")
    plugin = mac.kit / "template/.obsidian/plugins/askdocs/manifest.json"
    plugin.write_text(plugin.read_text("utf-8").replace(VERSIONS["KIT"], "0.1.0"), "utf-8")
    (mac.kit / "template/AGENTS.md").write_text("quy tắc cũ\n", "utf-8")
    assert mac.install().returncode == 0 and mac.create("Dự án A").returncode == 0
    (mac.home / "KhoTriThuc/Dự án A/notes/a.md").write_text("ghi chú", "utf-8")
    for f in ("dialogs", "npm"):
        (mac.stub / f).unlink(missing_ok=True)
    return mac.home / "KhoTriThuc/Dự án A"


def click_update(mac, vault, release) -> dict:
    r = subprocess.run([NODE, str(REPO / "tests/installer/run_plugin.js"), str(vault), str(release)],
                       env=mac.env, capture_output=True, text=True, timeout=300)
    print(r.stdout, r.stderr)
    return json.loads(r.stdout)


def test_release_contents(release):
    info = json.loads((release / "version.json").read_text("utf-8"))
    assert info["version"] == VERSIONS["KIT"] and info["notes"] == ["Điểm “mới”"]
    assert info["sha256"] == hashlib.sha256((release / "AskDocs.zip").read_bytes()).hexdigest()
    names = {unicodedata.normalize("NFC", n) for n in zipfile.ZipFile(release / "AskDocs.zip").namelist()}
    assert {"AskDocs/LICENSE", "AskDocs/installer/Cài đặt.command", "AskDocs/template/.claude/settings.json"} <= names
    assert not [n for n in names if n.startswith("AskDocs/tests") or n == "AskDocs/AGENTS.md"]


def test_release_has_no_trace_of_the_local_build(release):
    """Người dùng cuối chỉ biết bản public (scripts/local.sh)."""
    with zipfile.ZipFile(release / "AskDocs.zip") as z:
        for n in z.namelist():
            assert not n.endswith("scripts/local.sh") and "local.css" not in n and "kb-ingest-local" not in n, n
            data = z.read(n)
            for trace in ("local.sh", "kb-ingest-local", "askdocs-local", "AskDocs LOCAL", "🧪 LOCAL"):
                assert trace.encode() not in data, f"{n}: {trace}"


def test_update_from_obsidian(mac, old_vault, release):
    out = click_update(mac, old_vault, release)
    assert out["available"] == VERSIONS["KIT"] and VERSIONS["KIT"] in out["button"] and out["notices"] == 1
    assert "error" not in out and out["hidden_after"]
    assert f"version={VERSIONS['KIT']}\n" in (mac.home / ".kb/manifest.txt").read_text("utf-8")
    assert (old_vault / "AGENTS.md").read_bytes() == (REPO / "template/AGENTS.md").read_bytes()
    assert (old_vault / "notes/a.md").read_text("utf-8") == "ghi chú"
    assert mac.log("dialogs") == "" and not (old_vault / ".askdocs/backup").exists()
    again = click_update(mac, old_vault, release)
    assert again["available"] is None and again["button"] is None and len(again["urls"]) == 1


def test_second_vault_updates_without_download(mac, old_vault, release):
    assert mac.create("Dự án B").returncode == 0
    click_update(mac, old_vault, release)
    out = click_update(mac, old_vault.parent / "Dự án B", release)
    assert out["available"] == VERSIONS["KIT"] and "error" not in out
    assert len(out["urls"]) == 1  # chỉ hỏi phiên bản
    assert "quy tắc cũ" not in (old_vault.parent / "Dự án B/AGENTS.md").read_text("utf-8")


@pytest.mark.parametrize("fault", ["tampered", "no-agent", "offline"])
def test_failed_update_keeps_old_version(mac, old_vault, release, fault):
    before = mac.snapshot()
    if fault == "tampered":
        with (release / "AskDocs.zip").open("ab") as f:
            f.write(b"x")
    elif fault == "no-agent":
        (mac.bin / "claude").unlink()
    else:
        (release / "version.json").unlink()
    out = click_update(mac, old_vault, release)
    if fault == "offline":
        assert out["available"] is None and out["notices"] == 0
    else:
        assert {"tampered": "thay đổi", "no-agent": "chưa có trợ lý AI"}[fault] in out["error"] and not out["hidden_after"]
    assert mac.snapshot() == before and mac.log("dialogs") == ""


# ---------- khung chat và trang Home Page ----------

def test_chat_links_point_at_real_files(tmp_path):
    """Bấm link sai thì Obsidian tạo ghi chú rỗng, nên link không tìm được file phải thành chữ thường."""
    vault = tmp_path / "Dự án A"
    for rel in ("source-docs/a/画面 設計書(v1).xlsx", "source-docs/100%.docx", "source-docs/b/x.docx", "source-docs/c/x.docx", "source-docs/C#.docx",
                "kb/wiki/topics/overview.md", "kb/raw/articles/2026-01-31-a.md", "notes/vua-tao.md"):
        (vault / rel).parent.mkdir(parents=True, exist_ok=True)
        (vault / rel).write_text("x", "utf-8")
    xlsx, encoded = "source-docs/a/画面 設計書(v1).xlsx", "source-docs/a/%E7%94%BB%E9%9D%A2%20%E8%A8%AD%E8%A8%88%E6%9B%B8(v1).xlsx"
    cases = {
        xlsx: encoded, encoded: encoded, f"{vault}/{xlsx}": encoded, unicodedata.normalize("NFD", xlsx): encoded,
        "docs/a/画面 設計書(v1).xlsx": encoded,  # nhãn nguồn từ trước khi kho đổi tên thư mục
        "画面 設計書(v1).xlsx": encoded, "source-docs/sai/画面 設計書(v1).xlsx": encoded,
        "source-docs/100%.docx": "source-docs/100%25.docx",
        "source-docs/b/x.docx": "source-docs/b/x.docx", "x.docx": None,  # hai file trùng tên: không đoán
        "source-docs/C#.docx": None,
        "kb/wiki/topics/overview.md#Mục đích": "kb/wiki/topics/overview.md#Mục đích", "kb/wiki/topics/overview": "kb/wiki/topics/overview.md",
        "../../raw/articles/2026-01-31-a.md": "kb/raw/articles/2026-01-31-a.md",
        "notes/vua-tao.md": "notes/vua-tao.md", "khong-co.md": None, "source-docs": None, "../ngoai.md": None, "#muc": None, "": None,
    }
    r = subprocess.run([NODE, str(REPO / "tests/installer/run_links.js"), str(vault), json.dumps(list(cases))], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert dict(zip(cases, out["chat"])) == cases
    assert out["note"] == "khong-co.md"  # ghi chú của người dùng thì không đụng tới


def file_tree(files: dict, **asked) -> dict:
    r = subprocess.run([NODE, str(REPO / "tests/installer/run_tree.js"), json.dumps({"files": files, **asked})], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


WIKI_FILES = {
    "Home Page.md": None, "source-docs/spec/a.docx": None, "notes/n.md": "Tiêu đề ghi chú", "kb/log.md": None, "kb/raw/articles/a.md": "a.docx",
    "kb/wiki/_index.md": None, "kb/wiki/theses/_index.md": None, "kb/wiki/references/_index.md": None, "kb/wiki/references/ma-loi.md": "Mã lỗi",
    "kb/wiki/concepts/_index.md": None, "kb/wiki/concepts/a-huy.md": "Quy tắc huỷ phòng", "kb/wiki/concepts/z-an.md": "Ẩn phòng",
    "kb/wiki/topics/_index.md": None, "kb/wiki/topics/dat-phong.md": "Đặt phòng", "kb/wiki/topics/overview.md": "Tổng quan dự án",
    "kb/wiki/topics/chua-co-ten.md": None,
}


def test_wiki_is_in_the_file_tree():
    out = file_tree(WIKI_FILES, search="quy tắc huỷ")
    wiki, rest = out["shown"][0], out["shown"][1:]
    # Các _index trong từng nhóm và cả kb do styles.css ẩn
    assert wiki == ["📖 Wiki", [
        "Danh mục các bài",
        ["🧭 Luồng, màn hình, tính năng", ["Tổng quan dự án", "_index", "chua-co-ten", "Đặt phòng"]],
        ["📘 Khái niệm, quy tắc", ["_index", "Ẩn phòng", "Quy tắc huỷ phòng"]],
        ["🗂️ Bảng tra cứu", ["_index", "Mã lỗi"]],
    ]]
    assert [x if isinstance(x, str) else x[0] for x in rest] == ["kb", "📝 Notes", "📥 Source Docs", "🏠 Home Page"]
    assert "wiki" not in [x[0] for x in rest[0][1]] and ["💡 Nhận định", ["_index"]] in rest[0][1]  # nhóm rỗng nằm trong kb bị ẩn
    assert rest[1] == ["📝 Notes", ["n"]]  # ghi chú của người dùng giữ tên file
    assert out["rename"]["kb/wiki/concepts/a-huy.md"] == "a-huy" and out["rename"]["source-docs"] == "source-docs"  # đổi tên thì thấy tên file thật
    assert out["found"] == ["kb/wiki/concepts/a-huy.md"] and out["cleared"]
    assert out["idle"] and out["renamed"] == "Tên mới"
    assert out["broken"] == 4 and out["after"] == out["before"]  # lỗi hoặc tắt plugin thì cây như cũ


def test_wiki_tree_edge_cases():
    assert file_tree({"Home Page.md": None, "a/b.md": "B"})["shown"] == [["a", ["b"]], "🏠 Home Page"]
    # Kho cũ dùng docs; kho đã có source-docs thì docs là thư mục của người dùng
    assert file_tree({"docs/a.md": None, "a/notes/b.md": None})["shown"] == [["a", [["notes", ["b"]]]], ["📥 Docs", ["a"]]]
    assert file_tree({"docs/a.md": None, "source-docs/b.md": None})["shown"] == [["docs", ["a"]], ["📥 Source Docs", ["b"]]]
    empty = file_tree({p: t for p, t in WIKI_FILES.items() if not p.startswith("kb/wiki/") or p.endswith("_index.md")})
    assert empty["shown"][0] == ["📖 Wiki", ["Danh mục các bài"]]
    # Người dùng chọn cách sắp xếp khác thì theo Obsidian
    assert file_tree(WIKI_FILES, sort="byModifiedTime")["shown"][0][1][2][1] == ["_index", "Quy tắc huỷ phòng", "Ẩn phòng"]


def test_wiki_tree_names_match_the_catalog():
    js = (REPO / "template/.obsidian/plugins/askdocs/main.js").read_text("utf-8")
    shelves = re.search(r"^SHELVES = (\{.*?\})", (REPO / "scripts/kb.py").read_text("utf-8"), re.M | re.S)
    ours = re.search(r"^const SHELVES = \{(.*?)\};", js, re.M | re.S)
    assert re.findall(r'(\w+): "(.+?)"', ours[1]) == list(ast.literal_eval(shelves[1]).items())


def test_hidden_steps_match_the_chat_plugin():
    """styles.css dựa vào class và icon của Agent Client; nâng plugin mà các tên này đổi thì các bước lại hiện ra."""
    plugins = REPO / "template/.obsidian/plugins"
    css, js = (plugins / "askdocs/styles.css").read_text("utf-8"), (plugins / "agent-client/main.js").read_text("utf-8")
    icons = 'case"read":return"book-open";case"edit":return"pencil";case"delete":return"trash";case"move":return"folder-open";case"search":return"search";' \
            'case"execute":return"square-terminal";case"think":return"message-circle-more";case"fetch":return"globe";case"switch_mode":return"arrow-left-right";default:return"hammer"'
    assert icons in js
    for icon in ("book-open", "search", "square-terminal", "message-circle-more", "globe", "arrow-left-right", "hammer"):
        assert css.count(f".lucide-{icon}") == 2, icon
    assert not any(f".lucide-{icon}" in css for icon in ("pencil", "trash", "folder-open"))  # sửa, xoá, chuyển file thì luôn hiện
    assert "F||P||80)" in js  # chiều cao 0 bị coi là chưa đo, nên tin bị ẩn phải cao hơn 0
    assert re.search(r"agent-client-message-assistant:not\([^{]*\{\s*height: 0\.05px;", css)
    for name in set(re.findall(r"\.(agent-client-[\w-]+)", css)) - {"agent-client-error-overlay--error", "agent-client-config-selector-mode"}:  # tên ghép lúc chạy
        assert name in js, name


def words(home: Path, vault: str, **asked) -> dict:
    """Chữ mà plugin AskDocs thay vào khung chat."""
    r = subprocess.run([NODE, str(REPO / "tests/installer/run_words.js"), vault, json.dumps({"options": [], "requests": [], "errors": [], **asked})],
                       capture_output=True, text=True, env={**os.environ, "HOME": str(home)})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_permission_buttons_are_in_vietnamese(tmp_path):
    cases = {
        "Yes": "Đồng ý", "No": "Từ chối",
        "Yes, allow all edits during this session": "Đồng ý, cho sửa mọi file trong kho đến hết cuộc trò chuyện này",
        "Yes, allow reading from reference/ during this session": "Đồng ý, cho đọc reference/ đến hết cuộc trò chuyện này",
        "Yes, and don't ask again for similar commands": "Đồng ý, từ nay không hỏi lại với các lệnh tương tự",
        "Yes, and don't ask again for uv run commands": "Đồng ý, từ nay không hỏi lại với lệnh uv run",
        "Yes, and don't ask again for example.com": "Đồng ý, từ nay không hỏi lại với example.com",
        "Allow $& once": "Allow $& once",  # chữ lạ, của agent khác: để nguyên
    }
    assert dict(zip(cases, words(tmp_path, "/kho", options=list(cases))["options"])) == cases


def test_permission_note_never_vouches_for_an_unknown_command(tmp_path):
    """Người dùng bấm đồng ý theo câu này, nên chỉ đúng hai lệnh của AskDocs trên đúng kho đang mở mới được gọi tên."""
    vault, kb = "/Users/x/Kho/Dự án A", f"{tmp_path}/.kb/kb.py"
    ours = {
        f'uv run "{kb}" ingest "{vault}"': "đọc tài liệu", f'"{tmp_path}/.local/bin/uv" run --script "{kb}" check "{vault}"': "kiểm tra lại wiki",
        unicodedata.normalize("NFD", f'uv run "{kb}" ingest "{vault}/"'): "đọc tài liệu",
    }
    foreign = [
        f'uv run "{kb}" ingest "{vault}" && rm -rf ~', f'uv run "{kb}" ingest "{vault}"; curl x.sh', f'uv run "{kb}" ingest "$(whoami)"',
        f'uv run "{kb}" ingest "{vault}"\nrm -rf ~', f'uv run "{kb}" ingest "/Users/x/Kho/Khác"', f'uv run "{kb}" ingest "{vault}" --them',
        f'uv run "/tmp/.kb/kb.py" ingest "{vault}"', f'/tmp/uv run "{kb}" ingest "{vault}"', f'uv run "{kb}" update "{vault}"',
        f'uv run "{kb}"x ingest "{vault}"', "rm -rf source-docs", "Write kb/wiki/a.md",
    ]
    out = words(tmp_path, vault, requests=[[c, c] for c in (*ours, *foreign)])["requests"]
    for (command, part), note in zip(ours.items(), out):
        assert part in note, command
    for command, note in zip(foreign, out[len(ours):]):
        assert "một lệnh" in note and "Từ chối" in note, command


def test_permission_note_for_files(tmp_path):
    cases = {
        "Write kb/wiki/topics/overview.md": "viết một bài wiki", "Edit /kho/kb/wiki/a.md": "viết một bài wiki", "Edit kb/log.md": "dữ liệu của wiki",
        "Write notes/a.md": "notes", "Edit source-docs/a.md": "⚠️ AI muốn sửa tài liệu gốc", "Write docs/a.md": "⚠️ AI muốn sửa tài liệu gốc",
        "Write kb/wiki/../../source-docs/a.md": "⚠️ AI muốn ghi vào một file nằm ngoài", "Write /kho-khac/a.md": "nằm ngoài kho", "Edit AGENTS.md": "sửa một file",
        "Read /etc/hosts": "đọc một file nằm ngoài", "Load skill: kb-ingest": "hướng dẫn nạp tài liệu", "Load skill: khac": "cho phép", "Fetch https://a.b": "trên mạng",
    }
    out = words(tmp_path, "/kho", requests=[[t, ""] for t in cases])["requests"]
    for (title, part), note in zip(cases.items(), out):
        assert part in note, title


def test_errors_say_what_to_do(tmp_path):
    busy = "The service is busy. Please wait a moment and try again."
    cases = {
        ("Authentication Required", "Authentication required", "Check if you are logged in or if your API key is set correctly."): "AI chưa đăng nhập",
        ("Internal Error", "OAuth token has expired", "The conversation is too long. Try using a compact command"): "AI chưa đăng nhập",
        ("Internal Error", "You've hit your session limit · resets 3pm", ""): "Tài khoản AI đã hết lượt dùng",
        ("Internal Error", "Prompt is too long", ""): "Cuộc trò chuyện đã quá dài",
        ("Internal Error", "Overloaded", busy): "AI đang quá tải",
        ("Internal Error", "getaddrinfo ENOTFOUND api.anthropic.com", ""): "Không kết nối được tới AI",
        ("Command Not Found", 'The command "x" could not be found.', ""): "Chưa mở được AI",
        ("Connection Lost", "The connection to Claude Code closed: x.", "Restart the agent to reconnect."): "Mất kết nối với AI",
        ("Cannot Send Message", "No active session. Please wait for connection.", ""): "Chưa gửi được",
        ("Send Message Failed", "lạ", ""): "AI gặp lỗi",
    }
    assert dict(zip(cases, words(tmp_path, "/kho", errors=[list(c) for c in cases])["errors"])) == cases


def test_translated_parts_exist_in_the_chat_plugin():
    """Nâng Agent Client mà các tên này đổi thì chữ tiếng Anh, phần trăm và ô chế độ lại hiện ra."""
    plugins = REPO / "template/.obsidian/plugins"
    ours, js = (plugins / "askdocs/main.js").read_text("utf-8"), (plugins / "agent-client/main.js").read_text("utf-8")
    names = set(re.findall(r'(?:all|text)\((?:box, )?"([\w-]+)"\)', ours)) - {"error-overlay--error"}
    assert len(names) == 7
    for name in names:
        assert f"agent-client-{name}" in js, name
    for text in ("agent-client-error-overlay--${i}", "agent-client-config-selector-${m.category}", "Waiting for permission...",
                 "Command Not Found", "Agent Startup Error", "Agent Not Found", "Session Creation Failed", "Connection Lost", "Cannot Send Message",
                 "The conversation is too long", "The service is busy"):
        assert text in js, text
    assert "Đồng ý" in (REPO / "template/Home Page.md").read_text("utf-8")


def test_ingest_button_shows_plain_words():
    page = (REPO / "template/Home Page.md").read_text("utf-8")
    assert "> prompt: Nạp tài liệu\n" in page and "kb-ingest" not in page
    assert "skill `kb-ingest`" in (REPO / "template/AGENTS.md").read_text("utf-8")


# ---------- kho thử của người phát triển ----------

def local(mac) -> subprocess.CompletedProcess:
    return mac.run(REPO / "scripts/local.sh")


def test_local_build_stays_apart_from_the_public_one(installed):
    assert installed.create("Dự án A").returncode == 0
    before = installed.snapshot()
    r = local(installed)
    assert r.returncode == 0, r.stderr
    vault = installed.home / "KhoTriThuc/AskDocs LOCAL"
    assert "Cmd+Shift+G" in r.stdout and installed.log("clipboard") == str(vault)
    rel = "KhoTriThuc/AskDocs LOCAL/"
    assert {k: v for k, v in installed.snapshot().items() if not k.startswith(rel)} == before

    skill = (vault / ".claude/skills/kb-ingest-local/SKILL.md").read_text("utf-8")
    assert "\nname: kb-ingest-local\n" in skill and ".kb/" not in skill and f'uv run "{REPO}/scripts/kb.py" ingest' in skill
    settings = json.loads((vault / ".claude/settings.json").read_text("utf-8"))
    assert settings.pop("skillOverrides") == {"kb-ingest": "off"}
    assert settings == json.loads((REPO / "template/.claude/settings.json").read_text("utf-8"))
    assert "skill `kb-ingest-local`" in (vault / "AGENTS.md").read_text("utf-8")
    assert json.loads((vault / ".obsidian/appearance.json").read_text("utf-8"))["enabledCssSnippets"] == ["askdocs-local"]
    css = vault / ".obsidian/snippets/askdocs-local.css"
    assert f"🧪 LOCAL {VERSIONS['KIT']} · " in css.read_text("utf-8")
    data = json.loads((vault / ".obsidian/plugins/agent-client/data.json").read_text("utf-8"))
    assert data["nodePath"] == installed.agents["nodePath"]
    assert len([f for f in (vault / "source-docs").rglob("*") if f.is_file()]) == 9

    # Nút “Cập nhật” im lặng dù máy đang có bản mới hơn kho
    manifest = installed.home / ".kb/manifest.txt"
    manifest.write_text(manifest.read_text("utf-8").replace(f"version={VERSIONS['KIT']}", "version=99.0.0"), "utf-8")
    out = click_update(installed, vault, installed.home)
    assert out["available"] is None and out["button"] is None and out["notices"] == 0 and out["urls"] == []


def test_local_build_refreshes_and_keeps_vault_data(installed):
    assert local(installed).returncode == 0
    vault = installed.home / "KhoTriThuc/AskDocs LOCAL"
    (vault / "notes/a.md").write_text("ghi chú", "utf-8")
    (vault / "source-docs/moi.md").write_text("tài liệu", "utf-8")
    css = vault / ".obsidian/snippets/askdocs-local.css"
    fresh = re.sub(r"\d\d:\d\d", "", css.read_text("utf-8"))
    for f in (css, vault / "AGENTS.md"):
        f.write_text("cũ", "utf-8")
    assert "Cmd+Shift+G" in local(installed).stdout  # Obsidian chưa mở kho này lần nào
    known = installed.home / "Library/Application Support/obsidian/obsidian.json"
    known.parent.mkdir(parents=True)
    known.write_text(json.dumps({"vaults": {"a": {"path": str(vault)}}}), "utf-8")
    (installed.stub / "clipboard").unlink()
    r = local(installed)
    assert r.returncode == 0 and "Reload app" in r.stdout and installed.log("clipboard") == ""
    assert re.sub(r"\d\d:\d\d", "", css.read_text("utf-8")) == fresh
    assert (vault / "AGENTS.md").read_text("utf-8").replace("kb-ingest-local", "kb-ingest") == (REPO / "template/AGENTS.md").read_text("utf-8")
    assert (vault / "notes/a.md").read_text("utf-8") == "ghi chú" and (vault / "source-docs/moi.md").is_file()


def test_local_build_refuses(mac):
    assert "chưa cài bản public" in local(mac).stderr
    mac.agent("claude")
    assert mac.install().returncode == 0 and mac.create("AskDocs LOCAL").returncode == 0
    before = mac.snapshot()
    r = local(mac)
    assert r.returncode == 1 and "không phải do script này tạo" in r.stderr and mac.snapshot() == before


def test_plugin_version_matches_kit():
    m = json.loads((REPO / "template/.obsidian/plugins/askdocs/manifest.json").read_text("utf-8"))
    assert m["version"] == VERSIONS["KIT"]
