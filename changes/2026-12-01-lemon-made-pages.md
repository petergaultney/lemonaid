# Minor

#### Added

- **A lemon can build you pages: web apps, such as an interactive chart, a dashboard, a tool, or a form that answers the lemon, shown where its brief is.** `lemonaid page add --self <name> <file-or-folder>` publishes one; the stand shows it in a sandbox as a chip above the brief, and the terminal's brief view links to it. A page can save what you enter with `_lemonaid/page.js` and tell its lemon, which reads it with `lemonaid page state`. See `docs/pages.md`.
- **`[web] page_cdns` lists where a lemon's page may load scripts and styles from,** jsDelivr, cdnjs and unpkg unless you choose others.
