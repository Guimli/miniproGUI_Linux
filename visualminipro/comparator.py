"""Comparación binaria por posición, independiente de GTK y del programador."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import zlib
from bisect import bisect_right
from contextlib import ExitStack
from pathlib import Path
from threading import Event
from typing import Callable, Iterator

from .i18n import _

_CHUNK = 65536
_NONZERO = bytes([0] + [1] * 255)


def _check(cancel: Event) -> None:
    if cancel.is_set():
        raise InterruptedError(_("Comparison cancelled"))


def _identity(info: os.stat_result) -> tuple:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class Source:
    """Descriptor estable. pread permite refrescar la vista sin mover el cursor."""

    def __init__(self, path: Path, stack: ExitStack):
        self.path = path
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError(_("Select a regular binary file"))
        self._fd = fd
        self._identity = _identity(info)
        self.size = info.st_size
        self.sha256 = ""
        self._fingerprints = []

    def validate(self) -> None:
        if _identity(self.path.stat()) != self._identity:
            raise OSError(_("Source changed. Compare again."))

    def _chunk(self, offset: int) -> bytes:
        self.validate()
        data = os.pread(self._fd, _CHUNK, offset)
        if len(data) != min(_CHUNK, max(self.size - offset, 0)):
            raise OSError(_("Source changed. Compare again."))
        # Incluso dos escrituras del mismo tamaño pueden compartir mtime y ctime.
        if data:
            fingerprint = hashlib.sha256(data).digest()
            if not self.sha256:
                self._fingerprints.append(fingerprint)
            elif self._fingerprints[offset // _CHUNK] != fingerprint:
                raise OSError(_("Source changed. Compare again."))
        return data

    def read(self, offset: int, length: int) -> bytes:
        """Verifica los fragmentos que abarcan la ventana solicitada."""
        self.validate()
        start = offset - offset % _CHUNK
        data = b"".join(self._chunk(pos) for pos in
                        range(start, min(offset + length, self.size), _CHUNK))
        return data[offset - start:offset - start + length]


def _mask(left: bytes, right: bytes) -> bytes:
    """Un marcador por posición, incluida la cola ausente de un lado."""
    if left == right:
        return bytes(len(left))
    xor = int.from_bytes(left, "little") ^ int.from_bytes(right, "little")
    common = min(len(left), len(right))
    return (xor.to_bytes(max(len(left), len(right)), "little")[:common].translate(_NONZERO)
            + b"\x01" * abs(len(left) - len(right)))


class Diff:
    """Índice acumulativo en RAM y máscaras comprimidas en disco por fragmento."""

    def __init__(self):
        self._file = tempfile.TemporaryFile()
        self._counts = [0]
        self._starts = [0]
        self._positions = []
        self._previous = 0

    @property
    def count(self) -> int:
        return self._counts[-1]

    @property
    def blocks(self) -> int:
        return self._starts[-1]

    def _append(self, mask: bytes) -> None:
        data = zlib.compress(mask, 1)
        self._positions.append((self._file.tell(), len(data), self._previous))
        self._file.write(data)
        self._counts.append(self.count + mask.count(1))
        self._starts.append(self.blocks + mask.count(b"\x00\x01")
                            + int(mask.startswith(b"\x01") and not self._previous))
        self._previous = mask[-1] if mask else 0

    def _load(self, part: int) -> bytes:
        position, length, _previous = self._positions[part]
        self._file.flush()
        return zlib.decompress(os.pread(self._file.fileno(), length, position))

    def offset(self, index: int, block: bool = False) -> int:
        """Posición del byte diferente o del inicio de bloque, ordinal desde cero."""
        counts = self._starts if block else self._counts
        if not 0 <= index < counts[-1]:
            raise IndexError(index)
        part = bisect_right(counts, index) - 1
        mask = self._load(part)
        if block:
            previous = self._positions[part][2]
            mask = (bytes([previous]) + mask).replace(b"\x00\x01", b"\x00\x02")[1:]
        marker = 2 if block else 1
        target = index - counts[part]
        lo, hi = 0, len(mask)
        while lo < hi:
            mid = (lo + hi) // 2
            if mask.count(marker, 0, mid + 1) <= target:
                lo = mid + 1
            else:
                hi = mid
        return part * _CHUNK + lo

    def _ranges(self, cancel: Event) -> Iterator[tuple[int, int]]:
        start = None
        end = -1
        for part in range(len(self._positions)):
            _check(cancel)
            base = part * _CHUNK
            for match in re.finditer(b"\x01+", self._load(part)):
                if start is None or base + match.start() != end + 1:
                    if start is not None:
                        yield start, end
                    start = base + match.start()
                end = base + match.end() - 1
        if start is not None:
            yield start, end

    def close(self) -> None:
        self._file.close()


class Result:
    """Propietario de fuentes e índices. Cerrar una vez terminadas las tareas."""

    def __init__(self, stack: ExitStack, sources: list[Source]):
        self._stack = stack
        self.sources = sources
        self.pairs = []
        self.variable_count = 0
        self.hash_conflict = False
        self._extra = ExitStack()
        stack.callback(self._extra.close)
        for source in sources[1:]:
            diff = Diff()
            stack.callback(diff.close)
            self.pairs.append(diff)

    def close(self) -> None:
        self._stack.close()

    def pair(self, i: int, j: int, cancel: Event) -> Diff:
        """Devuelve un índice prestado hasta la siguiente selección o cierre."""
        _check(cancel)
        i, j = sorted((i, j))
        if not 0 <= i < j < len(self.sources):
            raise IndexError((i, j))
        a, b = self.sources[i], self.sources[j]
        a.validate()
        b.validate()
        self._extra.close()
        if i == 0:
            return self.pairs[j - 1]
        diff = Diff()
        self._extra.callback(diff.close)
        for pos in range(0, max(a.size, b.size), _CHUNK):
            _check(cancel)
            diff._append(_mask(a.read(pos, _CHUNK), b.read(pos, _CHUNK)))
        a.validate()
        b.validate()
        return diff

    def export(self, path: Path, metadata: dict, cancel: Event,
               selected: tuple[int, int, Diff] | None = None) -> None:
        """Publica JSON completo con enlace exclusivo tras revalidar cada fuente."""
        _check(cancel)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as out:
            if self.hash_conflict:
                verdict = "hash_conflict"
            elif len(self.sources) < 2 or metadata.get("state", "complete") != "complete":
                verdict = "incomplete"
            elif not any(source.size for source in self.sources):
                verdict = "empty"
            else:
                verdict = "different" if self.variable_count else "equal"
            header = {
                "verdict": verdict,
                "schema_version": 1,
                "hash_conflict": self.hash_conflict,
                "session": metadata,
                "reference": 1 if self.sources else None,
                "sources": [dict(ordinal=i, name=s.path.name, size=s.size, sha256=s.sha256)
                            for i, s in enumerate(self.sources, 1)],
                "variable_count": self.variable_count,
            }
            out.write(json.dumps(header, sort_keys=True)[:-1] + ', "comparisons": [')
            comparisons = [(1, n, diff) for n, diff in enumerate(self.pairs, 2)]
            if selected and selected[0] != 0:
                i, j, diff = selected
                comparisons.append((i + 1, j + 1, diff))
            for reference, ordinal, diff in comparisons:
                if reference != 1 or ordinal > 2:
                    out.write(',')
                out.write('{"reference":%d,"ordinal":%d,"count":%d,"blocks":%d,"ranges_inclusive":['
                          % (reference, ordinal, diff.count, diff.blocks))
                for n, (start, end) in enumerate(diff._ranges(cancel)):
                    out.write((", " if n else "") + "[%d,%d]" % (start, end))
                out.write(']}')
            out.write(']}\n')
            out.flush()
            os.fsync(out.fileno())
            for source in self.sources:
                for pos in range(0, source.size, _CHUNK):
                    _check(cancel)
                    source._chunk(pos)
            for source in self.sources:
                source.validate()
            _check(cancel)
            os.link(out.name, path)


def compare(paths: list[Path], cancel: Event, progress: Callable[[int], None]) -> Result:
    """Compara con la primera muestra y cuenta las posiciones variables únicas."""
    _check(cancel)
    if len(paths) > 10:
        raise ValueError(_("Select at most ten files"))
    stack = ExitStack()
    try:
        sources = [Source(path, stack) for path in paths]
        result = Result(stack, sources)
        hashes = [hashlib.sha256() for source in sources]
        size = max((s.size for s in sources), default=0)
        last = -1
        equal = {(i, j) for j in range(len(paths)) for i in range(j)}
        for pos in range(0, size, _CHUNK):
            _check(cancel)
            chunks = [s._chunk(pos) for s in sources]
            for digest, data in zip(hashes, chunks):
                digest.update(data)
            equal = {(i, j) for i, j in equal if chunks[i] == chunks[j]}
            union = 0
            for diff, data in zip(result.pairs, chunks[1:]):
                mask = _mask(chunks[0], data)
                diff._append(mask)
                union |= int.from_bytes(mask, "little")
            result.variable_count += union.to_bytes(_CHUNK, "little").count(1)
            pct = (pos + _CHUNK) * 100 // size
            if last < pct < 100:
                progress(pct)
                last = pct
        for source, digest in zip(sources, hashes):
            source.validate()
            source.sha256 = digest.hexdigest()
        result.hash_conflict = any(
            (sources[i].sha256 == sources[j].sha256) != ((i, j) in equal)
            for j in range(len(paths)) for i in range(j)
        )
        progress(100)
        _check(cancel)
        return result
    except BaseException:
        stack.close()
        raise
