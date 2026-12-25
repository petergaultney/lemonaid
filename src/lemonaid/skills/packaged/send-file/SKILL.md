---
name: send-file
description: Show your user a file, such as a screenshot or chart, on your page in lemonaid's stand. Use only when your user asks you to send or show them a file.
---

# Send your user a file

Use this only when your user asks you to send or show them a file. Not every user has the stand open, and one who doesn't will never see what you send. Otherwise give a file's path in your message.

Run `lemonaid send-file [--caption "<what it is>"] <file>...`. Each file is copied and shown in your conversation on the stand: an image as a picture, any other file as a link. Files over 20 MB are refused.

Say in your message what the file is, as you would for text. In Claude Code, `SendUserFile` shows the same way; use this command in any other harness.
