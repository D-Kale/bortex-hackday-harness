from __future__ import annotations


class EcoVisionError(Exception):
    """Domain exception mapped to a consistent API error payload."""

    def __init__(
        self,
        detail: str,
        error_code: str,
        status_code: int = 400,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.error_code = error_code
        self.status_code = status_code
