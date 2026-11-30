"""Plain data classes used across the project."""

from dataclasses import dataclass, field
from typing import Optional

NUTRIENTS = ("N", "P", "K")


@dataclass
class Crop:
    name: str
    season: str
    dose_kg_ha: dict          # {"N": .., "P": .., "K": ..} recommended per hectare
    price_rs_per_q: float
    typical_yield_q_ha: float
    r0: float                 # relative yield with none of a limiting nutrient


@dataclass
class Product:
    name: str
    pct: dict                 # nutrient % by weight, {"N": 18, "P": 46, "K": 0}
    price_rs_per_kg: float


@dataclass
class Farmer:
    # ---- read from farmers.csv ----
    farmer_id: str
    name: str
    district: str
    village: str
    lat: float
    lon: float
    acres: float
    season: str
    soil_n: Optional[float] = None
    soil_p: Optional[float] = None
    soil_k: Optional[float] = None
    ph: Optional[float] = None
    preferred_crop: Optional[str] = None
    arrival: int = 0
    # a farmer who grows two crops is stored as two plots (F001-1, F001-2);
    # total_acres is their whole farm, used for the land class
    total_acres: Optional[float] = None

    # ---- filled in by the pipeline ----
    land_class: str = ""
    priority_weight: float = 1.0
    subsidy_share: float = 0.0
    soil_source: str = ""                         # "soil test" or "estimated (ML)"
    crop: str = ""
    crop_source: str = ""                         # "farmer's choice" or "recommended"
    recommendations: list = field(default_factory=list)   # [(crop, score, reason)]
    yield_level_q_ha: float = 0.0                 # ML-predicted yield at full dose
    required: dict = field(default_factory=dict)  # kg nutrient the crop needs here
    need: dict = field(default_factory=dict)      # kg nutrient to be supplied
    full_gain_rs: float = 0.0                     # extra income if fully supplied
    full_cost_rs: float = 0.0                     # cost of the standard package
    priority: float = 0.0


@dataclass
class Allocation:
    farmer_id: str
    products: dict = field(default_factory=dict)   # product -> kg
    delivered: dict = field(default_factory=lambda: {"N": 0.0, "P": 0.0, "K": 0.0})
    cost_rs: float = 0.0
    subsidy_rs: float = 0.0
    gain_rs: float = 0.0
    used_substitute: bool = False
    limited_by: list = field(default_factory=list)  # e.g. ["DAP stock", "subsidy budget"]
    served_from_waitlist: bool = False
