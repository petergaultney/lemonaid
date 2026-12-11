# Minor

#### Changed

- **PO box owner folders sit directly in the shared folder.** A box is now `<root>/<owner>/<Lemon-ID>/` instead of `<root>/lemons/<owner>/<Lemon-ID>/`. Each owner's lemonaid moves its own old boxes up automatically, and every lemonaid reads both layouts until all have moved; `lemons` and `requests` can no longer be an `owner`.
