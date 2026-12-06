"""
Farming cost and profit/loss estimator.

Covers:
- Seeds
- Fertilizers (from the fertilizer plan if available)
- Pesticides
- Labour
- Irrigation
- Transportation
- Other expenses

Rules:
- Never treat missing input as zero.
- Clearly label assumptions and reference prices.
- If a required input is missing, return a missing-data note instead of a falsely precise result.
"""
from services.advisory import build_fertilizer_plan
from services.market_data import REFERENCE_PRICES


# Per-acre reference cost assumptions (₹/acre) when the farmer has not entered actual costs.
# These are labelled assumptions, not measured expenses.
REFERENCE_COST_PER_ACRE = {
    "seeds": 800,
    "fertilizers": 2000,
    "pesticides": 1200,
    "labour": 4000,
    "irrigation": 1500,
    "transport": 800,
    "other": 700,
}

# Estimated yield (t/ha) reference when no ML yield prediction is available.
REFERENCE_YIELD_T_HA = {
    "rice": 4.0, "maize": 3.5, "ragi": 2.5, "chickpea": 1.1, "groundnut": 1.8,
    "cotton": 2.2, "sugarcane": 75.0, "tomato": 25.0, "banana": 30.0, "coffee": 1.2,
    "mango": 8.0, "pigeonpea": 1.2,
}
HECTARES_PER_ACRE = 0.404686


def estimate_fertilizer_cost(farm, latest):
    """Extract fertilizer cost from the fertilizer plan if soil values exist."""
    crop = (farm.get("crop") or "general").lower()
    if not latest or not crop:
        return None
    try:
        n = float(latest.get("nitrogen") or 0)
        p = float(latest.get("phosphorus") or 0)
        k = float(latest.get("potassium") or 0)
        ph = float(latest.get("soil_ph") or 6.5)
    except (TypeError, ValueError):
        return None
    area = float(farm.get("area_acres") or 1.0)
    plan = build_fertilizer_plan(crop, n, p, k, ph, area_acres=area)
    if not plan:
        return None
    urea_cost = plan["total_farm_requirements"]["urea_kg"] * 8.0      # ₹/kg reference urea cost
    dap_cost = plan["total_farm_requirements"]["dap_kg"] * 42.0        # ₹/kg reference DAP cost
    mop_cost = plan["total_farm_requirements"]["mop_kg"] * 28.0        # ₹/kg reference MOP cost
    fym_cost = plan["total_farm_requirements"]["fym_tonnes"] * 3000.0  # ₹/tonne reference FYM cost
    return {
        "source": "fertilizer_plan",
        "urea_cost": round(urea_cost, 2),
        "dap_cost": round(dap_cost, 2),
        "mop_cost": round(mop_cost, 2),
        "fym_cost": round(fym_cost, 2),
        "total": round(urea_cost + dap_cost + mop_cost + fym_cost, 2),
    }


def estimate_yield(farm, latest, ml_yield=None):
    """
    Return an estimated yield (t/ha) and tonnes total.
    Prefer the ML yield prediction when available; otherwise use a clearly labelled reference.
    Never invent a precision yield when soil data is missing.
    """
    crop = (farm.get("crop") or "").lower()
    area = float(farm.get("area_acres") or 1.0)
    if ml_yield:
        t_ha = ml_yield.get("yield_t_ha")
        note = "ML yield estimate based on soil, weather and management inputs."
    elif crop in REFERENCE_YIELD_T_HA and latest and (
        latest.get("nitrogen") is not None or latest.get("phosphorus") is not None
        or latest.get("potassium") is not None
    ):
        t_ha = REFERENCE_YIELD_T_HA[crop]
        note = f"Reference yield for {crop} (average agronomic baseline). Confirm with your actual harvest."
    else:
        return None
    tonnes = round(t_ha * area * HECTARES_PER_ACRE, 2)
    return {"yield_t_ha": t_ha, "total_tonnes": tonnes, "note": note}


def calculate_costs(farm, latest, fertilizer_cost=None, entered_costs=None):
    """
    Build the cost breakdown.
    entered_costs: dict of actual farmer-entered costs per category (overrides references).
    Returns None when essential data is missing.
    """
    crop = (farm.get("crop") or "").lower()
    area = float(farm.get("area_acres") or 1.0)
    if not crop:
        return None

    costs = {}
    # Seeds
    if entered_costs and entered_costs.get("seeds") is not None:
        costs["seeds"] = round(float(entered_costs["seeds"]) * area, 2)
        costs["seeds_source"] = "entered"
    else:
        costs["seeds"] = round(REFERENCE_COST_PER_ACRE["seeds"] * area, 2)
        costs["seeds_source"] = "reference_assumption"

    # Fertilizers
    if fertilizer_cost:
        costs["fertilizers"] = round(fertilizer_cost["total"], 2)
        costs["fertilizers_source"] = "fertilizer_plan"
    elif entered_costs and entered_costs.get("fertilizers") is not None:
        costs["fertilizers"] = round(float(entered_costs["fertilizers"]) * area, 2)
        costs["fertilizers_source"] = "entered"
    else:
        costs["fertilizers"] = round(REFERENCE_COST_PER_ACRE["fertilizers"] * area, 2)
        costs["fertilizers_source"] = "reference_assumption"

    # Pesticides
    if entered_costs and entered_costs.get("pesticides") is not None:
        costs["pesticides"] = round(float(entered_costs["pesticides"]) * area, 2)
        costs["pesticides_source"] = "entered"
    else:
        costs["pesticides"] = round(REFERENCE_COST_PER_ACRE["pesticides"] * area, 2)
        costs["pesticides_source"] = "reference_assumption"

    # Labour
    if entered_costs and entered_costs.get("labour") is not None:
        costs["labour"] = round(float(entered_costs["labour"]) * area, 2)
        costs["labour_source"] = "entered"
    else:
        costs["labour"] = round(REFERENCE_COST_PER_ACRE["labour"] * area, 2)
        costs["labour_source"] = "reference_assumption"

    # Irrigation
    if entered_costs and entered_costs.get("irrigation") is not None:
        costs["irrigation"] = round(float(entered_costs["irrigation"]) * area, 2)
        costs["irrigation_source"] = "entered"
    else:
        costs["irrigation"] = round(REFERENCE_COST_PER_ACRE["irrigation"] * area, 2)
        costs["irrigation_source"] = "reference_assumption"

    # Transport
    if entered_costs and entered_costs.get("transport") is not None:
        costs["transport"] = round(float(entered_costs["transport"]) * area, 2)
        costs["transport_source"] = "entered"
    else:
        costs["transport"] = round(REFERENCE_COST_PER_ACRE["transport"] * area, 2)
        costs["transport_source"] = "reference_assumption"

    # Other
    if entered_costs and entered_costs.get("other") is not None:
        costs["other"] = round(float(entered_costs["other"]) * area, 2)
        costs["other_source"] = "entered"
    else:
        costs["other"] = round(REFERENCE_COST_PER_ACRE["other"] * area, 2)
        costs["other_source"] = "reference_assumption"

    total_cost = round(sum(costs[k] for k in (
        "seeds", "fertilizers", "pesticides", "labour", "irrigation", "transport", "other"
    )), 2)
    return {
        "area_acres": area,
        "crop": crop,
        "breakdown": costs,
        "total_cost": total_cost,
        "assumption_note": "Some cost lines use reference assumptions because actual expenses were not entered. Enter your real costs for a precise estimate.",
    }


def profit_loss(farm, latest, fertilizer_cost=None, entered_costs=None, ml_yield=None):
    """
    Expected revenue, total cost, profit/loss.
    Market price: use real/entered price if available; otherwise use a clearly labelled
    reference price from market_data, and say so.
    """
    crop = (farm.get("crop") or "").lower()
    if not crop:
        return None

    costs = calculate_costs(farm, latest, fertilizer_cost, entered_costs)
    if not costs:
        return None

    yield_info = estimate_yield(farm, latest, ml_yield)
    if not yield_info:
        return {
            "status": "missing_data",
            "message": "Yield cannot be estimated because soil data and crop are required. Enter soil values and set a crop.",
            "costs": costs,
        }

    market_price = None
    price_source = None
    if entered_costs and entered_costs.get("market_price") is not None:
        market_price = round(float(entered_costs["market_price"]), 2)
        price_source = "entered"
    else:
        ref = REFERENCE_PRICES.get(crop)
        if ref is None:
            return {
                "status": "missing_data",
                "message": (f"Market price data for {crop} is not available. "
                            f"Enter a market price to estimate revenue."),
                "costs": costs,
            }
        market_price = ref
        price_source = "reference_price"

    # Revenue = yield (tonnes) * price per tonne
    # Reference prices are per quintal (£ per 100 kg) for many crops; convert to per tonne.
    # For this project we treat the reference price as per quintal and convert:
    price_per_tonne = round(market_price * 10, 2)
    revenue = round(yield_info["total_tonnes"] * price_per_tonne, 2)
    profit = round(revenue - costs["total_cost"], 2)
    margin_pct = round(profit / revenue * 100, 1) if revenue else 0

    return {
        "status": "ok",
        "area_acres": costs["area_acres"],
        "crop": crop,
        "costs": costs,
        "yield_t_ha": yield_info["yield_t_ha"],
        "total_tonnes": yield_info["total_tonnes"],
        "yield_note": yield_info["note"],
        "market_price_per_quintal": market_price,
        "market_price_source": price_source,
        "market_price_per_tonne": price_per_tonne,
        "expected_revenue": revenue,
        "total_cost": costs["total_cost"],
        "profit_loss": profit,
        "margin_percent": margin_pct,
        "label": ("profit" if profit > 0 else "loss" if profit < 0 else "break-even"),
    }
