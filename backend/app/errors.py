class ServiceError(Exception):
    """A user-facing error. The API turns it into {"detail": message} with the given status."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status
