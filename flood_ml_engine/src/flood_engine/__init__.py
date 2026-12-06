"""flood_engine: hybrid flood-risk engine for MCG waterlogging hotspots (Gurugram).
Scores are relative severity scales, not probabilities of waterlogging."""
from .inference import FloodRiskEngine, DEFAULT_ROOT

__all__ = ["FloodRiskEngine", "DEFAULT_ROOT"]
__version__ = "1.0.0"
