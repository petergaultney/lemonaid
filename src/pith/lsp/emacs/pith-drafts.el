;;; pith-drafts.el --- comments the server hasn't confirmed  -*- lexical-binding: t; -*-

;;; Commentary:

;; What you write is saved as you type, one JSON file a draft, and removed
;; only when the server confirms the comment, so a refusal, a closed window
;; or emacs exiting never loses it:
;;
;;   {id, path, kind: "comment" | "reply", re, span, quote, body, updated}
;;
;; `quote' is the text of its parent that a reply's `span' covered when you
;; chose it.
;;
;; A draft in use (open in a compose buffer, or with the server) is held, so
;; it isn't offered again.  Another emacs may share the directory, so a draft
;; in use also holds emacs's own lock on its file (`lock-file'), which names
;; the process that holds it; a lock whose emacs has exited is free again.

;;; Code:

(require 'cl-lib)
(require 'json)

(defcustom pith-drafts-directory (locate-user-emacs-file "pith/drafts/")
  "Where drafts are kept."
  :type 'directory
  :group 'pith)

(define-error 'pith--draft-locked "Another emacs holds this draft")

(defvar pith--held (make-hash-table :test #'equal)
  "Drafts in use here, by id: `open' in a compose buffer, or the body sent.")

(defun pith--draft-file (id)
  (expand-file-name (concat id ".json") pith-drafts-directory))

(defmacro pith--with-locks (&rest body)
  "Run BODY with emacs's file locks on, in the drafts directory itself."
  `(let ((create-lockfiles t)
         (lock-file-name-transforms nil))
     ,@body))

(defun pith--lock (id)
  "Take draft ID's lock; nil if another emacs holds it."
  (make-directory pith-drafts-directory t)
  (let ((file (pith--draft-file id)))
    (pith--with-locks
     (and (memq (file-locked-p file) '(nil t))
          (condition-case nil
              (progn
                ;; `lock-file' asks you what to do when another emacs holds it;
                ;; we never take it from that emacs
                (cl-letf (((symbol-function 'ask-user-about-lock)
                           (lambda (file _owner) (signal 'pith--draft-locked (list file)))))
                  (lock-file file))
                t)
            (pith--draft-locked nil))))))

(defun pith--unlock (id)
  (pith--with-locks (ignore-errors (unlock-file (pith--draft-file id)))))

(defun pith--locked-elsewhere (id)
  (and (not (gethash id pith--held))
       (stringp (pith--with-locks (file-locked-p (pith--draft-file id))))))

(defun pith--read-draft (file)
  (condition-case nil
      (let ((draft (json-parse-string
                    (with-temp-buffer
                      (insert-file-contents file)
                      (buffer-string))
                    :object-type 'plist :null-object nil)))
        (and (plist-get draft :id) draft))
    (error nil)))

(defun pith-draft-new (path kind &optional re span quote)
  ;; unique across emacsen sharing the directory (the pid) and within one (the clock)
  (list :id (format "%d-%d-%d" (time-convert nil 'integer) (emacs-pid)
                    (car (time-convert nil 1000000000)))
        :path path :kind kind :re re :span span :quote quote :body ""))

(defun pith-draft-save (draft)
  "Write DRAFT beside its file and rename it over, so an interrupted save leaves
the last one whole.  Returns DRAFT, with its time, or nil when it couldn't
be saved, having said why."
  (let* ((draft (plist-put draft :updated (time-convert nil 'integer)))
         (file (pith--draft-file (plist-get draft :id)))
         (partial (concat file ".partial")))
    (condition-case oops
        (progn
          (make-directory pith-drafts-directory t)
          (let ((coding-system-for-write 'utf-8-unix))
            (write-region (json-serialize
                           (cl-loop for (key value) on draft by #'cddr
                                    nconc (list key (cond ((null value) :null)
                                                          ((consp value) (vconcat value))
                                                          (t value)))))
                          nil partial nil 'silent))
          (rename-file partial file t)
          draft)
      (error (message "pith: couldn't save your draft: %s" (error-message-string oops))
             nil))))

(defun pith-draft-remove (draft)
  "Delete DRAFT's saved text.
Its lock stays, since its compose buffer may save it again."
  (ignore-errors (delete-file (pith--draft-file (plist-get draft :id)))))

(defun pith-draft-claim (draft)
  "Take DRAFT for a compose buffer; nil if it is in use already."
  (let ((id (plist-get draft :id)))
    (when (and (not (gethash id pith--held)) (pith--lock id))
      (puthash id 'open pith--held)
      t)))

(defun pith-draft-claim-saved (draft)
  "Take DRAFT, chosen from a list, as it is saved now: (DRAFT) or (nil WHY)."
  (let ((id (plist-get draft :id)))
    (if (or (gethash id pith--held) (not (pith--lock id)))
        (list nil "that draft is open in another window")
      (let ((saved (pith--read-draft (pith--draft-file id))))
        (if (null saved)
            (progn (pith--unlock id) (list nil "that draft was sent or dropped meanwhile"))
          (puthash id 'open pith--held)
          (list saved))))))

(defun pith-draft-release (draft)
  "The compose buffer closed without sending DRAFT."
  (remhash (plist-get draft :id) pith--held)
  (pith--unlock (plist-get draft :id)))

(defun pith-draft-sent (draft)
  (puthash (plist-get draft :id) (list :sent (plist-get draft :body)) pith--held))

(defun pith-draft-confirmed (draft)
  "The server wrote DRAFT: remove it, unless you changed it since it was sent."
  (let* ((held (gethash (plist-get draft :id) pith--held))
         (sent-body (and (consp held) (plist-get held :sent)))
         (saved (pith--read-draft (pith--draft-file (plist-get draft :id)))))
    (when (or (null saved) (equal (plist-get saved :body) sent-body))
      (pith-draft-remove draft))
    (pith-draft-release draft)))

(defun pith-draft-returned (draft)
  "The server didn't write DRAFT: it can be offered again."
  (pith-draft-release draft))

(defun pith-drafts ()
  "Every saved draft, newest first."
  (sort (delq nil (mapcar #'pith--read-draft
                          (and (file-directory-p pith-drafts-directory)
                               (directory-files pith-drafts-directory t "\\.json\\'"))))
        (lambda (a b) (> (or (plist-get a :updated) 0) (or (plist-get b :updated) 0)))))

(defun pith-drafts-matching (path kind re)
  "Drafts of KIND on PATH (a reply's, to RE), newest first.
Leaves out those in use."
  (cl-remove-if-not
   (lambda (draft)
     (let ((id (plist-get draft :id)))
       (and (not (gethash id pith--held)) (not (pith--locked-elsewhere id))
            (equal (plist-get draft :path) path) (equal (plist-get draft :kind) kind)
            (or (not (equal kind "reply")) (equal (plist-get draft :re) re)))))
   (pith-drafts)))

(provide 'pith-drafts)
;;; pith-drafts.el ends here
