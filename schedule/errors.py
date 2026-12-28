"""Domain errors raised by services (schedule/services.py).

Services never import Ninja. They raise these, and
work_schedule/api/errors.py maps them to HTTP responses, so the same
service can back an HTML view, an API endpoint, or a management command.
"""


class FieldError(Exception):
    """One field failed a business rule (blank, duplicate, too long).

    API: 422 in Ninja's own validation shape, so the frontend maps it
    onto the field.
    """

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


class RuleError(Exception):
    """The request is well-formed but the current state forbids it
    ("team has members", "last admin"). API: 409 by default."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.message = message
        self.status = status
