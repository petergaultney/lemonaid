// Your threads with a lemon, in its brief: the bar atop the brief (lemon.html) that sends one and
// goes to the threads, where the lemon writes its answers, and replying in, collapsing or deleting one there.
// To reply, the bar's form moves to the end of that thread, and a redraw of the brief puts it back there.
// *call* makes the stand's call for this lemon and answers "" or why it did nothing; *changed* runs
// after one that did. What you typed stays in the box until it has gone. The page's keys
// (brief_keys.js) start one, go through them, and reply in, collapse or delete the one they last went to.
window.groveBriefThreads = ({bar, within, call, changed}) => {
  const [open, go, form, said] = ["button.ask", "button.threads", "form", ".said"].map(each => bar.querySelector(each));
  const [box, send, cancel] = ["textarea", "button.go", "button.quiet"].map(each => form.querySelector(each));
  const ARMED = "Delete for good?", ARMED_MS = 5000;  // how long the question stays asked
  const ASK = {title: send.textContent, hint: box.placeholder};  // the form as it starts a thread
  let typing = null;  // before a redraw: the ends of what is selected in the box, if it has the focus
  let sending = false, armedAt = 0, expiry = 0, current = null, replying = null;  // current: the `data-question` and number the keys went to
  const drafts = new Map(), place = to => JSON.stringify(to);  // what is typed for each thread, and for a new one
  // *to*: the number and title of the thread to reply in, or null to start one
  const put = () => {
    const entry = replying && !form.hidden && entries().find(each => place([Number(each.dataset.number), each.dataset.question]) === place(replying));
    if (entry) entry.open = true;
    (entry || bar).append(form, said);
  };
  const shown = (typing, to = null) => {
    if (typing) {
      drafts.set(place(replying), box.value);
      replying = to;
      box.value = drafts.get(place(to)) || "";
      send.textContent = to ? `Reply in T${to[0]}` : ASK.title;
      box.placeholder = to ? "Your reply" : ASK.hint;
    }
    form.hidden = !typing;
    open.hidden = typing && !to;
    put();
    if (typing) box.focus();
    if (typing && to) form.scrollIntoView({block: "nearest"});
  };
  const make = async (name, args, unsure) => {
    try {
      said.textContent = await call(name, args);
    } catch (error) {
      said.textContent = `${error}; ${unsure}`;
    }
    if (!said.textContent) changed();
    return !said.textContent;
  };
  const submit = async () => {
    if (sending || !box.value.trim()) return;

    sending = send.disabled = true;
    const typed = box.value, to = replying;
    const [name, args] = to ? ["reply_thread", [...to, typed]] : ["start_thread", [typed]];
    if (await make(name, args, "check the brief before sending it again")) {
      if (place(replying) !== place(to)) {
        if (drafts.get(place(to)) === typed) drafts.delete(place(to));
      } else if (box.value === typed) {
        box.value = "";
        shown(false);
      }
    }
    sending = send.disabled = false;
  };
  open.addEventListener("click", () => shown(true));
  cancel.addEventListener("click", () => shown(false));
  form.addEventListener("submit", event => { event.preventDefault(); submit(); });
  box.addEventListener("keydown", event => {
    if (event.key === "Escape") shown(false);
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;

    event.preventDefault();
    submit();
  });
  const entries = () => [...within.querySelectorAll(".thread-entry")];
  const same = entry => current && entry.dataset.number === current.number && entry.dataset.question === current.question;
  const marked = () => {
    for (const entry of entries()) entry.classList.toggle("current", Boolean(same(entry)));
    return entries().find(same);
  };
  const disarm = () => {
    for (const button of within.querySelectorAll(".thread-delete.armed")) {
      button.classList.remove("armed");
      button.textContent = "Delete";
    }
  };
  const next = () => {
    disarm();
    const all = entries();
    if (!all.length) return;

    const {number, question} = all[(all.findIndex(same) + 1) % all.length].dataset;
    current = {number, question};
    marked().scrollIntoView({block: "start"});
  };
  const remove = () => {
    const entry = marked();
    if (!entry) return;

    entry.querySelector("summary").scrollIntoView({block: "nearest"});  // its button says what a second press does
    entry.querySelector(".thread-delete").click();
  };
  go.addEventListener("click", () => within.querySelector("section.threads")?.scrollIntoView({block: "start"}));
  within.addEventListener("click", event => {
    const entry = event.target.closest(".thread-entry");
    if (!entry) return;

    const asked = [Number(entry.dataset.number), entry.dataset.question];
    if (event.target.closest(".thread-reply")) {
      const {number, question} = entry.dataset;
      disarm();
      current = {number, question};
      marked();
      return shown(true, asked);
    }

    const button = event.target.closest(".thread-delete");
    if (button) event.preventDefault();  // it is in the summary, whose clicks collapse the answer
    if (button && button.classList.contains("armed")) {
      const waited = Date.now() - armedAt;
      if (waited > ARMED_MS) disarm();
      else if (waited >= 400) make("delete_thread", asked, "check the brief");  // not a double tap
    } else if (button) {
      disarm();
      button.classList.add("armed");
      armedAt = Date.now();
      button.textContent = ARMED;
      clearTimeout(expiry);
      expiry = setTimeout(disarm, ARMED_MS);
    } else if (event.target.closest("summary")) {
      if (entry.open && place(asked) === place(replying)) shown(false);  // or a redraw would open it again
      make("fold_thread", [...asked, entry.open], "it may open again");  // still as it was before this click
    }
  });
  // Called before the brief is drawn again, which takes the form out of the page if it is in a thread.
  const hold = () => { typing = document.activeElement === box ? [box.selectionStart, box.selectionEnd] : null; };
  const show = brief => {
    marked();
    put();
    if (typing) {
      box.focus({preventScroll: true});
      box.setSelectionRange(...typing);
      typing = null;
    }
    const sections = brief?.sections || [], asked = sections.flatMap(s => s.asked || []);
    const waiting = asked.filter(e => e.waiting).length, yours = asked.filter(e => e.asks).length;
    bar.hidden = !sections.some(s => s.askable);
    go.hidden = !asked.length;
    go.textContent = `Threads ${asked.length}${waiting ? ` \u00b7 ${waiting} waiting` : ""}${yours ? ` \u00b7 ${yours} for you` : ""}`;
  };
  return {hold, show, start: () => shown(true), next, reply: () => marked()?.querySelector(".thread-reply").click(), fold: () => marked()?.querySelector("summary").click(), remove, disarm};
};
