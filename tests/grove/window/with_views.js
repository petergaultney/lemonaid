// A page's context for its functions to run in, with the views it draws (views.js): *given*'s zoom,
// data and the like are this grove's.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const views = fs.readFileSync(path.join(__dirname, "../../../src/lemonaid/grove/window/static/views.js"), "utf8");

module.exports = given => {
  const values = {...given};
  delete given.away;
  vm.createContext(given);
  vm.runInContext(views.replace("let away", "var away").replace("const here", "var here"), given);
  for (const name of Object.keys(vm.runInContext("freshView()", given))) if (name in values) given[name] = values[name];
  return given;
};
