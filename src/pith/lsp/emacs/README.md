# pith's emacs client

Review comments kept in the file they are about, drawn from what `pith lsp` sends and written
through its commands. It needs emacs 30. [docs/pith.md](../../../../docs/pith.md) describes
pith; this file covers setting the client up.

## Setup

```elisp
(add-to-list 'load-path
             (string-trim (shell-command-to-string "pith editor emacs-path")))
(require 'pith)
(pith-setup)
```

`pith-setup` turns `pith-mode` on in every Python and Markdown buffer, and starts the server for
the directory emacs starts in, so a lemon's `pith editor open` reaches emacs before you open a
file. The client runs `pith lsp` over a connection of its own, beside eglot, which keeps its own
server for your Python buffers. Your choices are `defcustom`s in the `pith` group
(`M-x customize-group RET pith`): `pith-autosave`, `pith-yield-function`, `pith-panel-width`,
`pith-drafts-directory` and the rest.

The marks go in the left margin, since a terminal frame has no fringe. The client widens the
margin of a buffer with threads; a hook that sets a window's margins to 0 afterwards hides
them.

## Keys

Under `C-c ;` (`pith-command-map`), in a buffer and in the thread panel:

| Key | Command | |
|---|---|---|
| `c` | `pith-comment` | comment on the region or the line; in the panel, reply to the comment at point, about the region if it is active |
| `r` | `pith-resolve` | resolve the thread here; in the panel, the comment here and its replies |
| `x` | `pith-delete` | delete the thread here, or in the panel the comment and its replies, after asking |
| `m` | `pith-move` | move a thread to the region |
| `p` | `pith-toggle-panel` | the thread panel |
| `t` | `pith-show-thread` | move to the thread here in the panel |
| `u` | `pith-toggle-unread` | show only threads with unread comments |
| `n`, `N` | `pith-next-unread`, `pith-previous-unread` | in the panel, the next unread comment, which reads it; in the file, the next thread with one. `n` and `N` repeat under `repeat-mode` |
| `w` | `pith-toggle-autosave` | save the file after each comment, so the lemon hears of it at once |
| `h` | `pith-toggle-markers` | show the hidden markers |
| `d` | `pith-list-drafts` | the comments the server never confirmed |

In the panel, `RET` goes to the thread's text, `g` redraws and `q` closes. In the buffer you
write a comment in, `C-c C-c` sends it and `C-c C-k` closes it, keeping a draft.

## For evil users

The letters under `C-c ;` are the nvim client's letters under `<leader>c`, so this gives you the
nvim client's keys. Set your leader first, with `evil-set-leader`.

```elisp
(with-eval-after-load 'pith
  (with-eval-after-load 'evil
    (evil-define-key '(normal visual) pith-mode-map
      (kbd "<leader>c") pith-command-map
      (kbd "]u") #'pith-next-unread
      (kbd "[u") #'pith-previous-unread)
    ;; the panel is read-only, so it starts in motion state
    (evil-set-initial-state 'pith-panel-mode 'motion)
    (evil-define-key '(motion visual) pith-panel-mode-map
      (kbd "<leader>c") pith-command-map
      (kbd "RET") #'pith-panel-jump   ; motion state has its own RET
      (kbd "]u") #'pith-next-unread
      (kbd "[u") #'pith-previous-unread)
    ;; and you write a comment in insert state, where C-c C-c still sends it
    (evil-set-initial-state 'pith-compose-mode 'insert)))
```

A selection in visual state is commented on as `y` would yank it: in visual-line state, the
lines and their final line break.

## Another comment system's keys

In a buffer with no threads, `pith-yield-function` can hand `C-c ; c` and `C-c ; p` to whatever
else binds them there, such as another comment plugin in a notes vault:

```elisp
(setq pith-yield-function (lambda (buffer) (buffer-local-value 'my-other-comments-mode buffer)))
```
