;;; pith.el --- review comments kept in the file they are about  -*- lexical-binding: t; -*-

;; Package-Requires: ((emacs "30.1"))

;;; Commentary:

;; pith's emacs client: it draws the threads `pith lsp' sends and writes
;; comments through the server's commands.  The server owns the format: we
;; never write a marker or a record ourselves.
;;
;;   (add-to-list 'load-path <`pith editor emacs-path'>)
;;   (require 'pith)
;;   (pith-setup)
;;
;;   pith-connection  the server, document sync, and the edits it sends
;;   pith-buffer      each buffer's threads, anchors and hidden markers
;;   pith-panel       every thread beside the buffer
;;   pith-compose     the buffer you write a comment in
;;   pith-drafts      what you wrote, until the server confirms it
;;
;; The keys are under C-c ; (`pith-command-map').  C-c ; c comments: on code
;; it anchors a new thread on the region or the line; in the panel it replies
;; to the comment under point, about the selected part of it when the region
;; is active.  A lemon's reply that arrives while you work is announced and
;; marked unread until you read it in the panel.  README.md has the keys and
;; a recipe for evil.

;;; Code:

(require 'cl-lib)
(require 'subr-x)
(require 'autorevert)
(require 'pith-connection)
(require 'pith-buffer)
(require 'pith-drafts)
(require 'pith-compose)
(require 'pith-panel)

(defcustom pith-autosave nil
  "Non-nil saves the file once the server confirms a comment, reply, resolve,
delete or move, so the lemon hears of it at once.  Nil leaves a batch of
comments to go out on one save."
  :type 'boolean
  :group 'pith)

(defcustom pith-yield-function #'ignore
  "Called with a buffer that has no threads; non-nil leaves the comment and
panel keys to whatever else binds them there (another comment system)."
  :type 'function
  :group 'pith)

(defcustom pith-auto-revert t
  "Non-nil turns on `auto-revert-mode' in pith's buffers when
`global-auto-revert-mode' is off, so a lemon's write reaches an unmodified
buffer."
  :type 'boolean
  :group 'pith)

(defvar pith-mode)
(declare-function evil-visual-state-p "evil-states")
(declare-function evil-visual-type "evil-common")
(declare-function evil-exit-visual-state "evil-states")

(defvar-local pith--asked-at nil "The version we last asked for threads at.")
(put 'pith--asked-at 'permanent-local t)

;;; Keys

(defvar-keymap pith-command-map
  :doc "pith's commands, under C-c ; in `pith-mode' and the panel."
  "c" #'pith-comment
  "r" #'pith-resolve
  "x" #'pith-delete
  "m" #'pith-move
  "p" #'pith-toggle-panel
  "t" #'pith-show-thread
  "u" #'pith-toggle-unread
  "n" #'pith-next-unread
  "N" #'pith-previous-unread
  "w" #'pith-toggle-autosave
  "h" #'pith-toggle-markers
  "d" #'pith-list-drafts)

(defvar-keymap pith-unread-repeat-map
  :doc "Repeat the unread jumps with n and N, under `repeat-mode'."
  :repeat t
  "n" #'pith-next-unread
  "N" #'pith-previous-unread)

(defvar-keymap pith-mode-map
  "C-c ;" pith-command-map)

(keymap-set pith-panel-mode-map "C-c ;" pith-command-map)

;;; Small things

(defun pith--say (format-string &rest arguments)
  (message "pith: %s" (apply #'format format-string arguments)))

(defun pith--key (command)
  "The key that runs COMMAND where you are, as text."
  (with-current-buffer (window-buffer (selected-window))
    (let ((keys (where-is-internal command nil t)))
      (if keys (key-description keys) (format "M-x %s" command)))))

(defun pith--in-panel-p ()
  (derived-mode-p 'pith-panel-mode))

(defun pith--error-text (error)
  (or (plist-get error :message) (format "%S" error)))

(defun pith--save-if-auto (buffer)
  "Save BUFFER after a confirmed change, when `pith-autosave' says to."
  (when (and pith-autosave (buffer-live-p buffer) (buffer-modified-p buffer))
    (condition-case oops
        (with-current-buffer buffer (save-buffer))
      (error (pith--say "couldn't save the file, so the lemon won't hear of it until you do: %s"
                        (error-message-string oops))))))

;;; What the server sends

(defun pith--on-stale (buffer)
  "BUFFER's threads no longer match it: ask for them again, once per version."
  (with-current-buffer buffer
    (unless (eql pith--asked-at pith--version)
      (setq pith--asked-at pith--version)
      (pith-run buffer "pith.refresh" (lambda () (list :uri pith--uri)) #'ignore))))

(setq pith-stale-function #'pith--on-stale)

(defun pith--fit (text room)
  "TEXT cut by display width to ROOM columns, with an ellipsis.
Nil if none of it fits."
  (let ((cut (truncate-string-to-width text (max 0 (1- room)))))
    (and (not (string-empty-p cut)) (concat cut "…"))))

(defun pith--show-unread-line (buffer arrived)
  "Say what ARRIVED in BUFFER, if anything, and how many comments you haven't read.
It keeps to one line, so the echo area never grows: the key hint goes
first, then the reply's text shrinks, then only who replied is left.  Only
an arrival goes into *Messages*."
  (let* ((name (file-name-nondirectory (or (buffer-file-name buffer) (buffer-name buffer))))
         (count (pith-unread-count buffer))
         (first (car arrived))
         (news (if (cdr arrived) (format "%d new replies · " (length arrived)) ""))
         (left (if (> count 0) (format "%d unread in %s" count name)
                 (format "nothing unread in %s" name)))
         (here (window-buffer (selected-window)))
         (in-front (eq here buffer))
         (in-panel (eq here (pith-panel-buffer)))
         ;; a key only where it reaches this file
         (hint (cond ((= count 0) "")
                     ((and (pith-panel-open-p) (eq (pith-panel-source) buffer) (or in-front in-panel))
                      (format "  (%s for the next)" (pith--key 'pith-next-unread)))
                     ((and in-front (not (pith-panel-open-p)))
                      (format "  (%s to see)" (pith--key 'pith-toggle-panel)))
                     (t "")))
         (room (1- (window-width (minibuffer-window))))
         (width (lambda (&rest parts) (string-width (apply #'concat "pith: " parts)))))
    (when (and first (null (cdr arrived)))
      (let* ((author (pith-comment-author first))
             (said (car (split-string (pith-comment-body first) "\n"))))
        (setq news (format "%s replied: %s · " author said))
        (when (> (funcall width news left hint) room) (setq hint ""))
        (let ((spare (- room (funcall width (format "%s replied:  · " author) left hint))))
          (when (> (string-width said) spare)
            (let ((cut (pith--fit said spare)))
              (setq news (if cut (format "%s replied: %s · " author cut)
                           (format "%s replied · " author))))))))
    (when (> (funcall width news left hint) room) (setq hint ""))
    (when (> (funcall width news left hint) room) (setq news ""))
    (let ((message-log-max (and arrived message-log-max)))
      (message "%s" (concat (propertize "pith" 'face (if (> count 0) 'pith-unread 'default))
                            ": " news left hint)))))

(defun pith--on-threads (params)
  (let ((buffer (pith--buffer-for-uri (plist-get params :uri))))
    (when buffer
      (with-current-buffer buffer
        (let ((version (plist-get params :version)))
          (if (and version (/= version pith--version))
              ;; threads for an older text would place anchors from text that has
              ;; moved since; keep what we have and ask for threads for it now
              (pith--on-stale buffer)
            (let ((arrived (pith-set-threads (append (plist-get params :threads) nil)
                                             (append (plist-get params :unread) nil))))
              (when arrived (pith--show-unread-line buffer arrived)))
            ;; the panel follows you, not the server
            (when (eq (window-buffer (selected-window)) buffer) (pith-panel-follow buffer))
            (when (eq (pith-panel-source) buffer) (pith-panel-draw))))))))

(defun pith--usable-frame-p (frame)
  (and (frame-live-p frame) (frame-visible-p frame)
       ;; a daemon's own frame has no terminal you can see
       (not (and (daemonp) (equal (terminal-name (frame-terminal frame)) "initial_terminal")))))

(defun pith--frame-beside ()
  "The frame a lemon's `pith editor open' shows a file in: the one you last used."
  (cl-find-if #'pith--usable-frame-p (cons (selected-frame) (frame-list))))

(defun pith--window-to-split (frame)
  (let ((window (frame-selected-window frame)))
    (if (or (window-parameter window 'window-side) (window-minibuffer-p window))
        (get-largest-window frame)
      window)))

(defun pith--show-document (params)
  "`pith editor open': show the file in a window of the frame you last used,
splitting one if none shows it, and leave point where it was unless the
lemon asked for focus."
  (let* ((uri (plist-get params :uri))
         (path (pith--path-of-uri uri))
         (focus (eq (plist-get params :takeFocus) t))
         (selection (plist-get params :selection))
         (frame (pith--frame-beside)))
    (cond
     ((eq (plist-get params :external) t) (browse-url uri) '(:success t))
     ((or (null path) (null frame)) '(:success :json-false))
     (t
      (let* ((buffer (find-file-noselect path))
             (before (frame-selected-window frame))
             (window (or (get-buffer-window buffer frame)
                         (let ((new (split-window (pith--window-to-split frame) nil 'right)))
                           (set-window-buffer new buffer)
                           new))))
        (if (and (eq window before) (not focus))
            ;; you are in that window: moving its point would be taking it, so we
            ;; say where instead
            (when selection
              (pith--say "%s, line %d" (abbreviate-file-name path)
                         (1+ (plist-get (plist-get selection :start) :line))))
          (when selection
            (let ((point (with-current-buffer buffer (pith--point-at (plist-get selection :start)))))
              (set-window-point window point)
              (with-selected-window window (recenter))))
          (when focus
            (select-frame-set-input-focus frame)
            (select-window window)))
        '(:success t))))))

;;; Reading

(defun pith--seen (buffer comment)
  "You read COMMENT of BUFFER in the panel: its inbox row drops it."
  (let ((cleared (pith-mark-seen buffer comment)))
    (when cleared
      (when (eq (pith-panel-source) buffer) (pith-panel-draw))
      (pith--show-unread-line buffer nil)
      (pith-run buffer "pith.seen" (lambda () (list :uri pith--uri :ids (vconcat cleared)))
                #'ignore))))

(setq pith-panel-visit-function #'pith--seen)

(defun pith--follow-selected (&optional _frame)
  (let ((buffer (window-buffer (selected-window))))
    (when (buffer-local-value 'pith--received buffer)
      (pith-panel-follow buffer))))

;;; Writing

(defun pith--chosen-range ()
  "The region, or the line, as (START . END); nil, having said why, for a block."
  (cond
   ((or (bound-and-true-p rectangle-mark-mode)
        (and (fboundp 'evil-visual-state-p) (evil-visual-state-p)
             (eq (evil-visual-type) 'block)))
    (pith--say "a block selection can't be commented; select lines or characters")
    nil)
   ((region-active-p) (cons (region-beginning) (region-end)))
   (t (cons (line-beginning-position) (line-end-position)))))

(defun pith--end-selection ()
  (if (and (fboundp 'evil-visual-state-p) (evil-visual-state-p))
      (evil-exit-visual-state)
    (deactivate-mark)))

(defun pith--keep (draft text)
  (pith-draft-returned draft)
  (pith--say "%s Your draft is kept; %s offers it again." text (pith--key 'pith-comment)))

(defun pith--comment-on-code (buffer range)
  (let* ((start (car range)) (end (cdr range))
         (selected (buffer-substring-no-properties start end))
         (still-selected (lambda ()
                           (with-current-buffer buffer
                             (and (<= end (point-max))
                                  (equal (buffer-substring-no-properties start end) selected))))))
    (pith-compose-open
     :path (file-truename (buffer-file-name buffer)) :kind "comment" :title "Comment"
     :on-submit
     (lambda (draft)
       (pith-run
        buffer "pith.comment"
        (lambda ()
          ;; you may have typed, or emacs reloaded the file, since you chose the text
          (if (not (funcall still-selected))
              (progn (pith--keep draft "The text you selected has changed; select it again.") nil)
            (list :uri pith--uri
                  :range (list :start (pith--position-at start) :end (pith--position-at end))
                  :body (plist-get draft :body))))
        (lambda (error _)
          (cond ((null error) (pith-draft-confirmed draft) (pith--save-if-auto buffer))
                ((equal (pith-refusal-reason error) "moved")
                 (pith--keep draft "The buffer changed while the comment was written; select the text again."))
                (t (pith--keep draft (pith--error-text error))))))))))

(defun pith--reply (source)
  "Reply in the panel to the comment under point, about the region if active."
  (let (comment span)
    (if (region-active-p)
        (pcase-let ((`(,found ,found-span) (pith-panel-span (region-beginning) (region-end))))
          (setq comment found span found-span)
          (pith--end-selection)
          (unless comment
            (pith--say "select text inside one comment to reply about it")))
      (let ((row (pith-panel--row)))
        (setq comment (or (plist-get row :comment)
                          (and row (pith-thread-root (plist-get row :thread)))))))
    (when comment
      (pith-compose-open
       :path (file-truename (buffer-file-name source)) :kind "reply"
       :re (pith-comment-id comment)
       :title (format "Reply to %s" (pith-comment-author comment))
       :span span
       ;; the text the span covers, so we can tell at sending that it still says that
       :quote (and span (substring (pith-comment-body comment) (nth 0 span) (nth 1 span)))
       :on-submit
       (lambda (draft)
         (let ((draft-span (append (plist-get draft :span) nil)))
           (pith-run
            source "pith.reply"
            (lambda ()
              (let* ((parent (cdr (pith-find-comment (plist-get draft :re))))
                     (now (and draft-span parent
                               (ignore-errors (substring (pith-comment-body parent)
                                                         (nth 0 draft-span) (nth 1 draft-span))))))
                (if (and draft-span (not (equal now (plist-get draft :quote))))
                    (progn (pith--keep draft "The comment you replied about no longer says what you selected; select it again.")
                           nil)
                  ;; the server checks the quote too, against the text it edits
                  `(:uri ,pith--uri :re ,(plist-get draft :re) :body ,(plist-get draft :body)
                         ,@(when draft-span
                             (list :span (vconcat draft-span) :quote (plist-get draft :quote)))))))
            (lambda (error _)
              (if error
                  (pith--keep draft (pith--error-text error))
                (pith-draft-confirmed draft)
                (pith--save-if-auto source))))))))))

(defun pith--finish (buffer)
  (lambda (error _)
    (if error
        (pith--say "%s" (pith--error-text error))
      (pith--save-if-auto buffer))))

(defun pith--resolve (source comment)
  (if (pith-comment-resolved comment)
      (pith--say "that comment is resolved already")
    (pith-run source "pith.resolve"
              (lambda () (list :uri pith--uri :id (pith-comment-id comment)))
              (pith--finish source))))

(defun pith--delete (source thread comment)
  "Delete COMMENT of THREAD and every reply below it; the first comment takes
the thread."
  (let* ((comments (pith-thread-comments thread))
         (below (cl-loop for rest on (cdr (memq comment comments))
                         while (> (pith-comment-depth (car rest)) (pith-comment-depth comment))
                         count t))
         (what (if (eq comment (pith-thread-root thread)) "this thread"
                 (format "%s's comment" (pith-comment-author comment))))
         (question (if (> below 0)
                       (format "Delete %s and %d %s below it? " what below
                               (if (= below 1) "reply" "replies"))
                     (format "Delete %s? " what))))
    (when (yes-or-no-p question)
      (pith-run source "pith.delete"
                (lambda () (list :uri pith--uri :id (pith-comment-id comment)))
                (pith--finish source)))))

(defun pith--panel-target ()
  "The source, thread and comment under point in the panel."
  (let ((row (pith-panel--row)))
    (when row
      (list (pith-panel-source) (plist-get row :thread)
            (or (plist-get row :comment) (pith-thread-root (plist-get row :thread)))))))

(defun pith--yield-p ()
  (and (not pith--threads) (funcall pith-yield-function (current-buffer))))

(defun pith--yield ()
  "Run what the keys that ran this command would run without `pith-mode'."
  (let* ((keys (this-command-keys-vector))
         (other (let ((pith-mode nil)) (key-binding keys t))))
    (if (and other (commandp other) (not (eq other this-command)))
        (call-interactively other)
      (pith--say "nothing else takes %s here" (key-description keys)))))

;;; Commands

(defun pith-comment ()
  "Comment on the region or the line; in the panel, reply to the comment here."
  (interactive)
  (cond
   ((pith--in-panel-p)
    (when (pith-panel-source) (pith--reply (pith-panel-source))))
   ((pith--yield-p) (pith--yield))
   ((not pith-mode) (pith--say "this buffer isn't one pith reads"))
   (t (let ((range (pith--chosen-range)))
        (when range
          (pith--end-selection)
          (pith--comment-on-code (current-buffer) range))))))

(defun pith-resolve ()
  "Resolve the thread here; in the panel, the comment here and its replies."
  (interactive)
  (if (pith--in-panel-p)
      (pcase-let ((`(,source ,_ ,comment) (pith--panel-target)))
        (when comment (pith--resolve source comment)))
    (let ((thread (pith-thread-at (point))))
      (if thread (pith--resolve (current-buffer) (pith-thread-root thread))
        (pith--say "no thread here")))))

(defun pith-delete ()
  "Delete the thread here; in the panel, the comment here and its replies."
  (interactive)
  (if (pith--in-panel-p)
      (pcase-let ((`(,source ,thread ,comment) (pith--panel-target)))
        (when comment (pith--delete source thread comment)))
    (let ((thread (pith-thread-at (point))))
      (if thread (pith--delete (current-buffer) thread (pith-thread-root thread))
        (pith--say "no thread here")))))

(defun pith-move ()
  "Move a thread's anchor to the region.
Asks which thread when the file has several."
  (interactive)
  (if (not (region-active-p))
      (pith--say "select the text to move a thread to, then %s" (pith--key 'pith-move))
    (let* ((range (pith--chosen-range))
           (buffer (current-buffer))
           (threads pith--threads))
      (when range
        (pith--end-selection)
        (let* ((start (car range)) (end (cdr range))
               (selected (buffer-substring-no-properties start end))
               (thread (cond ((null threads) (pith--say "no thread in this file to move") nil)
                             ((null (cdr threads)) (car threads))
                             (t (funcall pith-compose-choose-function "Move which thread here? "
                                         (mapcar (lambda (thread)
                                                   (let ((root (pith-thread-root thread)))
                                                     (cons (format "%s: %s" (pith-comment-author root)
                                                                   (car (split-string (pith-comment-body root) "\n")))
                                                           thread)))
                                                 threads))))))
          (when thread
            (pith-run
             buffer "pith.reanchor"
             (lambda ()
               ;; the buffer may have changed or reloaded since you selected
               (if (not (and (<= end (point-max))
                             (equal (buffer-substring-no-properties start end) selected)))
                   (progn (pith--say "the text you selected has changed; select it again") nil)
                 (list :uri pith--uri :id (pith-comment-id (pith-thread-root thread))
                       :range (list :start (pith--position-at start) :end (pith--position-at end)))))
             (pith--finish buffer))))))))

(defun pith-toggle-panel ()
  "Show or hide the thread panel."
  (interactive)
  (cond ((pith--in-panel-p) (pith-panel-close))
        ((pith--yield-p) (pith--yield))
        (t (pith-panel-toggle (current-buffer)))))

(defun pith-show-thread ()
  "Move to the thread here in the panel, onto its first unread comment."
  (interactive)
  (let ((thread (and (not (pith--in-panel-p)) (pith-thread-at (point)))))
    (if thread (pith-panel-show-thread (current-buffer) thread)
      (pith--say "no thread here"))))

(defun pith-toggle-unread ()
  "Show only threads with unread comments in the panel, or all of them."
  (interactive)
  (pith-panel-toggle-unread (if (pith--in-panel-p) (pith-panel-source) (current-buffer))))

(defun pith--unread-step (step)
  (if (pith--in-panel-p)
      (unless (pith-panel-visit-unread step) (pith--say "nothing unread"))
    (let ((thread (pith-unread-thread (point) step)))
      (cond (thread (goto-char (car (pith-anchor-range thread))))
            ;; the anchors are where a jump goes, and an orphaned thread has none
            ((> (pith-unread-count) 0)
             (pith--say "unread only in orphaned threads (%s to see)" (pith--key 'pith-toggle-panel)))
            (t (pith--say "nothing unread"))))))

(defun pith-next-unread ()
  "Go to the next unread comment in the panel and read it.\nIn the file, go to the next thread with one, reading nothing."
  (interactive)
  (pith--unread-step 1))

(defun pith-previous-unread ()
  "Go to the previous unread comment in the panel and read it.\nIn the file, go to the previous thread with one, reading nothing."
  (interactive)
  (pith--unread-step -1))

(defun pith-toggle-autosave ()
  "Save the file after each confirmed comment, or stop."
  (interactive)
  (setq pith-autosave (not pith-autosave))
  (pith--say "saving after each comment is %s" (if pith-autosave "on" "off")))

(defun pith-toggle-markers ()
  "Show or hide the comment markers."
  (interactive)
  (setq pith-show-markers (not pith-show-markers))
  (dolist (buffer (buffer-list))
    (when (buffer-local-value 'pith--markers buffer) (pith-check-markers buffer))))

(define-derived-mode pith-drafts-mode special-mode "pith drafts"
  "The comments you wrote that the server never confirmed.")

(keymap-set pith-drafts-mode-map "RET" #'pith-drafts-visit)

(defun pith-drafts-visit ()
  "Visit the file of the draft on this line."
  (interactive)
  (let ((path (get-text-property (point) 'pith-draft-path)))
    (when path (find-file-other-window path))))

(defun pith-list-drafts ()
  "List the comments you wrote that the server never confirmed."
  (interactive)
  (let ((drafts (pith-drafts)))
    (if (null drafts)
        (pith--say "no drafts")
      (with-current-buffer (get-buffer-create "*pith drafts*")
        (let ((inhibit-read-only t))
          (pith-drafts-mode)
          (erase-buffer)
          (dolist (draft drafts)
            (insert (propertize
                     (format "%s  %s: %s\n" (abbreviate-file-name (plist-get draft :path))
                             (if (equal (plist-get draft :kind) "reply")
                                 (format "reply to %s" (plist-get draft :re))
                               "comment")
                             (car (split-string (plist-get draft :body) "\n")))
                     'pith-draft-path (plist-get draft :path))))
          (goto-char (point-min)))
        (pop-to-buffer (current-buffer))))))

;;; The mode

;;;###autoload
(define-minor-mode pith-mode
  "Review comments kept in the file, through `pith lsp'.

\\{pith-mode-map}"
  :lighter " pith"
  :keymap pith-mode-map
  (if pith-mode
      (progn
        (add-hook 'window-selection-change-functions #'pith--follow-selected)
        (add-hook 'window-buffer-change-functions #'pith--follow-selected)
        (when (and pith-auto-revert (not global-auto-revert-mode) (not auto-revert-mode))
          (auto-revert-mode 1))
        (condition-case oops
            (pith-open-document)
          (error (pith--say "couldn't start the server: %s" (error-message-string oops))
                 (setq pith-mode nil))))
    (pith-close-document)
    (pith-forget)))

(defun pith--turn-on ()
  (when (and buffer-file-name (pith-kind buffer-file-name))
    (pith-mode 1)))

;;;###autoload
(define-globalized-minor-mode global-pith-mode pith-mode pith--turn-on
  :group 'pith)

;;;###autoload
(defun pith-setup ()
  "Turn pith on in every Python and Markdown buffer, and start the server for
the current directory, so a lemon's `pith editor open' reaches this emacs
before you open a file."
  (global-pith-mode 1)
  (add-hook 'kill-emacs-hook #'pith-shutdown)
  (condition-case oops
      (pith-connection default-directory)
    (error (pith--say "couldn't start the server: %s" (error-message-string oops)))))

(provide 'pith)
;;; pith.el ends here
