"""
Piece model for Falliant.
"""

from dataclasses import dataclass

from .constants import PIECE_CELLS


@dataclass
class Piece:
    """A falling piece: a kind, a rotation state, and a board position."""

    kind: int  # index into PIECE_CELLS
    rotation: int  # rotation state 0-3
    x: int  # board column of the bounding box's left edge
    y: int  # board row of the bounding box's top edge

    def cells(self) -> list:
        """Absolute board coordinates of the piece's four cells."""
        return [
            (self.x + cx, self.y + cy)
            for cx, cy in PIECE_CELLS[self.kind][self.rotation]
        ]
