"""Typed errors raised by the response processors.

Port of MiniproUI/Minipro/ResponseProcessors/MiniproAPIError.swift (Visual Minipro 1.5.8).
"""


from ..i18n import _


class MiniproAPIError(Exception):
    """Base class mirroring the Swift MiniproAPIError enum."""

    def __str__(self) -> str:
        return self.description

    @property
    def description(self) -> str:
        return _("Unknown error")


class ProgrammerNotFound(MiniproAPIError):
    @property
    def description(self) -> str:
        return _("Programmer not found")


class ProgrammerInfoUnavailable(MiniproAPIError):
    @property
    def description(self) -> str:
        return _("Programmer info unavailable")


class DeviceNotFound(MiniproAPIError):
    def __init__(self, device_id: str):
        super().__init__(device_id)
        self.device_id = device_id

    @property
    def description(self) -> str:
        return _("Chip not found: {device_id}").format(device_id=self.device_id)


class ReadError(MiniproAPIError):
    def __init__(self, exit_code: int):
        super().__init__(exit_code)
        self.exit_code = exit_code

    @property
    def description(self) -> str:
        return _("Unknown read error. Exit code: {exit_code}").format(exit_code=self.exit_code)


class UnsupportedChip(MiniproAPIError):
    @property
    def description(self) -> str:
        return _("Unsupported chip")


class InvalidChip(MiniproAPIError):
    def __init__(self, expected: str, actual: str):
        super().__init__(expected, actual)
        self.expected = expected
        self.actual = actual

    @property
    def description(self) -> str:
        return _("Invalid Chip ID: expected {expected}, actual {actual}").format(expected=self.expected, actual=self.actual)


class UnknownError(MiniproAPIError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    @property
    def description(self) -> str:
        return _("Unknown error: {message}").format(message=self.message)


class IOErrorResult(MiniproAPIError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    @property
    def description(self) -> str:
        return _("IO error: {message}").format(message=self.message)


class ChipIdMismatch(MiniproAPIError):
    def __init__(self, expected: str, actual: str):
        super().__init__(expected, actual)
        self.expected = expected
        self.actual = actual

    @property
    def description(self) -> str:
        return _("Chip ID mismatch: expected {expected}, actual {actual}").format(expected=self.expected, actual=self.actual)


class FirmwareUpdateError(MiniproAPIError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    @property
    def description(self) -> str:
        return _("Firmware update error: {message}").format(message=self.message)


class IncorrectFileSize(MiniproAPIError):
    def __init__(self, expected: int, actual: int):
        super().__init__(expected, actual)
        self.expected = expected
        self.actual = actual

    @property
    def description(self) -> str:
        return _("Incorrect file size: expected {expected}, actual {actual}").format(expected=self.expected, actual=self.actual)


class VerificationFailed(MiniproAPIError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    @property
    def description(self) -> str:
        return self.message


class LogicICTestError(MiniproAPIError):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    @property
    def description(self) -> str:
        return self.message


class ExecutableNotFound(MiniproAPIError):
    """Linux-specific: the `minipro` CLI could not be located on PATH.

    Replaces the Swift InvocationError.executableNotFound, which resolved the
    binary from the macOS app bundle via Bundle.main.path(forAuxiliaryExecutable:).
    """

    def __init__(self, searched: str = ""):
        super().__init__(searched)
        self.searched = searched

    @property
    def description(self) -> str:
        base = (
            _("The 'minipro' command-line tool was not found.\n\n"
            "Install it with:\n"
            "  git clone https://gitlab.com/DavidGriffith/minipro.git\n"
            "  cd minipro && make && sudo make install")
        )
        if self.searched:
            return _("{base}\n\nSearched: {searched}").format(base=base, searched=self.searched)
        return base
