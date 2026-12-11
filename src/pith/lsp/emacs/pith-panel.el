;;; pith-panel.el --- every thread of a file, beside it  -*- lexical-binding: t; -*-

;;; Commentary:

;; The panel lists the threads of the buffer you are in, in the order their
;; anchors appear, orphans (threads whose anchor is gone) last.  A resolved
;; thread is one line.  It follows the buffer you are in, and stays on the
;; last one with threads when you move elsewhere.  Each comment is a header
;; (author and time) and its body, indented by its depth:
;;
;;   L6  y = 3
;;     Caleb Gregory · 11-19 14:40
;;       why 3?
;;       ↳ ● BraveFig (Author) · 11-19 14:41
;;         on "why"
;;         because
;;
;; Each line carries a `pith-row' text property: (:thread :comment
;; :body-start :prefix), `body-start' the character offset into the body at
;; which a body line starts and `prefix' its indent, so a selection there
;; turns into a reply's `span'.
;;
;; The panel is where you read: a comment is read when point moves onto it
;; here.  The unread filter, one switch for the whole emacs, shows only
;; threads with a comment you haven't read; a thread you read while it is on
;; stays until you turn it off.

;;; Code:

(require 'cl-lib)
(require 'subr-x)
(require 'parse-time)
(require 'pith-buffer)

(defcustom pith-panel-width 50
  "Columns of the thread panel."
  :type 'integer
  :group 'pith)

(defconst pith--panel-name "*pith threads*")

(defvar pith-panel--source nil "The buffer whose threads the panel shows.")
(defvar pith-panel--at nil
  "Point when the panel last counted a visit or redrew; only a move reads.")
(defvar pith-panel--unread-only nil "Non-nil while the unread filter is on.")
(defvar pith-panel--shown (make-hash-table :test #'eq)
  "With the filter on, each source buffer's shown thread root ids: every
thread unread since the filter went on, read since or not.")
(defvar pith-panel--expanded (make-hash-table :test #'eq)
  "Each source buffer's threads drawn with their resolved comments, since one
was unread when drawn; kept after you read it, until the panel closes.")
(defvar pith-panel--focus nil "The overlay lighting up the anchor in the source.")

(defvar pith-panel-visit-function #'ignore
  "Called with the source buffer and a comment when point lands on it.")

(defvar-keymap pith-panel-mode-map
  :doc "Keys in the thread panel."
  "RET" #'pith-panel-jump
  "g" #'pith-panel-redraw
  "q" #'pith-panel-close)

(define-derived-mode pith-panel-mode special-mode "pith threads"
  "The thread panel: every thread of the file beside it."
  (setq-local truncate-lines nil
              word-wrap t
              cursor-in-non-selected-windows nil)
  (font-lock-mode -1)
  (add-hook 'post-command-hook #'pith-panel--after-command nil t)
  (add-hook 'kill-buffer-hook #'pith-panel--closed nil t))

;;; Rendering

(defun pith--when (at)
  "AT, a UTC time, in local time, month and day first."
  (condition-case nil
      (format-time-string "%m-%d %H:%M" (parse-iso8601-time-string at))
    (error (or at ""))))

(defun pith--one-line (text)
  (string-trim (replace-regexp-in-string "[ \t\n\r]+" " " text)))

(defun pith--insert-line (text row)
  (insert (propertize text 'pith-row row) (propertize "\n" 'pith-row row)))

(defun pith--insert-thread (thread indent with-resolved unread-p)
  "Insert THREAD's comments, indented by INDENT.
WITH-RESOLVED nil leaves resolved comments out; UNREAD-P marks comments
with a dot."
  (let ((by-id (make-hash-table :test #'equal))
        (body-lines (make-hash-table :test #'equal)))
    (dolist (comment (pith-thread-comments thread))
      (puthash (pith-comment-id comment) comment by-id))
    (dolist (comment (pith-thread-comments thread))
      (when (or with-resolved (not (pith-comment-resolved comment)))
        (let* ((resolved (pith-comment-resolved comment))
               (pad (make-string (+ indent (* 2 (pith-comment-depth comment))) ?\s))
               (arrow (if (> (pith-comment-depth comment) 0) "↳ " ""))
               (dot (if (funcall unread-p comment) (propertize "● " 'face 'pith-unread) ""))
               (author (propertize (pith-comment-author comment)
                                   'face (if resolved 'pith-resolved 'pith-author)))
               (stamp (propertize (concat " · " (pith--when (pith-comment-at comment))
                                          (if resolved " · resolved" ""))
                                  'face 'shadow))
               (row (list :thread thread :comment comment))
               (body-pad (concat pad "  "))
               (parent (and (pith-comment-re comment)
                            (gethash (pith-comment-re comment) by-id)))
               (span (pith-comment-span comment)))
          (pith--insert-line (concat pad arrow dot author stamp) row)
          (when (and span parent)
            (let ((quoted (substring (pith-comment-body parent)
                                     (min (nth 0 span) (length (pith-comment-body parent)))
                                     (min (nth 1 span) (length (pith-comment-body parent))))))
              (pith--insert-line
               (concat body-pad (propertize (format "on \"%s\"" (pith--one-line quoted))
                                            'face 'pith-hint))
               (list :thread thread :comment comment :quote t))))
          (let ((start 0) (lines nil))
            (dolist (line (split-string (pith-comment-body comment) "\n"))
              (let ((line-start (point)))
                (pith--insert-line
                 (if (string-empty-p line) ""
                   (concat body-pad (if resolved (propertize line 'face 'pith-resolved) line)))
                 (list :thread thread :comment comment :body-start start
                       :prefix (length body-pad)))
                (push (list line-start start line) lines))
              (setq start (+ start (length line) 1)))
            (puthash (pith-comment-id comment) (nreverse lines) body-lines)))))
    ;; a reply about part of its parent lights that part up
    (dolist (comment (pith-thread-comments thread))
      (let ((span (pith-comment-span comment))
            (lines (and (pith-comment-re comment)
                        (gethash (pith-comment-re comment) body-lines))))
        (when (and span lines (or with-resolved (not (pith-comment-resolved comment))))
          (dolist (entry lines)
            (pcase-let ((`(,line-start ,start ,text) entry))
              (let ((line-end (+ start (length text))))
                (when (and (< (nth 0 span) line-end) (> (nth 1 span) start))
                  (let ((body-at (+ line-start (plist-get (get-text-property line-start 'pith-row)
                                                          :prefix))))
                    (add-face-text-property
                     (+ body-at (- (max (nth 0 span) start) start))
                     (+ body-at (- (min (nth 1 span) line-end) start))
                     'pith-anchor)))))))))))

;;; The panel

(defun pith-panel-buffer ()
  (get-buffer pith--panel-name))

(defun pith-panel-window ()
  (when-let ((buffer (pith-panel-buffer)))
    (get-buffer-window buffer t)))

(defun pith-panel-open-p ()
  (and (pith-panel-window) t))

(defun pith-panel-source ()
  (and (buffer-live-p pith-panel--source) pith-panel--source))

(defun pith-panel--threads-shown (source threads)
  (if (not pith-panel--unread-only)
      threads
    (let ((shown (or (gethash source pith-panel--shown)
                     (puthash source (make-hash-table :test #'equal) pith-panel--shown))))
      (dolist (thread threads)
        (when (pith-thread-unread-p thread source)
          (puthash (pith-comment-id (pith-thread-root thread)) t shown)))
      (cl-remove-if-not (lambda (thread) (gethash (pith-comment-id (pith-thread-root thread)) shown))
                        threads))))

(defun pith-panel--row-key (row)
  (when row
    (list (pith-comment-id (pith-thread-root (plist-get row :thread)))
          (and (plist-get row :comment) (pith-comment-id (plist-get row :comment)))
          (plist-get row :body-start)
          (plist-get row :quote))))

(defun pith-panel--row (&optional point)
  (get-text-property (or point (point)) 'pith-row))

(defun pith-panel--keep-point-on (before line column)
  "After a redraw, put point back on what it was on: the same line of the same
comment, or else the same thread.  On a line that shows none, point stays
on LINE."
  (let ((wanted (pith-panel--row-key before))
        (thread-line nil))
    (unless wanted
      (goto-char (point-min))
      (forward-line (1- line))
      (move-to-column column))
    (when wanted
      (goto-char (point-min))
      (catch 'found
        (while (not (eobp))
          (let ((row (pith-panel--row)))
            (when (equal (pith-panel--row-key row) wanted)
              (move-to-column column)
              (throw 'found t))
            (when (and row (not thread-line)
                       (equal (pith-comment-id (pith-thread-root (plist-get row :thread)))
                              (car wanted)))
              (setq thread-line (point))))
          (forward-line 1))
        (goto-char (or thread-line (point-min)))))))

(defun pith-panel-draw ()
  "Draw the panel again from its source's threads, keeping point on what it was on."
  (when-let ((buffer (pith-panel-buffer)))
    (let* ((source (pith-panel-source))
           (window (get-buffer-window buffer t))
           (all (and source (buffer-local-value 'pith--threads source)))
           (threads (pith-panel--threads-shown source all))
           (expanded (and source (or (gethash source pith-panel--expanded)
                                     (puthash source (make-hash-table :test #'equal)
                                              pith-panel--expanded))))
           (unread-p (lambda (comment)
                       (pith-comment-unread-p (pith-comment-id comment) source))))
      (with-current-buffer buffer
        (let* ((point (if window (window-point window) (point)))
               (before (pith-panel--row point))
               (line (line-number-at-pos point))
               (column (save-excursion (goto-char point) (current-column)))
               (inhibit-read-only t))
          (erase-buffer)
          (when pith-panel--unread-only
            (insert (propertize (if threads
                                    (format "Unread only (%d of %d threads)" (length threads) (length all))
                                  (format "No unread comments (%d threads)" (length all)))
                                'face 'pith-unread)
                    "\n\n"))
          (dolist (thread threads)
            (let* ((root (pith-thread-root thread))
                   (root-id (pith-comment-id root))
                   (range (pith-anchor-range thread))
                   (label (if range
                              (format "L%d" (with-current-buffer source
                                              (save-restriction
                                                (widen)
                                                (line-number-at-pos (car range) t))))
                            "orphaned")))
              (dolist (comment (pith-thread-comments thread))
                (when (and (pith-comment-resolved comment) (funcall unread-p comment))
                  (puthash root-id t expanded)))
              (if (and (pith-comment-resolved root) (not (gethash root-id expanded)))
                  (pith--insert-line
                   (propertize (format "%s  ✓ %s: %s" label (pith-comment-author root)
                                       (pith--one-line (pith-comment-body root)))
                               'face 'pith-resolved)
                   (list :thread thread :comment root))
                (pith--insert-line
                 (concat (propertize label 'face 'line-number) "  "
                         (propertize (if range
                                         (with-current-buffer source
                                           (save-restriction
                                             (widen)
                                             (pith--one-line (buffer-substring-no-properties
                                                              (car range) (cdr range)))))
                                       "")
                                     'face 'pith-anchor))
                 (list :thread thread))
                (pith--insert-thread thread 2 (gethash root-id expanded) unread-p)
                (insert "\n"))))
          (when (= (buffer-size) 0) (insert "No comments in this buffer.\n"))
          (pith-panel--keep-point-on before line column)
          (when window (set-window-point window (point)))
          (setq pith-panel--at (point)))))))

(defun pith-panel-redraw ()
  (interactive)
  (pith-panel-draw))

(defun pith-panel--clear-focus ()
  (when (overlayp pith-panel--focus) (delete-overlay pith-panel--focus))
  (setq pith-panel--focus nil))

(defun pith-panel--after-command ()
  "Point moved in the panel: read the comment it is on, and light up its anchor."
  (let ((moved (not (eql (point) pith-panel--at)))
        (row (pith-panel--row))
        (source (pith-panel-source)))
    (setq pith-panel--at (point))
    (when (and moved source)
      (when (plist-get row :comment)
        (funcall pith-panel-visit-function source (plist-get row :comment)))
      (pith-panel--focus-on (plist-get row :thread)))))

(defun pith-panel--focus-on (thread)
  (pith-panel--clear-focus)
  (when-let* ((source (pith-panel-source))
              (range (and thread (pith-anchor-range thread))))
    (with-current-buffer source
      (save-restriction
       (widen)
      (let* ((point-anchor (= (car range) (cdr range)))
             (start (if point-anchor (save-excursion (goto-char (car range)) (line-beginning-position))
                      (car range)))
             (end (if point-anchor (save-excursion (goto-char (car range)) (line-end-position))
                    (pith--visible-end (car range) (cdr range)))))
        (setq pith-panel--focus (make-overlay start end))
        (overlay-put pith-panel--focus 'face 'pith-focus)
        (overlay-put pith-panel--focus 'priority 200)
        ;; scrolling a window moves its point in emacs, so we move it only when
        ;; the anchor is out of view
        (dolist (window (get-buffer-window-list source nil t))
          (unless (pos-visible-in-window-p start window)
            (set-window-point window start)
            (with-selected-window window (recenter (/ (window-body-height) 3))))))))))

(defun pith-panel-jump ()
  "Go to the anchor of the thread under point."
  (interactive)
  (let* ((row (pith-panel--row))
         (source (pith-panel-source))
         (range (and row (pith-anchor-range (plist-get row :thread))))
         (window (and source (get-buffer-window source))))
    (when (and range window)
      (select-window window)
      (goto-char (car range)))))

(defun pith-panel-close ()
  (interactive)
  (when-let ((window (pith-panel-window)))
    (delete-window window))
  (when-let ((buffer (pith-panel-buffer)))
    (kill-buffer buffer)))

(defun pith-panel--closed ()
  (pith-panel--clear-focus)
  (clrhash pith-panel--expanded))

(defun pith-panel--open (source)
  (setq pith-panel--source source)
  (let ((buffer (get-buffer-create pith--panel-name)))
    (with-current-buffer buffer
      (unless (derived-mode-p 'pith-panel-mode) (pith-panel-mode)))
    (display-buffer-in-side-window
     buffer `((side . right) (slot . 0) (window-width . ,pith-panel-width)
              (preserve-size . (t . nil))
              (window-parameters . ((no-delete-other-windows . t)))))
    (pith-panel-draw)))

(defun pith-panel-toggle (source)
  (if (pith-panel-open-p) (pith-panel-close) (pith-panel--open source)))

(defun pith-panel-toggle-unread (source)
  "Turn the unread filter on or off, opening the panel if it is closed."
  (setq pith-panel--unread-only (not pith-panel--unread-only))
  (clrhash pith-panel--shown)
  (if (pith-panel-open-p) (pith-panel-draw) (pith-panel--open source)))

(defun pith-panel-unread-only-p ()
  pith-panel--unread-only)

(defun pith-panel-follow (buffer)
  "The panel follows you to BUFFER when it has threads."
  (when (and (pith-panel-open-p) (not (eq buffer pith-panel--source))
             (buffer-local-value 'pith--received buffer))
    (pith-panel--clear-focus)
    (setq pith-panel--source buffer)
    (pith-panel-draw)))

;;; Moving to unread comments

(defun pith-panel--unread-lines ()
  "The start of the first line of each unread comment the panel shows, in order."
  (let ((seen (make-hash-table :test #'equal))
        (source (pith-panel-source))
        (found nil))
    (with-current-buffer (pith-panel-buffer)
      (save-excursion
        (goto-char (point-min))
        (while (not (eobp))
          (let ((comment (plist-get (pith-panel--row) :comment)))
            (when (and comment (not (gethash (pith-comment-id comment) seen)))
              (puthash (pith-comment-id comment) t seen)
              (when (pith-comment-unread-p (pith-comment-id comment) source)
                (push (point) found))))
          (forward-line 1))))
    (nreverse found)))

(defun pith-panel--land (point)
  "Move the panel's point to POINT and read the comment there, even when point
is there already."
  (let ((window (pith-panel-window)))
    (with-current-buffer (pith-panel-buffer)
      (goto-char point)
      (when window (set-window-point window point))
      (setq pith-panel--at point)
      (let ((row (pith-panel--row)))
        (when (plist-get row :comment)
          (funcall pith-panel-visit-function (pith-panel-source) (plist-get row :comment)))
        (pith-panel--focus-on (plist-get row :thread))))))

(defun pith-panel-visit-unread (step)
  "Move to the next (STEP 1) or previous (-1) unread comment, wrapping around,
and read it.  Nil when the panel shows none."
  (when (pith-panel-open-p)
    (let ((lines (pith-panel--unread-lines))
          (here (with-current-buffer (pith-panel-buffer)
                  (window-point (pith-panel-window)))))
      (when lines
        (pith-panel--land
         (if (> step 0)
             (or (cl-find-if (lambda (line) (> line here)) lines) (car lines))
           (or (cl-find-if (lambda (line) (< line (with-current-buffer (pith-panel-buffer)
                                                    (save-excursion (goto-char here)
                                                                    (line-beginning-position)))))
                           lines :from-end t)
               (car (last lines)))))
        t))))

(defun pith-panel-show-thread (source thread)
  "Move into the panel onto THREAD's first unread comment, else its first line,
opening the panel if it is closed.  The filter, if on, takes the thread in."
  (unless (pith-panel-open-p) (pith-panel--open source))
  (unless (eq pith-panel--source source)
    (pith-panel--clear-focus)
    (setq pith-panel--source source))
  (when pith-panel--unread-only
    (puthash (pith-comment-id (pith-thread-root thread)) t
             (or (gethash source pith-panel--shown)
                 (puthash source (make-hash-table :test #'equal) pith-panel--shown))))
  (pith-panel-draw)
  (let* ((root-id (pith-comment-id (pith-thread-root thread)))
         (in-thread (lambda (point)
                      (let ((row (with-current-buffer (pith-panel-buffer) (pith-panel--row point))))
                        (and row (equal (pith-comment-id (pith-thread-root (plist-get row :thread)))
                                        root-id)))))
         (line (or (cl-find-if in-thread (pith-panel--unread-lines))
                   (with-current-buffer (pith-panel-buffer)
                     (save-excursion
                       (goto-char (point-min))
                       (catch 'found
                         (while (not (eobp))
                           (when (funcall in-thread (point)) (throw 'found (point)))
                           (forward-line 1))))))))
    (when line
      (select-window (pith-panel-window))
      (pith-panel--land line)
      (recenter))))

(defun pith-panel-span (start end)
  "The comment the panel's region START..END lies in, and the span of its body
it covers, as (COMMENT (S E)); nil when it leaves the comment's body."
  (let* ((first (pith-panel--row start))
         ;; a region that ends at the start of a line ends with the line before it
         (end-at-bol (and (> end start)
                          (= end (save-excursion (goto-char end) (line-beginning-position)))))
         (last-point (if end-at-bol (1- end) end))
         (last (pith-panel--row last-point)))
    (when (and first last (plist-get first :body-start) (plist-get last :body-start)
               (eq (plist-get first :comment) (plist-get last :comment)))
      (let* ((comment (plist-get first :comment))
             (body-length (length (pith-comment-body comment)))
             (offset (lambda (row point)
                       (let* ((bol (save-excursion (goto-char point) (line-beginning-position)))
                              (eol (save-excursion (goto-char point) (line-end-position)))
                              (in-line (- (min point eol) bol)))
                         (+ (plist-get row :body-start)
                            (max 0 (min (- in-line (plist-get row :prefix))
                                        (- (- eol bol) (plist-get row :prefix))))))))
             (s (funcall offset first start))
             (e (min body-length
                     (if end-at-bol
                         (1+ (funcall offset last (save-excursion (goto-char last-point)
                                                                  (line-end-position))))
                       (funcall offset last end)))))
        (when (> e s) (list comment (list s e)))))))

(provide 'pith-panel)
;;; pith-panel.el ends here
