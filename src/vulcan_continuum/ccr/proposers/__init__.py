"""CSR proposers: deterministic repair-proposal generators (P8.1).

Re-exports the public proposer surface so callers can import from one place::

    from vulcan_continuum.ccr.proposers import REVERT_PROPOSER_ID, propose_revert

Context: src/vulcan_continuum/ccr/proposers/__init__.py — CSR proposers API.
"""

from __future__ import annotations

from vulcan_continuum.ccr.proposers.revert import REVERT_PROPOSER_ID, propose_revert

__all__ = [
    "REVERT_PROPOSER_ID",
    "propose_revert",
]
