// A vault note read in the brief pane (stand/vault_notes.py), for a device whose Obsidian has an old
// copy of the vault or none. Each vault link in the brief or the chat to a note the brief links to
// gets a `read here` button beside it; the link itself still opens Obsidian, under this device's
// name for the vault (vaults.js). The note is read from disk on every open, never kept in this
// browser, and Back returns to the brief or the chat message it was opened from. With a document
// plugin set up, the note's comments show in the pages' comment panel (vault_comments.js), where the
// stand's owner reads every thread, replies, and selects a passage to comment on it as themselves.
window.groveNoteReader = ({pane, reader, call, channel, toBrief, toChat, onChat}) => {
  let allowed = new Set();
  let from = null;  // where the reader was opened from, while it is open
  let asked = 0;  // the latest open, so a slow answer to an earlier one is dropped
  let stop = null;  // takes the comment panel off the open note
  const key = (vault, file) => `${vault}\n${file}`;
  const named = href => {
    if (!/^obsidian:\/\/open\?/i.test(href)) return null;

    const url = new URL(href);
    const vault = url.searchParams.get("vault"), written = url.searchParams.get("file");
    if (!vault || !written) return null;

    const [path, ...rest] = written.split("#");
    const file = /\.md$/i.test(path) ? path : `${path}.md`;
    let heading = rest.join("#");
    try { heading = heading || decodeURIComponent(url.hash.slice(1)); } catch {}
    return {vault, file, heading};
  };
  const button = found => {
    const made = document.createElement("button");
    made.type = "button";
    made.className = "readhere";
    made.textContent = "read here";
    made.title = `read ${found.file} from the stand's machine`;
    made.addEventListener("click", event => {
      event.preventDefault();
      event.stopPropagation();
      open(found);
    });
    return made;
  };
  // vaults.js keeps the link as the server wrote it in `data-vault-href`, even on a link it turned
  // into text because this device lacks the vault.
  const decorate = root => {
    for (const shown of root.querySelectorAll("a[href], [data-vault-href]")) {
      const found = named(shown.dataset.vaultHref || shown.getAttribute("href") || "");
      const has = shown.nextElementSibling?.classList.contains("readhere");
      const wanted = found && allowed.has(key(found.vault, found.file));
      if (wanted && !has) shown.after(button(found));
      if (!wanted && has) shown.nextElementSibling.remove();
    }
  };
  const scan = () => { for (const root of document.querySelectorAll("#briefbody, #log")) decorate(root); };
  new MutationObserver(scan).observe(document.documentElement, {childList: true, subtree: true});

  const escape = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  // Raw HTML in a note shows as text, and an image as its description, so a note loads nothing.
  const parser = window.marked && new window.marked.Marked({gfm: true}).use({renderer: {
    html: html => escape(typeof html === "string" ? html : html.text),
    image: (href, title, text) => escape(`[image: ${(typeof href === "object" ? href.text : text) || "no description"}]`),
  }});
  const rendered = text => parser && window.DOMPurify
    ? window.DOMPurify.sanitize(parser.parse(text), {
        ALLOWED_URI_REGEXP: /^(?:(?:https?|mailto|obsidian):|#)/i,
        SANITIZE_NAMED_PROPS: true,
        FORBID_TAGS: ["img", "picture", "video", "audio", "source", "iframe", "form", "input", "textarea", "button", "select", "style"],
        FORBID_ATTR: ["style", "srcset"],
      })
    : `<pre>${escape(text)}</pre>`;
  // Obsidian shows a note's frontmatter as its properties, not as prose.
  const withoutFrontmatter = text => text.replace(/^---\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/, "");
  const simple = s => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  const heading = text => {
    if (!text) return null;

    const wanted = simple(text);
    return [...reader.querySelectorAll(".note h1, .note h2, .note h3, .note h4, .note h5, .note h6")]
      .find(h => simple(h.textContent) === wanted) || null;
  };
  const comments = window.groveNoteComments({rendered, withoutFrontmatter});
  const unpanel = () => { stop?.(); stop = null; };
  const panel = async (found, note) => {
    const mine = asked, line = reader.querySelector(".notemeta + .said");
    const said = text => { line.textContent = text; line.hidden = !text; };
    const changed = now => { if (mine === asked && from) { unpanel(); draw(found, now, "the note changed, so it was read again"); } };
    const started = await comments({within: reader.querySelector(".note"), found, note, call, channel, said, changed});
    if (mine === asked && from && !stop) stop = started;
    else started();
  };
  const when = seconds => new Date(seconds * 1000).toLocaleString([], {dateStyle: "medium", timeStyle: "short"});
  const draw = (found, note, said = "") => {
    const obsidian = `obsidian://open?vault=${encodeURIComponent(found.vault)}&file=${encodeURIComponent(found.file.replace(/\.md$/i, ""))}`;
    const title = found.file.split("/").pop().replace(/\.md$/i, "");
    reader.innerHTML = `<div class="notebar"><button type="button" class="back">← back</button>`
      + `<b>${escape(title)}</b>`
      + `<button type="button" class="comments" data-short hidden>Comments</button>`
      + `<a class="obsidian" href="${escape(obsidian)}">open in Obsidian</a></div>`
      + (said ? `<div class="said">${escape(said)}</div>` : "")
      + (note.problem
        ? `<div class="problem">${escape(note.problem)}</div>`
        : `<div class="notemeta">${escape(found.vault)}/${escape(found.file)} · on ${escape(note.host)}, saved ${escape(when(note.changed))}`
          + `${note.comments_shown ? " · its comments couldn't be hidden" : ""}`
          + `${note.comments ? " · select a passage to comment on it" : ""}</div>`
          + `<div class="said" hidden></div><div class="note">${rendered(withoutFrontmatter(note.text))}</div>`);
    reader.querySelector(".back").addEventListener("click", () => history.back());
    if (note.comments && !note.problem) panel(found, note);
    const at = heading(found.heading);
    if (at) at.scrollIntoView({block: "start"});
    else pane.scrollTop = 0;
  };
  // A link within the note to one of its headings moves to it, without a new history entry.
  reader.addEventListener("click", event => {
    const link = event.target.closest && event.target.closest(".note a[href^='#']");
    if (!link) return;

    event.preventDefault();
    let text = link.getAttribute("href").slice(1);
    try { text = decodeURIComponent(text); } catch {}
    heading(text.replace(/-/g, " "))?.scrollIntoView({block: "start"});
  }, true);
  const open = async (found, said = "") => {
    if (!from) {
      from = {chat: onChat(), top: pane.scrollTop, entry: `${Date.now()}`};
      history.pushState({lemonaidNote: from.entry}, "");
    }
    pane.classList.add("reading");
    reader.hidden = false;
    unpanel();
    reader.innerHTML = '<div class="notemeta">reading…</div>';
    toBrief();
    const mine = ++asked;
    let note;
    try {
      note = await call("vault_note", [channel, found.vault, found.file]);
    } catch (error) {
      note = {problem: String(error)};
    }
    if (mine === asked && from) draw(found, note, said);
  };
  const close = () => {
    if (!from) return;

    const back = from;
    from = null;
    asked++;
    reader.hidden = true;
    unpanel();
    reader.replaceChildren();
    pane.classList.remove("reading");
    pane.scrollTop = back.top;
    if (back.chat) toChat();
  };
  // Any other history entry closes the reader, including one a reload left from an earlier reading.
  addEventListener("popstate", event => { if (event.state?.lemonaidNote !== from?.entry) close(); });
  return {
    // The notes the brief links to now, as [vault, file] pairs (the lemon view's `notes`).
    allow: notes => {
      allowed = new Set((notes || []).map(([vault, file]) => key(vault, file)));
      scan();
    },
  };
};
