"""Application exception types.

These are mapped to HTTP responses by exception handlers in ``main.py``.
Keeping them distinct from generic exceptions lets the API return a client
error (400) for user-fixable problems while masking internal details.
"""


class ImageProcessingError(Exception):
    """The uploaded image could not be analysed (corrupt, truncated, or
    unreadable file). Maps to a 400 response with a friendly message."""

    def __init__(self, message: str = "Unable to analyze the uploaded image."):
        super().__init__(message)
        self.message = message
