# Pages

A lemon can build you a web app and put it where its brief is: on its page in the stand, on a phone or a desktop, or from the brief view in the terminal. A page is any HTML, JavaScript and CSS, up to 10 MB across as many files as it needs, so it can be whatever a browser can run:

- an interactive chart or dashboard you can zoom, filter and hover over;
- a table you can sort and search, or a report with its own layout;
- a tool, such as a calculator, a planner or a simulator you can turn the knobs on;
- an interface to the lemon itself: a form, a checklist to tick through, a choice among drafts, whose answers the page saves and the lemon is woken to read.

The lemon can replace a page as often as it likes. A view with comments shows a "new version" bar with a Reload button (or Shift+R, while the page has focus) at the top of the page (above the Comments button on a phone), and reloading keeps where you were scrolled to. Inside the stand, a view without comments loads the new version by itself; a page opened alone without comments has to be reloaded by hand. The stand's [prefix key](stand.md) still works with the focus in a page.

## Making one

```sh
lemonaid page add --self cost-by-week chart.html       # a file becomes the page's index.html
lemonaid page add --self run-table ./run-table/        # or a folder that holds an index.html
lemonaid page list --self
lemonaid page rm --self run-table
```

A page belongs to the lemon's brief, so a lemon needs one first (`lemonaid brief new --self`). Its name is lowercase letters, digits and `-`. Adding a page under a name it already has replaces it, all at once. Open views offer or load the new version as described at the top of this page. The page's `<title>` describes it; its name labels it.

`page add` copies the page into `pages/<brief file name>/<page name>/` under lemonaid's state directory (`~/.local/state/lemonaid` unless `LEMONAID_STATE_DIR` says otherwise). It refuses a symlink, a file type other than HTML, JavaScript, CSS, JSON, CSV, text, Markdown, images, fonts and source maps, a folder named `_lemonaid` at the top, and more than 10 MB. An archived brief keeps its pages on disk, and the stand stops showing them.

Put the page's data in a file beside it. `data.js` setting a global (`window.pageData = {...}`) works everywhere, including a page opened straight from disk, where a browser refuses `fetch` of a local file; `fetch("data.json")` works through the stand. To change what a page shows, write the new data and run `page add` again.

A page may load scripts and styles from the CDNs in `[stand] page_cdns` ([config.md](config.md#stand)): jsDelivr, cdnjs and unpkg unless you choose others. `page list --json` says which. Pin an exact version. With an empty list, copy what the page uses into its folder. For charts, Apache ECharts is a good default (`https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js`).

A page may be loaded at no size and shown later, as on a phone's chat tab, so a chart should redraw on `resize`.

## Saving, and telling the lemon

A page can keep what you do in it and hand it to its lemon, which makes it a small interface to that lemon: a form, a list to tick through, a choice among options.

```html
<script src="_lemonaid/page.js"></script>
<script type="module">
  const earlier = await page.load("choice");          // null if nothing is saved
  await page.save("draft", {text: "..."});             // keep it
  await page.submit("choice", {picked: "beta"});        // keep it, and tell the lemon
</script>
```

Each key holds a JSON value of up to 64 KB, and a page up to 1 MB in all, kept beside the page so that replacing the page keeps it. `submit` also puts a message in the lemon's mailbox naming the page and the key, at most one every five seconds a page, later saves folded into it. The lemon reads what was saved with:

```sh
lemonaid page state --self cost-by-week            # every key, as JSON
lemonaid page state --self cost-by-week choice     # one key
```

What a page saves is input from a form, not your own words: anyone who has the page's link can fill it, and a page may show text its lemon didn't write. A lemon treats it as data, and asks before doing anything that matters.

A page opened from disk has nowhere to save, and `page.js` is missing there.

## Comments

You can comment on any page the stand serves, and its lemon answers in the same thread. Select some text and choose the comment icon that appears at the right edge beside it, or open `Comments` in the corner to read and answer the threads. To comment on a page as a whole, select its title. Closing the panel keeps a comment you have started to write, and clicking its marked text brings it back; an empty one goes away. The text stays marked while its thread is open. Each thread can be answered, resolved and reopened, and the page shows the lemon's reply a few seconds after it is written. The `Comments` button counts the open threads, and how many of them the lemon answered last. The lemon adds nothing to its page for this.

Comments are kept beside the page, so a new version of the page keeps them. Reloading for a new version discards an unsent comment (the bar says so), and a text selection is not kept; the scroll position is. Each one finds its text again when the text moved or changed a little, and otherwise says that the text changed or is gone. `page rm` removes them with the page.

A new comment puts a message in the lemon's mailbox with the marked text, the comment, who wrote it and what the lemon may do because of it. Comments within five seconds of each other go in one message. The lemon uses:

```sh
lemonaid page comments --self cost-by-week             # open threads; --all for resolved ones too
lemonaid page reply --self cost-by-week k7f "Fixed."   # --resolve to resolve it as well
lemonaid page resolve --self cost-by-week k7f
lemonaid page reopen --self cost-by-week k7f
```

A page with comments of its own, or one that needs its corner, turns these off with `<meta name="lemonaid-comments" content="off">`. A chart drawn on a canvas has no text to select, so give it a caption or title and comment on that. A page opened from disk has no comments.

### Whose comment it is

The stand decides who wrote a comment, not the page:

- **You:** a browser that has opened the stand itself, which on a stand that pairs browsers means a paired one. Open the stand once in each of your browsers, then, before you comment on a page opened from its link alone. `[stand] reader_name` is the name shown.
- **Someone you named:** a browser whose settings page says it comments under another name.
- **Anyone else:** a browser that only has the page's link. It can type a name, which nothing checks, and the lemon is told so.

A lemon treats your comments as if you had typed them to it. It answers anyone else, and may change its page, but checks with you before it does anything more. `[stand.comment_instructions]` changes what it is told, for you, for others or for each name, and `only_me = true` makes every comment yours on a stand nobody else can reach ([config.md](config.md#stand)).

A page's own scripts, and those it loads from a CDN, can send a comment as whoever is reading the page.

The records are JSON lines in `<page name>.comments.jsonl` beside the page, in the format [marj](https://github.com/calebgregory/marj) uses for comments in files. The marks in the text are drawn by [Penciled](https://www.npmjs.com/package/penciled), which lemonaid includes.

A name tells the lemon whose comment it is, and doesn't limit what that person can do: a browser that can open the stand can already write to its lemons as you. Give people only a page's link when their comments shouldn't count as yours.

## In the stand

A lemon with pages gets one row of chips at the top of its brief pane: `brief`, then each page. Tapping one shows the page where the brief was, on a phone (the brief tab) and on a wide screen alike. The row scrolls sideways when the chips don't fit, and keeps the shown page in view. Each browser remembers which one it last showed for each lemon, and `/lemon?channel=<channel>&page=<name>` opens a lemon on a page.

The `⋯` button at the end of the row opens a menu with:

- every page by name, and the brief;
- the shown page's text size, from 50% to 200%, which each browser remembers for that page;
- `Open alone`, which opens the page in a tab of its own.

Text size works like a browser's zoom on the page alone: the page is laid out wider or narrower and then scaled, so text sized in `px`, images and spacing all change with it. Below 100% a page sees a wider screen than the phone's, so its media queries may pick a wider layout, and its comment button and panel shrink too. A page opened alone has only the browser's own zoom.

A page you haven't opened since the lemon last published it has a dot on its chip and on the `⋯` button, and a phone's `brief` button shows how many pages there are, filled in while one is new. A lemon's answer to a [comment](#comments) on the page brings the dot back, until the page has shown you the answer. Opening a page on any device clears its dot on every device, since the stand keeps what you last opened.

The stand serves each page at `/p/<token>/`, where the token is a keyed hash of the brief and page name. A page runs sandboxed, with no origin of its own, in the frame and when opened alone: it can't call the stand's API, read its cookie or its stored drafts, or move the page around it. Its own requests come without the pairing cookie, so `/p/` doesn't ask for one; the token stands in for it, and anyone who can reach the stand and has a page's link can open it and save to it. The network rules (the tailnet, or the home network's address and names) apply as everywhere else.

In Safari, and any browser on an iPhone, a page can save only when the stand is opened by a name or an IPv4 address, not by an IPv6 address. An HTTPS proxy in front of the stand should pass on `Host` and set `X-Forwarded-Proto: https`, as `tailscale serve` does, or a page there can also call the same host over plain HTTP.

The sandbox keeps a page from the grove, not the page's own data from the page's code. A page's scripts, including those it loads from the CDNs it may use, see everything typed into it and saved by it, and can send it to those CDNs' hosts. Keep secrets out of page forms unless the page loads nothing from outside its folder.

## In the terminal

The brief view, in the inbox and in the `prefix b` popup, lists a brief's pages right under its title, each a link. `lemonaid page open <name> --self` opens one in the browser. Either one goes through a stand that answers on this machine, so the page can save, or else opens the file itself. A stand on `127.0.0.1` comes first, since its link needs no certificate; otherwise it is where the last other `stand serve` serves, and a stand with a certificate from your own CA opens without a warning only once this machine trusts that CA. `page open --print` only prints where.
