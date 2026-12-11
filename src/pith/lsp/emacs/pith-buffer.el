;;; pith-buffer.el --- each buffer's threads, as the server sent them  -*- lexical-binding: t; -*-

;;; Commentary:

;; The server sends threads (`pith/threads') only when the comments change,
;; not when text moves, so we put an overlay on each anchor when they arrive
;; and let emacs carry it as you edit.  The overlay lights up the text, puts
;; the thread's mark in the left margin (a terminal frame has no fringe) and
;; the thread's first line after its anchor's last line.
;;
;; Each thread's own markers are hidden with an `invisible' overlay, while the
;; buffer still holds the marker's text there; one that no longer does shows,
;; and we ask the server for threads again, once for it.
;;
;; A lemon's comment that arrives after the buffer's first notification is
;; unread until you read it in the panel; so is one the file's inbox row
;; lists.  Your own comments never are.

;;; Code:

(require 'cl-lib)
(require 'subr-x)
(require 'pith-connection)

(defface pith-anchor '((t :inherit lazy-highlight))
  "The text a thread is about, and in the panel the part of a comment a reply
is about.")
(defface pith-sign '((t :inherit success))
  "The margin mark of a thread.")
(defface pith-unread '((t :inherit warning))
  "The mark of a thread with a comment you haven't read, and the unread dot.")
(defface pith-resolved '((t :inherit shadow))
  "A resolved thread or comment.")
(defface pith-author '((t :inherit (shadow bold)))
  "A comment's author in the panel, quieter than its text.")
(defface pith-hint '((t :inherit font-lock-comment-face))
  "A thread's first line, after its anchor.")
(defface pith-focus '((t :inherit isearch))
  "The anchor of the thread under the panel's cursor.")

(defconst pith--hint-length 60)
(defconst pith--recheck-delay 0.1)

(cl-defstruct (pith-comment (:constructor pith--make-comment) (:copier nil))
  id re span author by at body resolved depth)

(cl-defstruct (pith-thread (:constructor pith--make-thread) (:copier nil))
  anchor markers comments root overlay highlight hint)

(defvar pith-show-markers nil
  "Non-nil shows the comment markers as written, for editing near them.")

(defvar pith-stale-function #'ignore
  "Called with the buffer when its threads no longer match it.")

(defvar-local pith--threads nil "The threads the server last sent, in its order.")
(defvar-local pith--received nil "Non-nil once the server has sent threads.")
(defvar-local pith--unread nil "The ids of comments you haven't read.")
(defvar-local pith--read nil "The ids of comments you have read, never marked again.")
(defvar-local pith--markers nil
  "Each of the threads' markers: (OVERLAY TEXT ASKED HIDER).  OVERLAY tracks
the marker, TEXT is what it should hold, ASKED says we asked the server
about it once, and HIDER is the overlay hiding it, while it is hidden.")
(defvar-local pith--marker-timer nil)
(defvar-local pith--margin-before nil "`left-margin-width' before we widened it.")

(dolist (variable '(pith--threads pith--received pith--unread pith--read pith--markers
                    pith--margin-before))
  (put variable 'permanent-local t))

;;; Reading what the server sent

(defun pith--comment-from (raw)
  (let ((span (plist-get raw :span)))
    (pith--make-comment
     :id (plist-get raw :id) :re (plist-get raw :re)
     :span (and span (list (aref span 0) (aref span 1)))
     :author (plist-get raw :author) :by (plist-get raw :by) :at (plist-get raw :at)
     :body (plist-get raw :body) :resolved (eq (plist-get raw :resolved) t)
     :depth (plist-get raw :depth))))

(defun pith--thread-from (raw)
  (let ((comments (mapcar #'pith--comment-from (plist-get raw :comments))))
    (pith--make-thread
     :anchor (plist-get raw :anchor)
     :markers (append (plist-get raw :markers) nil)
     :comments comments
     :root (car comments))))

;;; Unread

(defun pith-comment-unread-p (id &optional buffer)
  (with-current-buffer (or buffer (current-buffer))
    (and pith--unread (gethash id pith--unread) t)))

(defun pith-thread-unread-p (thread &optional buffer)
  (with-current-buffer (or buffer (current-buffer))
    (cl-some (lambda (comment) (pith-comment-unread-p (pith-comment-id comment)))
             (pith-thread-comments thread))))

(defun pith-unread-count (&optional buffer)
  (with-current-buffer (or buffer (current-buffer))
    (if pith--unread (hash-table-count pith--unread) 0)))

(defun pith-mark-seen (buffer comment)
  "You have read COMMENT in BUFFER.  Its id in a list when it was unread."
  (with-current-buffer buffer
    (when (and comment pith--read)
      (puthash (pith-comment-id comment) t pith--read)
      (when (gethash (pith-comment-id comment) pith--unread)
        (remhash (pith-comment-id comment) pith--unread)
        (pith-redraw)
        (list (pith-comment-id comment))))))

;;; Anchors

(defun pith-anchor-range (thread)
  "Where THREAD's anchor is now, (START . END), or nil."
  (let ((overlay (pith-thread-overlay thread)))
    (when (and overlay (overlay-buffer overlay))
      (cons (overlay-start overlay) (overlay-end overlay)))))

(defun pith--visible-end (start end)
  "END, or for a range that ends at the start of a line, the end of the line
before: a face on a line break paints a cell after the line's text."
  (if (and (> end start)
           (= end (save-excursion (goto-char end) (line-beginning-position))))
      (1- end)
    end))

(defun pith--first-line (body)
  (let ((line (car (split-string body "\n"))))
    (if (> (length line) pith--hint-length)
        (concat (substring line 0 (1- pith--hint-length)) "…")
      line)))

(defun pith--would-wrap (point text)
  "Whether TEXT after POINT's line runs past the edge of a window showing it."
  (let ((width (+ (string-width (buffer-substring-no-properties
                                 (save-excursion (goto-char point) (line-beginning-position))
                                 (save-excursion (goto-char point) (line-end-position))))
                  (string-width text))))
    (cl-some (lambda (window)
               (and (not truncate-lines)
                    (> width (window-max-chars-per-line window))))
             (get-buffer-window-list nil nil t))))

(defun pith--margin-mark (thread)
  (let* ((unread (pith-thread-unread-p thread))
         (resolved (pith-comment-resolved (pith-thread-root thread)))
         (mark (cond (unread "●") (resolved "✓") (t "┃")))
         (face (cond (unread 'pith-unread) (resolved 'pith-resolved) (t 'pith-sign))))
    (propertize " " 'display `((margin left-margin) ,(propertize mark 'face face)))))

(defun pith--decorate (thread)
  "Draw THREAD's margin mark and hint where its anchor is now."
  (let* ((overlay (pith-thread-overlay thread))
         (root (pith-thread-root thread))
         (resolved (pith-comment-resolved root))
         (start (overlay-start overlay))
         (end (overlay-end overlay)))
    (when (pith-thread-hint thread) (delete-overlay (pith-thread-hint thread)))
    (when (pith-thread-highlight thread) (delete-overlay (pith-thread-highlight thread)))
    (overlay-put overlay 'before-string (pith--margin-mark thread))
    (setf (pith-thread-hint thread) nil
          (pith-thread-highlight thread) nil)
    (unless resolved
      ;; the anchor tracks its line break, and the highlight stops before it
      (let ((highlight (make-overlay start (pith--visible-end start end) nil nil t)))
        (overlay-put highlight 'pith t)
        (overlay-put highlight 'face 'pith-anchor)
        (overlay-put highlight 'priority 100)
        (setf (pith-thread-highlight thread) highlight)))
    (unless resolved
      (let* ((replies (1- (length (pith-thread-comments thread))))
             (hint (format "%s: %s%s" (pith-comment-author root)
                           (pith--first-line (pith-comment-body root))
                           (if (> replies 0) (format " (+%d)" replies) "")))
             (last (pith--visible-end start end))
             ;; past a hidden marker there, since nothing shows inside one
             (eol (pith--past-hiders (save-excursion (goto-char last) (line-end-position))))
             (hint-overlay (make-overlay eol eol nil t t)))
        (overlay-put hint-overlay 'pith t)
        (overlay-put hint-overlay 'after-string
                     ;; on a line that wraps, the end has no room: a line of its own
                     (if (pith--would-wrap last (concat "  " hint))
                         (concat "\n" (propertize (concat "  ┃ " hint) 'face 'pith-hint))
                       (propertize (concat "  " hint) 'face 'pith-hint)))
        (setf (pith-thread-hint thread) hint-overlay)))))

(defun pith--past-hiders (point)
  "POINT, or the end of the hidden markers that start there."
  (let ((moved t))
    (while moved
      (setq moved nil)
      (dolist (marker pith--markers)
        (let ((hider (nth 3 marker)))
          (when (and hider (= (overlay-start hider) point) (> (overlay-end hider) point))
            (setq point (overlay-end hider) moved t))))))
  point)

(defun pith--draw-anchor (thread)
  (let* ((anchor (pith-thread-anchor thread))
         (start (pith--point-at (plist-get anchor :start)))
         (end (pith--point-at (plist-get anchor :end)))
         ;; text typed at either edge joins the anchor
         (overlay (make-overlay start end nil nil t)))
    (overlay-put overlay 'pith t)
    (overlay-put overlay 'pith-thread thread)
    (overlay-put overlay 'priority 100)
    (setf (pith-thread-overlay thread) overlay)
    (pith--decorate thread)))

(defun pith--show-margin ()
  "Widen the left margin to hold the marks, in this buffer's windows too."
  (unless pith--margin-before
    (setq pith--margin-before (list (or left-margin-width 0))))
  (setq-local left-margin-width (max 1 (car pith--margin-before)))
  (dolist (window (get-buffer-window-list nil nil t))
    (when (< (or (car (window-margins window)) 0) left-margin-width)
      (set-window-margins window left-margin-width (cdr (window-margins window))))))

(defun pith-redraw ()
  "Draw the anchors again where emacs has carried them, as after a read."
  (save-restriction
    (widen)
    (dolist (thread pith--threads)
      (when (pith-anchor-range thread) (pith--decorate thread))))
  (when pith--threads (pith--show-margin)))

;;; Hidden markers

(defun pith--place-markers ()
  "An overlay on each marker the buffer still holds where the notification put it.
So text that only looks like a marker is never hidden, and neither is
anything where the buffer no longer holds the marker's text."
  (pith--clear-markers)
  (dolist (thread pith--threads)
    (dolist (marker (pith-thread-markers thread))
      (let* ((range (plist-get marker :range))
             (start (pith--point-at (plist-get range :start)))
             (end (pith--point-at (plist-get range :end)))
             (expected (string-replace "\r" "" (plist-get marker :text))))
        (when (equal (buffer-substring-no-properties start end) expected)
          ;; text typed just before or after a marker stays outside it
          (let ((overlay (make-overlay start end nil t nil)))
            (overlay-put overlay 'pith t)
            (push (list overlay expected nil nil) pith--markers))))))
  (setq pith--markers (nreverse pith--markers)))

(defun pith--clear-markers ()
  (dolist (marker pith--markers)
    (delete-overlay (nth 0 marker))
    (when (nth 3 marker) (delete-overlay (nth 3 marker))))
  (setq pith--markers nil))

(defun pith--hide (overlay)
  "An overlay hiding the marker OVERLAY tracks.
A marker on a line of its own is hidden from the line break before it to
its own line's end: emacs numbers a screen line by the buffer line it
starts in, so a hidden line that started one would lend it its number."
  (let* ((start (overlay-start overlay))
         (end (overlay-end overlay))
         (whole-line (and (> start (point-min))
                          (= (char-before end) ?\n)
                          (= start (save-excursion (goto-char start) (line-beginning-position)))))
         ;; text typed at the end of the line before stays outside it
         (hider (if whole-line
                    (make-overlay (1- start) (1- end) nil t nil)
                  (make-overlay start end nil t nil))))
    (overlay-put hider 'pith t)
    (overlay-put hider 'invisible 'pith-marker)
    hider))

(defun pith--marker-in-place (overlay text)
  (let ((start (overlay-start overlay))
        (end (overlay-end overlay)))
    (and start
         (equal (buffer-substring-no-properties start end) text)
         ;; a whole-line marker must still start its line: text typed at its start
         ;; sits inside the line, and hiding the line would hide that text
         (or (not (string-suffix-p "\n" text))
             (= start (save-excursion (goto-char start) (line-beginning-position)))))))

(defun pith-check-markers (&optional buffer)
  "Hide each marker still in place.
Ask for threads again, once, for one that isn't."
  (with-current-buffer (or buffer (current-buffer))
    (let ((newly-off nil))
      (dolist (marker pith--markers)
        (let ((overlay (nth 0 marker))
              (in-place (pith--marker-in-place (nth 0 marker) (nth 1 marker))))
          (when (nth 3 marker)
            (delete-overlay (nth 3 marker))
            (setf (nth 3 marker) nil))
          (when (and in-place (not pith-show-markers))
            (setf (nth 3 marker) (pith--hide overlay)))
          (unless (or in-place (nth 2 marker))
            (setf (nth 2 marker) t)
            (setq newly-off t))))
      ;; the hints sit past the hidden markers, which may have changed
      (pith-redraw)
      (when newly-off (funcall pith-stale-function (current-buffer))))))

(defun pith--recheck-markers (&rest _)
  (when pith--markers
    (when (timerp pith--marker-timer) (cancel-timer pith--marker-timer))
    (setq pith--marker-timer
          (run-with-timer pith--recheck-delay nil
                          (lambda (buffer)
                            (when (buffer-live-p buffer) (pith-check-markers buffer)))
                          (current-buffer)))))
(put 'pith--recheck-markers 'permanent-local-hook t)

(defun pith--resized (window)
  "A window showing the buffer changed size: a hint may wrap now, or no longer."
  (with-current-buffer (window-buffer window) (pith-redraw)))
(put 'pith--resized 'permanent-local-hook t)

;;; Setting the threads

(defun pith-forget ()
  "Drop the buffer's threads and what draws them."
  (remove-overlays nil nil 'pith t)
  (setq pith--threads nil pith--received nil pith--markers nil
        pith--unread nil pith--read nil)
  (when pith--margin-before
    (setq-local left-margin-width (car pith--margin-before))
    (setq pith--margin-before nil)
    (dolist (window (get-buffer-window-list nil nil t))
      (set-window-margins window left-margin-width (cdr (window-margins window)))))
  (remove-hook 'after-change-functions #'pith--recheck-markers t)
  (remove-hook 'window-size-change-functions #'pith--resized t))

(defun pith-set-threads (raw-threads unread-ids)
  "Install RAW-THREADS, from a notification, in the current buffer.
UNREAD-IDS are the comments the file's inbox row says you haven't read,
so a reply written while the file was closed is unread when it opens.
Returns the comments newly unread, for announcing."
  (let* ((threads (mapcar #'pith--thread-from raw-threads))
         (previous pith--received)
         (known (make-hash-table :test #'equal))
         (from-inbox (make-hash-table :test #'equal))
         (unread (make-hash-table :test #'equal))
         (read (or pith--read (make-hash-table :test #'equal)))
         (arrived nil))
    (dolist (thread pith--threads)
      (dolist (comment (pith-thread-comments thread))
        (puthash (pith-comment-id comment) t known)))
    (mapc (lambda (id) (puthash id t from-inbox)) unread-ids)
    (dolist (thread threads)
      (dolist (comment (pith-thread-comments thread))
        (let* ((id (pith-comment-id comment))
               (new-reply (and previous (not (gethash id known))
                               (equal (pith-comment-by comment) "lemon")
                               (not (pith-comment-resolved comment)))))
          (cond ((and previous pith--unread (gethash id pith--unread))
                 (puthash id t unread))
                ((and (not (gethash id read))
                      (or new-reply (and (gethash id from-inbox) (not (gethash id known)))))
                 (puthash id t unread)
                 (push comment arrived))))))
    (remove-overlays nil nil 'pith t)
    (setq pith--threads threads pith--received t pith--unread unread pith--read read
          pith--markers nil)
    (save-restriction
      (widen)
      (dolist (thread threads)
        (when (pith-thread-anchor thread) (pith--draw-anchor thread)))
      (pith--place-markers))
    (add-to-invisibility-spec 'pith-marker)
    (add-hook 'after-change-functions #'pith--recheck-markers nil t)
    (add-hook 'window-size-change-functions #'pith--resized nil t)
    (if threads (pith--show-margin) (pith-forget-margin))
    (pith-check-markers)
    ;; a marker already out of place (the threads describe an older text) can't
    ;; be followed; ask for threads that match the buffer now
    (when (< (length pith--markers)
             (apply #'+ (mapcar (lambda (thread) (length (pith-thread-markers thread))) threads)))
      (funcall pith-stale-function (current-buffer)))
    (nreverse arrived)))

(defun pith-forget-margin ()
  (when pith--margin-before
    (setq-local left-margin-width (car pith--margin-before))
    (setq pith--margin-before nil)))

;;; Finding threads

(defun pith--past-hidden-markers (point)
  "POINT, or the end of the hidden markers it is in or before.
A Markdown anchor starts after its hidden opening marker, which may start
the line, where C-a leaves point."
  (let ((moved t))
    (while moved
      (setq moved nil)
      (dolist (marker pith--markers)
        (let ((overlay (car marker)))
          (when (and (nth 3 marker)
                     (<= (overlay-start overlay) point)
                     (< point (overlay-end overlay))
                     (not (string-suffix-p "\n" (nth 1 marker))))
            (setq point (overlay-end overlay) moved t))))))
  point)

(defun pith-thread-at (point)
  "The innermost unresolved thread whose anchor holds POINT, else the innermost
resolved one.  An empty anchor holds its whole line, and a hidden marker
counts as the text after it."
  (save-restriction
    (widen)
    (pith--thread-at point)))

(defun pith--thread-at (point)
  (let* ((best nil) (best-size nil)
         (point (pith--past-hidden-markers point))
         (line (line-number-at-pos point t)))
    (dolist (thread pith--threads)
      (when-let ((range (pith-anchor-range thread)))
        (let* ((start (car range)) (end (cdr range))
               (holds (if (= start end)
                          (= line (line-number-at-pos start t))
                        (and (>= point start) (< point end))))
               (size (+ (- end start)
                        (if (pith-comment-resolved (pith-thread-root thread))
                            most-positive-fixnum 0))))
          (when (and holds (or (null best-size) (< size best-size)))
            (setq best thread best-size size)))))
    best))

(defun pith-unread-thread (point step)
  "The next (STEP 1) or previous (-1) thread from POINT with an unread comment,
by where its anchor is now, wrapping around; nil when none is."
  (let ((found (sort (cl-loop for thread in pith--threads
                              for range = (pith-anchor-range thread)
                              when (and range (pith-thread-unread-p thread))
                              collect (cons (car range) thread))
                     (lambda (a b) (< (car a) (car b))))))
    (when found
      (if (> step 0)
          (cdr (or (cl-find-if (lambda (x) (> (car x) point)) found) (car found)))
        (cdr (or (cl-find-if (lambda (x) (< (car x) point)) found :from-end t)
                 (car (last found))))))))

(defun pith-find-comment (id)
  "The thread holding comment ID, and the comment, as (THREAD . COMMENT)."
  (cl-loop for thread in pith--threads
           for comment = (cl-find id (pith-thread-comments thread)
                                  :key #'pith-comment-id :test #'equal)
           when comment return (cons thread comment)))

(provide 'pith-buffer)
;;; pith-buffer.el ends here
