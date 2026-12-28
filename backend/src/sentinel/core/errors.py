"""Errors raised by business rules. The API layer turns these into HTTP responses."""


class SentinelError(Exception):
    """Base class. `code` is a stable identifier that clients can rely on."""

    code = "error"


class NotFoundError(SentinelError):
    code = "not_found"


class InvalidTransitionError(SentinelError):
    code = "invalid_transition"


class VersionConflictError(SentinelError):
    code = "version_conflict"


class ConflictError(SentinelError):
    code = "conflict"


class NotSignedInError(SentinelError):
    code = "not_signed_in"


class PermissionDeniedError(SentinelError):
    code = "permission_denied"


class TooManyAttemptsError(SentinelError):
    code = "too_many_attempts"


class InvalidRunbookError(SentinelError):
    code = "invalid_runbook"


class EvidenceSourceError(SentinelError):
    """Prometheus or Loki could not be read. This is not the same as finding nothing."""

    code = "evidence_source_unavailable"


class RepairNotDoneError(SentinelError):
    """The repair was certainly not carried out."""

    code = "repair_not_done"


class RepairUnknownError(SentinelError):
    """The repair may or may not have been carried out. Only a person can find out."""

    code = "repair_unknown"


class ModelUnavailableError(SentinelError):
    """The model gave no answer at all. A bad answer is a different thing."""

    code = "model_unavailable"
