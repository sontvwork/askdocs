// Chạy phần cây thư mục của plugin askdocs ngoài Obsidian: node run_tree.js <JSON {files: {đường dẫn: tiêu đề hoặc null}, sort, search}>
// Cây giả chép cách làm của Obsidian 1.16.2: getSortedFolderItems trả mục con, updateTitle ghi tên, bộ lọc chỉ nhìn file.path.
const path = require("path"), Module = require("module");
const { files, sort = "alphabetical", search } = JSON.parse(process.argv[2]);
const load = Module._load;
Module._load = (name, ...rest) => name === "obsidian" ? { Plugin: class {}, Modal: class {} } : load(name, ...rest);
global.document = { body: { removeClass() {} } };

const root = { path: "/", name: "", children: [] }, nodes = { "/": root };
const add = (p, isFile) => {
  if (nodes[p]) return nodes[p];
  const cut = p.lastIndexOf("/"), parent = cut < 0 ? root : add(p.slice(0, cut), false);
  nodes[p] = { path: p, name: p.slice(cut + 1), ...(isFile ? {} : { children: [] }) };
  parent.children.push(nodes[p]);
  return nodes[p];
};
for (const p of Object.keys(files)) add(p, true);

class Item {
  constructor(file) { this.file = file; this.innerEl = { textContent: "" }; this.updateTitle(); }
  getTitle() { return this.file.children ? this.file.name : this.file.name.replace(/\.md$/, ""); }
  updateTitle() { this.innerEl.textContent = this.getTitle(); }
  shouldDisplay() { return true; }
}
class Tree { setSearchFilter(f) { this.filter = f; } }
class View {
  constructor() {
    this.sortOrder = sort; this.tree = new Tree(); this.fileItems = {};
    for (const [p, f] of Object.entries(nodes)) if (p !== "/") this.fileItems[p] = new Item(f);
  }
  getSortedFolderItems(folder) {
    const dir = (f) => (f.children ? 0 : 1);
    return [...folder.children].sort((a, b) => dir(a) - dir(b) || (a.name < b.name ? -1 : 1)).map((f) => this.fileItems[f.path]);
  }
  requestSort() { this.sorted = (this.sorted || 0) + 1; }
}
const view = new View(), titles = { ...files };
const draw = (folder = root) => view.getSortedFolderItems(folder).map((i) => i.file.children ? [i.innerEl.textContent, draw(i.file)] : i.innerEl.textContent);
const plugin = new (require(path.join(__dirname, "../../template/.obsidian/plugins/askdocs/main.js")))();
plugin.app = {
  vault: { getAbstractFileByPath: (p) => nodes[p] || null },
  workspace: { getLeavesOfType: () => [{ view }, { view: {} }] },  // cây chưa mở lần nào thì chưa có fileItems
  metadataCache: { getFileCache: (f) => (titles[f.path] ? { frontmatter: { title: titles[f.path] } } : null) },
};
const before = draw();
plugin.showWiki();
plugin.showWiki();
const out = { before, shown: draw(), rename: Object.fromEntries(Object.entries(view.fileItems).map(([p, i]) => [p, i.getTitle()])) };
if (search) {
  view.tree.setSearchFilter((n) => n.shouldDisplay() && n.file.path.toLowerCase().includes(search));
  out.found = Object.values(view.fileItems).filter((i) => view.tree.filter(i)).map((i) => i.file.path);
  view.tree.setSearchFilter(null);
  out.cleared = view.tree.filter === null;
}
const page = Object.keys(files).find((p) => p.startsWith("kb/wiki/topics/") && files[p]);
if (page) {
  const sorted = view.sorted;
  plugin.refreshWiki();
  out.idle = view.sorted === sorted;  // không có gì đổi thì không vẽ lại cây
  titles[page] = "Tên mới";
  plugin.refreshWiki();
  out.renamed = view.fileItems[page].innerEl.textContent;
}
plugin.arrange = () => { throw new Error("thử"); };
console.error = () => {};
out.broken = draw().length;
plugin.hideWiki();
out.after = draw();
console.log(JSON.stringify(out));
