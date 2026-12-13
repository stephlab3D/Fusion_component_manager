"""Maillage neutre échangé entre les processus de conversion et l'interface."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

DEFAULT_COLOR = (168, 178, 190)


@dataclass
class MeshData:
    vertices: np.ndarray                     # (N, 3) float32, en mm
    triangles: np.ndarray                    # (M, 3) int32
    colors: np.ndarray                       # (M, 3) uint8, une couleur par triangle
    edge_points: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float32))
    edge_offsets: np.ndarray = field(default_factory=lambda: np.zeros(1, np.int32))
    info: dict = field(default_factory=dict)

    @property
    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        used = self.vertices[np.unique(self.triangles)]
        return used.min(axis=0), used.max(axis=0)

    @property
    def size(self) -> tuple[float, float, float]:
        lo, hi = self.bounds
        return tuple(float(v) for v in hi - lo)

    def save(self, path: Path) -> None:
        """Écriture atomique : un fichier partiel n'est jamais visible dans le cache."""
        tmp = path.with_suffix(".tmp.npz")
        np.savez(tmp, v=self.vertices, t=self.triangles, c=self.colors,
                 ep=self.edge_points, eo=self.edge_offsets)
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> "MeshData":
        with np.load(path) as z:
            return cls(z["v"], z["t"], z["c"], z["ep"], z["eo"])


def uniform_colors(count: int, color=DEFAULT_COLOR) -> np.ndarray:
    return np.tile(np.array(color, np.uint8), (count, 1))
