/* AskDocs: báo khi có bản mới và cập nhật ngay trong Obsidian. Viết tay, không qua bước build.
 *
 * Có hai số phiên bản: bản cài trên máy (~/.kb/manifest.txt) và bản của kho đang mở (manifest.json của plugin này).
 * Bấm “Cập nhật”: máy cũ hơn GitHub thì tải bản phát hành, đối chiếu sha256 và chạy bộ cài ở chế độ không hỏi;
 * sau đó `kb.py update` thay quy tắc, plugin và cấu hình của kho này. docs/, kb/ và notes/ không bị đụng tới.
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
    this.button = this.addStatusBarItem();
    this.button.addClass("askdocs-update", "mod-clickable");
    this.button.hide();
    this.registerDomEvent(this.button, "click", () => new UpdateModal(this).open());
    this.addCommand({ id: "check", name: "Kiểm tra bản mới", callback: () => this.check(true) });
    this.app.workspace.onLayoutReady(() => this.check());
    this.registerInterval(window.setInterval(() => this.check(), EVERY));
  }

  onunload() {
    if (this.notice) this.notice.hide();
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
      const report = JSON.parse(await run(uv || "uv", ["run", "--script", path.join(root(), "kb.py"), "update", this.app.vault.adapter.getBasePath()]));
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
