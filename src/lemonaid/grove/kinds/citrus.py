"""The lemon tree, which a grove grows unless told otherwise."""

from .kind import Fruit, Kind

CITRUS = Kind(
    name="citrus",
    leaf=("#2b5230", "#3d7039", "#548f45", "#79b25a"),
    lead_leaf=("#33602f", "#4a8540", "#66a850", "#93cc68"),
    bark=("#8a6239", "#5a3c24"),
    fruit=Fruit(
        glyphs=(("●", "∘"),),
        sprites=(
            (".hff.", "hfffs", ".sss."),
            (".hff.", "hffff", "ffffs", ".sss."),
            (".hfff.", "hfffff", "ffffss", ".ssss."),
            (".hff..", "hfffff", "ffffss", ".sss.."),  # tapering to one end
        ),
    ),
)
