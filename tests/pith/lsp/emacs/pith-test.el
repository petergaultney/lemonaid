;;; pith-test.el --- pith's emacs client against a real `pith lsp'  -*- lexical-binding: t; -*-

;; test_emacs_client.py runs these in `emacs --batch' with the client (and
;; evil, when it is installed) on `load-path', `pith' on PATH, and WORK a
;; scratch directory holding a .git, so the server's workspace is WORK.  Each
;; test writes its own files under WORK and kills its buffers when it ends;
;; the server keeps running between tests, as it would in an editor.

;;; Code:

(require 'ert)
(require 'cl-lib)
(require 'pith)

(defvar pith-test--work (file-truename (file-name-as-directory (getenv "WORK"))))
(setq default-directory pith-test--work)
(setq auto-revert-use-notify nil auto-revert-interval 0.2)
(transient-mark-mode 1)  ; on in every interactive emacs, off in batch
(global-pith-mode 1)

;;; Helpers

(defun pith-test--wait (seconds predicate)
  "Run timers and process output until PREDICATE holds or SECONDS pass."
  (let ((deadline (+ (float-time) seconds)))
    (while (and (not (funcall predicate)) (< (float-time) deadline))
      (accept-process-output nil 0.02))
    (funcall predicate)))

(defun pith-test--settle (&optional seconds)
  (pith-test--wait (or seconds 0.3) #'ignore))

(defvar pith-test--counter 0)
(defvar-local pith-test--before nil)

(defun pith-test--file (name lines)
  "Write LINES to a fresh file called NAME under WORK; its path."
  (let* ((directory (expand-file-name (format "t%d/" (cl-incf pith-test--counter)) pith-test--work))
         (path (expand-file-name name directory)))
    (make-directory directory t)
    (with-temp-file path (insert (mapconcat #'identity lines "\n") "\n"))
    path))

(defun pith-test--visit (path)
  "Visit PATH in the selected window and wait for its threads."
  (find-file path)
  (should (pith-test--wait 10 (lambda () pith--received)))
  (current-buffer))

(defun pith-test--text (&optional buffer)
  (with-current-buffer (or buffer (current-buffer))
    (buffer-substring-no-properties (point-min) (point-max))))

(defun pith-test--has (text &optional buffer)
  (string-search text (pith-test--text buffer)))

(defun pith-test--keys (keys)
  (execute-kbd-macro (kbd keys)))

(defun pith-test--goto-line (line &optional column)
  (goto-char (point-min))
  (forward-line (1- line))
  (forward-char (or column 0)))

(defun pith-test--pith (&rest arguments)
  "Run `pith' with ARGUMENTS; (EXIT-CODE . OUTPUT)."
  (with-temp-buffer
    (let ((code (apply #'call-process "pith" nil t nil arguments)))
      (cons code (string-trim (buffer-string))))))

(defun pith-test--lemon-reply (path re body)
  "A lemon's reply to RE in PATH, written through `pith comments'; its id."
  (let ((result (pith-test--pith "comments" "reply" path "--re" re "--as" "BraveFig (Author)" body)))
    (should (= (car result) 0))
    (cdr result)))

(defvar pith-test--messages nil "What pith said, newest first.")

(defun pith-test--said (text)
  (cl-some (lambda (said) (string-search text said)) pith-test--messages))

(advice-add 'message :before
            (lambda (format-string &rest arguments)
              (when format-string
                (push (apply #'format-message format-string arguments) pith-test--messages))))

(defconst pith-test--seconds 60
  "How long one test may take.  A Lisp loop that lets emacs run timers (one that
waits for output, as `pith-test--wait' does) fails the test then; a loop that
never yields, or one inside emacs's C code, runs on until test_emacs_client.py
kills the run.")

(defmacro pith-test--with-work (&rest body)
  "Run BODY with drafts of its own, and kill every buffer it visited after.
BODY fails after `pith-test--seconds' if it lets emacs run timers by then."
  (declare (indent 0))
  `(let ((pith-drafts-directory (make-temp-file "pith-drafts-" t))
         (before (buffer-list))
         (pith-autosave nil)
         (pith-test--messages nil))
     (unwind-protect
         (with-timeout (pith-test--seconds
                        (ert-fail (format "the test ran past %d s" pith-test--seconds)))
           (delete-other-windows)
           ,@body)
       (pith-panel-close)
       (when pith-panel--unread-only (setq pith-panel--unread-only nil))
       (delete-other-windows)
       ;; the files it visited and what pith opened, not the server's own buffers
       (dolist (buffer (buffer-list))
         (unless (or (memq buffer before)
                     (not (or (buffer-file-name buffer)
                              (string-prefix-p "*pith " (buffer-name buffer)))))
           (with-current-buffer buffer (set-buffer-modified-p nil))
           (kill-buffer buffer))))))

(defun pith-test--python-file ()
  (pith-test--file
   "code.py"
   '("def f():"
     "    return 1"
     ""
     "x = 2"
     "# [lma:SleepRib]"
     "y = 3"
     "# [/lma:SleepRib]"
     ""
     "# [lma:threads]"
     "# {\"id\": \"SleepRib\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"why 3?\\nsecond line\"}"
     "# {\"id\": \"TinOwl\", \"re\": \"SleepRib\", \"span\": [0, 3], \"author\": \"BraveFig (Author)\", \"at\": \"2026-11-19T19:41:00Z\", \"body\": \"because\"}")))

(defun pith-test--anchored-text (thread)
  (let ((range (pith-anchor-range thread)))
    (and range (buffer-substring-no-properties (car range) (cdr range)))))

(defun pith-test--hidden-lines ()
  "The lines a marker overlay hides now."
  (let (lines)
    (dolist (marker pith--markers)
      (when (nth 3 marker)
        (push (line-number-at-pos (overlay-start (car marker))) lines)))
    (sort lines #'<)))

(defvar pith-test--sent nil
  "Each command the client sent, newest first: (COMMAND ARGUMENT TEXT), TEXT the
buffer's text in the argument's range when it went.")

(advice-add 'jsonrpc-async-request :before
            (lambda (_connection method params &rest _)
              (when (eq method :workspace/executeCommand)
                (let* ((argument (aref (plist-get params :arguments) 0))
                       (range (plist-get argument :range))
                       (buffer (pith--buffer-for-uri (plist-get argument :uri))))
                  (push (list (plist-get params :command) argument
                              (and range buffer
                                   (with-current-buffer buffer
                                     (buffer-substring-no-properties
                                      (pith--point-at (plist-get range :start))
                                      (pith--point-at (plist-get range :end))))))
                        pith-test--sent)))))

(defun pith-test--comment (keys body)
  "Press KEYS, which open a compose buffer, write BODY, and send it."
  (pith-test--keys keys)
  (should (derived-mode-p 'pith-compose-mode))
  (insert body)
  (pith-test--keys "C-c C-c"))

;;; Seeing comments

(ert-deftest pith-test-threads-arrive-and-draw ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (should (= (length pith--threads) 1))
    (let ((thread (car pith--threads)))
      (should (= (length (pith-thread-comments thread)) 2))
      (should (equal (pith-test--anchored-text thread) "y = 3\n"))
      (should (eq (pith-thread-at (progn (pith-test--goto-line 6 2) (point))) thread))
      (should-not (pith-thread-at (progn (pith-test--goto-line 4) (point))))
      ;; the margin mark and the hint
      (should (string-search "┃" (format "%S" (overlay-get (pith-thread-overlay thread) 'before-string))))
      (should (string-search "Caleb Gregory: why 3? (+1)"
                             (overlay-get (pith-thread-hint thread) 'after-string))))
    (should (equal (pith-test--hidden-lines) '(5 7)))
    (should (>= left-margin-width 1))))

(ert-deftest pith-test-a-hidden-marker-line-lends-no-line-its-number ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    ;; hidden from the line break before it, so line 6 starts its own screen line
    (let ((hider (nth 3 (car pith--markers))))
      (should (= (overlay-start hider) (save-excursion (pith-test--goto-line 4) (line-end-position))))
      (should (= (overlay-end hider) (save-excursion (pith-test--goto-line 5) (line-end-position)))))
    ;; the hint shows past the closing marker's hidden range, where nothing shows inside
    (let ((hint (pith-thread-hint (car pith--threads))))
      (should (= (overlay-start hint) (save-excursion (pith-test--goto-line 7) (line-end-position))))
      (should-not (invisible-p (overlay-start hint))))
    ;; a resized window draws the hint again, on a line of its own when it would wrap
    (split-window-right 30)
    (pith--resized (selected-window))
    (should (string-prefix-p "\n" (overlay-get (pith-thread-hint (car pith--threads)) 'after-string)))
    (delete-other-windows)
    ;; text typed at the end of the line before shows
    (pith-test--goto-line 4)
    (end-of-line)
    (insert " # typed")
    (pith-check-markers)
    (should-not (invisible-p (1- (point))))))

(ert-deftest pith-test-the-anchor-highlight-stops-before-the-line-break ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (let ((thread (car pith--threads)))
      (should (equal (pith-test--anchored-text thread) "y = 3\n"))
      (let ((highlight (pith-thread-highlight thread)))
        (should (equal (buffer-substring-no-properties (overlay-start highlight) (overlay-end highlight))
                       "y = 3"))))
    (pith-test--keys "C-c ; p")
    (select-window (pith-panel-window))
    (goto-char (point-min))
    (pith-test--keys "C-n")
    (should (equal (with-current-buffer (overlay-buffer pith-panel--focus)
                     (buffer-substring-no-properties (overlay-start pith-panel--focus)
                                                     (overlay-end pith-panel--focus)))
                   "y = 3"))))

(ert-deftest pith-test-markers-show-on-request-and-text-stays ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (let ((text (pith-test--text)))
      (pith-toggle-markers)
      (should (equal (pith-test--hidden-lines) nil))
      (pith-toggle-markers)
      (should (equal (pith-test--hidden-lines) '(5 7)))
      (should (equal (pith-test--text) text))
      (should-not (buffer-modified-p)))))

;;; Writing comments

(ert-deftest pith-test-comment-on-the-line ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--goto-line 2 4)
    (setq-local pith-test--before (pith-test--text))
    (pith-test--comment "C-c ; c" "why return 1?")
    (should (pith-test--wait 10 (lambda () (pith-test--has "why return 1?"))))
    (should (pith-test--wait 5 (lambda () (= (length pith--threads) 2))))
    ;; a Python comment's markers go on lines of their own, so it takes the whole line
    (should (equal (pith-test--anchored-text (car pith--threads)) "    return 1\n"))
    (should (pith-test--wait 5 (lambda () (null (pith-drafts)))))
    ;; one undo takes the whole comment out
    (pith-test--keys "C-/")
    (should (equal (pith-test--text) pith-test--before))))

(ert-deftest pith-test-comment-on-the-region-is-what-copying-it-takes ()
  (pith-test--with-work
    (pith-test--visit (pith-test--file "notes.md" '("# Notes" "" "some words here" "and more")))
    (dolist (case '((3 5 3 10) (3 0 4 0) (3 5 3 6)))
      (pcase-let ((`(,line ,column ,end-line ,end-column) case))
        (pith-test--goto-line line column)
        (push-mark (point) t t)
        (pith-test--goto-line end-line end-column)
        (let ((copied (progn (kill-ring-save (region-beginning) (region-end) t)
                             (current-kill 0))))
          (push-mark (save-excursion (pith-test--goto-line line column) (point)) t t)
          (let ((count (length pith--threads)))
            (pith-test--comment "C-c ; c" (format "on %S" copied))
            (should (equal (nth 2 (car pith-test--sent)) copied))
            (should (pith-test--wait 10 (lambda () (= (length pith--threads) (1+ count)))))))))))

(ert-deftest pith-test-reply-in-the-panel-about-part-of-a-comment ()
  (pith-test--with-work
    (let ((buffer (pith-test--visit (pith-test--python-file))))
      (pith-test--keys "C-c ; p")
      (should (pith-panel-open-p))
      (select-window (pith-panel-window))
      (goto-char (point-min))
      (search-forward "why 3?")
      (goto-char (match-beginning 0))
      (push-mark (point) t t)
      (forward-char 3)
      (pith-test--comment "C-c ; c" "about why")
      (should (pith-test--wait 10 (lambda ()
                                    (with-current-buffer buffer
                                      (save-excursion
                                        (goto-char (point-min))
                                        (re-search-forward
                                         "\"span\": \\[0, 3\\][^\n]*\"body\": \"about why\"" nil t)))))))))

(ert-deftest pith-test-resolve-the-thread-here ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--goto-line 6)
    (pith-test--keys "C-c ; r")
    (should (pith-test--wait 10 (lambda () (pith-test--has "\"resolves\": \"SleepRib\""))))
    (should (pith-test--wait 5 (lambda () (pith-comment-resolved (pith-thread-root (car pith--threads))))))
    (should (string-search "✓" (format "%S" (overlay-get (pith-thread-overlay (car pith--threads))
                                                          'before-string))))))

(ert-deftest pith-test-delete-the-thread-here-after-asking ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--goto-line 6)
    (cl-letf (((symbol-function 'yes-or-no-p) (lambda (_) nil)))
      (pith-test--keys "C-c ; x"))
    (pith-test--settle)
    (should (pith-test--has "SleepRib"))
    (let (asked)
      (cl-letf (((symbol-function 'yes-or-no-p) (lambda (question) (setq asked question) t)))
        (pith-test--keys "C-c ; x"))
      (should (equal asked "Delete this thread and 1 reply below it? ")))
    (should (pith-test--wait 10 (lambda () (not (pith-test--has "SleepRib")))))))


;;; A lemon writes the file

(ert-deftest pith-test-a-lemons-write-reloads-an-unmodified-buffer ()
  (pith-test--with-work
    (let ((path (pith-test--python-file)))
      (pith-test--visit path)
      (pith-test--lemon-reply path "TinOwl" "lemon reply")
      (should (pith-test--wait 10 (lambda () (pith-test--has "lemon reply"))))
      (should-not (buffer-modified-p)))))

(ert-deftest pith-test-a-comment-sent-before-the-reload-is-reloaded-and-sent-again ()
  (pith-test--with-work
    (let ((path (pith-test--python-file)))
      (pith-test--visit path)
      (let ((auto-revert-interval 3600))  ; emacs doesn't notice the write by itself
        (auto-revert-set-timer)
        (unwind-protect
            (progn
              (pith-test--lemon-reply path "TinOwl" "second lemon reply")
              (setq pith-test--sent nil)
              (pith-test--goto-line 1)
              (pith-test--comment "C-c ; c" "after a lemon")
              (should (pith-test--wait 10 (lambda () (pith-test--has "after a lemon"))))
              (should (pith-test--has "second lemon reply"))
              ;; sent twice: refused as diverged, then again after the reload
              (should (= (cl-count "pith.comment" pith-test--sent :key #'car :test #'equal) 2)))
          (setq auto-revert-interval 0.2)
          (auto-revert-set-timer))))))

(ert-deftest pith-test-text-that-moved-before-sending-keeps-the-draft ()
  (pith-test--with-work
    (let ((path (pith-test--python-file)))
      (pith-test--visit path)
      (pith-test--goto-line 4)
      (pith-test--keys "C-c ; c")
      (insert "once more")
      (pith-test--pith "comments" "add" path "--lines" "1" "--as" "BraveFig (Author)" "moves")
      (with-current-buffer (find-buffer-visiting path) (revert-buffer t t t))
      (pith-test--keys "C-c C-c")
      (should (pith-test--wait 5 (lambda () (pith-test--said "select it again"))))
      (should (= (length (pith-drafts)) 1))
      (should-not (pith-test--has "once more")))))

(ert-deftest pith-test-markers-moved-by-hand-are-asked-for-again ()
  (pith-test--with-work
    (pith-test--visit (pith-test--file "fresh.md" '("# Fresh" "" "a claim here" "")))
    (pith-test--goto-line 3 2)
    (push-mark (point) t t)
    (forward-char 5)
    (pith-test--comment "C-c ; c" "is this true?")
    (should (pith-test--wait 10 (lambda () (= (length pith--threads) 1))))
    (save-buffer)
    (let* ((id (pith-comment-id (pith-thread-root (car pith--threads))))
           (opening (format "<!-- [lma:%s] -->" id)))
      (should (equal (pith-test--anchored-text (car pith--threads)) "claim"))
      (pith-test--goto-line 3)
      (should (search-forward opening (line-end-position) t))
      (replace-match "")
      (beginning-of-line)
      (insert opening)
      ;; the marker shows where it was moved to, until the server's threads hide it
      (should (pith-test--wait 10 (lambda ()
                                    (equal (pith-test--anchored-text (car pith--threads))
                                           "a claim"))))
      (should (= (length (pith-test--hidden-lines)) 2)))))

(ert-deftest pith-test-only-a-threads-own-markers-hide-and-one-edited-into-code-shows ()
  (pith-test--with-work
    (pith-test--visit
     (pith-test--file
      "hidden.py"
      '("EXAMPLE = \"\"\""
        "# [lma:Root]"
        "\"\"\""
        "# [lma:Root]"
        "x = 1"
        "# [/lma:Root]"
        "# [lma:Reply]"
        ""
        "# [lma:threads]"
        "# {\"id\": \"Root\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"why?\"}"
        "# {\"id\": \"Reply\", \"re\": \"Root\", \"author\": \"BraveFig (Author)\", \"at\": \"2026-11-19T19:41:00Z\", \"body\": \"because\"}")))
    (should (equal (pith-test--hidden-lines) '(4 6)))
    (pith-test--goto-line 4)
    (insert "y = 2 ")
    (pith-check-markers)
    (should (equal (pith-test--hidden-lines) '(6)))
    (pith-test--settle 0.5)
    (should-not (memq 4 (pith-test--hidden-lines)))))

(ert-deftest pith-test-an-older-notification-leaves-the-threads-alone ()
  (pith-test--with-work
    (let* ((buffer (pith-test--visit (pith-test--python-file)))
           (held pith--threads))
      (pith--on-threads (list :uri pith--uri :version -1 :threads []))
      (should (eq pith--threads held))
      (pith-forget)
      (pith--on-threads (list :uri pith--uri :version -1
                              :threads (vector (list :anchor nil :markers [] :comments []))))
      (should-not pith--received)
      ;; it asked for current threads instead
      (should (pith-test--wait 10 (lambda () (buffer-local-value 'pith--received buffer)))))))

;;; Edits from the server

(ert-deftest pith-test-an-edit-that-fails-partway-leaves-the-buffer-as-it-was ()
  (pith-test--with-work
    (pith-test--visit (pith-test--file "partial.md" '("# Partial" "first line" "second line")))
    (let ((before (pith-test--text)))
      ;; the first line can't be edited, and the edit to the second goes in first
      (let ((inhibit-read-only t))
        (put-text-property (point-min) (save-excursion (goto-char (point-min)) (line-end-position))
                           'read-only t))
      (let ((answer (pith--apply-edit
                     (list :edit
                           (list :documentChanges
                                 (vector (list :textDocument (list :uri pith--uri :version pith--version)
                                               :edits (vector
                                                       (list :range '(:start (:line 0 :character 2) :end (:line 0 :character 9))
                                                             :newText "X")
                                                       (list :range '(:start (:line 2 :character 0) :end (:line 2 :character 0))
                                                             :newText "Y")))))))))
        (should (eq (plist-get answer :applied) :json-false))
        (should (equal (pith-test--text) before))))))

(ert-deftest pith-test-a-quit-during-an-edit-leaves-the-buffer-as-it-was ()
  (pith-test--with-work
    (pith-test--visit (pith-test--file "quit.md" '("# Quit" "first line" "second line")))
    (let ((before (pith-test--text))
          (changes 0))
      ;; the second insertion is interrupted
      (let ((after-change-functions
             (cons (lambda (&rest _) (when (= (cl-incf changes) 2) (signal 'quit nil)))
                   after-change-functions)))
        ;; `should-error' doesn't catch a quit
        (should (eq (condition-case nil
                        (pith--apply-text-edits
                         (list (list :range '(:start (:line 1 :character 0) :end (:line 1 :character 0))
                                     :newText "X")
                               (list :range '(:start (:line 2 :character 0) :end (:line 2 :character 0))
                                     :newText "Y")))
                      (quit 'quit))
                    'quit)))
      (should (= changes 2))
      (should (equal (pith-test--text) before)))))

;;; Drafts

(ert-deftest pith-test-a-kept-draft-is-offered-again-and-sent ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--goto-line 4)
    (pith-test--keys "C-c ; c")
    (insert "kept for later")
    (pith-test--keys "C-c C-k")
    (should (equal (mapcar (lambda (draft) (plist-get draft :body)) (pith-drafts)) '("kept for later")))
    (let (offered)
      (let ((pith-compose-choose-function
             (lambda (_prompt choices) (setq offered choices) (cdr (nth 1 choices)))))
        (pith-test--keys "C-c ; c"))
      (should (equal (mapcar #'car offered) '("A new comment" "Draft: kept for later"))))
    (should (equal (buffer-substring-no-properties (point-min) (point-max)) "kept for later"))
    (pith-test--keys "C-c C-c")
    (should (pith-test--wait 10 (lambda () (pith-test--has "kept for later"))))
    (should (pith-test--wait 5 (lambda () (null (pith-drafts)))))))

(ert-deftest pith-test-a-draft-is-saved-as-you-type ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; c")
    (insert "written so far")
    (should (pith-test--wait 3 (lambda () (equal (mapcar (lambda (draft) (plist-get draft :body)) (pith-drafts))
                                                 '("written so far")))))
    ;; held while its buffer is open, so it isn't offered elsewhere
    (should-not (pith-drafts-matching (plist-get (car (pith-drafts)) :path) "comment" nil))
    (erase-buffer)
    (pith-test--keys "C-c C-c")
    (should (null (pith-drafts)))))

(ert-deftest pith-test-text-changed-after-sending-stays-a-draft ()
  (pith-test--with-work
    (let ((draft (pith-draft-new "/x.py" "comment")))
      (should (pith-draft-claim draft))
      (setq draft (pith-draft-save (plist-put draft :body "as sent")))
      (pith-draft-sent draft)
      (pith-draft-save (plist-put (copy-sequence draft) :body "changed while it was sent"))
      (pith-draft-confirmed draft)
      (should (equal (mapcar (lambda (draft) (plist-get draft :body)) (pith-drafts))
                     '("changed while it was sent"))))))

(defun pith-test--other-emacs (draft-id)
  "Another emacs holding DRAFT-ID's lock until it is killed."
  (let ((process (make-process
                  :name "other emacs" :buffer (generate-new-buffer " *other emacs*")
                  :command (list (expand-file-name invocation-name invocation-directory)
                                 "--batch" "-Q" "-L" (file-name-directory (locate-library "pith"))
                                 "--eval"
                                 (format "(progn (require 'pith-drafts) (setq pith-drafts-directory %S) (princ (if (pith-draft-claim (list :id %S)) \"held\\n\" \"refused\\n\")) (sleep-for 60))"
                                         pith-drafts-directory draft-id)))))
    (should (pith-test--wait 10 (lambda () (with-current-buffer (process-buffer process)
                                             (string-search "\n" (buffer-string))))))
    process))

(ert-deftest pith-test-a-draft-another-emacs-holds-isnt-taken-until-it-exits ()
  (pith-test--with-work
    (let* ((draft (pith-draft-save (plist-put (pith-draft-new "/x.py" "comment") :body "shared")))
           (other (pith-test--other-emacs (plist-get draft :id))))
      (should (string-search "held" (with-current-buffer (process-buffer other) (buffer-string))))
      (should-not (pith-drafts-matching "/x.py" "comment" nil))
      (should-not (pith-draft-claim draft))
      ;; killed, not exited: a crashed emacs's lock is free again
      (signal-process other 'SIGKILL)
      (should (pith-test--wait 5 (lambda () (not (process-live-p other)))))
      (should (pith-drafts-matching "/x.py" "comment" nil))
      (should (pith-draft-claim draft)))))

(ert-deftest pith-test-a-draft-that-cant-be-saved-keeps-its-buffer ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; c")
    (let ((compose (current-buffer)))
      (insert "nowhere to keep this")
      (set-file-modes pith-drafts-directory #o500)
      (unwind-protect
          (progn
            (setq pith-test--sent nil)
            (pith-test--keys "C-c C-c")
            (should (buffer-live-p compose))
            (should-not pith-test--sent)
            (should (pith-test--said "not sent"))
            ;; closing asks before the text goes
            (let (asked)
              (should (eq (window-buffer (selected-window)) compose))
              (cl-letf (((symbol-function 'yes-or-no-p) (lambda (question) (setq asked question) nil)))
                (pith-test--keys "C-c C-k"))
              (should asked)
              (should (buffer-live-p compose))
              (should (eq (window-buffer (selected-window)) compose))))
        (set-file-modes pith-drafts-directory #o700))
      ;; an ordinary exit asks before the unsaved text goes
      (set-file-modes pith-drafts-directory #o500)
      (unwind-protect
          (let (asked)
            (cl-letf (((symbol-function 'yes-or-no-p) (lambda (question) (setq asked question) nil)))
              (should-not (run-hook-with-args-until-failure 'kill-emacs-query-functions)))
            (should asked))
        (set-file-modes pith-drafts-directory #o700))
      ;; once it can be saved, it sends
      (pith-test--keys "C-c C-c")
      (should (pith-test--wait 10 (lambda () (pith-test--has "nowhere to keep this" (other-buffer compose t))))))))

;;; The panel

(defun pith-test--panel-text ()
  (with-current-buffer (pith-panel-buffer) (buffer-substring-no-properties (point-min) (point-max))))

(defun pith-test--panel-row ()
  (with-selected-window (pith-panel-window) (pith-panel--row)))

(ert-deftest pith-test-the-panel-lists-threads-in-order-resolved-ones-short ()
  (pith-test--with-work
    (pith-test--visit
     (pith-test--file
      "order.md"
      '("# Order" "" "<!-- [lma:Two] -->second<!-- [/lma:Two] --> and <!-- [lma:One] -->first<!-- [/lma:One] -->"
        ""
        "<!-- [lma:threads]"
        "{\"id\": \"One\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"later in the record\"}"
        "{\"id\": \"Gone\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"an orphan\"}"
        "{\"id\": \"Two\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"done with\"}"
        "{\"resolves\": \"Two\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:41:00Z\"}"
        "-->")))
    (pith-test--keys "C-c ; p")
    (let ((text (pith-test--panel-text)))
      (should (string-match-p "\\`L3  ✓ Caleb Gregory: done with\nL3  first\n" text))
      (should (string-search "later in the record" text))
      (should (string-match-p "orphaned  \n  Caleb Gregory · [0-9-]+ [0-9:]+\n    an orphan" text)))
    ;; moving onto a thread lights up its anchor, and RET goes there
    (select-window (pith-panel-window))
    (goto-char (point-min))
    (pith-test--keys "C-n")
    (should (equal (with-current-buffer (overlay-buffer pith-panel--focus)
                     (buffer-substring-no-properties (overlay-start pith-panel--focus)
                                                     (overlay-end pith-panel--focus)))
                   "first"))
    (pith-test--keys "RET")
    (should (equal (buffer-substring-no-properties (point) (+ (point) 5)) "first"))))

(ert-deftest pith-test-a-redraw-keeps-point-on-the-same-comment ()
  (pith-test--with-work
    (let* ((path (pith-test--file "keep.md" '("# Keep" "" "late here" "" "early here" "")))
           (buffer (pith-test--visit path)))
      (pith-test--goto-line 5)
      (pith-test--comment "C-c ; c" "the late one")
      (should (pith-test--wait 10 (lambda () (= (length pith--threads) 1))))
      (save-buffer)
      (pith-test--keys "C-c ; p")
      (select-window (pith-panel-window))
      (goto-char (point-min))
      (search-forward "the late one")
      (let ((before (pith-comment-id (plist-get (pith-test--panel-row) :comment))))
        (select-window (get-buffer-window buffer))
        (pith-test--goto-line 3)
        (pith-test--comment "C-c ; c" "an early one")
        (should (pith-test--wait 10 (lambda () (= (length pith--threads) 2))))
        (should (string-search "an early one" (pith-test--panel-text)))
        (should (equal (pith-comment-id (plist-get (pith-test--panel-row) :comment)) before))))))

(ert-deftest pith-test-the-part-of-a-comment-a-reply-is-about-is-lit-up ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; p")
    (with-current-buffer (pith-panel-buffer)
      (goto-char (point-min))
      ;; TinOwl's span [0, 3] covers "why" in the body "why 3?"
      (search-forward "why 3?")
      (let ((why (match-beginning 0)))
        (should (memq 'pith-anchor (ensure-list (get-text-property why 'face))))
        (should (memq 'pith-anchor (ensure-list (get-text-property (+ why 2) 'face))))
        (should-not (memq 'pith-anchor (ensure-list (get-text-property (+ why 3) 'face))))))))

(ert-deftest pith-test-the-panel-draws-authors-quieter-than-their-text ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; p")
    (with-current-buffer (pith-panel-buffer)
      (goto-char (point-min))
      (search-forward "Caleb Gregory ·")
      (should (eq (get-text-property (match-beginning 0) 'face) 'pith-author)))
    (should (equal (face-attribute 'pith-author :inherit) '(shadow bold)))))

(ert-deftest pith-test-a-redraw-keeps-point-on-a-quote-line ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; p")
    (select-window (pith-panel-window))
    (goto-char (point-min))
    (search-forward "on \"why\"")
    (goto-char (+ (line-beginning-position) 6))
    (let ((line (line-number-at-pos)) (column (current-column)))
      (pith-test--keys "g")
      (should (= (line-number-at-pos) line))
      (should (= (current-column) column)))))

(ert-deftest pith-test-the-panel-draws-a-narrowed-buffers-threads ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (narrow-to-region (point-min) (save-excursion (pith-test--goto-line 3) (point)))
    (with-timeout (5 (ert-fail "drawing the panel hung"))
      (pith-test--keys "C-c ; p")
      (should (string-search "L6  y = 3" (pith-test--panel-text))))
    (should (= (point-max) (save-excursion (pith-test--goto-line 3) (point))))))

(ert-deftest pith-test-the-panel-follows-you-not-the-server ()
  (pith-test--with-work
    (let* ((one (pith-test--visit (pith-test--python-file)))
           (two-path (pith-test--python-file)))
      (pith-test--keys "C-c ; p")
      (should (eq (pith-panel-source) one))
      (let ((two (pith-test--visit two-path)))
        ;; redisplay runs the window change hooks, and batch emacs has none
        (pith--follow-selected)
        (should (eq (pith-panel-source) two))
        (switch-to-buffer one)
        (pith--follow-selected)
        (should (eq (pith-panel-source) one))
        ;; a reply in the background file leaves the panel where it is
        (pith-test--lemon-reply two-path "TinOwl" "in the background")
        (should (pith-test--wait 10 (lambda () (pith-test--has "in the background" two))))
        (pith-test--settle)
        (should (eq (pith-panel-source) one))))))

;;; Unread

(defun pith-test--commented-file (name)
  "A Markdown file NAME with one comment of yours, saved; its path."
  (let ((path (pith-test--file name '("# Fresh" "" "a claim here" "" "and another" ""))))
    (pith-test--visit path)
    (pith-test--goto-line 3)
    (pith-test--comment "C-c ; c" "is this true?")
    (should (pith-test--wait 10 (lambda () (= (length pith--threads) 1))))
    (save-buffer)
    path))

(ert-deftest pith-test-a-lemons-reply-is-announced-and-unread-until-read-in-the-panel ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "fresh.md"))
           (root (pith-comment-id (pith-thread-root (car pith--threads)))))
      (should (= (pith-unread-count) 0))
      (pith-test--lemon-reply path root "yes, it is")
      (should (pith-test--wait 10 (lambda () (pith-test--said "pith: BraveFig (Author) replied: yes, it is · 1 unread in fresh.md"))))
      (should (= (pith-unread-count) 1))
      (should (string-search "●" (format "%S" (overlay-get (pith-thread-overlay (car pith--threads))
                                                            'before-string))))
      ;; the anchor reads nothing; the panel does
      (pith-test--goto-line 3)
      (pith-test--keys "C-c ; t")
      (should (derived-mode-p 'pith-panel-mode))
      (should (= (with-current-buffer (find-buffer-visiting path) (pith-unread-count)) 0))
      (should (pith-test--said "nothing unread in fresh.md")))))

(ert-deftest pith-test-a-reply-written-while-the-file-was-closed-is-unread-on-open ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "closed.md"))
           (root (pith-comment-id (pith-thread-root (car pith--threads)))))
      (kill-buffer (current-buffer))
      (should (= 0 (car (pith-test--pith "comments" "reply" path "--re" root "--self" "while you were away"))))
      (pith-test--visit path)
      (should (pith-test--wait 10 (lambda () (= (pith-unread-count) 1))))
      (should (pith-test--said "while you were away"))
      (should (pith-test--inbox-row-for path))
      (pith-test--goto-line 3)
      (pith-test--keys "C-c ; t")
      (should (= (with-current-buffer (find-buffer-visiting path) (pith-unread-count)) 0))
      ;; the server marks the file's inbox row read
      (should (pith-test--wait 10 (lambda () (not (pith-test--inbox-row-for path)))))
      ;; the count's update stays out of *Messages*; the arrival went in
      (with-current-buffer (messages-buffer)
        (should (string-search "replied: while you were away" (buffer-string)))
        (should-not (string-search "nothing unread in closed.md" (buffer-string)))))))

(defun pith-test--inbox-row-for (path)
  "The fake inbox's row for PATH's replies, if it has one."
  (let ((rows (with-temp-buffer
                (call-process (getenv "PITH_LEMONAID") nil t nil "inbox" "list" "--json")
                (goto-char (point-min))
                (ignore-errors (json-parse-buffer :object-type 'plist)))))
    (cl-find-if (lambda (row) (string-suffix-p (concat "|" (file-truename path)) (plist-get row :channel)))
                rows)))

(ert-deftest pith-test-unread-jumps-filter-and-dots ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "unread.md"))
           (buffer (current-buffer))
           (first-root (pith-comment-id (pith-thread-root (car pith--threads)))))
      (pith-test--goto-line 5)
      (pith-test--comment "C-c ; c" "another?")
      (should (pith-test--wait 10 (lambda () (= (length pith--threads) 2))))
      (save-buffer)
      (let* ((second-root (pith-comment-id (pith-thread-root (cadr pith--threads))))
             (one (pith-test--lemon-reply path first-root "answer one")))
        (should (pith-test--wait 10 (lambda () (= (pith-unread-count) 1))))
        ;; in the file, the jump lands on the thread and reads nothing
        (goto-char (point-max))
        (pith-test--keys "C-c ; n")
        (should (equal (pith-comment-id (pith-thread-root (pith-thread-at (point)))) first-root))
        (should (pith-comment-unread-p one))
        ;; the filter opens the panel on the unread thread alone
        (pith-test--keys "C-c ; u")
        (should (pith-panel-open-p))
        (should (string-search "Unread only (1 of 2 threads)" (pith-test--panel-text)))
        (should-not (string-search "another?" (pith-test--panel-text)))
        (should (string-search "● BraveFig (Author)" (pith-test--panel-text)))
        ;; in the panel, the jump reads the comment it lands on; its thread stays
        (select-window (pith-panel-window))
        (goto-char (point-min))
        (pith-test--keys "C-c ; n")
        (should (equal (pith-comment-id (plist-get (pith-test--panel-row) :comment)) one))
        (should-not (pith-comment-unread-p one buffer))
        (should (string-search "answer one" (pith-test--panel-text)))
        (should-not (string-search "●" (pith-test--panel-text)))
        ;; a reply arriving while the filter is on joins the list
        (pith-test--lemon-reply path second-root "answer two")
        (should (pith-test--wait 10 (lambda () (string-search "Unread only (2 of 2 threads)" (pith-test--panel-text)))))
        ;; off, and on again: what you read is gone
        (pith-test--keys "C-c ; u")
        (should-not (string-search "Unread only" (pith-test--panel-text)))
        (pith-test--keys "C-c ; n")
        (pith-test--keys "C-c ; u")
        (should (string-search "No unread comments (2 threads)" (pith-test--panel-text)))))))

(ert-deftest pith-test-moving-onto-a-comment-reads-it-and-a-redraw-reads-nothing ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "moves.md"))
           (buffer (current-buffer))
           (root (pith-comment-id (pith-thread-root (car pith--threads))))
           (one (pith-test--lemon-reply path root "first answer")))
      (should (pith-test--wait 10 (lambda () (pith-comment-unread-p one buffer))))
      (pith-test--keys "C-c ; p")
      (select-window (pith-panel-window))
      (goto-char (point-min))
      ;; the thread's first line reads none of it
      (pith-test--keys "C-a")
      (should (pith-comment-unread-p one buffer))
      (search-forward "first answer")
      (pith-test--keys "C-a")
      (should-not (pith-comment-unread-p one buffer))
      ;; a reply drawn under point, which stays put, stays unread: point on the
      ;; blank line below the thread, where the reply's lines will go
      (goto-char (1- (point-max)))
      (let ((two (pith-test--lemon-reply path one "second answer")))
        (should (pith-test--wait 10 (lambda () (string-search "second answer" (pith-test--panel-text)))))
        (should (equal (pith-comment-id (plist-get (pith-test--panel-row) :comment)) two))
        ;; a command that leaves point where it is reads nothing either
        (pith-test--keys "C-l")
        (should (pith-comment-unread-p two buffer))))))

(ert-deftest pith-test-the-unread-line-counts-and-fits ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "count.md"))
           (root (pith-comment-id (pith-thread-root (car pith--threads))))
           (long (mapconcat #'identity (make-list 40 "a long answer") " ")))
      (pith-test--lemon-reply path root long)
      (should (pith-test--wait 10 (lambda () (pith-test--said "1 unread in count.md"))))
      (let ((line (car pith-test--messages)))
        (should (<= (string-width line) (1- (window-width (minibuffer-window)))))
        (should (string-match-p "\\`pith: BraveFig (Author) replied: a long answer.*… · 1 unread in count.md" line))
        (should (eq (get-text-property 0 'face line) 'pith-unread))))))

(ert-deftest pith-test-unread-only-in-an-orphan-says-so ()
  (pith-test--with-work
    (let* ((path (pith-test--file "orphan.md"
                                  '("# Orphan" ""
                                    "<!-- [lma:threads]"
                                    "{\"id\": \"Gone\", \"author\": \"Caleb Gregory\", \"at\": \"2026-11-19T19:40:00Z\", \"body\": \"an orphan\"}"
                                    "-->"))))
      (pith-test--visit path)
      (pith-test--lemon-reply path "Gone" "to the orphan")
      (should (pith-test--wait 10 (lambda () (= (pith-unread-count) 1))))
      (pith-test--keys "C-c ; n")
      (should (pith-test--said "unread only in orphaned threads")))))

(ert-deftest pith-test-a-reply-under-a-resolved-comment-shows-in-full-and-stays ()
  (pith-test--with-work
    (let* ((path (pith-test--commented-file "resolved.md"))
           (buffer (current-buffer))
           (root (pith-comment-id (pith-thread-root (car pith--threads)))))
      (pith-test--goto-line 3)
      (pith-test--keys "C-c ; r")
      (should (pith-test--wait 10 (lambda () (pith-comment-resolved (pith-thread-root (car pith--threads))))))
      (save-buffer)
      (kill-buffer buffer)
      ;; a lemon's reply (--self), listed by the file's inbox row while it was closed
      (let ((late (cdr (pith-test--pith "comments" "reply" path "--re" root "--self" "a late answer"))))
        (setq buffer (pith-test--visit path))
        (should (pith-test--wait 10 (lambda () (pith-comment-unread-p late buffer))))
        (pith-test--keys "C-c ; p")
        (should (string-search "●" (format "%S" (overlay-get (pith-thread-overlay (car pith--threads))
                                                              'before-string))))
        (should (string-search "a late answer" (pith-test--panel-text)))
        (should (string-search "is this true?\n" (pith-test--panel-text)))
        (select-window (pith-panel-window))
        (goto-char (point-min))
        (pith-test--keys "C-c ; n")
        (should-not (pith-comment-unread-p late buffer))
        (should (string-search "a late answer" (pith-test--panel-text)))))))

;;; Saving after each comment

(ert-deftest pith-test-autosave-saves-after-a-comment ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (pith-test--keys "C-c ; w")
    (should pith-autosave)
    (pith-test--goto-line 4)
    (pith-test--comment "C-c ; c" "saved at once")
    (should (pith-test--wait 10 (lambda ()
                                  (with-temp-buffer
                                    (insert-file-contents (buffer-file-name (other-buffer nil t)))
                                    nil)
                                  (and (pith-test--has "saved at once") (not (buffer-modified-p))))))))

;;; Moving a thread

(ert-deftest pith-test-move-the-thread-to-the-region ()
  (pith-test--with-work
    (pith-test--commented-file "move.md")
    (pith-test--goto-line 5 4)
    (push-mark (point) t t)
    (forward-char 7)
    (pith-test--keys "C-c ; m")
    (should (pith-test--wait 10 (lambda () (equal (pith-test--anchored-text (car pith--threads)) "another"))))))

;;; Being reached by a lemon

(defun pith-test--editor-open (&rest arguments)
  "Run `pith editor open' with ARGUMENTS, answering the server meanwhile; its exit code."
  (let ((process (make-process :name "pith editor open" :buffer (generate-new-buffer " *open*")
                               :command (append '("pith" "editor" "open") arguments))))
    (should (pith-test--wait 15 (lambda () (not (process-live-p process)))))
    (process-exit-status process)))

(ert-deftest pith-test-editor-open-splits-and-leaves-point ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (let ((here (selected-window))
          (guide (pith-test--file "guide.md" '("# Guide" "" "line three"))))
      (should (= (pith-test--editor-open guide "--line" "3") 0))
      (let ((window (get-buffer-window (find-buffer-visiting guide))))
        (should window)
        (should (eq (selected-window) here))
        (should (= (with-current-buffer (window-buffer window)
                     (line-number-at-pos (window-point window)))
                   3))))))

(ert-deftest pith-test-editor-open-on-the-file-you-are-in-leaves-point ()
  (pith-test--with-work
    (let ((path (pith-test--python-file)))
      (pith-test--visit path)
      (goto-char (point-min))
      (should (= (pith-test--editor-open path "--line" "6") 0))
      (should (= (point) (point-min)))
      (should (pith-test--said "line 6")))))

(ert-deftest pith-test-editor-open-with-focus-moves-there ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (let ((guide (pith-test--file "guide.md" '("# Guide" "" "line three"))))
      (should (= (pith-test--editor-open guide "--line" "3" "--focus") 0))
      (should (eq (window-buffer (selected-window)) (find-buffer-visiting guide)))
      (should (= (with-current-buffer (window-buffer (selected-window))
                   (line-number-at-pos (window-point)))
                 3)))))

(ert-deftest pith-test-editor-notify-shows-a-message ()
  (pith-test--with-work
    (pith-test--visit (pith-test--python-file))
    (let ((process (make-process :name "notify" :command '("pith" "editor" "notify" "hello from a lemon"))))
      (should (pith-test--wait 10 (lambda () (pith-test--said "pith: hello from a lemon"))))
      (pith-test--wait 5 (lambda () (not (process-live-p process)))))))

;;; Another comment system's keys

(defvar-keymap pith-test-other-mode-map "C-c ; c" #'pith-test-other-comment)
(define-minor-mode pith-test-other-mode "Another comment system." :keymap pith-test-other-mode-map)
(defvar pith-test--other-pressed nil)
(defun pith-test-other-comment () (interactive) (setq pith-test--other-pressed t))

(ert-deftest pith-test-a-buffer-with-its-own-comments-keeps-its-comment-key ()
  (pith-test--with-work
    (let ((pith-yield-function (lambda (buffer) (buffer-local-value 'pith-test-other-mode buffer)))
          (pith-test--other-pressed nil))
      (find-file (pith-test--file "vault.md" '("# Vault" "" "a {==claim==}{>>really?<<} here")))
      (pith-test-other-mode 1)
      ;; pith's map comes first, as a minor mode turned on later would put it
      (pith-mode -1) (pith-mode 1)
      (should (pith-test--wait 10 (lambda () pith--received)))
      (pith-test--keys "C-c ; c")
      (should pith-test--other-pressed)
      (should-not (get-buffer "*pith comment*")))))

;;; Hints on long lines

(ert-deftest pith-test-on-a-line-that-wraps-the-hint-gets-a-line-of-its-own ()
  (pith-test--with-work
    (pith-test--visit (pith-test--file "long.md" (list "# Long" "" (string-trim (apply #'concat (make-list 30 "word "))) "")))
    (pith-test--goto-line 3)
    (pith-test--comment "C-c ; c" "a hint for a long line")
    (should (pith-test--wait 10 (lambda () (= (length pith--threads) 1))))
    (should (string-prefix-p "\n" (overlay-get (pith-thread-hint (car pith--threads)) 'after-string)))))

;;; evil

(require 'evil nil t)

(defun pith-test--evil-recipe ()
  "The recipe for evil users, as the client's README ships it."
  (with-temp-buffer
    (insert-file-contents (expand-file-name "README.md" (file-name-directory (locate-library "pith"))))
    (goto-char (point-min))
    (search-forward "## For evil users")
    (re-search-forward "^```elisp\n")
    (let ((start (point)))
      (re-search-forward "^```$")
      (car (read-from-string (buffer-substring start (match-beginning 0)))))))

(defmacro pith-test--with-evil (&rest body)
  (declare (indent 0))
  `(progn
     (skip-unless (featurep 'evil))
     (unwind-protect
         (progn
           (evil-mode 1)
           (evil-set-leader '(normal visual motion) (kbd "SPC"))
           (eval (pith-test--evil-recipe) t)
           (pith-test--with-work ,@body))
       (evil-mode -1))))

(defun pith-test--yanked (start keys)
  "What KEYS, a visual selection ending in y, yank from START."
  (goto-char start)
  (evil-normal-state)
  (pith-test--keys keys)
  (substring-no-properties (current-kill 0)))

(defun pith-test--commented-on (start keys)
  "The text a comment made with KEYS from START was sent about."
  (goto-char start)
  (evil-normal-state)
  (setq pith-test--sent nil)
  (pith-test--keys keys)
  (should (derived-mode-p 'pith-compose-mode))
  (should (evil-insert-state-p))
  (insert "on it")
  (pith-test--keys "C-c C-c")
  (nth 2 (car pith-test--sent)))

(ert-deftest pith-test-evil-a-selection-is-commented-on-as-y-yanks-it ()
  (pith-test--with-evil
    (let ((buffer (pith-test--visit (pith-test--file "evil.md" '("# Evil" "" "some words here" "and more" "")))))
      (dolist (selection '("v e" "v" "V" "V j" "v j $"))
        (let* ((start (save-excursion (pith-test--goto-line 3 5) (point)))
               (yanked (pith-test--yanked start (concat selection " y")))
               (count (length pith--threads)))
          (should (equal (list selection (pith-test--commented-on start (concat selection " SPC c c")))
                         (list selection yanked)))
          (should (pith-test--wait 10 (lambda () (= (length (buffer-local-value 'pith--threads buffer))
                                                    (1+ count)))))
          (with-current-buffer buffer (save-buffer)))))))

(ert-deftest pith-test-evil-the-line-the-panel-and-unread-keys ()
  (pith-test--with-evil
    (let* ((path (pith-test--file "evil-panel.md" '("# Evil" "" "a claim" "")))
           (buffer (pith-test--visit path)))
      (pith-test--goto-line 3)
      (should (equal (pith-test--commented-on (point) "SPC c c") "a claim"))
      (should (pith-test--wait 10 (lambda () (= (length (buffer-local-value 'pith--threads buffer)) 1))))
      (with-current-buffer buffer (save-buffer))
      (let ((one (pith-test--lemon-reply path (pith-comment-id (pith-thread-root (car pith--threads)))
                                         "an answer")))
        (should (pith-test--wait 10 (lambda () (pith-comment-unread-p one buffer))))
        (goto-char (point-max))
        (pith-test--keys "] u")
        (should (pith-thread-at (point)))
        (pith-test--keys "SPC c p")
        (should (pith-panel-open-p))
        (select-window (pith-panel-window))
        (should (evil-motion-state-p))
        ;; RET on a thread goes to its text
        (goto-char (point-min))
        (pith-test--keys "RET")
        (should (eq (window-buffer (selected-window)) buffer))
        (should (equal (pith-thread-at (point)) (car pith--threads)))
        (select-window (pith-panel-window))
        (goto-char (point-min))
        (pith-test--keys "] u")
        (should-not (pith-comment-unread-p one buffer))
        ;; a reply about part of the comment, selected in visual state
        (search-forward "an answer")
        (goto-char (match-beginning 0))
        (setq pith-test--sent nil)
        (pith-test--keys "v l SPC c c")
        (should (derived-mode-p 'pith-compose-mode))
        (insert "which one?")
        (pith-test--keys "C-c C-c")
        (let ((argument (nth 1 (car pith-test--sent))))
          (should (equal (plist-get argument :span) [0 2]))
          (should (equal (plist-get argument :quote) "an")))
        (should (pith-test--wait 10 (lambda () (pith-test--has "which one?" buffer))))))))

(provide 'pith-test)
;;; pith-test.el ends here
