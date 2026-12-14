(() => {
  // The question a lemon waits on (questions.py), drawn in *box* from the lemon's own words as
  // text, never as HTML. A refresh redraws it only for a new question, so picks survive it.
  // *send(id, answers)* answers it, with why it couldn't or "".
  const element = (tag, props = {}, children = []) => {
    const made = Object.assign(document.createElement(tag), props);
    made.append(...children);
    return made;
  };
  const choice = (type, name, label, about) => {
    const input = element("input", {type, name});
    return {input, row: element("label", {className: "choice"}, [
      input, element("span", {className: "label", textContent: label}),
      ...(about && about !== label ? [element("span", {className: "about", textContent: about})] : []),
    ])};
  };
  const drawn = (q, at, answerable) => {
    const type = q.multi ? "checkbox" : "radio", name = `q${at}`;
    const options = q.options.map(o => choice(type, name, o.label, o.description));
    const other = choice(type, name, "Something else:", "");
    const typed = element("input", {type: "text", className: "typed", placeholder: "type an answer"});
    typed.addEventListener("input", () => { if (typed.value.trim()) other.input.checked = true; });
    other.row.append(typed);
    for (const each of [...options, other]) each.input.disabled = !answerable;
    typed.disabled = !answerable;
    const part = element("fieldset", {}, [
      ...(q.header ? [element("legend", {textContent: q.header})] : []),
      element("div", {className: "asks", textContent: q.text}),
      ...options.map(o => o.row),
      ...(answerable ? [other.row] : []),
    ]);
    const answer = () => ({
      picked: options.flatMap((o, i) => o.input.checked ? [i] : []),
      other: other.input.checked ? typed.value : "",
    });
    return {part, answer};
  };
  const make = (box, send) => {
    let shownId = null, busy = false, latest = null, warned = false;
    const show = q => {
      latest = q;
      if (busy) return;  // drawn once the answer comes back, so its result isn't wiped
      if (!q && warned) {
        box.querySelectorAll("input, button").forEach(each => { each.disabled = true; });
        return;
      }
      if (!q) { box.hidden = true; box.replaceChildren(); shownId = null; return; }
      if (q.id === shownId) return;

      shownId = q.id;
      warned = false;
      const parts = q.questions.map((each, at) => drawn(each, at, q.answerable));
      const said = element("div", {className: "said", textContent: q.why});
      const button = element("button", {type: "button", textContent: "answer", hidden: !q.answerable});
      button.addEventListener("click", async () => {
        busy = true;
        button.disabled = true;
        said.textContent = "answering...";
        let why = "";
        try { why = await send(q.id, parts.map(p => p.answer())); }
        catch (error) { why = String(error); }
        said.textContent = why || "answered";
        warned = Boolean(why);
        busy = false;
        button.disabled = false;
        show(latest);
      });
      box.replaceChildren(element("div", {className: "about", textContent: "It's waiting on your answer:"}),
        ...parts.map(p => p.part), element("div", {className: "act"}, [button, said]));
      box.hidden = false;
    };
    return show;
  };
  window.groveQuestion = make;
})();
