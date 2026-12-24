// Keys pressed inside a page never reach the stand framing it, so the page passes it the prefix key
// and the one key after it. The stand says which key that is, since a page can't read its config.
const textless = /^(button|checkbox|color|file|image|radio|range|reset|submit)$/;
const typing = at => at?.isContentEditable || /^(TEXTAREA|SELECT)$/.test(at?.tagName) || (at?.tagName === "INPUT" && !textless.test(at.type));
let prefix = null, armed = false;
const pass = event => {
  event.preventDefault();
  parent.postMessage({lemonaidKey: {key: event.key, ctrlKey: event.ctrlKey}}, "*");
};

// A keydown of the prefix, outside a text field, that no handler of the page's own has taken.
export const passPrefix = event => {
  if (armed || !prefix || event.defaultPrevented || event.isComposing || event.metaKey || event.altKey) return;
  if (event.key.toLowerCase() !== prefix.key || event.ctrlKey !== prefix.ctrl || typing(event.composedPath()[0])) return;

  armed = true;
  pass(event);
};

if (parent !== window) {
  addEventListener("message", event => {
    if (event.source === parent && event.data?.lemonaidPrefix) prefix = event.data.lemonaidPrefix;
  });
  // The key after the prefix is the stand's whatever it is, so it goes ahead of the page's handlers.
  addEventListener("keydown", event => {
    if (!armed || event.isComposing || ["Shift", "Control", "Alt", "Meta"].includes(event.key)) return;

    armed = false;
    event.stopImmediatePropagation();
    pass(event);
  }, true);
  addEventListener("keydown", passPrefix);  // after the page's handlers
  // Focus left before the second key, so the stand must not take whatever is typed next for it.
  addEventListener("blur", () => {
    if (!armed) return;

    armed = false;
    parent.postMessage({lemonaidKeyDrop: true}, "*");
  });
}
