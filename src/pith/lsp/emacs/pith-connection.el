;;; pith-connection.el --- pith's connection to `pith lsp'  -*- lexical-binding: t; -*-

;;; Commentary:

;; One `pith lsp' per workspace (the directory holding `.git', else the file's
;; own directory), over a `jsonrpc' connection of our own rather than eglot's:
;; eglot attaches one server to a buffer, and a Python buffer's belongs to its
;; type checker.  So we do what an LSP client would: `initialize', the
;; document's text on open and after each change (the server asks for whole
;; documents), `didSave' and `didClose', and the server's
;; `workspace/applyEdit', which we apply to the buffer ourselves.
;;
;; Positions are UTF-32, which the server offers: a character is one unit, as
;; it is in an emacs buffer.

;;; Code:

(require 'cl-lib)
(require 'jsonrpc)
(require 'url-util)

(declare-function pith--on-threads "pith" (params))
(declare-function pith--show-document "pith" (params))

(defgroup pith nil
  "Review comments kept in the file, through `pith lsp'."
  :group 'tools
  :prefix "pith-")

(defcustom pith-server-command '("pith" "lsp")
  "The command that runs pith's server."
  :type '(repeat string))

(defcustom pith-sync-delay 0.1
  "Seconds of quiet after an edit before the buffer's text goes to the server.
A command flushes it at once, so the server always has the text a
command was computed from."
  :type 'number)

(defcustom pith-events-buffer-size 0
  "Characters of the JSON-RPC log kept per server; 0 keeps none, nil all."
  :type '(choice (const :tag "All" nil) integer))

(defvar pith--connections (make-hash-table :test #'equal)
  "Each workspace root's running connection.")

(defvar pith--stopping nil "Non-nil while `pith-shutdown' stops the servers.")

(defvar pith--buffers (make-hash-table :test #'equal)
  "The buffer each open document's uri names, the uri percent-decoded.")

(defvar-local pith--connection nil "The connection this buffer's document is open on.")
(defvar-local pith--uri nil "The uri the server knows this buffer by.")
(defvar-local pith--version 0 "Bumped by every change to the buffer.")
(defvar-local pith--sent-version nil
  "The version the server last had, or nil when the document isn't open there.")
(defvar-local pith--sync-timer nil)

;; A revert that runs the major mode again (`revert-buffer' without
;; preserving modes) kills local variables; the document stays open on the
;; server, so what we know of it stays too.
(dolist (variable '(pith--connection pith--uri pith--version pith--sent-version))
  (put variable 'permanent-local t))

(defconst pith--location-variables
  '("TMUX" "TMUX_PANE" "WEZTERM_PANE" "WEZTERM_UNIX_SOCKET" "CMUX_SURFACE_ID")
  "What `pith lsp' reads to record which terminal workspace its editor is in.")

;;; Paths and positions

(defun pith--uri-of (path)
  (concat "file://" (url-hexify-string path url-path-allowed-chars)))

(defun pith--path-of-uri (uri)
  (when (string-prefix-p "file://" uri)
    (decode-coding-string (url-unhex-string (substring uri (length "file://"))) 'utf-8)))

(defun pith--uri-key (uri)
  (url-unhex-string uri))

(defun pith--buffer-for-uri (uri)
  (let ((buffer (gethash (pith--uri-key uri) pith--buffers)))
    (and (buffer-live-p buffer) buffer)))

(defun pith-kind (path)
  "The kind of file pith reads comments in, by PATH's suffix, or nil."
  (let ((suffix (downcase (or (file-name-extension path) ""))))
    (cond ((equal suffix "py") "python")
          ((member suffix '("md" "markdown")) "markdown"))))

(defun pith--point-at (position)
  "POSITION, an LSP position, as a point in the current buffer.
Past the end of its line is the line's end, and past the last line the
buffer's end, as LSP asks."
  (save-restriction
    (widen)
    (save-excursion
      (goto-char (point-min))
      (if (> (forward-line (plist-get position :line)) 0)
          (point-max)
        (min (+ (point) (plist-get position :character)) (line-end-position))))))

(defun pith--position-at (point)
  "POINT as an LSP position."
  (save-restriction
    (widen)
    (save-excursion
      (goto-char point)
      (list :line (1- (line-number-at-pos point t))
            :character (- point (line-beginning-position))))))

(defun pith--buffer-text ()
  (save-restriction
    (widen)
    (buffer-substring-no-properties (point-min) (point-max))))

;;; The connection

(defun pith--root (directory)
  (file-truename (or (locate-dominating-file directory ".git") directory)))

(defun pith--server-environment ()
  "`process-environment', with the terminal of the selected frame's emacsclient.
A daemon's own environment says where it started, not where you are; a
frame `emacsclient -t' made carries its client's environment."
  (let ((frame-environment (frame-parameter nil 'environment)))
    (if (null frame-environment)
        process-environment
      (append (mapcar (lambda (name)
                        (let ((value (getenv-internal name frame-environment)))
                          (if value (concat name "=" value) name)))
                      pith--location-variables)
              process-environment))))

(defun pith--initialize-params (root)
  (let ((uri (pith--uri-of root)))
    (list :processId (emacs-pid)
          :clientInfo '(:name "pith.el")
          :rootPath root
          :rootUri uri
          :workspaceFolders (vector (list :uri uri :name root))
          :capabilities
          (list :general '(:positionEncodings ["utf-32"])
                :workspace '(:applyEdit t :workspaceEdit (:documentChanges t))
                :window '(:showDocument (:support t))
                :textDocument '(:synchronization (:didSave t))))))

(defun pith-connection (directory)
  "The running connection for DIRECTORY's workspace, started if need be."
  (let* ((root (pith--root directory))
         (running (gethash root pith--connections)))
    (if (and running (jsonrpc-running-p running))
        running
      (pith--start root))))

(defun pith--start (root)
  (let* ((name (format "pith lsp %s" (abbreviate-file-name root)))
         (default-directory root)
         (process-environment (pith--server-environment))
         (connection
          (make-instance
           'jsonrpc-process-connection
           :name name
           :events-buffer-config `(:size ,pith-events-buffer-size)
           :notification-dispatcher #'pith--dispatch-notification
           :request-dispatcher #'pith--dispatch-request
           :on-shutdown #'pith--on-shutdown
           :process (lambda (_)
                      (make-process
                       :name name
                       :command pith-server-command
                       :connection-type 'pipe
                       :coding 'utf-8-emacs-unix
                       :noquery t
                       ;; jsonrpc finds the stderr buffer by this name
                       :stderr (get-buffer-create (format "*%s stderr*" name))
                       :file-handler nil)))))
    (let ((answer (jsonrpc-request connection :initialize (pith--initialize-params root)
                                   :timeout 30)))
      (unless (equal (plist-get (plist-get answer :capabilities) :positionEncoding) "utf-32")
        (message "pith: the server doesn't count in UTF-32; comments near wide characters may be misplaced")))
    (jsonrpc-notify connection :initialized (make-hash-table))
    (puthash root connection pith--connections)
    connection))

(defun pith--on-shutdown (connection)
  (maphash (lambda (root running)
             (when (eq running connection) (remhash root pith--connections)))
           pith--connections)
  (dolist (buffer (buffer-list))
    (with-current-buffer buffer
      (when (eq pith--connection connection)
        (setq pith--connection nil pith--sent-version nil))))
  (unless pith--stopping
    (message "pith: the server for %s stopped" (jsonrpc-name connection))))

(defun pith-shutdown ()
  "Stop every `pith lsp' this emacs started."
  (interactive)
  (let ((pith--stopping t))
    (dolist (connection (hash-table-values pith--connections))
      (when (jsonrpc-running-p connection)
        (ignore-errors (jsonrpc-request connection :shutdown nil :timeout 3))
        (ignore-errors (jsonrpc-notify connection :exit nil))
        (jsonrpc-shutdown connection t))))
  (clrhash pith--connections))

;;; What the server sends

(defun pith--dispatch-notification (_connection method params)
  (condition-case-unless-debug oops
      (pcase method
        ('pith/threads (pith--on-threads params))
        ('window/showMessage (message "pith: %s" (plist-get params :message)))
        (_ nil))
    (error (message "pith: couldn't handle %s: %s" method (error-message-string oops)))))

(defun pith--dispatch-request (_connection method params)
  (pcase method
    ('workspace/applyEdit (pith--apply-edit params))
    ('window/showDocument (pith--show-document params))
    (_ (jsonrpc-error :code -32601 :message (format "pith.el has no %s" method)))))

(defun pith--apply-edit (params)
  "Apply the server's edit to its buffer, in one undo step, or none of it.
We refuse an edit for a version of the buffer the server doesn't have
yet, as the server expects; it computes the edit again."
  (let* ((changes (append (plist-get (plist-get params :edit) :documentChanges) nil))
         (refusal
          (cl-some (lambda (change)
                     (let* ((document (plist-get change :textDocument))
                            (buffer (pith--buffer-for-uri (plist-get document :uri))))
                       (cond ((null buffer) "the buffer is gone")
                             ((with-current-buffer buffer
                                (or buffer-read-only
                                    (not (eql (plist-get document :version) pith--version))))
                              "the buffer has changed since"))))
                   changes)))
    ;; the server sends one document's edits at a time, so a failure partway
    ;; leaves no other document changed
    (dolist (change (and (not refusal) changes))
      (let ((buffer (pith--buffer-for-uri (plist-get (plist-get change :textDocument) :uri))))
        (unless refusal
          (with-current-buffer buffer
            (setq refusal (pith--apply-text-edits (append (plist-get change :edits) nil)))
            (pith--flush buffer)))))
    (if refusal
        (list :applied :json-false :failureReason refusal)
      (list :applied t))))

(defun pith--apply-text-edits (edits)
  "Apply EDITS as one change; on an error, undo what went in and return why.
Any other way out, a quit included, undoes it too."
  (let* ((placed (mapcar (lambda (edit)
                           (let ((range (plist-get edit :range)))
                             (list (pith--point-at (plist-get range :start))
                                   (pith--point-at (plist-get range :end))
                                   (plist-get edit :newText))))
                         edits))
         ;; each range is in the text before any edit, so the last goes first
         (last-first (sort placed (lambda (a b) (> (car a) (car b)))))
         (group (prepare-change-group))
         (done nil)
         (deactivate-mark nil))
    (save-restriction
      (widen)
      (save-excursion
        (activate-change-group group)
        (unwind-protect
            (condition-case oops
                (progn
                  (dolist (edit last-first)
                    (goto-char (nth 0 edit))
                    (delete-region (nth 0 edit) (nth 1 edit))
                    (insert (nth 2 edit)))
                  (accept-change-group group)
                  (undo-amalgamate-change-group group)
                  (setq done t)
                  nil)
              (error (format "couldn't edit the buffer: %s" (error-message-string oops))))
          (unless done (cancel-change-group group)))))))

;;; Documents

(defun pith--after-change (&rest _)
  (cl-incf pith--version)
  (when pith--sent-version
    (when (timerp pith--sync-timer) (cancel-timer pith--sync-timer))
    (setq pith--sync-timer (run-with-timer pith-sync-delay nil #'pith--flush (current-buffer)))))

(defun pith--flush (&optional buffer)
  "Send BUFFER's text to the server if it has changed since it was last sent."
  (let ((buffer (or buffer (current-buffer))))
    (when (buffer-live-p buffer)
      (with-current-buffer buffer
        (when (timerp pith--sync-timer)
          (cancel-timer pith--sync-timer)
          (setq pith--sync-timer nil))
        (when (and pith--sent-version (/= pith--version pith--sent-version)
                   pith--connection (jsonrpc-running-p pith--connection))
          (jsonrpc-notify pith--connection :textDocument/didChange
                          (list :textDocument (list :uri pith--uri :version pith--version)
                                :contentChanges (vector (list :text (pith--buffer-text)))))
          (setq pith--sent-version pith--version))))))

(defun pith--after-save ()
  (when (and pith--sent-version pith--connection (jsonrpc-running-p pith--connection))
    (pith--flush)
    (jsonrpc-notify pith--connection :textDocument/didSave
                    (list :textDocument (list :uri pith--uri)))))

(defun pith--close ()
  "Tell the server the buffer's document is closed."
  (when (and pith--sent-version pith--connection (jsonrpc-running-p pith--connection))
    (jsonrpc-notify pith--connection :textDocument/didClose
                    (list :textDocument (list :uri pith--uri))))
  (when pith--uri (remhash (pith--uri-key pith--uri) pith--buffers))
  (when (timerp pith--sync-timer) (cancel-timer pith--sync-timer))
  (setq pith--sent-version nil pith--sync-timer nil))

(defun pith--renamed ()
  "The buffer visits another file now (`set-visited-file-name')."
  (when pith--sent-version
    (pith--close)
    (pith-open-document)))

(dolist (hook-function '(pith--after-change pith--after-save pith--close pith--renamed))
  (put hook-function 'permanent-local-hook t))

(defun pith-open-document ()
  "Open the current buffer's file on its workspace's server.
Does nothing for a buffer already open there, or one pith doesn't read."
  (let* ((path (and buffer-file-name (file-truename buffer-file-name)))
         (kind (and path (pith-kind path))))
    (when (and kind (not (and pith--sent-version pith--connection
                              (jsonrpc-running-p pith--connection))))
      (setq pith--connection (pith-connection (file-name-directory path))
            pith--uri (pith--uri-of path))
      (puthash (pith--uri-key pith--uri) (current-buffer) pith--buffers)
      (add-hook 'after-change-functions #'pith--after-change nil t)
      (add-hook 'after-save-hook #'pith--after-save nil t)
      (add-hook 'kill-buffer-hook #'pith--close nil t)
      (add-hook 'after-set-visited-file-name-hook #'pith--renamed nil t)
      (cl-incf pith--version)
      (jsonrpc-notify pith--connection :textDocument/didOpen
                      (list :textDocument (list :uri pith--uri :languageId kind
                                                :version pith--version
                                                :text (pith--buffer-text))))
      (setq pith--sent-version pith--version))))

(defun pith-close-document ()
  (pith--close)
  (remove-hook 'after-change-functions #'pith--after-change t)
  (remove-hook 'after-save-hook #'pith--after-save t)
  (remove-hook 'kill-buffer-hook #'pith--close t)
  (remove-hook 'after-set-visited-file-name-hook #'pith--renamed t))

;;; Commands

(defun pith-refusal-reason (error)
  "The `data.reason' of a refusal ERROR: \"diverged\" or \"moved\", else nil."
  (plist-get (plist-get error :data) :reason))

(defun pith-run (buffer command argument done)
  "Run server COMMAND on BUFFER with the argument ARGUMENT returns, then DONE.
ARGUMENT runs in BUFFER, again for a resend, and returns nil to give up,
having said why.  DONE gets the error (a plist with `:message') or nil, and
the result.

After a lemon writes the file, the server refuses an edit until the buffer
holds the file again (\"diverged\").  When the buffer has no changes of its
own we reload it and send once more.  Only after that outright refusal,
never after silence: a command the server may still carry out must not go
twice."
  (let ((connection (buffer-local-value 'pith--connection buffer)))
    (if (not (and connection (jsonrpc-running-p connection)))
        (funcall done '(:message "pith lsp isn't running for this buffer") nil)
      (cl-labels
          ((attempt (retried)
             (let ((argument-value (with-current-buffer buffer (funcall argument))))
               (when argument-value
                 (pith--flush buffer)
                 (jsonrpc-async-request
                  connection :workspace/executeCommand
                  (list :command command :arguments (vector argument-value))
                  :timeout 30
                  :success-fn (lambda (result) (funcall done nil result))
                  :error-fn
                  (lambda (error)
                    (if (and (equal (pith-refusal-reason error) "diverged") (not retried)
                             (buffer-live-p buffer) (not (buffer-modified-p buffer)))
                        (progn
                          (with-current-buffer buffer (revert-buffer t t t))
                          (attempt t))
                      (funcall done error nil)))
                  :timeout-fn
                  (lambda ()
                    (funcall done '(:message "pith lsp didn't answer; check the file before sending again")
                             nil)))))))
        (attempt nil)))))

(provide 'pith-connection)
;;; pith-connection.el ends here
