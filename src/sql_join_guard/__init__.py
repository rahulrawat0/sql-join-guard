"""sql-join-guard: catch the SQL JOIN mistakes that silently change results."""

from .analyzer import Finding, analyze

__all__ = ["Finding", "analyze"]
__version__ = "1.0.0"
