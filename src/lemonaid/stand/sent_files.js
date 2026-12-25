// What a sent message took with it. A file the stand still keeps (attachments.py) links to it: an
// image as a thumbnail that opens full size over the page, any other file as its name. One the
// stand no longer keeps, or the conversation gives no id for, is its name alone. A message still
// pending brings its own thumbnails; *thumbs* are those this browser kept, by attachment id.
window.groveSentFiles = ({escape, thumbs}) => {
  const image = /\.(png|jpe?g|gif|webp)$/i;
  const jpeg = /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/;
  const kindOf = name => (name.includes(".") ? name.split(".").pop().slice(0, 4) : "file").toUpperCase();
  const card = name => `<b>${escape(kindOf(name))}</b>${escape(name)}`;
  const opening = (f, url, small) => {
    const opens = `href="${escape(url)}" target="_blank" rel="noopener"`;
    const named = `alt="${escape(f.name)}" title="${escape(f.name)}"`;
    return image.test(f.name)
      ? `<a class="shot" ${opens}><img src="${small || escape(url)}" loading="lazy" ${named}></a>`
      : `<a class="card" ${opens}>${card(f.name)}</a>`;
  };
  const drawn = (f, kept) => {
    if (f.url) return opening(f, f.url, "");
    if (f.size === -2) return `<span class="card">${card(f.name)} (too large to show)</span>`;
    if (f.size < 0) return `<span class="card">${card(f.name)} (gone)</span>`;
    if (f.id && !kept.has(f.id)) return `<span class="card">${card(f.name)}</span>`;

    const thumb = f.thumb || (f.id && thumbs[f.id]) || "", small = jpeg.test(thumb) ? thumb : "";
    const named = `alt="${escape(f.name)}" title="${escape(f.name)}"`;
    if (!f.id) return small ? `<img src="${small}" ${named}>` : `<span class="card">${card(f.name)}</span>`;

    return opening(f, `attachments/${f.id}/${encodeURIComponent(f.name)}`, small);
  };
  return (files, kept) => !files || !files.length ? ""
    : `<div class="sent-files">${files.map(f => drawn(f, kept)).join("")}</div>`;
};
// A tap on a thumbnail shows the whole image over the page, and another tap or Escape puts it
// away: an installed phone app would open a new page as a window of its own.
window.groveImageView = log => {
  log.addEventListener("click", event => {
    const link = event.target.closest && event.target.closest("a.shot");
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;

    event.preventDefault();
    const view = document.createElement("dialog");
    view.className = "shot-view";
    const full = document.createElement("img");
    full.src = link.href;
    full.alt = link.querySelector("img").alt;
    view.append(full);
    view.addEventListener("click", () => view.close());
    view.addEventListener("close", () => view.remove());
    document.body.append(view);
    view.showModal();
  });
};
