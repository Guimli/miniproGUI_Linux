"""Process invocation layer.

Port of MiniproUI/Utilities/ProcessInvoker.swift and
MiniproUI/Minipro/MiniproInvoker.swift (Visual Minipro 1.5.8).

Linux differences from the macOS original:
  * The macOS app ships `minipro` inside its bundle and resolves it via
    Bundle.main.path(forAuxiliaryExecutable:). Here it is a system tool, so we
    look it up on PATH (with the usual /usr/local/bin fallback).
  * Swift structured concurrency (async/await + DispatchQueue) is replaced by a
    plain blocking call that GUI code runs on a worker thread; progress is
    marshalled back to the GTK main loop by the caller.
"""

from __future__ import annotations

import logging
import os
import selectors
import shutil
import subprocess
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

from ..i18n import _
from .errors import ExecutableNotFound

logger = logging.getLogger("visualminipro.invoker")
libusb_logger = logging.getLogger("visualminipro.libusb")

ProgressCallback = Callable[[bytes], None]

# Candidate locations, in the order minipro's `make install` and the distro
# packages use. Searched after PATH.
_MINIPRO_FALLBACKS = (
    "/usr/local/bin/minipro",
    "/usr/bin/minipro",
)

# Printed by the C minipro on every --version, with or without a programmer
# attached. Other tools also named "minipro" exist (minipro-rs, for one) with
# incompatible option names and output, so a candidate has to prove it speaks
# the dialect the response processors parse before we commit to it.
_DIALECT_MARKER = "Supported programmers:"

# find_minipro() is called on every invocation; probing spawns a process, so
# the outcome is memoised until reset_minipro_cache() is called.
_resolution_lock = threading.Lock()
_resolved: Optional[tuple[Optional[str], tuple[str, ...]]] = None


@dataclass
class InvocationResult:
    exit_code: int
    std_out: bytes
    std_err: str

    @property
    def std_out_string(self) -> str:
        return self.std_out.decode("utf-8", errors="replace")

    def __repr__(self) -> str:
        return (
            f"exitCode: {self.exit_code}\n"
            f"stdOut: {len(self.std_out)} bytes\n"
            f"stdErr: {_shorten(self.std_err)}"
        )


def _shorten(string: str, max_length: int = 500) -> str:
    if len(string) <= max_length:
        return string
    half = max_length // 2
    return f"{string[:half]}...{string[-half:]}"


def _candidate_paths() -> list[str]:
    """Every executable named minipro on PATH, then the usual install spots."""
    candidates: list[str] = []
    seen: set[str] = set()

    directories = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d]
    for directory in directories + list(_MINIPRO_FALLBACKS):
        candidate = directory if directory.endswith("minipro") else os.path.join(
            directory, "minipro"
        )
        real = os.path.realpath(candidate)
        if real in seen:
            continue
        seen.add(real)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            candidates.append(candidate)
    return candidates


def _speaks_expected_dialect(path: str) -> bool:
    """True if `path --version` looks like the C minipro we parse."""
    try:
        completed = subprocess.run(
            [path, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.info("probe of %s failed: %s", path, exc)
        return False
    blob = (completed.stdout + completed.stderr).decode("utf-8", errors="replace")
    return _DIALECT_MARKER in blob


_access_lock = threading.Lock()
_session_owner = None
_active_calls = 0


@contextmanager
def programmer_access(*, exclusive: bool = False):
    """Impide que una serie y otras invocaciones USB se solapen en el proceso."""
    global _session_owner, _active_calls
    with _access_lock:
        if (exclusive and _active_calls) or _session_owner not in (None, threading.get_ident()):
            raise RuntimeError(_("Programmer busy"))
        if exclusive:
            _session_owner = threading.get_ident()
        _active_calls += 1
    try:
        yield
    finally:
        with _access_lock:
            _active_calls -= 1
            if exclusive:
                _session_owner = None


@programmer_access()
def _resolve() -> tuple[Optional[str], tuple[str, ...]]:
    """Pick the first compatible candidate; also report the ones rejected."""
    from ..utils.settings import settings  # deferred: avoids an import cycle

    override = settings.minipro_path
    if override:
        expanded = os.path.expanduser(override)
        if os.path.isfile(expanded) and os.access(expanded, os.X_OK):
            logger.info("using minipro override %s", expanded)
            return expanded, ()
        logger.warning("configured minipro path is not executable: %s", expanded)
        return None, ()

    incompatible: list[str] = []
    for candidate in _candidate_paths():
        if _speaks_expected_dialect(candidate):
            if incompatible:
                logger.warning(
                    "using %s; skipped incompatible: %s",
                    candidate,
                    ", ".join(incompatible),
                )
            return candidate, tuple(incompatible)
        logger.info("%s is not the expected minipro dialect", candidate)
        incompatible.append(candidate)
    return None, tuple(incompatible)


def find_minipro() -> Optional[str]:
    """Locate a usable minipro executable, or None if there is none.

    Prefers an explicitly configured path, otherwise the first binary on PATH
    that actually behaves like the C minipro.
    """
    global _resolved
    with _resolution_lock:
        if _resolved is None:
            _resolved = _resolve()
        return _resolved[0]


def incompatible_candidates() -> tuple[str, ...]:
    """Binaries named minipro that were found but rejected as incompatible."""
    global _resolved
    with _resolution_lock:
        if _resolved is None:
            _resolved = _resolve()
        return _resolved[1]


def reset_minipro_cache() -> None:
    """Forget the resolved binary so the next lookup probes again."""
    global _resolved
    with _resolution_lock:
        _resolved = None


class ProcessInvoker:
    """Runs a subprocess, capturing stdout as bytes and streaming stderr.

    stdout is kept binary because `minipro --read -` writes the chip contents
    there. stderr carries all human-readable output *and* the progress
    indicators, so it is read incrementally and handed to `on_progress`.
    """

    @staticmethod
    def invoke(
        executable: str,
        arguments: Sequence[str],
        stdin_data: Optional[bytes] = None,
        cwd: Optional[str] = None,
        on_progress: Optional[ProgressCallback] = None,
        env: Optional[dict] = None,
        output: Optional[Callable[[bytes], None]] = None,
    ) -> InvocationResult:
        logger.info("invoking %s with arguments: %s", os.path.basename(executable), list(arguments))

        with selectors.DefaultSelector() as selector, subprocess.Popen(
            [executable, *arguments],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            env=env,
        ) as process:
            stdout_chunks: list[bytes] = []
            stderr_chunks: list[bytes] = []

            def write_stdin() -> None:
                try:
                    if stdin_data:
                        process.stdin.write(stdin_data)
                    process.stdin.close()
                except (BrokenPipeError, OSError):
                    pass

            # minipro can block writing to stdout while we are still feeding stdin
            # (large --write payloads), so stdin runs on its own thread.
            stdin_thread = threading.Thread(target=write_stdin, daemon=True)
            stdin_thread.start()

            selector.register(process.stdout, selectors.EVENT_READ, "stdout")
            selector.register(process.stderr, selectors.EVENT_READ, "stderr")
            open_streams = 2
            stream_error = None
            diagnostic_size = 0

            while open_streams > 0:
                for key, _events in selector.select():
                    stream = key.fileobj
                    chunk = os.read(stream.fileno(), 65536)
                    if not chunk:
                        selector.unregister(stream)
                        open_streams -= 1
                        continue
                    # Drenar ambos canales hasta que termine el hijo incluso si falla el disco.
                    if stream_error is not None:
                        continue
                    try:
                        if key.data == "stdout":
                            (output or stdout_chunks.append)(chunk)
                        else:
                            diagnostic_size += len(chunk)
                            if output is not None and diagnostic_size > 4 * 1024 * 1024:
                                raise RuntimeError(_("Excessive programmer diagnostics"))
                            stderr_chunks.append(chunk)
                            if on_progress is not None:
                                on_progress(chunk)
                    except Exception as exc:
                        stream_error = exc

            stdin_thread.join(timeout=5)

        if stream_error is not None:
            raise stream_error
        result = InvocationResult(
            exit_code=process.returncode,
            std_out=b"".join(stdout_chunks),
            std_err=b"".join(stderr_chunks).decode("utf-8", errors="replace"),
        )
        logger.info("invocation completed, exit code %d", result.exit_code)
        return result


class MiniproInvoker:
    LIBUSB_HEADER = "[timestamp] [threadID] facility level [function call] <message>"
    LIBUSB_SEPARATOR = "-" * 80

    @staticmethod
    @programmer_access()
    def invoke(
        arguments: Sequence[str],
        stdin_data: Optional[bytes] = None,
        on_progress: Optional[ProgressCallback] = None,
        output: Optional[Callable[[bytes], None]] = None,
    ) -> InvocationResult:
        executable = find_minipro()
        if executable is None:
            logger.error("minipro executable not found")
            raise ExecutableNotFound(os.environ.get("PATH", ""))

        result = ProcessInvoker.invoke(
            executable=executable,
            arguments=arguments,
            stdin_data=stdin_data,
            on_progress=on_progress,
            env=os.environ.copy(),
            output=output,
        )
        return MiniproInvoker.filter_libusb_lines(result)

    @staticmethod
    def filter_libusb_lines(result: InvocationResult) -> InvocationResult:
        """Route libusb debug chatter to the log so it never reaches the parsers."""
        normal_lines: list[str] = []
        for line in result.std_err.split("\n"):
            if "] libusb: " in line:
                libusb_logger.info("%s", line)
            elif line == MiniproInvoker.LIBUSB_HEADER or line == MiniproInvoker.LIBUSB_SEPARATOR:
                pass  # libusb preamble - discard
            else:
                normal_lines.append(line)
        return InvocationResult(
            exit_code=result.exit_code,
            std_out=result.std_out,
            std_err="\n".join(normal_lines),
        )
