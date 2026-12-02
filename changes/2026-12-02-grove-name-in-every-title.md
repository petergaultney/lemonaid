# Minor

#### Added

- **A grove's name and color show in the title of every view of it:** the stand's pages, the grove window's chip, the inbox's header and the terminal grove's title row. Name it from the grove's own machine with *edit* on *this grove* in the groves panel or a local browser's picker, and every view, open pages included, shows the change within about ten seconds. A browser on another machine can still give the grove its own name and color, for that browser alone. See docs/grove.md.
- **The name and color live in the grove's database,** so two groves run from one machine keep their own. `stand serve --name` and `--color` now name only a grove that has neither yet.
