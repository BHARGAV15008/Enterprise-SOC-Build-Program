"""aiops.anomaly.model_store — Per-metric model persistence.

Stores trained Isolation Forest models in Redis (for fast access) with
a disk fallback (joblib serialization). Each metric gets its own model
keyed by (device_id, metric_name).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

import joblib


@dataclass
class ModelStore:
    """Per-metric model store.

    Models are cached in memory (dict) for sub-millisecond access.
    On first use, they're loaded from disk (joblib files).
    On retrain, they're saved to both disk + memory.

    Usage:
        store = ModelStore(model_dir="/var/lib/soc/models")
        model = store.get(device_id="sw1", metric_name="interface.eth0.in.bytes")
        store.save(device_id="sw1", metric_name="interface.eth0.in.bytes", model=model)
    """
    model_dir: str = "/tmp/soc-models"
    _cache: dict[str, Any] = field(default_factory=dict, repr=False)

    def _key(self, device_id: str, metric_name: str) -> str:
        return f"{device_id}:{metric_name}"

    def _path(self, device_id: str, metric_name: str) -> str:
        key = hashlib.sha256(self._key(device_id, metric_name).encode()).hexdigest()[:16]
        from pathlib import Path
        Path(self.model_dir).mkdir(parents=True, exist_ok=True)
        return f"{self.model_dir}/{key}.joblib"

    def get(self, device_id: str, metric_name: str) -> Any | None:
        """Get a cached or persisted model. Returns None if not found."""
        key = self._key(device_id, metric_name)
        if key in self._cache:
            return self._cache[key]
        # Try loading from disk
        from pathlib import Path
        path = self._path(device_id, metric_name)
        if Path(path).exists():
            try:
                model = joblib.load(path)
                self._cache[key] = model
                return model
            except Exception:
                return None
        return None

    def save(self, device_id: str, metric_name: str, model: Any) -> None:
        """Save a model to both memory cache and disk."""
        key = self._key(device_id, metric_name)
        self._cache[key] = model
        path = self._path(device_id, metric_name)
        try:
            joblib.dump(model, path, compress=3)
        except Exception:
            pass  # disk write failure is non-fatal; memory cache still works

    def has(self, device_id: str, metric_name: str) -> bool:
        return self.get(device_id, metric_name) is not None

    def evict(self, device_id: str, metric_name: str) -> None:
        key = self._key(device_id, metric_name)
        self._cache.pop(key, None)
        from pathlib import Path
        path = self._path(device_id, metric_name)
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass

    def list_models(self) -> list[str]:
        """Return all cached model keys."""
        return list(self._cache.keys())

    def clear(self) -> None:
        self._cache.clear()
