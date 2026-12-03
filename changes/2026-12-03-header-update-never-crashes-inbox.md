# Patch

#### Fixed

- **The inbox no longer exits when its header's grove name or usage pace updates at the wrong moment.** The grove name's background refresh looked up the header from its own thread, and could miss it while the inbox was redrawing; either update could also arrive while the header's title wasn't in place. Both now update the header only from the inbox's own thread, and only when it is there.
