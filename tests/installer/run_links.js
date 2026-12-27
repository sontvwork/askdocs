// Chạy phần sửa link trong khung chat của plugin askdocs ngoài Obsidian: node run_links.js <kho> <JSON danh sách link>
// In ra link sau khi sửa; null nghĩa là link bị đổi thành chữ thường.
const fs = require("fs"), path = require("path"), Module = require("module");
const [, , vault, links] = process.argv;
const load = Module._load;
Module._load = (name, ...rest) => name === "obsidian" ? { Plugin: class {}, Modal: class {} } : load(name, ...rest);
global.createSpan = (o) => o;
const walk = (dir, rel = "") => fs.readdirSync(dir, { withFileTypes: true }).filter((e) => !e.name.startsWith(".")).flatMap((e) =>
  e.isDirectory() ? walk(path.join(dir, e.name), `${rel}${e.name}/`) : [{ name: e.name, path: rel + e.name }]);
const files = walk(vault).filter((f) => !f.name.startsWith("vua-tao"));  // Obsidian chưa kịp thấy file vừa tạo
const plugin = new (require(path.join(__dirname, "../../template/.obsidian/plugins/askdocs/main.js")))();
plugin.app = { vault: { adapter: { getBasePath: () => vault }, getFiles: () => files } };
const fix = (href, sourcePath) => {
  const a = { href, textContent: "tên", getAttribute: () => a.href, setAttribute: (k, v) => (a.href = v), replaceWith: () => (a.href = null) };
  plugin.fixChatLinks({ querySelectorAll: () => [a] }, { sourcePath });
  return a.href;
};
console.log(JSON.stringify({ chat: JSON.parse(links).map((l) => fix(l, "")), note: fix("khong-co.md", "notes/a.md") }));
