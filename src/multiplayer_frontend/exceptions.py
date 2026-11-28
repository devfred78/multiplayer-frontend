"""Custom exceptions for the multiplayer-frontend application.

All the exceptions raised by the frontend are grouped in this module in order
to keep their maintenance simple. The set is deliberately small: every error
condition of the frontend falls into one of three categories, namely a broken
local configuration, a failed exchange with the multiplayer server, or a
generic frontend failure.
"""


class FrontendError(Exception):
    """Base class for every exception raised by multiplayer-frontend."""


class ConfigurationError(FrontendError):
    """Raised when the local frontend configuration cannot be used.

    This covers a `frontend.json` file that cannot be read, parsed or written,
    as well as a language catalogue that cannot be loaded.
    """


class AvatarGenerationError(FrontendError):
    """Raised when avatar generation, validation or manifest building fails."""


class AvatarUploadError(FrontendError):
    """Raised when an image uploaded as a user avatar cannot be used.

    Attributes:
        reason_key (str): The key of the localised message explaining the
            failure, looked up in the translation catalogues by the interface.
    """

    def __init__(self, message: str, reason_key: str = "account.upload_failed"):
        """Initializes the exception.

        Args:
            message (str): The explanatory message, in English.
            reason_key (str): The key of the localised message to display.
                Defaults to `"account.upload_failed"`.
        """
        super().__init__(message)
        self.reason_key: str = reason_key


class ServerCommunicationError(FrontendError):
    """Raised when an exchange with the multiplayer server fails.

    This covers connection failures, refused requests and responses reported
    as unsuccessful by the server. When the server provides one, the protocol
    error code is available through the `error_code` attribute.

    Attributes:
        error_code (str | None): The protocol error code returned by the
            server, or `None` when the failure happened before any response
            could be read.
    """

    def __init__(self, message: str, error_code: str | None = None):
        """Initializes the exception.

        Args:
            message (str): The explanatory message, in English.
            error_code (str | None): The protocol error code returned by the
                server, when available. Defaults to `None`.
        """
        super().__init__(message)
        self.error_code: str | None = error_code
