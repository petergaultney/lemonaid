# Patch

#### Fixed

- **`lemonaid watch --self` counts a reply signed with the bare Brief-ID name as the lemon's own.** On a doc in the brief's Docs table or a PR row's Review cell it used to count only the lemon's role signatures, such as `IndexElf (Author)`, so a lemon that signed `IndexElf` was woken on its own reply; the `watch-doc` skill now says to sign with `lemonaid watch doc --signature <doc>` when a brief is attached (run `lemonaid skills install` to get it).
