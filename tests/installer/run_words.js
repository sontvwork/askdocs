// Chạy phần dịch khung chat của plugin askdocs ngoài Obsidian: node run_words.js <kho> <JSON {options, requests: [[tiêu đề, lệnh]], errors: [[tiêu đề, nội dung, gợi ý]]}>
const fs = require("fs"), path = require("path"), Module = require("module");
const [, , vault, input] = process.argv;
const load = Module._load;
Module._load = (name, ...rest) => name === "obsidian" ? { Plugin: class {}, Modal: class {} } : load(name, ...rest);
const file = path.join(__dirname, "../../template/.obsidian/plugins/askdocs/main.js");
const m = new Module(file);
m.paths = module.paths;
m._compile(fs.readFileSync(file, "utf8") + "\nmodule.exports = { translateOption, explainRequest, explainError };", file);
const { options, requests, errors } = JSON.parse(input);
console.log(JSON.stringify({
  options: options.map(m.exports.translateOption),
  requests: requests.map(([title, command]) => m.exports.explainRequest(title, command, vault)),
  errors: errors.map((e) => m.exports.explainError(...e).title),
}));
