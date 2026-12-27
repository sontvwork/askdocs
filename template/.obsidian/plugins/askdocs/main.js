/* AskDocs: báo khi có bản mới và cập nhật ngay trong Obsidian; giữ cho link trong khung chat bấm được,
 * dịch hộp xin quyền và thông báo lỗi của khung chat. Viết tay, không qua bước build.
 *
 * Có hai số phiên bản: bản cài trên máy (~/.kb/manifest.txt) và bản của kho đang mở (manifest.json của plugin này).
 * Bấm “Cập nhật”: máy cũ hơn GitHub thì tải bản phát hành, đối chiếu sha256 và chạy bộ cài ở chế độ không hỏi;
 * sau đó `kb.py update` thay quy tắc, plugin và cấu hình của kho này. source-docs/, kb/ và notes/ không bị đụng tới.
 */
"use strict";
const { Modal, Notice, Plugin, requestUrl } = require("obsidian");
const { createHash } = require("crypto");
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const RELEASES = "https://github.com/sontvwork/askdocs/releases";
const VERSION = /^\d+\.\d+\.\d+$/;
const EVERY = 6 * 60 * 60 * 1000;
const WINDOWS = process.platform === "win32";

const root = () => path.join(os.homedir(), ".kb");
const tool = () => path.join(root(), "kb.py");

function newer(a, b) {
  const [x, y] = [a, b].map((v) => v.split(".").map(Number));
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
  return false;
}

/** Giá trị một dòng `tên=giá trị` trong danh sách của bộ cài, rỗng nếu máy chưa cài. */
function installed(key) {
  try {
    const line = fs.readFileSync(path.join(root(), "manifest.txt"), "utf8").split(/\r?\n/).find((l) => l.startsWith(key + "="));
    return line ? line.slice(key.length + 1).trim() : "";
  } catch (e) {
    return "";
  }
}

/** Chạy một lệnh, trả về những gì nó in ra; lệnh lỗi thì ném lý do viết cho người dùng. */
function run(command, args, onLine = () => {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: os.homedir(),
      env: { ...process.env, KB_AUTO: "1", LC_ALL: "en_US.UTF-8" },
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });
    let out = "", err = "";
    child.stdout.setEncoding("utf8").on("data", (s) => {
      out += s;
      const last = s.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).pop();
      if (last) onLine(last);
    });
    child.stderr.setEncoding("utf8").on("data", (s) => (err += s));
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) return resolve(out);
      const reason = /CHƯA CÀI ĐƯỢC: ([\s\S]+)/.exec(out) || /^kb: ([\s\S]+)/m.exec(err);
      reject(new Error((reason ? reason[1] : (err || out).slice(-400)).trim() || `Lệnh dừng với mã ${code}.`));
    });
  });
}

// ---------- chữ của khung chat ----------
// Agent Client chỉ có tiếng Anh. Chữ nào không có ở đây thì giữ nguyên, nên nâng Agent Client không làm hỏng khung chat.

/** Nút trong hộp xin quyền, theo chữ của claude-agent-acp. */
const OPTIONS = [
  [/^Yes$/, "Đồng ý"],
  [/^No$/, "Từ chối"],
  [/^Yes, during this session$/, "Đồng ý cho đến hết cuộc trò chuyện này"],
  [/^Yes, allow all edits during this session$/, "Đồng ý, cho sửa mọi file trong kho đến hết cuộc trò chuyện này"],
  [/^Yes, allow all edits in (.+) during this session$/, "Đồng ý, cho sửa mọi file trong $1 đến hết cuộc trò chuyện này"],
  [/^Yes, allow reading from (.+) during this session$/, "Đồng ý, cho đọc $1 đến hết cuộc trò chuyện này"],
  [/^Yes, allow reading from (.+) from this project$/, "Đồng ý, từ nay luôn cho đọc $1"],
  [/^Yes, and always allow access to (.+) from this project$/, "Đồng ý, từ nay luôn cho truy cập $1"],
  [/^Yes, and allow access to (.+) and (.+) commands$/, "Đồng ý, từ nay luôn cho truy cập $1 và chạy lệnh $2"],
  [/^Yes, and allow (.+) access and (.+) commands$/, "Đồng ý, từ nay luôn cho truy cập $1 và chạy lệnh $2"],
  [/^Yes, and allow Claude to edit its own settings for this session$/, "Đồng ý, cho AI sửa cài đặt của chính nó đến hết cuộc trò chuyện này"],
  [/^Yes, and don't ask again for similar commands$/, "Đồng ý, từ nay không hỏi lại với các lệnh tương tự"],
  [/^Yes, and don't ask again for (.+) commands$/, "Đồng ý, từ nay không hỏi lại với lệnh $1"],
  [/^Yes, and don't ask again for (.+)$/, "Đồng ý, từ nay không hỏi lại với $1"],
  [/^Yes, enter plan mode$/, "Đồng ý, lập kế hoạch trước"],
  [/^No, start implementing now$/, "Không, làm luôn"],
  [/^No, keep planning$/, "Chưa, xem lại kế hoạch"],
  [/^Yes, and use auto mode$/, "Đồng ý, để AI tự quyết định việc cần xin phép"],
  [/^Yes, and bypass permissions$/, "Đồng ý, không hỏi lại bất cứ việc gì"],
  [/^Yes, auto-accept edits$/, "Đồng ý, cho sửa file không cần hỏi"],
  [/^Yes, manually approve edits$/, "Đồng ý, nhưng hỏi mỗi lần sửa file"],
];

const NEW_CHAT = "Bấm dấu + ở đầu khung chat để mở cuộc trò chuyện mới.";
/** Lỗi: [dấu hiệu trong lỗi gốc, tiêu đề, việc cần làm]. Lấy dòng khớp đầu tiên, dòng cuối nhận mọi lỗi còn lại. */
const ERRORS = [
  [/authentication|unauthorized|not logged in|login expired|run \/login|sign in with|api key|oauth token|\b401\b/i, "AI chưa đăng nhập",
    "Đăng nhập lại vào AI bạn đang dùng, rồi mở cuộc trò chuyện mới. Với Claude Code: mở Terminal, gõ “claude auth login” và làm theo hướng dẫn."],
  [/hit your .*limit|(usage|session|weekly) limit|limit reached|credit balance/i, "Tài khoản AI đã hết lượt dùng", "Đợi tới khi có lượt mới rồi gửi lại. Giờ có lượt mới thường ghi ở dòng chi tiết."],
  [/conversation is too long|prompt is too long/i, "Cuộc trò chuyện đã quá dài", NEW_CHAT],
  [/service is busy|overloaded/i, "AI đang quá tải", "Đợi một phút rồi gửi lại."],
  [/\b(ENOTFOUND|ECONN|ETIMEDOUT)|fetch failed|connection error|unable to connect|network/i, "Không kết nối được tới AI", "Kiểm tra mạng rồi gửi lại."],
  [/^(Command Not Found|Agent Startup Error|Agent Not Found|Session Creation Failed)$/m, "Chưa mở được AI",
    "Đóng Obsidian rồi mở lại. Nếu vẫn lỗi, bấm đúp “Cài đặt” trong bộ cài để cài lại; tài liệu của bạn được giữ nguyên."],
  [/^Connection Lost$|exited unexpectedly/m, "Mất kết nối với AI", NEW_CHAT],
  [/^Cannot Send Message$/m, "Chưa gửi được", "AI đang khởi động. Đợi vài giây rồi gửi lại."],
  [/(?:)/, "AI gặp lỗi", `Thử gửi lại. Nếu vẫn lỗi: ${NEW_CHAT.toLowerCase()}`],
];

const WIKI = "kb/wiki";
/** Tên hiện của các mục ở gốc kho. Tên thật trên máy giữ nguyên; `docs` là tên cũ của `source-docs` */
const TOP = { [WIKI]: "📖 Wiki", notes: "📝 Notes", "source-docs": "📥 Source Docs", docs: "📥 Docs", "Home Page.md": "🏠 Home Page" };
/** Tên và thứ tự các nhóm bài trong cây thư mục, giống SHELVES trong scripts/kb.py */
const SHELVES = {
  topics: "🧭 Luồng, màn hình, tính năng",
  concepts: "📘 Khái niệm, quy tắc",
  references: "🗂️ Bảng tra cứu",
  theses: "💡 Nhận định",
};

const slashes = (p) => p.replace(/\\/g, "/").replace(/\/+$/, "").normalize("NFC");

/** Lệnh của AskDocs mà AI đang xin chạy: "ingest", "check", hoặc rỗng nếu là lệnh khác.
 *  So từng phần, không đoán: gọi nhầm một lệnh lạ là “nạp tài liệu” thì người dùng sẽ bấm đồng ý mà không đọc. */
function ownCommand(command, vault) {
  const text = command.trim();
  const words = /[`$;&|<>\r\n]/.test(text) ? [] : text.match(/"[^"]*"|[^\s"]+/g) || [];
  if (words.join(" ") !== text) return "";
  const [uv, run, ...rest] = words.map((w) => w.replace(/"/g, ""));
  if (rest[0] === "--script") rest.shift();
  const [script, action, folder] = rest;
  const known = ["uv", installed("uv"), path.join(os.homedir(), ".local/bin/uv"), "/opt/homebrew/bin/uv"];
  return rest.length === 3 && run === "run" && known.includes(uv) && slashes(script) === slashes(tool())
    && slashes(folder) === slashes(vault) && ["ingest", "check"].includes(action) ? action : "";
}

/** Một câu nói AI xin làm gì, đặt trên nội dung gốc của hộp xin quyền. */
function explainRequest(title, command, vault) {
  if (command) {
    return { ingest: "AI muốn đọc tài liệu của bạn để đưa vào wiki.", check: "AI muốn kiểm tra lại wiki vừa viết." }[ownCommand(command, vault)]
      || "AI muốn chạy một lệnh trên máy bạn. Nếu thấy lạ, bấm Từ chối rồi hỏi AI lệnh đó để làm gì.";
  }
  const [, verb, target] = /^(Write|Edit|Read) (.+)$/s.exec(title) || [];
  if (verb) {
    const base = slashes(vault) + "/";
    let file = slashes(target);
    if (file.startsWith(base)) file = file.slice(base.length);
    const outside = /^(\/|~|[A-Za-z]:)/.test(file) || file.split("/").includes("..");
    if (verb === "Read") return outside ? "AI muốn đọc một file nằm ngoài kho này." : "AI muốn đọc một file trong kho.";
    if (outside) return "⚠️ AI muốn ghi vào một file nằm ngoài kho này. Nếu bạn không nhờ việc đó, bấm Từ chối.";
    if (/^(source-docs|docs)\//.test(file)) return "⚠️ AI muốn sửa tài liệu gốc của bạn. Nếu bạn không nhờ việc đó, bấm Từ chối.";
    if (file.startsWith("kb/wiki/")) return "AI muốn viết một bài wiki.";
    if (file.startsWith("kb/")) return "AI muốn ghi vào dữ liệu của wiki.";
    if (file.startsWith("notes/")) return "AI muốn lưu vào thư mục notes.";
    return "AI muốn sửa một file trong kho.";
  }
  if (/^Load skill: kb-ingest\b/.test(title)) return "AI muốn mở hướng dẫn nạp tài liệu.";
  if (/^(Fetch|Web search|Search ")/.test(title)) return "AI muốn tra cứu trên mạng.";
  return "AI cần bạn cho phép làm việc dưới đây.";
}

function explainError(title, message, suggestion) {
  const all = [title, message, suggestion].join("\n");
  const [, name, help] = ERRORS.find(([sign]) => sign.test(all));
  return { title: name, help };
}

function translateOption(name) {
  const [sign, text] = OPTIONS.find(([re]) => re.test(name)) || [];
  return sign ? name.replace(sign, text) : name;
}

class UpdateModal extends Modal {
  constructor(plugin) {
    super(plugin.app);
    this.plugin = plugin;
  }

  onOpen() {
    const { version, notes } = this.plugin.available;
    this.show(`AskDocs ${version}`, "Tài liệu, wiki và ghi chú của bạn được giữ nguyên. Nếu AI đang trả lời hoặc đang nạp tài liệu, hãy đợi xong rồi cập nhật.",
      [["Để sau", () => this.close()], ["Cập nhật", () => this.start(), true]], notes);
  }

  show(title, text, buttons = [], list = []) {
    this.titleEl.setText(title);
    this.contentEl.empty();
    if (list.length) {
      const ul = this.contentEl.createEl("ul");
      for (const item of list) ul.createEl("li", { text: item });
    }
    this.textEl = this.contentEl.createEl("p", { text, cls: "askdocs-text" });
    const row = this.contentEl.createDiv({ cls: "askdocs-buttons" });
    for (const [label, action, main] of buttons) {
      row.createEl("button", { text: label, cls: main ? "mod-cta" : "" }).addEventListener("click", action);
    }
  }

  async start() {
    this.show("Đang cập nhật…", "Đang tải bản mới…");
    try {
      const todo = await this.plugin.update((line) => this.textEl.setText(line));
      this.show("Đã cập nhật xong 🎉", "Mở lại kho để dùng bản mới.", [["Mở lại kho", () => this.plugin.reload(), true]], todo);
      if (!this.containerEl.isConnected) new Notice("AskDocs đã cập nhật xong. Mở lại Obsidian để dùng bản mới.", 0);
    } catch (e) {
      console.error("[AskDocs]", e);
      this.show("Chưa cập nhật được", `${e.message}\n\nBản đang có vẫn dùng bình thường.`,
        [["Đóng", () => this.close()], ["Thử lại", () => this.start(), true]]);
      if (!this.containerEl.isConnected) new Notice(`AskDocs chưa cập nhật được: ${e.message}`, 0);
    }
  }
}

module.exports = class AskDocs extends Plugin {
  async onload() {
    this.available = null;
    this.registerMarkdownPostProcessor((el, ctx) => this.fixChatLinks(el, ctx));
    this.button = this.addStatusBarItem();
    this.button.addClass("askdocs-update", "mod-clickable");
    this.button.hide();
    this.registerDomEvent(this.button, "click", () => new UpdateModal(this).open());
    this.addCommand({ id: "check", name: "Kiểm tra bản mới", callback: () => this.check(true) });
    this.addCommand({ id: "toggle-steps", name: "Hiện/ẩn các bước AI làm", callback: () => this.toggleSteps() });
    this.app.workspace.onLayoutReady(() => {
      this.check();
      this.watchChat();
      this.showWiki();
      this.registerEvent(this.app.workspace.on("layout-change", () => this.showWiki()));
      this.registerEvent(this.app.metadataCache.on("resolved", () => this.refreshWiki()));
    });
    this.registerInterval(window.setInterval(() => this.check(), EVERY));
  }

  onunload() {
    if (this.notice) this.notice.hide();
    document.body.removeClass("askdocs-show-steps");
    this.hideWiki();
  }

  /** Dùng khi cần xem AI đã đọc gì, đang ở chế độ nào. Mở lại Obsidian thì trở về ẩn. */
  toggleSteps() {
    const shown = document.body.classList.toggle("askdocs-show-steps");
    new Notice(shown ? "Đang hiện các bước AI làm." : "Đã ẩn các bước AI làm.");
  }

  /** Dịch ngay khi khung chat vẽ xong, trước khi chữ tiếng Anh kịp hiện lên. */
  watchChat() {
    this.shown = new WeakMap();  // phần tử → { source, text }: chữ gốc và chữ đã thay
    const observer = new MutationObserver(() => this.translateChat());
    observer.observe(document.body, { childList: true, characterData: true, subtree: true });
    this.register(() => observer.disconnect());
    this.translateChat();
  }

  translateChat() {
    const all = (name) => [...document.getElementsByClassName(`agent-client-${name}`)];
    const text = (box, name) => box.querySelector(`.agent-client-${name}`)?.textContent || "";
    const vault = this.app.vault.adapter.getBasePath();
    // Thêm phần tử vào giữa cây của React có thể làm khung chat lỗi, nên câu giải thích để trong thuộc tính, styles.css hiện nó ra
    const attach = (box, name, value) => box.getAttribute(name) !== value && box.setAttribute(name, value);
    for (const box of all("permission-dialog")) {
      attach(box, "data-askdocs-note", explainRequest(text(box, "permission-dialog-title"), text(box, "message-tool-call-command"), vault));
    }
    for (const el of all("permission-option-label")) this.replaceText(el, translateOption);
    for (const el of all("loading-status")) this.replaceText(el, (s) => (s === "Waiting for permission..." ? "Đang chờ bạn cho phép..." : s));
    for (const box of all("error-overlay--error")) {
      const title = box.querySelector(".agent-client-error-overlay-title");
      if (!title) continue;
      const error = explainError(this.sourceOf(title), text(box, "error-overlay-message"), text(box, "error-overlay-suggestion"));
      this.replaceText(title, () => error.title);
      attach(box, "data-askdocs-help", error.help);
    }
  }

  /** Chữ gốc: khung chat chỉ viết lại khi chữ của nó đổi, nên phải nhớ mình đã thay chữ nào. */
  sourceOf(el) {
    const last = this.shown.get(el);
    return last && last.text === el.textContent ? last.source : el.textContent;
  }

  replaceText(el, translate) {
    const source = this.sourceOf(el), text = translate(source);
    this.shown.set(el, { source, text });
    if (el.textContent !== text && el.firstChild) el.firstChild.nodeValue = text;
  }

  /** Các cây thư mục đang mở. Obsidian không có API cho cây này, nên thiếu phần nào mình dựa vào thì bỏ qua:
   *  khi đó styles.css vẫn ẩn cả kb, người dùng đọc wiki qua trang Home Page. */
  trees() {
    return this.app.workspace.getLeavesOfType("file-explorer").map((leaf) => leaf.view)
      .filter((v) => v.fileItems && typeof v.getSortedFolderItems === "function" && typeof v.requestSort === "function");
  }

  /** Đưa kb/wiki ra gốc cây với tên tiếng Việt, đặt tên hiện cho các mục ở gốc. Chỉ đổi cách hiện, không đổi file.
   *  Hàm thay thế gắn thẳng vào từng đối tượng, xoá đi là Obsidian trở về như cũ. */
  showWiki() {
    for (const view of this.trees()) {
      if (Object.hasOwn(view, "getSortedFolderItems")) continue;
      view.getSortedFolderItems = (folder) => {
        const items = Object.getPrototypeOf(view).getSortedFolderItems.call(view, folder);
        try {
          const shown = this.arrange(view, folder, items);
          for (const item of shown) this.nameItem(item);
          return shown;
        } catch (e) {
          console.error("AskDocs", e);
          return items;
        }
      };
      this.searchByName(view.tree);
      view.requestSort();
    }
  }

  hideWiki() {
    for (const view of this.trees()) {
      if (!Object.hasOwn(view, "getSortedFolderItems")) continue;
      delete view.getSortedFolderItems;
      if (view.tree) delete view.tree.setSearchFilter;
      for (const item of Object.values(view.fileItems)) {
        if (!Object.hasOwn(item, "updateTitle")) continue;
        delete item.updateTitle;
        item.updateTitle();
      }
      view.requestSort();
    }
  }

  /** Bài mới viết hoặc đổi tiêu đề: Obsidian đọc xong frontmatter thì mới biết tên. */
  refreshWiki() {
    for (const view of this.trees()) {
      let changed = false;
      for (const [file, item] of Object.entries(view.fileItems)) {
        if (!file.startsWith(WIKI) || !Object.hasOwn(item, "updateTitle") || view.fileBeingRenamed === item.file) continue;
        const before = item.innerEl.textContent;
        item.updateTitle();
        changed = changed || item.innerEl.textContent !== before;
      }
      if (changed) view.requestSort();
    }
  }

  /** Các mục con của một thư mục, theo thứ tự hiện trong cây. */
  arrange(view, folder, items) {
    const wiki = view.fileItems[WIKI];
    if (!wiki) return items;
    const shelves = Object.keys(SHELVES).map((name) => view.fileItems[`${WIKI}/${name}`]).filter(Boolean);
    const empty = shelves.filter((s) => !s.file.children.some((f) => f.name !== "_index.md"));
    if (folder.path === "/") return [wiki, ...items];
    // Nhóm chưa có bài nằm lại trong kb, là thư mục bị ẩn
    if (folder.path === "kb") return [...items.filter((i) => i !== wiki), ...empty];
    if (folder.path === WIKI) {
      const first = [view.fileItems[`${WIKI}/_index.md`], ...shelves].filter((i) => i && !empty.includes(i));
      return [...first, ...items.filter((i) => !first.includes(i) && !empty.includes(i))];
    }
    if (!folder.path.startsWith(WIKI + "/") || view.sortOrder !== "alphabetical") return items;
    const rank = (i) => (i.file.name === "overview.md" ? 0 : 1);
    const name = (i) => this.treeName(i.file) || i.file.name;
    return [...items].sort((a, b) => rank(a) - rank(b) || name(a).localeCompare(name(b), "vi", { numeric: true }));
  }

  /** Tên hiện trong cây; null nghĩa là để nguyên tên file. */
  treeName(file) {
    // Kho đã có source-docs thì docs là thư mục riêng của người dùng
    if (Object.hasOwn(TOP, file.path)) return file.path === "docs" && this.app.vault.getAbstractFileByPath("source-docs") ? null : TOP[file.path];
    if (file.path === WIKI + "/_index.md") return "Danh mục các bài";
    if (!file.path.startsWith(WIKI + "/")) return null;
    if (file.children) return SHELVES[file.path.slice(WIKI.length + 1)] || null;
    const title = this.app.metadataCache.getFileCache(file)?.frontmatter?.title;
    return title ? String(title).normalize("NFC") : null;
  }

  /** Không thay getTitle: khi đổi tên, người dùng phải thấy tên file thật. */
  nameItem(item) {
    if (Object.hasOwn(item, "updateTitle") || !item.innerEl) return;
    if (!item.file.path.startsWith(WIKI) && !this.treeName(item.file)) return;
    item.updateTitle = () => {
      Object.getPrototypeOf(item).updateTitle.call(item);
      const name = this.treeName(item.file);
      if (name) item.innerEl.textContent = name;
    };
    item.updateTitle();
  }

  /** Ô tìm của cây chỉ so với đường dẫn file; cho nó so thêm với tên đang hiện. */
  searchByName(tree) {
    if (!tree || typeof tree.setSearchFilter !== "function") return;
    tree.setSearchFilter = (matches) => {
      const byName = (item) => {
        const name = item.file && this.treeName(item.file);
        return !!name && matches(Object.create(item, { file: { value: Object.create(item.file, { path: { value: name } }) } }));
      };
      Object.getPrototypeOf(tree).setSearchFilter.call(tree, matches && ((item) => matches(item) || byName(item)));
    };
  }

  /** Link trong khung chat do AI viết nên có thể sai, mà bấm vào link sai thì Obsidian tạo một ghi chú rỗng.
   *  Tìm được file thì trỏ link về đúng chỗ, không thì đổi link thành chữ thường. */
  fixChatLinks(el, ctx) {
    if (ctx.sourcePath) return;  // bài và ghi chú trong kho có đường dẫn, khung chat thì không
    for (const a of el.querySelectorAll("a.internal-link")) {
      const target = this.findTarget(a.getAttribute("data-href") || "");
      if (target === null) a.replaceWith(createSpan({ text: a.textContent, cls: "askdocs-no-link" }));
      else a.setAttribute("data-href", target);
    }
  }

  /** Trả về link đúng, tính từ gốc kho và đã mã hoá như Agent Client chờ đợi; null nếu không có file đó. */
  findTarget(href) {
    let link = href;
    try { link = decodeURIComponent(href); } catch (e) { /* tên file có dấu % */ }
    link = link.replace(/\\/g, "/").normalize("NFC");
    const base = this.app.vault.adapter.getBasePath().replace(/\\/g, "/").normalize("NFC") + "/";
    if (link.startsWith(base)) link = link.slice(base.length);
    const files = this.app.vault.getFiles();
    const at = (p) => files.find((f) => f.path.normalize("NFC") === p);
    // Phần sau dấu # thường là tên một mục trong bài. Tên file có dấu # thì Obsidian không mở được bằng link
    for (const cut of [link.length, link.indexOf("#")]) {
      if (cut < 1) continue;
      const file = link.slice(0, cut).replace(/^(\.\/)+/, "");
      const other = file.startsWith("docs/") ? "source-" + file : file.startsWith("source-docs/") ? file.slice(7) : "";
      const named = files.filter((f) => f.name.normalize("NFC") === file.split("/").pop());
      const found = at(file) || at(file + ".md") || (other && at(other)) || (named.length === 1 && named[0]);
      if (found) return found.path.includes("#") ? null : encodeURI(found.path) + link.slice(cut);
      // File vừa được tạo, Obsidian chưa kịp thấy
      if (!file.includes("../") && fs.statSync(path.join(base, file), { throwIfNoEntry: false })?.isFile()) return encodeURI(file) + link.slice(cut);
    }
    return null;
  }

  async latest() {
    const r = (await requestUrl({ url: `${RELEASES}/latest/download/version.json` })).json;
    if (!r || !VERSION.test(r.version) || !/^[0-9a-f]{64}$/.test(r.sha256)) throw new Error("Thông tin bản phát hành không hợp lệ.");
    return { version: r.version, sha256: r.sha256, notes: Array.isArray(r.notes) ? r.notes.map(String) : [] };
  }

  /** Tìm bản mới. `asked`: người dùng tự bấm kiểm tra, nên luôn báo kết quả. */
  async check(asked = false) {
    const machine = installed("version"), vault = this.manifest.version;
    if (this.updated) return;
    if (!VERSION.test(machine)) {
      if (asked) new Notice("Máy này chưa cài AskDocs. Hãy chạy “Cài đặt” trong bộ cài.");
      return;
    }
    let found = null, failed = false;
    try {
      const release = await this.latest();
      if (newer(release.version, machine)) found = release;
    } catch (e) {  // không có mạng: im lặng, lần sau thử lại
      failed = true;
      console.warn("[AskDocs] không kiểm tra được bản mới:", e);
    }
    // Máy đã được cập nhật từ một kho khác: kho này chỉ cần làm mới, không phải tải
    if (!found && newer(machine, vault)) found = { version: machine, notes: [] };
    if (!found) {
      if (asked) new Notice(failed ? "Chưa kiểm tra được bản mới. Xem lại mạng rồi thử lại." : `AskDocs ${vault} đang là bản mới nhất.`);
      return;
    }
    const announced = this.available && this.available.version === found.version;
    this.available = found;
    this.button.setText(`⬆️ Cập nhật AskDocs ${found.version}`);
    this.button.show();
    if (asked) new UpdateModal(this).open();
    else if (!announced) this.announce(found.version);
  }

  announce(version) {
    if (this.notice) this.notice.hide();
    this.notice = new Notice("", 0);
    const box = this.notice.messageEl;
    box.createDiv({ text: `✨ AskDocs có bản mới ${version}` });
    const row = box.createDiv({ cls: "askdocs-buttons" });
    row.createEl("button", { text: "Để sau" });  // bấm vào thông báo là nó tự đóng; nút ở thanh dưới vẫn còn
    row.createEl("button", { text: "Cập nhật", cls: "mod-cta" }).addEventListener("click", () => new UpdateModal(this).open());
  }

  /** Cập nhật máy nếu cần, rồi cập nhật kho đang mở. Trả về những điều người dùng cần biết. */
  async update(onLine) {
    if (this.running) throw new Error("Một lần cập nhật khác đang chạy.");
    this.running = true;
    try {
      const { version, sha256 } = this.available;
      let log = "";
      if (newer(version, installed("version"))) log = await this.install(version, sha256, onLine);
      onLine("Đang làm mới kho này…");
      const uv = installed("uv");
      const report = JSON.parse(await run(uv || "uv", ["run", "--script", tool(), "update", this.app.vault.adapter.getBasePath()]));
      this.updated = true;
      this.button.hide();
      const todo = log.split(/\r?\n/).filter((l) => l.startsWith("  ! ")).map((l) => l.slice(4));
      if (report.backup) todo.push(`Bạn từng sửa vài file của AskDocs. Bản của bạn được cất trong ${report.backup}: ${report.backed_up.join(", ")}`);
      return todo.concat(report.warnings);
    } finally {
      this.running = false;
    }
  }

  async install(version, sha256, onLine) {
    const data = Buffer.from((await requestUrl({ url: `${RELEASES}/download/v${version}/AskDocs.zip` })).arrayBuffer);
    if (createHash("sha256").update(data).digest("hex") !== sha256) throw new Error("File tải về bị lỗi hoặc đã bị thay đổi, nên không cài. Hãy thử lại sau.");
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "askdocs-"));
    try {
      const zip = path.join(tmp, "AskDocs.zip"), kit = path.join(tmp, "AskDocs", "installer");
      fs.writeFileSync(zip, data);
      await run(WINDOWS ? path.join(process.env.SystemRoot, "System32", "tar.exe") : "/usr/bin/tar", ["-xf", zip, "-C", tmp]);
      const log = WINDOWS
        ? await run("powershell.exe", ["-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", path.join(kit, "windows", "install.ps1")], onLine)
        : await run("/bin/bash", [path.join(kit, "Cài đặt.command")], onLine);
      if (installed("version") !== version) throw new Error("Bộ cài đã chạy nhưng máy chưa nhận bản mới.");
      return log;
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  }

  reload() {
    this.app.commands.executeCommandById("app:reload");
  }
};
