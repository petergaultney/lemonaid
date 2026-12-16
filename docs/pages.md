# Pages

A lemon can build you a web app and put it where its brief is: on its page in the stand, on a phone or a desktop, or from the brief view in the terminal. A page is any HTML, JavaScript and CSS, up to 10 MB across as many files as it needs, so it can be whatever a browser can run:

- an interactive chart or dashboard you can zoom, filter and hover over;
- a table you can sort and search, or a report with its own layout;
- a tool, such as a calculator, a planner or a simulator you can turn the knobs on;
- an interface to the lemon itself: a form, a checklist to tick through, a choice among drafts, whose answers the page saves and the lemon is woken to read.

The lemon can replace a page as often as it likes, and every open view of it reloads with the new version.

## Making one

```sh
lemonaid page add --self cost-by-week chart.html       # a file becomes the page's index.html
lemonaid page add --self run-table ./run-table/        # or a folder that holds an index.html
lemonaid page list --self
lemonaid page rm --self run-table
```

A page belongs to the lemon's brief, so a lemon needs one first (`lemonaid brief new --self`). Its name is lowercase letters, digits and `-`. Adding a page under a name it already has replaces it, all at once, and a stand showing it loads it again within a second or two. The page's `<title>` describes it; its name labels it.

`page add` copies the page into `pages/<brief file name>/<page name>/` under lemonaid's state directory (`~/.local/state/lemonaid` unless `LEMONAID_STATE_DIR` says otherwise). It refuses a symlink, a file type other than HTML, JavaScript, CSS, JSON, CSV, text, Markdown, images, fonts and source maps, a folder named `_lemonaid` at the top, and more than 10 MB. An archived brief keeps its pages on disk, and the stand stops showing them.

Put the page's data in a file beside it. `data.js` setting a global (`window.pageData = {...}`) works everywhere, including a page opened straight from disk, where a browser refuses `fetch` of a local file; `fetch("data.json")` works through the stand. To change what a page shows, write the new data and run `page add` again.

A page may load scripts and styles from the CDNs in `[web] page_cdns` ([config.md](config.md#web)): jsDelivr, cdnjs and unpkg unless you choose others. `page list --json` says which. Pin an exact version. With an empty list, copy what the page uses into its folder. For charts, Apache ECharts is a good default (`https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js`).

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

## In the stand

A lemon with pages gets a row of chips at the top of its brief pane: `brief`, then each page. Tapping one shows the page where the brief was, on a phone (the brief tab) and on a wide screen alike, and `open alone` opens it in a tab of its own. Each browser remembers which one it last showed for each lemon, and `/lemon?channel=<channel>&page=<name>` opens a lemon on a page. A page you haven't opened since the lemon last published it has a dot on its chip, and a phone's `brief` button shows how many pages there are, filled in while one is new. Opening a page on any device clears its dot on every device, since the stand keeps which version you last opened.

The stand serves each page at `/p/<token>/`, where the token is a keyed hash of the brief and page name. A page runs sandboxed, with no origin of its own, in the frame and when opened alone: it can't call the stand's API, read its cookie or its stored drafts, or move the page around it. Its own requests come without the pairing cookie, so `/p/` doesn't ask for one; the token stands in for it, and anyone who can reach the stand and has a page's link can open it and save to it. The network rules (the tailnet, or the home network's address and names) apply as everywhere else.

In Safari, and any browser on an iPhone, a page can save only when the stand is opened by a name or an IPv4 address, not by an IPv6 address. An HTTPS proxy in front of the stand should pass on `Host` and set `X-Forwarded-Proto: https`, as `tailscale serve` does, or a page there can also call the same host over plain HTTP.

The sandbox keeps a page from the grove, not the page's own data from the page's code. A page's scripts, including those it loads from the CDNs it may use, see everything typed into it and saved by it, and can send it to those CDNs' hosts. Keep secrets out of page forms unless the page loads nothing from outside its folder.

## In the terminal

The brief view, in the inbox and in the `prefix b` popup, lists a brief's pages right under its title, each a link. `lemonaid page open <name> --self` opens one in the browser. Either one goes through a stand that answers on this machine, so the page can save, or else opens the file itself. A stand on `127.0.0.1` comes first, since its link needs no certificate; otherwise it is where the last other `stand serve` serves, and a stand with a certificate from your own CA opens without a warning only once this machine trusts that CA. `page open --print` only prints where.
