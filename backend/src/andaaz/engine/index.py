"""Search frames by meaning. Exact search: 1,200 vectors fit in memory and need no service."""
from io import BytesIO

import numpy as np

EVERY_S = 1.0


class FrameIndex:
    def __init__(self, times: list[float], vectors):
        self.times = list(times)
        v = np.asarray(vectors, dtype=np.float32)
        v = v.reshape(len(self.times), -1) if self.times else np.zeros((0, 1), np.float32)
        self.vectors = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9) if len(v) else v

    def search(self, vector: list[float], k: int = 6, apart: float = 3.0) -> list[tuple[float, float]]:
        """The best (time, score) pairs, at least `apart` seconds from each other."""
        if not self.times:
            return []
        q = np.asarray(vector, dtype=np.float32)
        scores = self.vectors @ (q / (np.linalg.norm(q) + 1e-9))
        out: list[tuple[float, float]] = []
        for n in np.argsort(-scores, kind="stable"):
            if len(out) == k:
                break
            if all(abs(self.times[n] - t) >= apart for t, _ in out):
                out.append((self.times[n], float(scores[n])))
        return out

    def dump(self) -> bytes:
        f = BytesIO()
        np.savez_compressed(f, times=np.asarray(self.times), vectors=self.vectors.astype(np.float16))
        return f.getvalue()

    @classmethod
    def load(cls, data: bytes) -> "FrameIndex":
        with np.load(BytesIO(data), allow_pickle=False) as z:
            return cls(z["times"].tolist(), z["vectors"])
