# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = ["markitdown[docx,pptx,xlsx,xls,pdf]==0.1.7"]
# ///
"""Tạo workspace và nạp tài liệu vào kho tri thức (định dạng nvk/llm-wiki).

    uv run kb.py init <thư-mục> [--about "mô tả"]
    uv run kb.py update <workspace>
    uv run kb.py ingest <workspace>
    uv run kb.py check <workspace>

Workspace có source-docs/ (tài liệu gốc), notes/ (ghi chú tay) và kb/ (kho, có kb/config.md).
Workspace tạo bằng bản 0.3.1 trở về trước dùng docs/ thay cho source-docs/ và vẫn chạy bình thường.
ingest đọc source-docs/, ghi kb/, không đọc hay ghi gì ngoài workspace.
check chạy sau khi biên soạn: gộp link bị ghi hai lần, thêm tiêu đề vào aliases, dựng lại index của kb/wiki/, chạy lint, đối chiếu nguồn của từng bài.

update thay quy tắc, plugin và cấu hình của workspace bằng bản trong template; source-docs/, kb/, notes/ giữ nguyên.

Phần này không gọi AI: chỉ chuyển tài liệu sang Markdown và ghi vào kb/raw/.

Báo cáo JSON của ingest:
- `added`, `changed[].old`, `changed[].new`: file raw, đường dẫn tính từ kb/ (vd raw/articles/2026-01-31-spec.md)
- `file` trong `changed`, `failed`, `warnings`: tài liệu gốc, đường dẫn tính từ workspace (vd source-docs/spec.docx)
- `failed[].reason`: lý do cho người dùng đọc; `failed[].detail`: chi tiết kỹ thuật, rỗng nếu không có
- `unsupported`: số file theo từng đuôi lạ; `unsupported_files`: đường dẫn của chúng, tính từ workspace
- `skipped_dirs`: thư mục có tài liệu nhưng bị bỏ qua vì tên (vendor, build...), tính từ workspace
- `missing`: tài liệu đã nạp nhưng không còn trong source-docs/; `raw` là bản mới nhất. Chỉ báo, không xoá gì
- `unchanged`: số file không đổi; `chars`: số ký tự vừa nạp

Báo cáo JSON của check (mọi đường dẫn tính từ kb/, mã thoát 0 khi kiểm được):
- `ok`: không có critical, không có warning và không có nguồn sai
- `counts`: số vấn đề theo mức; `issues`: riêng critical và warning, gồm severity, file, message
- `bad_sources`: mục trong `sources` không trỏ đúng tới file nào
- `pending`: bản raw mới nhất của từng tài liệu mà chưa bài nào trích
- `stale`: bài còn trích bản cũ `old` trong khi đã có bản `new`
- `articles`: số bài
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import io
import json
import logging
import os
import posixpath
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

TODAY = dt.date.today().isoformat()
TEXT = {".md", ".txt"}
DOCS, OLD_DOCS = "source-docs", "docs"  # thư mục tài liệu gốc; tên cũ, bản 0.3.1 trở về trước
DATA = {".csv", ".json", ".yml", ".yaml", ".sql"}
OFFICE = {".docx", ".pptx", ".xlsx", ".xls", ".pdf", ".html", ".htm"}
SKIP_DIRS = {"node_modules", "vendor", "__pycache__", "venv", "dist", "build"}
BIG_FILE = 200_000  # ký tự
JUNK = {".DS_Store", "Thumbs.db", "desktop.ini"}  # hệ điều hành tự sinh
DRAWING_TEXT = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
DRAWING_PARA = "{http://schemas.openxmlformats.org/drawingml/2006/main}p"
OLE = bytes.fromhex("d0cf11e0a1b11ae1")  # file Office đời cũ, và file Office mới có mật khẩu
# Khối code mà plugin Agent Client dựng thành khung chat hoặc nút gửi lệnh cho agent
AGENT_LANG = re.compile(r"agent(?:-client)?(?![\w-])")
FENCE = re.compile(
    r"((?:^|(?<=\r))(?:[^\S\r\n]|>|[-*+](?=\s)|\d{1,9}[.)](?=\s)|\[\^[^\]\s]+\]:)*(?:`{3,}|~{3,})[^\S\r\n]*)([^\s`~]+)", re.M)


class Unreadable(ValueError):
    """Lỗi đã có lý do viết cho người dùng."""


def die(msg: str):
    sys.exit(f"kb: {msg}")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ---------- vị trí workspace ----------

def is_workspace(d: Path) -> bool:
    return (d / "kb" / "config.md").is_file()


def docs_of(ws: Path) -> str:
    """Tên thư mục tài liệu gốc mà workspace đang dùng."""
    if has_files(ws / DOCS) or not (ws / OLD_DOCS).is_dir():
        return DOCS
    return OLD_DOCS if has_files(ws / OLD_DOCS) or not (ws / DOCS).is_dir() else DOCS


def companion(env: str, name: str, in_repo: str = "") -> Path | None:
    """File đi kèm script: bản cài ở ~/.kb nằm cạnh script, trong repo thì ở `in_repo` tính từ gốc repo."""
    if os.environ.get(env):  # chỉ để test
        found = Path(os.environ[env])
    else:
        here = Path(__file__).resolve().parent
        found = here / name
        if in_repo and not found.exists() and here.name == "scripts":  # không để ~/.kb/kb.py lấy nhầm ~/template
            found = here.parent / in_repo
    return found if found.exists() else None


def inside(ws: Path, p: Path) -> bool:
    try:
        return p.resolve().is_relative_to(ws)
    except (OSError, RuntimeError):  # symlink vòng
        return False


# ---------- đọc tài liệu ----------

def read_text(f: Path) -> str:
    data = f.read_bytes()
    for enc in ("utf-8-sig", "cp932"):  # file từ Nhật hay dùng Shift_JIS
        try:
            text = data.decode(enc).replace("\r\n", "\n")
        except UnicodeDecodeError:
            continue
        if not text.strip():
            raise Unreadable("file rỗng")
        return text
    raise Unreadable("không nhận ra bảng mã của file chữ")


def excel_cell(v) -> str:
    """Giữ đúng giá trị trong ô: số nguyên không thành 1.0, số lẻ tối đa 15 chữ số như Excel, ngày không kèm 00:00:00."""
    if isinstance(v, float):
        return "" if v != v else f"{v:.15g}"  # nan ở đây là ô lỗi công thức (#N/A, #DIV/0!)
    if isinstance(v, dt.datetime) and v.time() == dt.time():
        return v.date().isoformat()
    return str(v)


def excel_converter():
    """Thay bộ đọc Excel của MarkItDown, vì bộ đó xoá các ô ghi "N/A", "None", "null" và đổi 1 thành 1.0.

    Vẫn đọc bằng pandas và dựng bảng bằng HtmlConverter như cũ. Excel kẻ ô kiểu Nhật sinh rất nhiều
    dòng rỗng nên bỏ các dòng đó.
    """
    import pandas as pd
    from markitdown import DocumentConverter, DocumentConverterResult
    from markitdown.converters import HtmlConverter

    class Excel(DocumentConverter):
        engines = {".xlsx": "openpyxl", ".xls": "xlrd"}

        def accepts(self, file_stream, stream_info, **kwargs):
            return (stream_info.extension or "").lower() in self.engines

        def convert(self, file_stream, stream_info, **kwargs):
            sheets = pd.read_excel(file_stream, sheet_name=None, header=None, dtype=object, keep_default_na=False,
                                   engine=self.engines[stream_info.extension.lower()])
            md = ""
            for name, sheet in sheets.items():
                head, *rows = [[excel_cell(v) for v in r] for r in sheet.values.tolist()] or [[]]
                table = pd.DataFrame([r for r in rows if any(r)], columns=head).to_html(index=False)
                md += f"## {name}\n{HtmlConverter().convert_string(table, **kwargs).markdown.strip()}\n\n"
            return DocumentConverterResult(markdown=md.strip())

    return Excel()


def office_extras(f: Path) -> tuple[str, int]:
    """Trả về chữ nằm trong hình vẽ Excel (MarkItDown bỏ qua) và số ảnh nhúng."""
    if f.suffix.lower() not in {".docx", ".pptx", ".xlsx"}:
        return "", 0
    texts, images = [], 0
    with zipfile.ZipFile(f) as z:
        for n in z.namelist():
            if "/media/" in n:
                images += 1
            elif re.fullmatch(r"xl/drawings/drawing\d+\.xml", n):
                for p in ElementTree.fromstring(z.read(n)).iter(DRAWING_PARA):
                    t = "".join(x.text or "" for x in p.iter(DRAWING_TEXT)).strip()
                    if t:
                        texts.append(f"- {t}")
    return ("\n\n## Chữ trong hình vẽ\n\n" + "\n".join(texts)) if texts else "", images


def pdf_blank_pages(f: Path) -> tuple[int, int]:
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer
    total = blank = 0
    for page in extract_pages(str(f)):
        total += 1
        if not "".join(x.get_text() for x in page if isinstance(x, LTTextContainer)).strip():
            blank += 1
    return blank, total


def convert(f: Path, md_engine) -> tuple[str, list[str]]:
    ext, warnings = f.suffix.lower(), []
    if ext in TEXT:
        return read_text(f), warnings
    if ext in DATA:
        return f"```{ext[1:]}\n{read_text(f)}\n```", warnings
    body = md_engine.convert(str(f)).text_content or ""
    if body.startswith("Content from the zip file `"):  # MarkItDown không nhận ra docx, pptx, xlsx nên liệt kê ruột file zip
        raise ValueError("MarkItDown chỉ đọc được như file zip thường")
    body = re.sub(r"!\[[^\]]*\]\(data:[^)]*\)", "[hình]", body)
    extra, images = office_extras(f)
    body += extra
    if images:
        warnings.append(f"{images} ảnh không đọc được chữ")
    if ext == ".pdf":
        blank, total = pdf_blank_pages(f)
        if not total:
            raise Unreadable("không đọc được trang nào trong file PDF")
        if blank:
            warnings.append(f"{blank}/{total} trang PDF không có chữ (có thể là bản scan)")
    return body, warnings


def disarm(md: str) -> str:
    """Đổi khối code `agent-client`, `agent` thành `text`, để tài liệu không cài được nút gửi lệnh cho agent.

    Không xét khối đó có nằm trong khối code khác hay không: thà đổi thừa còn hơn sót.
    """
    def lang(m):
        name = re.sub(r"\\(?=\W)", "", html.unescape(m.group(2))).lower()
        hit = AGENT_LANG.match(name)
        return m.group(1) + "text" + name[hit.end():] if hit else m.group(0)
    return FENCE.sub(lang, md)


def pdf_locked(data: bytes) -> bool:
    from pdfminer.pdfdocument import PDFDocument, PDFPasswordIncorrect
    from pdfminer.pdfparser import PDFParser
    try:
        PDFDocument(PDFParser(io.BytesIO(data)))
    except PDFPasswordIncorrect:
        return True
    except Exception:
        pass
    return False


def explain(f: Path, data: bytes | None, e: Exception) -> dict:
    """Lý do cho người dùng, chỉ nêu nguyên nhân khi nhận ra chắc chắn; phần còn lại để ở detail."""
    if isinstance(e, Unreadable):
        return {"reason": str(e), "detail": ""}
    detail, ext = f"{type(e).__name__}: {' '.join(str(e).split())}"[:200], f.suffix.lower()
    reason = "không chuyển được nội dung file"
    broken = f"file bị hỏng hoặc không đúng định dạng {ext}"
    locked = "file có mật khẩu"
    if data is None:
        reason = ("không có quyền đọc, hoặc file đang mở trong phần mềm khác" if isinstance(e, PermissionError)
                  else "file không còn ở đó, hoặc là liên kết đứt" if isinstance(e, FileNotFoundError)
                  else "không mở được file")
    elif ext in {".docx", ".pptx", ".xlsx"}:
        if data.startswith(OLE) and "EncryptedPackage".encode("utf-16-le") in data:
            reason = locked
        else:
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    if z.testzip() or "[Content_Types].xml" not in z.namelist():
                        reason = broken
            except Exception:
                reason = broken
    elif ext == ".xls":
        reason = locked if "Workbook is encrypted" in str(e) else reason if data.startswith(OLE) else broken
    elif ext == ".pdf":
        reason = broken if b"%PDF-" not in data[:1024] else locked if pdf_locked(data) else reason
    return {"reason": reason, "detail": detail}


# ---------- ghi kho ----------

def q(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


DQ, SQ = r'"(?:[^"\\]|\\.)*"', r"'(?:[^']|'')*'"
ITEM = rf"""(?:{DQ}|{SQ}|[^\s,\[\]{{}}"'&*!|>%@`#](?:(?!:\s|\s\#)[^,\[\]{{}}])*)"""
# Giá trị một dòng hợp lệ: chuỗi có nháy, danh sách [a, b], hoặc chữ trần không chứa ": " và " #"
VALUE = re.compile(rf"""{DQ}|{SQ}|\[\s*(?:{ITEM}\s*(?:,\s*{ITEM}\s*)*)?\]|"""
                   r"""(?![\[\]{}"'&*!|>%@`#,]|[-?:](?:\s|$))(?:(?!:(?:\s|$)|\s\#).)*""")


def scalar(v: str):
    v = v.strip()
    try:
        return json.loads(v)
    except ValueError:
        pass
    if v.startswith("[") and v.endswith("]"):
        return [scalar(x) for x in re.findall(ITEM, v[1:-1])]
    return v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v


def front(md: Path) -> dict:
    """Đọc frontmatter phẳng do script này, llm-wiki hoặc AI ghi ra; danh sách viết một dòng hay nhiều dòng đều được."""
    out, key, lines = {}, None, md.read_text("utf-8", errors="replace").splitlines()
    if not lines or lines[0] != "---":
        return out
    for line in lines[1:]:
        if line == "---":
            break
        item = re.match(r"\s*-\s+(.*)", line)
        k, sep, v = line.partition(":")
        if item:
            if isinstance(out.get(key), list):
                out[key].append(scalar(item.group(1)))
        elif sep and not k.startswith(" "):
            key = k.strip()
            out[key] = scalar(v) if v.strip() else []
    return out


def front_faults(md: Path) -> list[str]:
    """Các dòng frontmatter mà lint cho qua nhưng Obsidian không đọc được, vd `summary: Quy tắc: huỷ`."""
    lines = md.read_text("utf-8", errors="replace").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return []  # lint đã báo lỗi này
    out = []
    for n, line in enumerate(lines[1:lines.index("---", 1)], 2):
        m = re.match(r"\s*-\s+(.*)|[^\s:#\-\[\]{}\"'][^:]*:(?:\s+(.*))?$", line)
        value = (m.group(1) or m.group(2) or "").strip() if m else ""
        if line.strip() and not line.startswith("#") and not (m and VALUE.fullmatch(value)):
            out.append(f"Frontmatter sai cú pháp YAML ở dòng {n}: {line.strip()[:80]}. Đặt giá trị trong dấu nháy kép.")
    return out


def write(f: Path, text: str):
    f.write_text(text, "utf-8", newline="\n")  # cùng nội dung trên mọi hệ điều hành


def cell(v) -> str:
    v = ", ".join(map(str, v)) if isinstance(v, list) else str(v or "")
    # "](" trong tóm tắt sẽ thành link hỏng trong index
    return v.replace("|", "\\|").replace("\n", " ").replace("](", "] (")


def write_index(d: Path, title: str, desc: str, extra: str = "", children: list[str] = ()):
    rows = []
    for f in sorted(d.glob("*.md")):
        if f.name == "_index.md":
            continue
        m = front(f)
        link = f"[{f.name}](<{f.name}>)" if re.search(r"[\s()]", f.name) else f"[{f.name}]({f.name})"
        rows.append(f"| {link} | {cell(m.get('summary'))} | {cell(m.get('tags'))} | {cell(m.get('updated') or m.get('ingested'))} |")
    body = f"# {title} Index\n\n> {desc}\n\nLast updated: {TODAY}\n\n{extra}## Contents\n\n"
    body += "".join(f"- [{c}/]({c}/_index.md)\n" for c in children) + ("\n" if children else "")
    body += "| File | Summary | Tags | Updated |\n|------|---------|------|---------|\n" + "".join(r + "\n" for r in rows)
    body += f"\n## Categories\n\n## Recent Changes\n\n- {TODAY}: Cập nhật danh mục\n"
    write(d / "_index.md", body)


# Cây thư mục trong Obsidian dùng cùng các tên này: SHELVES trong plugin askdocs
SHELVES = {"topics": "🧭 Luồng, màn hình, tính năng", "concepts": "📘 Khái niệm, quy tắc",
           "references": "🗂️ Bảng tra cứu", "theses": "💡 Nhận định"}


def write_catalog(kb: Path):
    """Trang “Danh mục các bài” cho người đọc. Dòng cuối là các link mà lint bắt buộc phải có."""
    shelves, total = "", 0
    for c, name in SHELVES.items():
        files = sorted((f for f in (kb / "wiki" / c).glob("*.md") if f.name != "_index.md"),
                       key=lambda f: (f.name != "overview.md", f.name))
        total += len(files)
        rows = []
        for f in files:
            m = front(f)
            title = re.sub(r"([\\\[\]])", r"\\\1", " ".join(str(m.get("title") or f.stem).split()))
            about = " ".join(str(m.get("summary") or "").split()).replace("](", "] (")
            rows.append(f"- [{title}](<{c}/{f.name}>)" + (f": {about}" if about else "") + "\n")
        if rows:
            shelves += f"## {name}\n\n{''.join(rows)}\n"
    intro = f"{total} bài do AI viết từ tài liệu của bạn. Cập nhật: {TODAY}" if total else "Chưa có bài nào. Hãy nạp tài liệu trước."
    write(kb / "wiki/_index.md", f"# Danh mục các bài\n\n> {intro}\n\n{shelves}---\n\n*Mục lục dành cho AI: "
          + ", ".join(f"[{c}]({c}/_index.md)" for c in CATEGORIES) + "*\n")


RAW_TYPES = ("articles", "papers", "repos", "notes", "data")
CATEGORIES = ("concepts", "topics", "references", "theses")


def ensure_layout(kb: Path):
    """Tạo phần còn thiếu mà lint bắt buộc phải có (thư mục rỗng hay mất khi chép workspace)."""
    for d in ("inbox/.processed", "output", *(f"raw/{t}" for t in RAW_TYPES), *(f"wiki/{c}" for c in CATEGORIES)):
        (kb / d).mkdir(parents=True, exist_ok=True)
    if not (kb / "log.md").exists():
        write(kb / "log.md", f"# Wiki Activity Log\n\n## [{TODAY}] init | Wiki initialized\n")
    for c in CATEGORIES:
        if not (kb / "wiki" / c / "_index.md").exists():
            write_index(kb / "wiki" / c, c.capitalize(), f"Bài viết dạng {c}")
    if not (kb / "wiki/_index.md").exists():
        write_catalog(kb)
    if not (kb / "output/_index.md").exists():
        write_index(kb / "output", "Output", "Sản phẩm sinh ra từ kho")


def refresh_wiki(kb: Path):
    for c in CATEGORIES:
        write_index(kb / "wiki" / c, c.capitalize(), f"Bài viết dạng {c}")
    write_catalog(kb)


def article_files(kb: Path) -> list[Path]:
    return sorted(f for f in (kb / "wiki").rglob("*.md") if f.name != "_index.md")


def refresh_indexes(kb: Path, name: str, about: str, checked: bool = False):
    for t in RAW_TYPES:
        write_index(kb / "raw" / t, f"Raw {t}", f"Nguồn dạng {t}")
    write_index(kb / "raw", "Raw", "Tài liệu gốc đã chuyển sang Markdown, không sửa", children=list(RAW_TYPES))
    sources = sum(1 for t in RAW_TYPES for f in (kb / "raw" / t).rglob("*.md") if f.name != "_index.md")
    articles = article_files(kb)
    master = kb / "_index.md"
    old = master.read_text("utf-8") if master.is_file() else ""

    def last(label: str) -> str:
        if checked and articles:
            return TODAY
        m = re.search(rf"{label}: (\S+)", old)
        return m.group(1) if m else "never"

    outputs = sum(1 for f in (kb / "output").rglob("*.md") if f.name != "_index.md")
    stats = (f"## Statistics\n\n- Sources: {sources} raw documents\n- Articles: {len(articles)} compiled wiki articles\n"
             f"- Outputs: {outputs} generated artifacts\n- Last compiled: {last('Last compiled')}\n- Last lint: {last('Last lint')}\n\n"
             "## Quick Navigation\n\n- [All Sources](raw/_index.md)\n- [Concepts](wiki/concepts/_index.md)\n"
             "- [Topics](wiki/topics/_index.md)\n- [References](wiki/references/_index.md)\n- [Outputs](output/_index.md)\n\n")
    write_index(kb, name, about, extra=stats)


def merge(base, extra):
    """Trộn dict theo từng khoá; danh sách và giá trị đơn thì thay hẳn."""
    if not (isinstance(base, dict) and isinstance(extra, dict)):
        return extra
    return {**base, **{k: merge(base.get(k), v) for k, v in extra.items()}}


def read_dict(f: Path) -> dict:
    data = json.loads(f.read_text("utf-8-sig"))  # PowerShell hay ghi kèm BOM
    if not isinstance(data, dict):
        raise ValueError("không phải một object JSON")
    return data


def apply_agents(target: Path, warnings: list[str]) -> str:
    """Trộn cấu hình agent của máy (agents.json do bộ cài ghi) vào cấu hình plugin của workspace."""
    src, dst = companion("KB_AGENTS", "agents.json"), target / ".obsidian/plugins/agent-client/data.json"
    if not src:
        return "missing"
    if not dst.is_file():
        warnings.append("template không có cấu hình plugin Agent Client: chưa áp dụng được agents.json")
        return "no-plugin"
    for f in (src, dst):
        try:
            read_dict(f)
        except (OSError, ValueError) as e:
            warnings.append(f"không đọc được {f}: {e}. Khung chat có thể chưa chạy được")
            return "invalid"
    write(dst, json.dumps(merge(read_dict(dst), read_dict(src)), ensure_ascii=False, indent=2) + "\n")
    return "merged"


def init(target: Path, about: str) -> dict:
    title = nfc(target.name)
    about = " ".join(about.split()) or f"Kho tri thức {title}"
    kb = target / "kb"
    for d in (target / DOCS, target / "notes", kb):
        d.mkdir(parents=True, exist_ok=True)
    write(kb / "config.md",
          f"---\ntitle: {q(title)}\ndescription: {q(about)}\ncreated: {TODAY}\nfreshness_threshold: 70\n---\n\n"
          f"# Wiki Configuration\n\n## Scope\n\n{about}\n\n## Conventions\n\n"
          "- Giữ thuật ngữ gốc (tiếng Nhật, tiếng Anh) trong ngoặc sau bản dịch.\n"
          "- Trích dẫn về tên tài liệu gốc ở trường `source` của file raw.\n")
    ensure_layout(kb)
    refresh_indexes(kb, title, about)

    warnings, src = [], companion("KB_TEMPLATE", "template", "template")
    # .gitkeep chỉ để git giữ thư mục rỗng
    names = [f for f in src.rglob("*") if f.is_file() and f.name not in JUNK | {".gitkeep"}] if src else []
    if names:
        shutil.copytree(src, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*JUNK, ".gitkeep"))
    else:
        warnings.append("chưa có template: workspace thiếu cấu hình Obsidian và quy tắc hỏi đáp")
    agents = apply_agents(target, warnings)
    if names:
        remember(target, {nfc(f.relative_to(src).as_posix()): digest(f) for f in names})
    repo = next((d for d in (target, *target.parents) if (d / ".git").exists()), None)
    if repo:
        warnings.append(f"workspace nằm trong repo git {repo}: đưa cả thư mục này vào .gitignore để không commit nhầm tài liệu")
    status = "copied" if names else "empty" if src else "missing"
    return {"workspace": str(target), "title": title, "about": about,
            "template": {"status": status, "path": str(src) if src else None, "files": len(names)},
            "agents": agents, "warnings": warnings}


# ---------- cập nhật workspace đã có ----------

PLUGIN_DATA = ".obsidian/plugins/agent-client/data.json"
PLUGIN_LIST = ".obsidian/community-plugins.json"
RENAMED = {"Tổng quan.md": "Home Page.md"}  # file AskDocs đã đổi tên: tên cũ, từ bản 0.3.1 trở về trước → tên mới
# Giao diện Obsidian là của người dùng: chỉ tạo khi thiếu
USER_FILES = {".obsidian/app.json", ".obsidian/appearance.json", ".obsidian/workspace.json"}


def digest(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def remember(ws: Path, files: dict):
    """Ghi mã của các file AskDocs đã đặt vào workspace, để lần sau biết file nào người dùng đã sửa."""
    (ws / ".askdocs").mkdir(exist_ok=True)
    write(ws / ".askdocs/files.json", json.dumps(files, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def replace(f: Path, data: bytes):
    """Ghi xong hẳn rồi mới đổi tên, nên không bao giờ để lại file dở dang."""
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".askdocs-tmp")
    tmp.write_bytes(data)
    os.replace(tmp, f)


def cmd_update(folder: str) -> dict:
    ws = Path(folder).expanduser().resolve()
    if not is_workspace(ws):
        die(f"không phải workspace (thiếu kb/config.md): {ws}")
    src = companion("KB_TEMPLATE", "template", "template")
    files = {nfc(f.relative_to(src).as_posix()): f for f in sorted(src.rglob("*"))
             if f.is_file() and f.name not in JUNK | {".gitkeep"}} if src else {}
    files = {rel: f for rel, f in files.items() if rel.split("/")[0] not in (DOCS, OLD_DOCS, "kb", "notes")}
    if not files:
        die("không thấy template cạnh kb.py")
    for rel in (*files, ".askdocs/files.json"):
        if not inside(ws, ws / rel):
            die(f"liên kết trỏ ra ngoài workspace, không ghi: {ws / rel}")
    docs = docs_of(ws)
    # Quy tắc và trang Home Page phải gọi đúng tên thư mục mà workspace này đang có
    ours = {rel: f.read_bytes().replace(DOCS.encode(), docs.encode()).replace(b"Source Docs", b"Source Docs" if docs == DOCS else b"Docs") if "/" not in rel and rel.endswith(".md") else f.read_bytes()
            for rel, f in files.items()}
    try:
        known = read_dict(ws / ".askdocs/files.json")
    except (OSError, ValueError):  # workspace tạo trước khi có lệnh update
        known = {}
    for old, new in RENAMED.items():
        was, now = ws / old, ws / new
        # Chỉ đổi một lần: đã ghi nhận tên mới thì file mang tên cũ là do người dùng tự tạo
        if new in ours and new not in known and was.is_file() and not was.is_symlink() and not now.exists():
            os.replace(was, now)
            if old in known:
                known[new] = known[old]

    updated, backed_up, warnings = [], [], []
    backup = f".askdocs/backup/{dt.datetime.now():%Y%m%d-%H%M%S}"

    def keep(rel: str):
        replace(ws / backup / rel, (ws / rel).read_bytes())
        backed_up.append(rel)

    for rel, new in ours.items():
        dst = ws / rel
        old = dst.read_bytes() if dst.is_file() else None
        if old is not None and rel in USER_FILES:
            continue
        if old is not None and rel in (PLUGIN_DATA, PLUGIN_LIST):
            try:
                if rel == PLUGIN_DATA:  # lựa chọn của người dùng thắng giá trị mẫu
                    merged = merge(json.loads(new), read_dict(dst))
                else:
                    have = json.loads(old)
                    merged = have + [p for p in json.loads(new) if p not in have]
                new = (json.dumps(merged, ensure_ascii=False, indent=2) + "\n").encode()
            except (ValueError, TypeError):
                keep(rel)
        elif old is not None and old != new and known.get(rel) != hashlib.sha256(old).hexdigest():
            keep(rel)
        if old != new:
            replace(dst, new)
            updated.append(rel)
    agents = apply_agents(ws, warnings)
    remember(ws, {rel: hashlib.sha256(data).hexdigest() for rel, data in ours.items()})
    return {"workspace": str(ws), "updated": updated, "backup": backup if backed_up else "", "backed_up": backed_up,
            "agents": agents, "warnings": warnings}


def visible(name: str) -> bool:
    return not name.startswith((".", "~$")) and name not in JUNK


def has_files(d: Path) -> bool:
    for _, dirs, files in os.walk(d):
        dirs[:] = [n for n in dirs if not n.startswith(".")]
        if any(map(visible, files)):
            return True
    return False


def find_files(ws: Path, folder: str, skipped: list[str]):
    """Trả về từng file trong thư mục tài liệu gốc `folder`: (file, đường dẫn tính từ đó, lý do không được đọc hoặc None).

    Thư mục bị bỏ qua vì tên mà có file bên trong thì ghi vào `skipped`.
    """
    docs, errors = ws / folder, []

    def rel(p) -> str:
        return nfc(Path(p).relative_to(docs).as_posix())

    for root, dirs, files in os.walk(docs, onerror=errors.append):
        keep = []
        for n in sorted(dirs):
            d = Path(root) / n
            if n.startswith("."):
                continue
            if not inside(ws, d):
                yield d, rel(d), "liên kết trỏ ra ngoài workspace"
            elif d.is_symlink():
                yield d, rel(d), "liên kết tới thư mục khác, không đi theo"
            elif n in SKIP_DIRS:
                if has_files(d):
                    skipped.append(f"{folder}/{rel(d)}")
            else:
                keep.append(n)
        dirs[:] = keep
        for n in sorted(files):
            if visible(n):
                f = Path(root) / n
                yield f, rel(f), None if inside(ws, f) else "liên kết trỏ ra ngoài workspace"
    for e in errors:
        yield Path(e.filename), rel(e.filename), f"không mở được thư mục: {e.strerror}"


def slug_of(rel: str) -> str:
    return re.sub(r"[\W_]+", "-", Path(rel).with_suffix("").as_posix().lower()).strip("-")[:60].strip("-") or "tai-lieu"


def version_of(raw: str, slug: str) -> tuple[str, int]:
    """Thứ tự phiên bản: ngày, rồi số đuôi. Bỏ slug trước, vì slug cũng có thể kết thúc bằng số."""
    stem = nfc(Path(raw).stem)
    m = re.fullmatch(r"-(\d+)", stem[11:].removeprefix(slug))
    return stem[:10], int(m.group(1)) if m else 1


def label(source: str) -> str:
    """Đổi nhãn nguồn về tên thư mục mới, để đổi tên docs thành source-docs không làm mọi tài liệu thành mới."""
    old = f"doc:{OLD_DOCS}/"
    return f"doc:{DOCS}/{source[len(old):]}" if source.startswith(old) else source


def raw_versions(kb: Path) -> dict[str, list[tuple[str, str]]]:
    """Các bản raw của từng nguồn, cũ trước mới sau: {label(source): [(đường dẫn tính từ kb/, sha)]}."""
    known: dict[str, list] = {}
    for f in sorted((kb / "raw").rglob("*.md")):
        m = front(f)
        if m.get("sha"):
            known.setdefault(label(str(m.get("source") or "")), []).append((f.relative_to(kb).as_posix(), m["sha"]))
    for source, raws in known.items():
        slug = slug_of(source.removeprefix(f"doc:{DOCS}/"))
        raws.sort(key=lambda v: version_of(v[0], slug))
    return known


def find_missing(ws: Path, folder: str, known: dict, seen: set[str], blocked: list[str]) -> list[dict]:
    out = []
    for source, raws in sorted(known.items()):
        rel = source.removeprefix(f"doc:{DOCS}/")
        name = f"{folder}/{rel}"
        if rel == source or name in seen or any(name.startswith(b + "/") for b in blocked):
            continue
        if SKIP_DIRS & set(rel.split("/")) and os.path.lexists(ws / name):
            continue  # vẫn còn đó, chỉ là nằm trong thư mục bị bỏ qua
        out.append({"file": name, "raw": raws[-1][0]})
    return out


def ingest(ws: Path, folder: str) -> dict:
    logging.disable(logging.WARNING)
    from markitdown import MarkItDown
    engine, kb = MarkItDown(enable_plugins=False), ws / "kb"
    engine.register_converter(excel_converter())
    known, seen, denied = raw_versions(kb), set(), []

    rep = {"added": [], "changed": [], "unchanged": 0, "failed": [], "warnings": [], "unsupported": Counter(),
           "unsupported_files": [], "skipped_dirs": [], "missing": [], "chars": 0}
    logs = []
    for f, rel, blocked in find_files(ws, folder, rep["skipped_dirs"]):
        ext, name = f.suffix.lower(), f"{folder}/{rel}"
        seen.add(name)
        if blocked:
            denied.append(name)
            rep["failed"].append({"file": name, "reason": blocked, "detail": ""})
            continue
        if ext not in TEXT | DATA | OFFICE:
            rep["unsupported"][ext or "(không đuôi)"] += 1
            rep["unsupported_files"].append(name)
            continue
        # Tiền tố doc: để llm-wiki hiểu đây là nhãn tài liệu ngoài kho, không phải đường dẫn trong kho
        source, slug = f"doc:{name}", slug_of(rel)
        # Chỉ so với bản mới nhất: file quay về nội dung cũ vẫn là thay đổi so với wiki hiện tại
        old, old_sha = known.get(label(source), [(None, None)])[-1]
        data = None
        try:
            data = f.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if sha == old_sha:
                rep["unchanged"] += 1
                continue
            body, warns = convert(f, engine)
            if not body.replace("[hình]", "").strip():
                raise Unreadable("không có chữ nào (file scan hoặc chỉ có ảnh)")
        except Exception as e:  # một file hỏng không được làm dừng cả lô
            rep["failed"].append({"file": name, **explain(f, data, e)})
            continue

        kind = "data" if ext in DATA else "articles"
        day, i = version_of(old, slug) if old else ("", 0)
        i = i + 1 if day == TODAY else 1  # luôn lớn hơn bản mới nhất, kể cả khi bản cũ hơn đã bị xoá
        while (dst := kb / "raw" / kind / f"{TODAY}-{slug}{f'-{i}' if i > 1 else ''}.md").exists():
            i += 1
        body, title = disarm(body), " ".join(Path(rel).stem.splitlines())
        text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"<!--.*?-->", "", body[:3000]))
        summary = re.sub(r"[#|>`*\-\s]+", " ", text).strip()[:160] or title
        tags = [t.lower() for t in Path(rel).parent.parts][:3] + [ext[1:]]
        note = "".join(f"> Lưu ý: {w}\n" for w in warns)
        write(dst,
              f"---\ntitle: {q(title)}\nsource: {q(source)}\ntype: {kind}\ningested: {TODAY}\n"
              f"tags: {q(tags)}\nsummary: {q(summary)}\nsha: {q(sha)}\n---\n\n"
              f"# {title}\n\n> Nguồn: {' '.join(name.splitlines())}\n{note}\n{body.strip()}\n")
        new = dst.relative_to(kb).as_posix()
        if old:
            rep["changed"].append({"file": name, "old": old, "new": new})
        else:
            rep["added"].append(new)
        rep["warnings"] += [{"file": name, "note": w} for w in warns]
        if len(body) > BIG_FILE:
            rep["warnings"].append({"file": name, "note": f"rất dài ({len(body):,} ký tự)"})
        rep["chars"] += len(body)
        logs.append(f"## [{TODAY}] ingest | {title} ({new})\n")
    rep["missing"] = find_missing(ws, folder, known, seen, denied)
    with (kb / "log.md").open("a", encoding="utf-8", newline="\n") as fh:
        fh.writelines(logs)
    return rep


def cmd_init(folder: str, about: str) -> dict:
    if not folder.strip():
        die("chưa có tên thư mục")
    target = Path(folder).expanduser().resolve()
    if is_workspace(target):
        die(f"đã là workspace: {target}")
    outer = next((d for d in target.parents if is_workspace(d)), None)
    if outer:
        die(f"không tạo workspace bên trong workspace khác: {outer}")
    if target.exists() and not target.is_dir():
        die(f"đã có file trùng tên: {target}")
    if target.is_dir() and any(p.name not in JUNK for p in target.iterdir()):
        die(f"thư mục đã có nội dung: {target}")
    return init(target, about)


def clear_junk(kb: Path):
    """Xoá file rác của hệ điều hành trong kb/, vì lint coi đó là file lạ."""
    if kb.is_symlink():
        return
    for root, dirs, files in os.walk(kb):
        dirs[:] = [n for n in dirs if inside(kb, Path(root) / n)]  # junction của Windows không phải symlink
        for n in JUNK & set(files):
            try:
                (Path(root) / n).unlink()
            except OSError:
                pass  # đang bị khoá thì để lần sau


def open_workspace(folder: str, *parts: str) -> Path:
    """Kiểm tra workspace, và kb/ cùng `parts` không trỏ ra ngoài."""
    ws = Path(folder).expanduser().resolve()
    kb = ws / "kb"
    if not is_workspace(ws):
        die(f"không phải workspace (thiếu kb/config.md): {ws}")
    for p in (*(ws / x for x in parts), kb, *kb.rglob("*")):
        if not inside(ws, p):
            die(f"liên kết trỏ ra ngoài workspace, không đọc và không ghi: {p}")
    return ws


def names_of(ws: Path) -> tuple[str, str]:
    m = front(ws / "kb/config.md")
    title = str(m.get("title") or ws.name)
    return title, str(m.get("description") or title)


def cmd_ingest(folder: str) -> dict:
    ws = open_workspace(folder, DOCS, OLD_DOCS)
    docs = docs_of(ws)
    if has_files(ws / DOCS) and has_files(ws / OLD_DOCS):
        die(f"kho có tài liệu ở cả hai thư mục {OLD_DOCS} và {DOCS}. Hãy chuyển hết vào {DOCS} rồi nạp lại")
    if not (ws / docs).is_dir():
        die(f"không thấy thư mục {docs} trong {ws}")
    clear_junk(ws / "kb")
    ensure_layout(ws / "kb")
    rep = ingest(ws, docs)
    refresh_indexes(ws / "kb", *names_of(ws))
    return {"workspace": str(ws), **rep}


def run_lint(kb: Path, lint: Path) -> dict:
    # Lint gọi git chỉ để ghi số commit của chính nó. Trên máy Mac chưa có Command Line Tools, lệnh git
    # bật hộp thoại đòi cài, nên cho PATH trỏ vào thư mục không có git; lint tự bỏ qua khi không thấy.
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(lint), "lint", str(kb), "--json"],
                       capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                       cwd=lint.parent, env={**os.environ, "PATH": str(lint.parent)})
    try:
        return json.loads(r.stdout)
    except ValueError:
        die(f"lint không chạy được: {(r.stderr or r.stdout).strip()[-300:]}")


# Bài do bản 0.3.0 trở về trước biên soạn ghi link hai dạng liền nhau: [[ten-bai|Tên]] ([Tên](../topics/ten-bai.md))
DOUBLE_LINK = re.compile(rb"\[\[([^\]|#\n]+)(?:[|#][^\]\n]*)?\]\] ?\((\[[^\]\n]+\]\((?:[^)\n]*/)?\1\.md(?:#[^)\n]*)?\))\)")


def single_links(ws: Path, kb: Path):
    """Bỏ dạng [[...]] khi ngay sau nó là link Markdown tới cùng bài, để người đọc không thấy tên bài hai lần."""
    for f in article_files(kb):
        old = f.read_bytes()
        new = DOUBLE_LINK.sub(rb"\2", old)
        if new != old and inside(ws, f):
            replace(f, new)


def title_aliases(ws: Path, kb: Path):
    """Ghi tiêu đề vào `aliases`: ô mở nhanh của Obsidian tìm theo tên file và aliases, không tìm theo `title`."""
    for f in article_files(kb):
        m = front(f)
        title, names = m.get("title"), m.get("aliases") or []
        names = [str(n) for n in (names if isinstance(names, list) else [names])]
        if not title or isinstance(title, list) or str(title) in names or front_faults(f) or not inside(ws, f):
            continue
        try:
            lines = f.read_bytes().decode("utf-8").splitlines(keepends=True)
        except UnicodeDecodeError:
            continue
        end = next((n for n, x in enumerate(lines[1:], 1) if x.rstrip("\r\n") == "---"), 0)
        if not end:
            continue  # lint sẽ báo lỗi này
        at = next((n for n in range(1, end) if re.match(r"aliases\s*:", lines[n])), end)
        after = at + (at < end)
        while after < end and re.match(r"\s*(-\s|$)", lines[after]):  # danh sách cũ viết nhiều dòng
            after += 1
        new = "aliases: " + json.dumps([str(title), *names], ensure_ascii=False) + lines[0][3:]
        replace(f, "".join([*lines[:at], new, *lines[after:]]).encode("utf-8"))


def cmd_check(folder: str) -> dict:
    ws = open_workspace(folder)
    kb = ws / "kb"
    lint = companion("KB_LINT", "llm-wiki-lint/llm-wiki", "vendor/llm-wiki-lint/llm-wiki")
    if not lint:
        die("không thấy script lint llm-wiki-lint/llm-wiki cạnh kb.py")
    ensure_layout(kb)
    single_links(ws, kb)
    title_aliases(ws, kb)
    refresh_wiki(kb)
    refresh_indexes(kb, *names_of(ws), checked=True)
    report = run_lint(kb, lint.resolve())
    counts = report["counts"]
    issues = [{"severity": i["severity"], "file": i["path"] or "", "message": i["message"]}
              for i in report["issues"] if i["severity"] in ("critical", "warning")]

    articles, bad, stale, cited = article_files(kb), [], [], set()
    # So với danh sách file thật: lint đoán theo tên gần giống, còn macOS và Windows không phân biệt hoa thường
    files = {nfc(f.relative_to(kb).as_posix()) for f in kb.rglob("*.md") if f.name != "_index.md" and f.is_file()}
    versions = [[nfc(raw) for raw, _ in raws] for raws in raw_versions(kb).values()]
    newer = {raw: raws[-1] for raws in versions for raw in raws[:-1]}
    for f in articles:
        name = f.relative_to(kb).as_posix()
        for message in front_faults(f):
            issues.append({"severity": "warning", "file": name, "message": message})
            counts["warning"] += 1
        sources = front(f).get("sources") or []
        for s in dict.fromkeys(map(str, sources if isinstance(sources, list) else [sources])):
            path = nfc(s)
            if path.startswith(("./", "../")):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(nfc(name)), path))
            if path not in files:
                bad.append({"article": name, "source": s})
                continue
            cited.add(path)
            if path in newer:
                stale.append({"article": name, "old": path, "new": newer[path]})
    return {"workspace": str(ws), "ok": not (counts["critical"] or counts["warning"] or bad), "counts": counts,
            "issues": issues, "bad_sources": bad, "pending": sorted(v[-1] for v in versions if v[-1] not in cited),
            "stale": stale, "articles": len(articles)}


def main(argv: list[str] | None = None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="kb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="tạo workspace mới")
    p.add_argument("folder")
    p.add_argument("--about", default="", help="mô tả phạm vi của kho")
    p = sub.add_parser("update", help="đưa quy tắc, plugin và cấu hình mới vào workspace đã có")
    p.add_argument("workspace")
    p = sub.add_parser("ingest", help="nạp tài liệu mới hoặc đã đổi trong source-docs/")
    p.add_argument("workspace")
    p = sub.add_parser("check", help="dựng lại index và kiểm tra kho sau khi biên soạn")
    p.add_argument("workspace")
    a = ap.parse_args(argv)
    try:
        out = (cmd_init(a.folder, a.about) if a.cmd == "init"
               else cmd_update(a.workspace) if a.cmd == "update"
               else cmd_ingest(a.workspace) if a.cmd == "ingest" else cmd_check(a.workspace))
    except OSError as e:
        die(str(e))
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
