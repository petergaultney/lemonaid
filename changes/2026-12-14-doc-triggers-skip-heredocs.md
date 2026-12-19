# Patch

#### Fixed

- **A doc's `command` trigger no longer fires on the body of a quoted heredoc.** A script piped in with `python3 - <<'EOF'` counted each of its lines as a command, so a trigger could deliver a doc the lemon didn't need, or refuse a call because of words the script only mentioned. lemonaid now skips such a body when it is sure of it, and otherwise searches every line as before; an unquoted `<<EOF` body is searched as before, since Bash runs its substitutions.
