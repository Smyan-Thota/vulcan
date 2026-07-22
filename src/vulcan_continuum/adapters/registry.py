"""Adapter capability registry enforcement (ADP-001/002 spirit)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Never

from vulcan_continuum.adapters.errors import AdapterCapabilityError, AdapterRegistryError
from vulcan_continuum.adapters.manifest import CapabilityManifest, parse_capability_manifest
from vulcan_continuum.adapters.mode import AdapterMode


def _mode_supported(manifest: CapabilityManifest, mode: AdapterMode) -> bool:
    if mode is AdapterMode.LIVE:
        return manifest.supports_live
    if mode is AdapterMode.RECORDED:
        return manifest.supports_recorded
    if mode is AdapterMode.SIMULATED:
        return manifest.supports_simulated
    if mode is AdapterMode.REPLAY_EMULATED:
        # Exact replay is entered from a live capture path; require live capability declared.
        return manifest.supports_live
    unreachable: Never = mode
    raise AdapterRegistryError(f"unknown adapter mode for capability check: {unreachable!r}")


@dataclass
class AdapterRegistry:
    """Require every adapter to publish a valid capability manifest before use.

    Unregistered adapters cannot bind/invoke. Declared mode support must match
    the session mode (ADP-001/002 spirit).
    """

    _manifests: dict[str, CapabilityManifest] = field(default_factory=dict)

    def register(self, manifest: CapabilityManifest) -> CapabilityManifest:
        """Register a validated capability manifest; refuse duplicates and empties."""
        if not isinstance(manifest, CapabilityManifest):
            raise AdapterRegistryError(
                "adapter registry requires a CapabilityManifest instance (ADP-001)"
            )
        adapter_id = manifest.adapter_id.strip()
        if not adapter_id:
            raise AdapterRegistryError("adapter_id is required for registration (ADP-001)")
        if not (
            manifest.supports_live
            or manifest.supports_recorded
            or manifest.supports_simulated
        ):
            raise AdapterRegistryError(
                f"adapter {adapter_id!r} must declare at least one supported mode (ADP-002)"
            )
        if adapter_id in self._manifests:
            raise AdapterRegistryError(f"adapter already registered: {adapter_id}")
        self._manifests[adapter_id] = manifest
        return manifest

    def register_payload(self, payload: dict[str, Any]) -> CapabilityManifest:
        """Validate raw payload then register (fail closed on invalid manifests)."""
        try:
            manifest = parse_capability_manifest(payload)
        except AdapterCapabilityError as exc:
            raise AdapterRegistryError(
                f"refusing to register invalid capability manifest: {exc}"
            ) from exc
        return self.register(manifest)

    def get(self, adapter_id: str) -> CapabilityManifest:
        key = adapter_id.strip()
        if not key:
            raise AdapterRegistryError("adapter_id is required")
        try:
            return self._manifests[key]
        except KeyError as exc:
            raise AdapterRegistryError(
                f"adapter not registered: {key!r} (ADP-001)"
            ) from exc

    def require_registered(self, adapter_id: str) -> CapabilityManifest:
        """Refuse unregistered adapters (bind/invoke gate)."""
        return self.get(adapter_id)

    def assert_mode_compatible(self, adapter_id: str, mode: AdapterMode) -> None:
        """Refuse adapters whose declared modes contradict the session mode."""
        manifest = self.require_registered(adapter_id)
        if not _mode_supported(manifest, mode):
            raise AdapterRegistryError(
                f"adapter {adapter_id!r} does not declare support for mode "
                f"{mode.value!r} (ADP-002); refusing bind/invoke"
            )

    def assert_bind_allowed(self, adapter_id: str, mode: AdapterMode) -> CapabilityManifest:
        """Combined registration + mode gate for harness bind."""
        self.assert_mode_compatible(adapter_id, mode)
        return self.get(adapter_id)

    def __contains__(self, adapter_id: str) -> bool:
        return adapter_id.strip() in self._manifests

    def __len__(self) -> int:
        return len(self._manifests)

    def listed_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._manifests))
