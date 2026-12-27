// Chạy plugin askdocs ngoài Obsidian: node run_plugin.js <kho> <thư mục có version.json và AskDocs.zip>
// Obsidian được thay bằng vài hàm giả; tải file, sha256, giải nén, bộ cài và kb.py đều chạy thật trong HOME của test.
const fs = require("fs"), path = require("path"), Module = require("module");
const [, , vault, release] = process.argv;
const seen = { urls: [], notices: [] };
const el = () => new Proxy({ hidden: false, text: "" }, {
  get: (t, k) => k in t ? t[k] : k === "hide" ? () => (t.hidden = true) : k === "show" ? () => (t.hidden = false)
    : k === "setText" ? (s) => (t.text = s) : k === "addClass" || k === "addEventListener" ? () => {} : () => el(),
});
class Plugin {
  constructor() {
    this.manifest = JSON.parse(fs.readFileSync(path.join(vault, ".obsidian/plugins/askdocs/manifest.json"), "utf8"));
    this.app = { vault: { adapter: { getBasePath: () => vault } }, workspace: { onLayoutReady() {} } };
  }
  addStatusBarItem() { return el(); }
  registerDomEvent() {} registerMarkdownPostProcessor() {} addCommand() {} registerInterval() {}
}
class Notice { constructor(t) { seen.notices.push(t); this.messageEl = el(); } hide() {} }
const requestUrl = async ({ url }) => {
  seen.urls.push(url);
  const f = path.join(release, path.basename(url));
  if (!fs.existsSync(f)) throw new Error("net::ERR_INTERNET_DISCONNECTED");
  const data = fs.readFileSync(f);
  return { get json() { return JSON.parse(data); }, arrayBuffer: data.buffer.slice(data.byteOffset, data.byteOffset + data.length) };
};
const load = Module._load;
Module._load = (name, ...rest) => name === "obsidian" ? { Plugin, Notice, Modal: class {}, requestUrl } : load(name, ...rest);
global.window = { setInterval: () => 0 };
(async () => {
  const p = new (require(path.join(vault, ".obsidian/plugins/askdocs/main.js")))();
  await p.onload();
  await p.check();
  const out = { available: p.available && p.available.version, button: p.button.hidden ? null : p.button.text, notices: seen.notices.length };
  if (p.available) {
    const lines = [];
    try { out.todo = await p.update((l) => lines.push(l)); } catch (e) { out.error = e.message; }
    Object.assign(out, { lines, hidden_after: p.button.hidden });
  }
  console.log(JSON.stringify({ ...out, urls: seen.urls }));
})();
