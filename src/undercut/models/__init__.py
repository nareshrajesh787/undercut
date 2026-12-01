"""Models (SPEC §6). Entry points live in ``undercut.models.registry``."""

from undercut.models.priors import build_priors
from undercut.models.registry import get_hazard_model, get_lap_model, get_pit_loss_model

__all__ = ["build_priors", "get_hazard_model", "get_lap_model", "get_pit_loss_model"]
