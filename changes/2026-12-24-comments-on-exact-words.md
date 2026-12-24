# Patch

#### Fixed

- **A comment on a vault note in the stand marks the words you selected.** One comment on a code block used to shift the marks of every comment below it. To mark part of a code block rather than all of it, the document plugin has to say which part, as marj will from the release that keeps a comment's `quote`.
- **The stand no longer refuses a comment on text that is still in the note.** It refused common words, words beside another comment, selections across paragraphs, and any comment on a note that changed while you read or wrote; now the comment follows its passage to where it is in the note.
- **A comment on a brief in the stand can be on code, and goes in after the brief changed.** Words in a code block or inline code were refused, and so was any comment on a brief that changed while you wrote.
- **A question the brief shows from a linked note can be commented on.** The comment goes into that note, and the note's own comments on the question show in the brief. Before, it was refused, as was one on a bullet with a checkbox.
