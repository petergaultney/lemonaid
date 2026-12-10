# Minor

#### Added

- **PO boxes in more than one shared folder.** List more folders with `[[po-box.folders]]`, each with its own `root` and optional `owner`. A lemon's box opens in every attached folder. `tell owner/lemon` uses the first folder, in config order, where that address has a box, and its `Reply-To` names the sender's box in that same folder. `po-box list` adds each box's folder as a last column.
