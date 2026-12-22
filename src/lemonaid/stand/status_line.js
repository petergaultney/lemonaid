// The one line under a lemon page's box, after Claude Code's status line: <time seconds-since-your-message>
// place branch context model. The lemon's name and Brief-ID are in the page's header.
window.groveStatusLine = box => {
  let line = null, working = false, asked = 0, answered = 0, ticking = null;
  const span = (kind, text, color = "", title = "") => {
    const made = document.createElement("span");
    made.className = kind;
    made.textContent = text;
    made.style.color = color;
    made.title = title;
    return made;
  };
  const clock = ms => new Date(ms).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit", second: "2-digit"});
  // Mid-turn the clock runs; between turns it stands at the conversation's last entry.
  const times = () => {
    const since = line.asked ? line.asked * 1000 : asked, end = working ? Date.now() : answered;
    if (!end) return null;

    const made = span("when", `<${clock(end)}`);
    if (since && end >= since) made.append(" ", span("elapsed", `${Math.floor((end - since) / 1000)}s`, "", "since your last message"));
    made.append(">");
    return made;
  };
  const draw = () => {
    if (!line) return;

    box.replaceChildren(...[
      times(),
      line.place && span("place", line.place, "", line.cwd),
      line.branch && span("branch", line.branch),
      line.context && span("context", line.context, line.context_color, line.context_detail),
      line.model && span("model", line.model, line.model_color),
    ].filter(Boolean));
  };
  return {
    view(shown, midTurn) {
      line = shown || null;
      working = midTurn;
      clearInterval(ticking);
      ticking = line && working ? setInterval(draw, 1000) : null;
      if (!line) box.replaceChildren();
      draw();
    },
    talk(entries) {
      const at = entry => entry ? Date.parse(entry.at) || 0 : 0;
      asked = at(entries.findLast(e => e.role === "user"));
      answered = at(entries[entries.length - 1]);
      draw();
    },
  };
};
