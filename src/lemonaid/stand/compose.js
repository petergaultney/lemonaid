// The message box on a lemon's page: a plain-text `contenteditable` element that answers like a
// textarea (`value`, `selectionStart`, `selectionEnd`, `setSelectionRange`, `placeholder`, `form`).
// Chrome on Android only accepts an image from the keyboard into a `contenteditable` element, so
// the box can't be a textarea. Images and files never enter it: they go to `onFiles`.
(() => {
  const BLOCKS = new Set(["DIV", "P", "LI", "PRE", "BLOCKQUOTE", "H1", "H2", "H3", "H4", "H5", "H6"]);

  // The text a node holds, as typed: a <br> is a newline (but not one that only holds a line open
  // at the end of its parent), and a block is a line of its own.
  const textOf = node => {
    let out = "";
    const walk = parent => {
      const kids = [...parent.childNodes].filter(kid => kid.nodeName !== "IMG");
      kids.forEach((kid, i) => {
        if (kid.nodeType === 3) out += kid.data;
        else if (kid.nodeName === "BR") { if (i < kids.length - 1) out += "\n"; }
        else if (BLOCKS.has(kid.nodeName)) {
          if (out && !out.endsWith("\n")) out += "\n";
          walk(kid);
          if (i < kids.length - 1) out += "\n";
        } else if (kid.nodeType === 1) walk(kid);
      });
    };
    walk(node);
    return out;
  };

  const filesOf = transfer => {
    if (!transfer) return [];

    const listed = [...(transfer.files || [])];
    if (listed.length) return listed;

    return [...(transfer.items || [])].filter(item => item.kind === "file").map(item => item.getAsFile()).filter(Boolean);
  };

  // *box* is the element; *onFiles(files)* takes what was pasted, dropped or inserted from the keyboard.
  window.groveCompose = (box, onFiles) => {
    const doc = box.ownerDocument || document;
    let composing = false;
    // Keeps the caret in view when the box is taller than its max-height; a caret on a fresh last line
    // has no rectangle to measure, so the end of the box stands in for it.
    const follow = () => {
      const selection = doc.getSelection();
      if (!selection || !selection.rangeCount || !box.contains(selection.anchorNode)) return;

      const rect = selection.getRangeAt(0).getClientRects()[0], bounds = box.getBoundingClientRect();
      if (!rect || caret("end") >= textOf(box).length) box.scrollTop = box.scrollHeight;
      else if (rect.bottom > bounds.bottom) box.scrollTop += rect.bottom - bounds.bottom;
      else if (rect.top < bounds.top) box.scrollTop -= bounds.top - rect.top;
    };
    // One text node, then at most a <br>, which is what lets the caret sit on the line after a trailing newline.
    const isCanonical = () => {
      const [first, second, ...rest] = box.childNodes;
      return !rest.length && (!first || first.nodeType === 3 || first.nodeName === "BR") && (!second || second.nodeName === "BR");
    };
    const mark = () => box.toggleAttribute("data-empty", !textOf(box));  // CSS draws the placeholder
    const write = value => {
      box.textContent = value;
      if (value.endsWith("\n")) box.append(doc.createElement("br"));
      mark();
    };
    const place = (start, end) => {
      const node = box.firstChild, selection = doc.getSelection();
      if (!node || node.nodeType !== 3) return;

      const range = doc.createRange();
      range.setStart(node, Math.min(start, node.data.length));
      range.setEnd(node, Math.min(end, node.data.length));
      selection.removeAllRanges();
      selection.addRange(range);
    };
    const offset = (container, at) => {
      const before = doc.createRange();
      before.selectNodeContents(box);
      before.setEnd(container, at);
      return textOf(before.cloneContents()).length;
    };
    const caret = which => {
      const selection = doc.getSelection();
      if (!selection || !selection.rangeCount) return textOf(box).length;

      const range = selection.getRangeAt(0);
      if (!box.contains(range.commonAncestorContainer)) return textOf(box).length;

      return which === "start" ? offset(range.startContainer, range.startOffset) : offset(range.endContainer, range.endOffset);
    };
    // Anything but one text node (a browser's <br> or <div> for a line, a pasted element) becomes text.
    const tidy = () => {
      if (isCanonical()) return mark();

      const [start, end] = [caret("start"), caret("end")], value = textOf(box);
      write(value);
      place(start, end);
    };
    // The browser's undo doesn't follow this box's own rewrites, so undo and redo walk snapshots;
    // typing or deleting in one burst is a single step, as in a textarea.
    let steps = [{value: "", start: 0, end: 0}], at = 0, burst = "", lastEdit = 0;
    const record = kind => {
      const value = textOf(box);
      if (value === steps[at].value) return;

      const entry = {value, start: caret("start"), end: caret("end")};
      steps = steps.slice(0, at + 1);
      if (kind && kind === burst && Date.now() - lastEdit < 800 && at > 0) steps[at] = entry;
      else { steps.push(entry); at += 1; }
      burst = kind;
      lastEdit = Date.now();
    };
    const travel = by => {
      const to = at + by;
      if (to < 0 || to >= steps.length) return;

      at = to;
      burst = "";
      write(steps[at].value);
      place(steps[at].start, steps[at].end);
      follow();
      box.dispatchEvent(new Event("input", {bubbles: true}));
    };
    // The browser's own insertion puts the caret after the text; the rewrite is for a browser that refuses it.
    let inserting = false;
    const insert = text => {
      tidy();
      inserting = true;
      try { if (doc.execCommand("insertText", false, text)) return; } finally { inserting = false; }

      const selection = doc.getSelection(), range = selection.rangeCount && box.contains(selection.anchorNode) ? selection.getRangeAt(0) : null;
      const start = range ? caret("start") : textOf(box).length, end = range ? caret("end") : start;
      const value = textOf(box);
      write(value.slice(0, start) + text + value.slice(end));
      place(start + text.length, start + text.length);
      box.dispatchEvent(new Event("input", {bubbles: true}));
    };
    // An image the keyboard inserted as an element: attach it when it is inline data, drop it otherwise.
    const rescue = async () => {
      const found = [...box.querySelectorAll("img")].map(img => img.src).filter(Boolean);
      for (const src of found) {
        if (!/^(data|blob):/.test(src)) continue;

        try {
          const blob = await (await fetch(src)).blob();
          onFiles([new File([blob], `image.${(blob.type.split("/")[1] || "png").split("+")[0]}`, {type: blob.type})]);
        } catch {}
      }
    };

    Object.defineProperties(box, {
      value: {get: () => textOf(box), set: value => {
        write(String(value));
        steps = [{value: textOf(box), start: 0, end: 0}];
        at = 0;
      }},
      selectionStart: {get: () => caret("start")},
      selectionEnd: {get: () => caret("end")},
      placeholder: {get: () => box.dataset.placeholder || "", set: value => { box.dataset.placeholder = value; }},
      form: {get: () => box.closest("form")},
    });
    box.setSelectionRange = (start, end) => {
      if (!isCanonical()) write(textOf(box));
      if (!box.firstChild) box.focus();
      else place(start, end);
    };
    box.addEventListener("paste", event => {
      event.preventDefault();
      const files = filesOf(event.clipboardData);
      if (files.length) onFiles(files);
      else insert((event.clipboardData && event.clipboardData.getData("text/plain")) || "");
    });
    box.addEventListener("beforeinput", event => {
      if (inserting) return;

      const files = filesOf(event.dataTransfer);
      if (files.length) { event.preventDefault(); onFiles(files); return; }

      if (event.inputType === "historyUndo" || event.inputType === "historyRedo") {
        event.preventDefault();
        travel(event.inputType === "historyUndo" ? -1 : 1);
        return;
      }

      if (event.inputType === "insertParagraph" || event.inputType === "insertLineBreak") { event.preventDefault(); insert("\n"); return; }

      if (event.inputType === "insertFromPaste" || event.inputType === "insertFromDrop") {
        event.preventDefault();
        const text = event.dataTransfer && event.dataTransfer.getData("text/plain");
        if (text) insert(text);
      }
    });
    // Chrome fires no undo or redo event once its own history is empty, so the keys are read here.
    box.addEventListener("keydown", event => {
      const key = event.key.toLowerCase();
      if (!(event.metaKey || event.ctrlKey) || event.altKey || event.isComposing) return;

      if (key === "z") { event.preventDefault(); travel(event.shiftKey ? 1 : -1); }
      else if (key === "y" && event.ctrlKey) { event.preventDefault(); travel(1); }
    });
    box.addEventListener("input", event => {
      if (composing) return;

      if (box.querySelector("img")) rescue();
      tidy();
      follow();
      record(!inserting && /^(insertText|deleteContent)/.test(event.inputType || "") ? event.inputType.slice(0, 6) : "");
    });
    box.addEventListener("compositionstart", () => { composing = true; });
    box.addEventListener("compositionend", () => {
      composing = false;
      tidy();
      record("");
    });
    mark();
    return {composing: () => composing};
  };
})();
