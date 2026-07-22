"""Adapter integrity and capability errors (ADP-004/005/006)."""

from __future__ import annotations


class AdapterError(ValueError):
    """Base error for Continuum adapter failures."""


class AdapterIntegrityError(AdapterError):
    """Raised when live mode would return recorded fixtures or silent fallback (ADP-004/005)."""


class AdapterCapabilityError(AdapterError):
    """Raised when a capability manifest is missing, invalid, or unsupported."""


class ExactReplayTransportError(AdapterError):
    """Raised when begin_exact_replay would open provider transport (ADP-006)."""


class AdapterClaimBridgeError(AdapterError):
    """Raised when Continuum CLAIM binary PASS lacks required CLM-010 legacy labeling."""


class ProviderFailoverError(AdapterError):
    """Raised when cross-provider failover would silently continue (ADP-011)."""


class AdapterRegistryError(AdapterError):
    """Raised when an adapter is unregistered or mode contradicts its manifest (ADP-001/002)."""
