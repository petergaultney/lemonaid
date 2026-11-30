-- pith's review-comments server (`pith lsp`, docs/pith.md), which
-- reads and writes the comments a file keeps about itself.  lua/pith draws what it sends
-- and calls its commands.  With this directory on 'runtimepath' (`pith editor
-- nvim-path` prints it), `vim.lsp.enable("pith")` starts it.
local pith = require("pith")

return {
  cmd = { "pith", "lsp" },
  filetypes = { "python", "markdown" },
  root_markers = { ".git" },
  handlers = {
    ["pith/threads"] = pith.on_threads,
    -- nvim's own handler loads a file it isn't asked to focus without showing it
    ["window/showDocument"] = pith.show_document,
  },
  on_attach = pith.on_attach,
}
