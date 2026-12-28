"""Editable experiment. Cache topology and stable row encodings independently."""

from dispatch.engine import Stream


class Candidate(Stream):
    def __init__(
        self,
        *args,
        cache_paths=True,
        cache_bytes=True,
        invalidate_factory=True,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.cache_paths = cache_paths
        self.cache_bytes = cache_bytes
        self.invalidate_factory = invalidate_factory
        self._paths = None
        self._bytes = {}

    def apply(self, event):
        change = super().apply(event)
        if change == "updated":
            if event.source == "ERP" or (
                event.source == "MES" and self.invalidate_factory
            ):
                self._paths = None
            self._bytes.pop((event.source, event.key), None)
        return change

    def paths(self):
        if not self.cache_paths:
            return super().paths()
        if self._paths is None:
            self._paths = tuple(tuple(p) for p in super().paths())
        return [list(p) for p in self._paths]

    def encoded(self, key):
        if not self.cache_bytes:
            return super().encoded(key)
        if key not in self._bytes:
            self._bytes[key] = super().encoded(key)
        return self._bytes[key]
