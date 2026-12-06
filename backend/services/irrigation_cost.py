"""Irrigation running-cost estimator (PRD NF-21).

Converts a water volume and pump details into an energy/fuel cost. Deliberately a pure
function with explicit assumptions so the numbers can be explained to a farmer.
"""
from config import Config

DEFAULT_FLOW_LPH = 25000.0      # litres per hour through a typical 5 HP field pump
DIESEL_LPH_PER_HP = 0.22        # rule of thumb for diesel pump sets
PUMP_KW_PER_HP = 0.746
ENERGY_SOURCES = ("electric", "diesel", "solar")

DEFAULTS = {
    "pump_hp": 5.0,
    "energy_source": "electric",
    "tariff_per_kwh": float(getattr(Config, "ELECTRICITY_TARIFF", 6.5)),
    "diesel_price_per_litre": float(getattr(Config, "DIESEL_PRICE", 92.0)),
    "flow_lph": DEFAULT_FLOW_LPH,
}


def estimate_irrigation_cost(litres, hours=None, pump_hp=None, energy_source=None,
                            tariff_per_kwh=None, diesel_price_per_litre=None, flow_lph=None):
    """Return an itemised cost estimate, or {'error': ...} for bad input."""
    try:
        litres = float(litres)
    except (TypeError, ValueError):
        return {"error": "litres must be a number"}
    if litres <= 0:
        return {"error": "litres must be greater than 0"}

    pump_hp = float(pump_hp or DEFAULTS["pump_hp"])
    if pump_hp <= 0:
        return {"error": "pump_hp must be greater than 0"}
    source = (energy_source or DEFAULTS["energy_source"]).lower()
    if source not in ENERGY_SOURCES:
        return {"error": f"energy_source must be one of {', '.join(ENERGY_SOURCES)}"}
    tariff = float(tariff_per_kwh if tariff_per_kwh not in (None, "") else DEFAULTS["tariff_per_kwh"])
    diesel_price = float(diesel_price_per_litre if diesel_price_per_litre not in (None, "")
                         else DEFAULTS["diesel_price_per_litre"])
    flow = float(flow_lph or DEFAULTS["flow_lph"])
    if flow <= 0:
        return {"error": "flow_lph must be greater than 0"}

    if hours in (None, ""):
        hours = litres / flow
        hours_estimated = True
    else:
        hours = float(hours)
        if hours <= 0:
            return {"error": "hours must be greater than 0"}
        hours_estimated = False

    kw = round(pump_hp * PUMP_KW_PER_HP, 2)
    kwh = round(kw * hours, 2)
    assumptions = []

    if source == "electric":
        energy_cost = round(kwh * tariff, 2)
        if hours_estimated:
            assumptions.append(f"Runtime derived from {int(flow)} L/h through a {pump_hp} HP pump.")
        assumptions.append(f"{kwh} kWh at ₹{tariff}/unit.")
        energy_label = "Electricity"
        fuel_used = None
    elif source == "diesel":
        fuel_used = round(DIESEL_LPH_PER_HP * pump_hp * hours, 2)
        energy_cost = round(fuel_used * diesel_price, 2)
        if hours_estimated:
            assumptions.append(f"Runtime derived from {int(flow)} L/h through a {pump_hp} HP pump.")
        assumptions.append(f"{fuel_used} L diesel at ₹{diesel_price}/L ({DIESEL_LPH_PER_HP} L/h per HP).")
        energy_label = "Diesel"
    else:
        fuel_used = None
        energy_cost = 0.0
        assumptions.append("Solar pumping treated as zero running fuel cost; panel and battery "
                           "depreciation is not included.")
        energy_label = "Solar"

    per_1000 = round(energy_cost / litres * 1000, 2)
    return {
        "litres": round(litres, 1),
        "hours": round(hours, 2),
        "hours_estimated": hours_estimated,
        "pump_hp": pump_hp,
        "pump_kw": kw,
        "energy_source": source,
        "energy_label": energy_label,
        "energy_kwh": kwh,
        "fuel_litres": fuel_used,
        "energy_cost": energy_cost,
        "total_cost": energy_cost,
        "cost_per_1000_litres": per_1000,
        "currency": "INR",
        "assumptions": assumptions,
    }
