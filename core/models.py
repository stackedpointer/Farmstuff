NUTRIENTS = ("N", "P", "K")


class Crop:
    def __init__(self, name, season, dose_kg_ha, price_rs_per_q, typical_yield_q_ha, r0):
        self.name = name
        self.season = season
        self.dose_kg_ha = dose_kg_ha
        self.price_rs_per_q = price_rs_per_q
        self.typical_yield_q_ha = typical_yield_q_ha
        self.r0 = r0


class Product:
    def __init__(self, name, pct, price_rs_per_kg):
        self.name = name
        self.pct = pct
        self.price_rs_per_kg = price_rs_per_kg


class Farmer:
    def __init__(self, farmer_id, name, district, village, lat, lon, acres, season,
                 soil_n=None, soil_p=None, soil_k=None, ph=None,
                 preferred_crop=None, arrival=0, total_acres=None):
        self.farmer_id = farmer_id
        self.name = name
        self.district = district
        self.village = village
        self.lat = lat
        self.lon = lon
        self.acres = acres
        self.season = season
        self.soil_n = soil_n
        self.soil_p = soil_p
        self.soil_k = soil_k
        self.ph = ph
        self.preferred_crop = preferred_crop
        self.arrival = arrival
        self.total_acres = total_acres

        self.land_class = ""
        self.priority_weight = 1.0
        self.subsidy_share = 0.0
        self.soil_source = ""
        self.crop = ""
        self.crop_source = ""
        self.recommendations = []
        self.yield_level_q_ha = 0.0
        self.required = {}
        self.need = {}
        self.priority = 0.0


class Allocation:
    def __init__(self, farmer_id):
        self.farmer_id = farmer_id
        self.products = {}
        self.delivered = {"N": 0.0, "P": 0.0, "K": 0.0}
        self.cost_rs = 0.0
        self.subsidy_rs = 0.0
        self.gain_rs = 0.0
        self.used_substitute = False
        self.limited_by = []
        self.served_from_waitlist = False
