"""Application errors that map to HTTP responses."""

from __future__ import annotations


class DomainError(RuntimeError):
    """Expected, user-readable failure."""


class ValidationFailure(DomainError):
    """The submitted repository, revision or review is not usable."""


class NotFound(DomainError):
    """A review id does not exist."""


class GitFailure(DomainError):
    """A bounded git command failed."""
