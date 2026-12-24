// Your threads with a lemon, in its brief: the bar atop the brief (lemon.html) that sends one and
// goes to the threads, where the lemon writes its answers, and collapsing or deleting one there.
// *call* makes the stand's call for this lemon and answers "" or why it did nothing; *changed* runs
// after one that did. What you typed stays in the box until it has gone.
window.groveBriefThreads = ({bar, within, call, changed}) => {
  const [open, go, form, said] = ["button.ask", "button.threads", "form", ".said"].map(each => bar.querySelector(each));
  const [box, send, cancel] = ["textarea", "button.go", "button.quiet"].map(each => form.querySelector(each));
  const ARMED = "delete for good?";
  let sending = false, armedAt = 0;
  const shown = typing => {
    form.hidden = !typing;
    open.hidden = typing;
    if (typing) box.focus();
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
    const typed = box.value;
    if (await make("start_thread", [typed], "check the brief before asking again") && box.value === typed) {
      box.value = "";
      shown(false);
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
  go.addEventListener("click", () => within.querySelector("section.threads")?.scrollIntoView({block: "start"}));
  within.addEventListener("click", event => {
    const entry = event.target.closest(".thread-entry");
    if (!entry) return;

    const asked = [Number(entry.dataset.number), entry.dataset.question];
    const button = event.target.closest(".thread-delete");
    if (button && button.classList.contains("armed")) {
      if (Date.now() - armedAt >= 400) make("delete_thread", asked, "check the brief");  // not a double tap
    } else if (button) {
      button.classList.add("armed");
      armedAt = Date.now();
      button.textContent = ARMED;
    } else if (event.target.closest("summary"))
      make("fold_thread", [...asked, entry.open], "it may open again");  // still as it was before this click
  });
  return brief => {
    const sections = brief?.sections || [], entries = sections.flatMap(s => s.asked || []);
    const waiting = entries.filter(e => e.waiting).length;
    bar.hidden = !sections.some(s => s.askable);
    go.hidden = !entries.length;
    go.textContent = `Threads ${entries.length}${waiting ? ` \u00b7 ${waiting} waiting` : ""}`;
  };
};
