// The keys of a lemon's page: the terminal brief view's keys for its threads, and `?`,
// which lists them. Each works alone while no text box has the focus, and after the prefix key
// (prefix.js) from anywhere, since the page opens with the message box focused.
// *keys* are the configured ones by action, "" for an unbound one; *actions* has a function for each,
// and *can* says whether the brief shown can be asked. *escape* makes text safe in HTML.
window.groveBriefKeys = ({keys, stand, actions, can, panel, button, escape}) => {
  const WHAT = {
    new_thread: "start a thread: ask the lemon a question, answered in its brief",
    next_thread: "go to each thread in turn",
    reply_thread: "reply in that thread",
    fold_thread: "collapse or open that thread",
    delete_thread: "delete that thread; press it twice",
  };
  const pressed = (event, name) => {
    if (!name) return false;

    const parts = name.length > 1 ? name.split("+") : [name], key = parts.pop();
    const held = each => parts.includes(each);
    if (event.ctrlKey !== held("ctrl") || event.altKey !== held("alt") || event.metaKey) return false;
    return key.length === 1 && !parts.length ? event.key === key : event.key.toLowerCase() === key && event.shiftKey === held("shift");
  };
  const list = () => {
    const after = key => `${stand.prefix} then ${key}`;
    const rows = [
      ...(can() ? Object.keys(WHAT).filter(each => keys[each]).map(each => [keys[each], WHAT[each]]) : []),
      ["?", "this list"],
      ...(stand.prefix ? [
        [after(stand.brief), "focus the brief: arrow keys scroll it, and the keys above work"],
        [after("a key above"), "use it from anywhere, a text box included"],
        [after(stand.home === "prefix" ? stand.prefix : stand.home), "back to the grove"],
        [after("g"), "switch groves"],
        [after(stand.literal), `type ${stand.prefix}`],
      ] : []),
      ["ctrl or cmd + enter", "send the message you typed"],
    ];
    panel.innerHTML = `<h1>Keys</h1><table>${rows.map(([key, what]) => `<tr><th>${escape(key)}</th><td>${escape(what)}</td></tr>`).join("")}</table>`;
    panel.hidden = false;
  };
  const take = event => {
    if (event.key === "?") { list(); return true; }

    const action = can() && Object.keys(WHAT).find(each => pressed(event, keys[each]));
    if (action) actions[action]();
    return Boolean(action);
  };
  const typing = at => Boolean(at?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(at?.tagName));
  document.addEventListener("keydown", event => {
    if (["Shift", "Control", "Alt", "Meta"].includes(event.key)) return;
    if (!panel.hidden) {
      panel.hidden = true;
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);
  document.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.repeat || event.isComposing || typing(event.target)) return;
    if (take(event)) event.preventDefault();
  });
  document.addEventListener("grove-prefixed", event => take(event.detail));
  document.addEventListener("pointerdown", event => { if (!panel.contains(event.target)) panel.hidden = true; });
  button.addEventListener("click", list);
};
