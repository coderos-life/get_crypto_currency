"""Domain error hierarchy."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for all domain-level errors."""


class InvalidInstrumentError(DomainError):
    """Raised when a string is not a recognized canonical instrument form."""
