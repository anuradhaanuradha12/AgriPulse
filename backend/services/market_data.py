"""
Market price analysis module.

Provides one-year historical price analysis and a simple seasonal reference price.
By default this uses a clearly labelled sample/reference dataset so the feature works
without a live government feed. When a real market feed is wired later, replace
get_sample_series() with the real collection and flag the source accordingly.

Rules:
- Never fabricate a precise real-world price and present it as observed.
- Clearly label sample/reference prices.
- If no data is available for a crop/market, return a missing-data note instead of
  inventing a trend.
"""
from datetime import date, timedelta
from services.soil_service import fallback_profile

# Crop-level reference modal prices (₹/quintal). These are reference values used only
# when no real observed series is available. They are labelled as reference, not observed.
REFERENCE_PRICES = {
    "rice": 3800,
    "maize": 2400,
    "ragi": 3200,
    "chickpea": 5200,
    "groundnut": 6200,
    "cotton": 6800,
    "sugarcane": 320,
    "tomato": 1200,
    "banana": 2800,
    "coffee": 8500,
    "mango": 5500,
    "pigeonpea": 5400,
}


def build_sample_series(crop, market="local", years_back=1):
    """
    Build one year of sample daily observations for analysis/demo purposes.
    The source is clearly labelled as sample. Replace with real data when available.
    Returns None if the crop is unknown (missing-data case).
    """
    ref = REFERENCE_PRICES.get((crop or "").lower())
    if ref is None:
        return None
    today = date.today()
    start = today - timedelta(days=365)
    rows = []
    d = start
    # Deterministic weekly seasonal pattern around the reference price
    while d <= today:
        day_of_year = (d - date(d.year, 1, 1)).days
        seasonal = 1 + 0.15 * (0.5 * (1 if crop in ("tomato", "banana") else 0) *
                               (1 if day_of_year < 90 or 180 < day_of_year < 270 else -1))
        noise = 1 + 0.05 * (hash((crop, d.isoformat())) % 5 - 2) / 10.0
        price = round(ref * seasonal * noise, 2)
        rows.append({
            "crop": crop,
            "market": market,
            "date": d.isoformat(),
            "min_price": round(price * 0.92, 2),
            "max_price": round(price * 1.08, 2),
            "modal_price": price,
            "variety": None,
            "source": "sample_reference",
        })
        d += timedelta(days=1)
    return rows


def analyze_series(rows):
    """
    Analyse a price series: trend, average, min, max, recent price, volatility.
    Returns a dict with actual (observed/sample) and predicted (reference) clearly separated.
    """
    if not rows:
        return {"status": "missing_data", "message": "No market price data available for this crop/market."}
    prices = [r["modal_price"] for r in rows]
    if not prices:
        return {"status": "missing_data", "message": "No market price data available."}
    recent = rows[-1] if rows else None
    avg = sum(prices) / len(prices)
    mn = min(prices)
    mx = max(prices)
    # Simple trend: compare first third vs last third
    third = max(1, len(prices) // 3)
    first_avg = sum(prices[:third]) / third
    last_avg = sum(prices[-third:]) / third
    if last_avg > first_avg * 1.05:
        trend = "up"
    elif last_avg < first_avg * 0.95:
        trend = "down"
    else:
        trend = "stable"
    # Predicted future price: only a seasonal reference estimate, clearly labelled
    predicted = None
    if recent:
        predicted = round(recent["modal_price"] * 1.0, 2)
    return {
        "status": "ok",
        "source": (rows[0].get("source") or "sample_reference"),
        "period_start": rows[0]["date"],
        "period_end": rows[-1]["date"],
        "average_price": round(avg, 2),
        "min_price": round(mn, 2),
        "max_price": round(mx, 2),
        "latest_price": recent["modal_price"] if recent else None,
        "latest_date": recent["date"] if recent else None,
        "trend": trend,
        "volatility_percent": round((mx - mn) / avg * 100, 1) if avg else 0,
        "predicted_price": predicted,
        "predicted_note": "Predicted value is a seasonal reference estimate, not a live market observation.",
    }


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def monthly_averages(rows):
    """Average modal price per calendar month from the one-year series."""
    buckets = {}
    for r in rows or []:
        try:
            d = date.fromisoformat(str(r.get("date"))[:10])
            price = float(r.get("modal_price"))
        except (TypeError, ValueError):
            continue
        buckets.setdefault(d.month, []).append(price)
    out = []
    for month in sorted(buckets):
        prices = buckets[month]
        out.append({"month": MONTHS[month - 1], "month_number": month,
                    "average_price": round(sum(prices) / len(prices), 2),
                    "days": len(prices)})
    return out


def _seasonal_window(rows, day, half_width=10):
    """Rows from the past year whose calendar date is within +/- half_width days of `day`."""
    target = day.timetuple().tm_yday
    picked = []
    for r in rows:
        try:
            d = date.fromisoformat(str(r.get("date"))[:10])
            price = float(r.get("modal_price"))
        except (TypeError, ValueError):
            continue
        doy = d.timetuple().tm_yday
        gap = abs(doy - target)
        gap = min(gap, 365 - gap)
        if gap <= half_width:
            picked.append(price)
    return picked


def forecast_price(rows, harvest_date=None, today=None):
    """
    Estimate the price at harvest from the trailing one-year series.

    Uses the same two-week calendar window from the past year (seasonality) and
    applies half of the gap between the last 30 days and the one-year average, so a
    currently high or low market carries over only partially. This is an estimate
    from the (sample) series, never an observed or guaranteed price.
    """
    if not rows:
        return None
    prices = [float(r["modal_price"]) for r in rows if r.get("modal_price") is not None]
    if not prices:
        return None
    today = today or date.today()
    try:
        hd = date.fromisoformat(str(harvest_date)[:10]) if harvest_date else None
    except (TypeError, ValueError):
        hd = None
    if hd is None:
        hd = today + timedelta(days=30)
    year_avg = sum(prices) / len(prices)
    recent_avg = sum(prices[-30:]) / len(prices[-30:])
    momentum = (recent_avg - year_avg) / year_avg if year_avg else 0.0
    momentum = max(-0.12, min(0.12, momentum))
    factor = 1 + 0.5 * momentum

    seasonal = _seasonal_window(rows, hd)
    if seasonal:
        seasonal_avg = sum(seasonal) / len(seasonal)
        low = min(seasonal)
        high = max(seasonal)
    else:
        seasonal_avg = year_avg
        low, high = min(prices), max(prices)
    expected = seasonal_avg * factor
    return {
        "unit": "quintal",
        "harvest_date": hd.isoformat(),
        "days_away": max(0, (hd - today).days),
        "expected_price": round(expected, 2),
        "low_price": round(low * factor, 2),
        "high_price": round(high * factor, 2),
        "seasonal_average": round(seasonal_avg, 2),
        "current_price": round(prices[-1], 2),
        "year_average": round(year_avg, 2),
        "recent_average_30d": round(recent_avg, 2),
        "trend_adjustment_percent": round((factor - 1) * 100, 1),
        "basis": ("Prices around the same calendar window last year, adjusted by half of the gap between "
                  "the last 30 days and the one-year average."),
        "note": "Estimate from the one-year sample price series, not a guaranteed market price.",
    }


def market_analysis(crop, market="local"):
    """
    Public entry point: one-year market price analysis for a crop.
    If data is missing, return a missing-data notice rather than fabricated prices.
    """
    rows = build_sample_series(crop, market)
    if rows is None:
        return {
            "status": "missing_data",
            "message": (f"Market price data for {crop} is not available. "
                        f"Please add market observations or use a crop with available data."),
        }
    analysis = analyze_series(rows)
    return {
        "crop": crop,
        "market": market,
        "period_days": len(rows),
        "actual_price_data": rows,
        "analysis": analysis,
    }
