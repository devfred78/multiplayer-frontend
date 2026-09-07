"""Tests of the exceptions of multiplayer-frontend."""

import pytest

from multiplayer_frontend.exceptions import (
    ConfigurationError,
    FrontendError,
    ServerCommunicationError,
)


def test_every_exception_derives_from_the_base_one() -> None:
    """Every exception of the frontend derives from `FrontendError`."""
    assert issubclass(ConfigurationError, FrontendError)
    assert issubclass(ServerCommunicationError, FrontendError)


def test_the_base_exception_derives_from_exception() -> None:
    """The base exception derives from `Exception`, not `BaseException`."""
    assert FrontendError.__mro__[1] is Exception


def test_server_error_keeps_its_message_and_code() -> None:
    """A communication error exposes its message and its protocol code."""
    error = ServerCommunicationError("Invalid group password.", "INVALID_GROUP_PASSWORD")

    assert str(error) == "Invalid group password."
    assert error.error_code == "INVALID_GROUP_PASSWORD"


def test_server_error_without_code() -> None:
    """The protocol code of a communication error is optional."""
    error = ServerCommunicationError("The connection was closed.")

    assert error.error_code is None


def test_exceptions_can_be_chained() -> None:
    """An exception of the frontend keeps the exception that caused it."""
    cause = OSError("Permission denied")

    with pytest.raises(ConfigurationError) as raised:
        try:
            raise cause
        except OSError as exc:
            raise ConfigurationError("Cannot write 'frontend.json'.") from exc

    assert raised.value.__cause__ is cause


def test_exceptions_are_catchable_as_frontend_errors() -> None:
    """Both exceptions can be caught through their base class."""
    for exception in (
        ConfigurationError("broken configuration"),
        ServerCommunicationError("refused request"),
    ):
        with pytest.raises(FrontendError):
            raise exception
