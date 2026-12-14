# Patch

#### Fixed

- **A message sent from a phone no longer reappears in the box after switching away.** A keyboard still holding a dictated or half-typed message when it was sent can put it back once the page loses focus, and the stand saved that as a draft. The stand now ends the keyboard's input before clearing the box on send.
- **A send the stand never heard back about comes back to the box only if it didn't arrive.** Its text returns only when the next read of the conversation lacks it, and leaves the box again if the conversation records it later and the box is untouched.
