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


class TaskConflict(DomainError):
    """The task is not in a state that allows this action."""


class ModelFailure(DomainError):
    """The model endpoint failed or returned unusable JSON."""


class BudgetExhausted(DomainError):
    """The task used its reserved model-call budget."""


class TaskCancelled(DomainError):
    """The task saw a cooperative cancellation request."""