"""The one error both sides share."""


class Refused(Exception):
    """The network said no. `status` is the HTTP status and `reason` is for people."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason
