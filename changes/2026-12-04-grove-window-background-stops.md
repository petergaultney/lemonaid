# Patch

#### Fixed

- **The grove window no longer goes permanently still after a failed frame.** A failure while the background was drawn left the page painting into its off-screen canvas, so nothing on screen changed until the window restarted; the page now recovers on the next frame, and keeps its last font measurements when a display change makes them unreadable.
