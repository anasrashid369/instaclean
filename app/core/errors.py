"""Application exception hierarchy."""


class InstaCleanError(Exception):
    """Base class for expected, user-presentable errors."""


class ExportImportError(InstaCleanError):
    """The selected Instagram export could not be imported."""


class ProtectedAccountError(InstaCleanError):
    """An operation was refused because the account is on the protected whitelist."""


class InvalidTransitionError(InstaCleanError):
    """A review action is not valid for the account's current review state."""


class NotFoundError(InstaCleanError):
    pass


class DatabaseVersionError(InstaCleanError):
    """The database was created by a newer, incompatible InstaClean version."""


class BrowserUnavailableError(InstaCleanError):
    """No usable browser could be launched through Playwright."""
