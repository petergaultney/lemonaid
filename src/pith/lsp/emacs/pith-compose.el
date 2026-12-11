;;; pith-compose.el --- the buffer you write a comment in  -*- lexical-binding: t; -*-

;;; Commentary:

;; A small buffer in a window at the bottom, as a commit message's is: C-c C-c
;; sends the comment, C-c C-k closes it and keeps a draft (`pith-drafts'),
;; which the next comment on the same thing offers again.  Sending it empty
;; drops it.  It is saved as you type, so nothing you write depends on the
;; buffer staying open.

;;; Code:

(require 'cl-lib)
(require 'pith-drafts)

(defcustom pith-compose-height 10
  "Lines of the window you write a comment in."
  :type 'integer
  :group 'pith)

(defconst pith--save-delay 0.2)

(defvar-local pith-compose--draft nil)
(defvar-local pith-compose--on-submit nil)
(defvar-local pith-compose--submitted nil)
(defvar-local pith-compose--save-timer nil)

(defvar-keymap pith-compose-mode-map
  :doc "Keys in the buffer you write a comment in."
  "C-c C-c" #'pith-compose-send
  "C-c C-k" #'pith-compose-keep)

(define-derived-mode pith-compose-mode text-mode "pith comment"
  "Writing a review comment: \\[pith-compose-send] sends it, \\[pith-compose-keep] keeps a draft."
  (setq-local word-wrap t)
  (add-hook 'after-change-functions #'pith-compose--changed nil t)
  (add-hook 'kill-buffer-query-functions #'pith-compose--may-kill nil t)
  (add-hook 'kill-buffer-hook #'pith-compose--killed nil t))

(defun pith-compose--text ()
  (string-trim-right (buffer-substring-no-properties (point-min) (point-max))))

(defun pith-compose--keep-draft ()
  "Save the draft as it stands; an empty one has nothing to keep.
Nil when the text couldn't be saved."
  (if (not (and pith-compose--draft (not pith-compose--submitted)))
      t
    (setq pith-compose--draft (plist-put pith-compose--draft :body (pith-compose--text)))
    (if (string-empty-p (plist-get pith-compose--draft :body))
        (progn (pith-draft-remove pith-compose--draft) t)
      (and (pith-draft-save pith-compose--draft) t))))

(defun pith-compose--may-kill ()
  "Kill the buffer only once its text is saved, or you say to lose it."
  (or pith-compose--submitted
      (pith-compose--keep-draft)
      (yes-or-no-p "pith couldn't save this draft; close it and lose the text? ")))

(defun pith-compose--changed (&rest _)
  (when (timerp pith-compose--save-timer) (cancel-timer pith-compose--save-timer))
  (setq pith-compose--save-timer
        (run-with-timer pith--save-delay nil
                        (lambda (buffer)
                          (when (buffer-live-p buffer)
                            (with-current-buffer buffer (pith-compose--keep-draft))))
                        (current-buffer))))

(defun pith-compose--killed ()
  (when (timerp pith-compose--save-timer) (cancel-timer pith-compose--save-timer))
  (unless pith-compose--submitted
    (when pith-compose--draft
      (pith-draft-release pith-compose--draft)
      (unless (string-empty-p (plist-get pith-compose--draft :body))
        (message "pith: kept your draft; the comment key offers it again, M-x pith-list-drafts lists them")))))

(defun pith-compose--save-all ()
  "Emacs is exiting: save every compose buffer's draft.
Nil when one couldn't be saved."
  (let ((all-saved t))
    (dolist (buffer (buffer-list))
      (with-current-buffer buffer
        (when (and (derived-mode-p 'pith-compose-mode) (not (pith-compose--keep-draft)))
          (setq all-saved nil))))
    all-saved))

(defun pith-compose--may-exit ()
  "Let emacs exit once every draft is saved, or you say to lose the rest."
  (or (pith-compose--save-all)
      (yes-or-no-p "pith couldn't save a draft you are writing; exit and lose it? ")))

;; asked on an ordinary exit (C-x C-c), which can still stop; saved on any exit
(add-hook 'kill-emacs-query-functions #'pith-compose--may-exit)
(add-hook 'kill-emacs-hook #'pith-compose--save-all)

(defun pith-compose-send ()
  "Send the comment."
  (interactive)
  (unless pith-compose--submitted
    (let* ((draft (plist-put pith-compose--draft :body (pith-compose--text)))
           (empty (string-empty-p (plist-get draft :body)))
           ;; saved before the buffer goes, so a refusal finds the text to offer again
           (saved (or empty (pith-draft-save draft)))
           (on-submit pith-compose--on-submit)
           (buffer (current-buffer)))
      (when (timerp pith-compose--save-timer) (cancel-timer pith-compose--save-timer))
      (if (not saved)
          (message "pith: not sent, since your draft couldn't be saved; the text stays here")
        (setq pith-compose--submitted t)
        (quit-window t (get-buffer-window buffer))
        (when (buffer-live-p buffer) (kill-buffer buffer))
        (if empty
            (progn (pith-draft-remove draft) (pith-draft-release draft))
          (pith-draft-sent saved)
          (funcall on-submit saved))))))

(defun pith-compose-keep ()
  "Close the buffer, keeping what you wrote as a draft."
  (interactive)
  ;; the window goes only with the buffer, which waits for its text to be saved
  (when (pith-compose--may-kill)
    (quit-window t (get-buffer-window (current-buffer)))))

(defun pith-compose--open-buffer (draft title on-submit)
  "Open a compose buffer on DRAFT, which must be claimed."
  (let ((buffer (generate-new-buffer "*pith comment*")))
    (with-current-buffer buffer
      (pith-compose-mode)
      (insert (plist-get draft :body))
      (setq pith-compose--draft draft
            pith-compose--on-submit on-submit)
      (setq header-line-format
            (substitute-command-keys
             (format "%s · \\<pith-compose-mode-map>\\[pith-compose-send] sends it, \\[pith-compose-keep] keeps a draft"
                     title))))
    (select-window
     (display-buffer buffer `((display-buffer-reuse-window display-buffer-at-bottom)
                              (window-height . ,pith-compose-height))))
    buffer))

(defvar pith-compose-choose-function
  (lambda (prompt choices)
    (let ((names (mapcar #'car choices)))
      (cdr (assoc (completing-read prompt names nil t nil nil (car names)) choices))))
  "Asks which of CHOICES, an alist of (NAME . VALUE), to take; returns its VALUE.")

(cl-defun pith-compose-open (&key path kind re span quote title on-submit)
  "Open a compose buffer for a comment of KIND (\"comment\" or \"reply\") on PATH.
A reply names the comment it answers (RE) and may carry a SPAN and the QUOTE
it covers.  When drafts of the same kind are waiting, asks which to continue.
ON-SUBMIT gets the draft to send; its caller tells `pith-drafts' whether the
server wrote it."
  (let ((waiting (pith-drafts-matching path kind re)))
    (if (null waiting)
        (let ((draft (pith-draft-new path kind re span quote)))
          (pith-draft-claim draft)
          (pith-compose--open-buffer draft title on-submit))
      (let ((choice (funcall pith-compose-choose-function "Drafts waiting here: "
                             (cons (cons "A new comment" 'new)
                                   (mapcar (lambda (draft)
                                             (cons (format "Draft: %s"
                                                           (car (split-string (plist-get draft :body) "\n")))
                                                   draft))
                                           waiting)))))
        (when choice
          (let ((draft nil))
            (if (eq choice 'new)
                (progn (setq draft (pith-draft-new path kind re span quote))
                       (pith-draft-claim draft))
              (pcase-let ((`(,saved ,why) (pith-draft-claim-saved choice)))
                (if saved (setq draft saved) (message "pith: %s" why))))
            (when draft
              ;; a new selection replaces the draft's; without one it keeps its own,
              ;; which is checked against its parent's text when it is sent
              (when span
                (setq draft (plist-put (plist-put draft :span span) :quote quote)))
              (pith-compose--open-buffer draft title on-submit))))))))

(provide 'pith-compose)
;;; pith-compose.el ends here
