"""Desktop client — a thin client over the shared HAIL backend.

The desktop application keeps NO local database. It authenticates against
the same backend the browser uses and renders the same API responses.
"""

from .api_client import HailClient, HailError

__all__ = ["HailClient", "HailError"]
