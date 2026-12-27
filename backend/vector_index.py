"""
In-memory semantic index: every shoe embedding in one normalized numpy matrix.

Loaded from Mongo once per process and refreshed every REFRESH_SECONDS, so a
search is one matrix-vector product instead of pulling ~2k documents with
384-float arrays from Atlas on every request (~3 MB of RAM as float32).
"""
import threading
import time
from typing import Optional

import numpy as np

REFRESH_SECONDS = 15 * 60


class VectorIndex:
    def __init__(self, refresh_seconds: int = REFRESH_SECONDS):
        self._refresh_seconds = refresh_seconds
        self._lock = threading.Lock()
        self._models: list = []
        self._matrix: Optional[np.ndarray] = None
        self._loaded_at = 0.0

    def _is_stale(self) -> bool:
        return self._matrix is None or time.monotonic() - self._loaded_at > self._refresh_seconds

    def _load(self, collection) -> None:
        models, vectors = [], []
        for doc in collection.find({"embeddings": {"$exists": True}}, {"_id": 0, "model": 1, "embeddings": 1}):
            vector = doc.get("embeddings")
            if doc.get("model") and vector:
                models.append(doc["model"])
                vectors.append(vector)
        matrix = None
        if vectors:
            matrix = np.asarray(vectors, dtype=np.float32)
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            matrix = matrix / norms
        self._models, self._matrix, self._loaded_at = models, matrix, time.monotonic()

    def ensure_loaded(self, collection) -> None:
        if not self._is_stale():
            return
        with self._lock:
            if self._is_stale():
                self._load(collection)

    def invalidate(self) -> None:
        with self._lock:
            self._matrix, self._models, self._loaded_at = None, [], 0.0

    def vector_for(self, collection, model: str) -> Optional[np.ndarray]:
        self.ensure_loaded(collection)
        try:
            return self._matrix[self._models.index(model)]
        except (ValueError, TypeError):
            return None

    def search(self, collection, query_vector, k: int, exclude: Optional[set] = None) -> list:
        """Models of the k most similar shoes, best first. Empty when no index."""
        self.ensure_loaded(collection)
        if self._matrix is None or query_vector is None:
            return []
        query = np.asarray(query_vector, dtype=np.float32)
        norm = np.linalg.norm(query)
        if norm == 0 or query.shape[0] != self._matrix.shape[1]:
            return []
        scores = self._matrix @ (query / norm)
        exclude = exclude or set()
        ranked = np.argsort(-scores)
        return [self._models[i] for i in ranked if self._models[i] not in exclude][:k]


shoe_index = VectorIndex()
