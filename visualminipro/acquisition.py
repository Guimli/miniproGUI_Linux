"""Adquisiciones de solo lectura con custodia local de los flujos originales."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event
from typing import Callable

from .i18n import _
from .minipro.api import MiniproAPI, ProgrammerInfo, ReadOptions
from .minipro.invoker import MiniproInvoker, find_minipro, programmer_access
from .minipro.processors import ProgrammerInfoProcessor, VisualMiniproInfoProcessor


@dataclass
class Acquisition:
    folder: Path
    paths: list[Path] = field(default_factory=list)
    state: str = "complete"
    error: str = ""
    metadata: dict = field(default_factory=dict)


def _resources(infoic: Path, algorithms: Path | None) -> list[tuple[int, ...]]:
    """Compara identidad, tamaño y tiempos de modificación, sin usar atime."""
    executable = find_minipro()
    paths = [Path(executable)] if executable else []
    stats = (path.stat() for path in [*paths, infoic, algorithms] if path)
    return [(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in stats]


def acquire(
    folder: Path, count: int, device: str, programmer: ProgrammerInfo,
    infoic: Path, algorithms: Path | None, expected: int | None,
    cancel: Event, progress: Callable[[int, int], None],
) -> Acquisition:
    """Guarda cada lectura antes de la siguiente. La parada espera al hijo activo.

    Configuración inválida o directorio inaccesible lanzan una excepción. Tras
    crear la sesión se devuelven también los resultados incompletos.
    """
    if type(count) is not int or not 2 <= count <= 10 or not device or device.startswith("-"):
        raise ValueError(_("Select a chip and request 2 to 10 readings."))
    if expected is not None and expected <= 0:
        raise ValueError(_("Invalid expected size"))
    result = Acquisition(Path(tempfile.mkdtemp(prefix="capture-", dir=folder)))
    result.metadata = {
        "requested": count, "device": device, "programmer": programmer.model.value,
        "firmware": programmer.firmware_version, "expected_bytes": expected,
        "algorithms": algorithms is not None, "readings": [],
    }
    ordinal = 1
    try:
        with programmer_access(exclusive=True):
            if programmer.model.is_algo_based and algorithms is None:
                raise RuntimeError(_("Programming algorithms are not installed"))
            resources = _resources(infoic, algorithms)
            if expected and shutil.disk_usage(result.folder).free < count * expected:
                raise RuntimeError(_("Insufficient disk space for all readings"))
            for ordinal in range(1, count + 1):
                if cancel.is_set():
                    break
                progress(ordinal, 0)
                if cancel.is_set():
                    break
                status = MiniproInvoker.invoke(["--version"])
                current = ProgrammerInfoProcessor.run(status)
                if status.exit_code:
                    raise RuntimeError(_("Programmer detection failed"))
                if ordinal == 1:
                    details = VisualMiniproInfoProcessor.run(status).details
                    result.metadata["minipro"] = next(
                        (pair.value for pair in details if pair.key == "minipro version"), None
                    )
                if (current.model, current.firmware_version, current.device_code, current.serial_number) != (
                    programmer.model, programmer.firmware_version, programmer.device_code, programmer.serial_number
                ):
                    raise RuntimeError(_("The connected programmer has changed."))
                if resources != _resources(infoic, algorithms):
                    raise RuntimeError(_("The executable or a database has changed."))
                if cancel.is_set():
                    break

                partial = result.folder / f"read-{ordinal:02d}.part"
                final = partial.with_suffix(".bin")
                digest = hashlib.sha256()
                last_percent = 0

                def update(event):
                    nonlocal last_percent
                    if last_percent < event.percentage <= 100:
                        last_percent = event.percentage
                        progress(ordinal, last_percent)

                with partial.open("xb") as stream:
                    os.fchmod(stream.fileno(), 0o600)

                    def write(chunk: bytes) -> None:
                        stream.write(chunk)
                        digest.update(chunk)

                    MiniproAPI.read(device, algorithms, ReadOptions(), infoic, update, output=write)
                    size = stream.tell()
                    if not size or (expected is not None and size != expected):
                        raise RuntimeError(_("Invalid reading length: {size} bytes").format(size=size))
                    stream.flush()
                    os.fsync(stream.fileno())

                if resources != _resources(infoic, algorithms):
                    raise RuntimeError(_("The executable or a database has changed."))
                # link publica sin sustituir un destino preexistente.
                os.link(partial, final)
                partial.unlink()
                result.paths.append(final)
                result.metadata["readings"].append({
                    "ordinal": ordinal, "size": size, "sha256": digest.hexdigest(),
                })
                directory = os.open(result.folder, os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            if cancel.is_set():
                result.state = "cancelled"
    except Exception as exc:
        result.state = "failed"
        result.error = _("Reading {number}: {reason}").format(number=ordinal, reason=exc)
        result.metadata.update(error=type(exc).__name__, failed_at=ordinal)
    result.metadata.update(state=result.state, completed=len(result.paths))
    return result
