"""
Geolocation Soil Profiling (spec section 4.1 / 4.2)
  - OpenStreetMap Nominatim reverse geocoding
  - ISRIC SoilGrids v2.0 REST query (0-5 cm layer)
  - USDA soil texture triangle classification
  - Latitude-based fallback profiles when SoilGrids is unreachable
"""
import requests

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
SOILGRIDS_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
HEADERS = {"User-Agent": "AgriPulse/2.1 (smart-agriculture academic project)"}
SOIL_PROPERTIES = ["clay", "sand", "silt", "soc", "bdod", "nitrogen", "phh2o"]


def reverse_geocode(lat, lon):
    try:
        r = requests.get(NOMINATIM_URL, params={"lat": lat, "lon": lon, "format": "json",
                                                "zoom": 14, "addressdetails": 1},
                         headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        a = data.get("address", {})
        village = (a.get("village") or a.get("hamlet") or a.get("town") or a.get("suburb")
                   or a.get("city") or a.get("county") or "")
        return {
            "village": village,
            "district": a.get("state_district") or a.get("county") or "",
            "state": a.get("state", ""),
            "country": a.get("country", ""),
            "display_name": data.get("display_name", ""),
            "source": "nominatim",
        }
    except Exception as exc:
        print(f"[SOIL] Nominatim failed: {exc}")
        return {"village": "", "district": "", "state": "", "country": "",
                "display_name": f"{lat:.4f}, {lon:.4f}", "source": "coordinates-only"}


def usda_texture(sand, silt, clay):
    """Classify soil texture using the USDA soil texture triangle (inputs in %)."""
    total = sand + silt + clay
    if total <= 0:
        return "Unknown"
    sand, silt, clay = (sand * 100 / total, silt * 100 / total, clay * 100 / total)
    if silt + 1.5 * clay < 15:
        return "Sand"
    if silt + 1.5 * clay >= 15 and silt + 2 * clay < 30:
        return "Loamy Sand"
    if (7 <= clay < 20 and sand > 52 and silt + 2 * clay >= 30) or (clay < 7 and silt < 50 and silt + 2 * clay >= 30):
        return "Sandy Loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "Loam"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "Silt Loam"
    if silt >= 80 and clay < 12:
        return "Silt"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "Sandy Clay Loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "Clay Loam"
    if 27 <= clay < 40 and sand <= 20:
        return "Silty Clay Loam"
    if clay >= 35 and sand > 45:
        return "Sandy Clay"
    if clay >= 40 and silt >= 40:
        return "Silty Clay"
    if clay >= 40 and sand <= 45 and silt < 40:
        return "Clay"
    return "Loam"


def fetch_soilgrids(lat, lon):
    params = [("lon", lon), ("lat", lat), ("depth", "0-5cm"), ("value", "mean")]
    params += [("property", p) for p in SOIL_PROPERTIES]
    r = requests.get(SOILGRIDS_URL, params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    layers = r.json().get("properties", {}).get("layers", [])
    raw = {}
    for layer in layers:
        name = layer.get("name")
        factor = (layer.get("unit_measure") or {}).get("d_factor", 1) or 1
        for depth in layer.get("depths", []):
            mean = (depth.get("values") or {}).get("mean")
            if mean is not None:
                raw[name] = mean / factor
    if not all(k in raw for k in ("clay", "sand", "silt")):
        raise ValueError("SoilGrids returned no texture data for this point (water/urban/no-data cell)")
    # After d_factor: clay/sand/silt in %, soc g/kg, bdod kg/dm3 (=g/cm3), nitrogen g/kg, pH
    return {
        "clay": round(raw["clay"], 1),
        "sand": round(raw["sand"], 1),
        "silt": round(raw["silt"], 1),
        "organic_carbon": round(raw.get("soc", 0), 2),      # g/kg
        "bulk_density": round(raw.get("bdod", 1.35) or 1.35, 2),  # g/cm3
        "nitrogen": round(raw.get("nitrogen", 0), 2),       # g/kg
        "ph": round(raw.get("phh2o", 6.5), 2),
    }


def fallback_profile(lat):
    alat = abs(lat)
    if alat < 23.5:
        p = {"zone": "Tropical", "clay": 32, "sand": 35, "silt": 33, "organic_carbon": 12.0,
             "bulk_density": 1.38, "nitrogen": 1.1, "ph": 6.2,
             "soil_moisture": 38.0, "air_temp": 28.0, "air_humidity": 72.0, "rain_status": "clear"}
    elif alat < 50:
        p = {"zone": "Temperate", "clay": 20, "sand": 40, "silt": 40, "organic_carbon": 18.0,
             "bulk_density": 1.32, "nitrogen": 1.5, "ph": 6.8,
             "soil_moisture": 42.0, "air_temp": 22.0, "air_humidity": 65.0, "rain_status": "clear"}
    else:
        p = {"zone": "Sub-boreal", "clay": 10, "sand": 62, "silt": 28, "organic_carbon": 25.0,
             "bulk_density": 1.25, "nitrogen": 1.8, "ph": 5.6,
             "soil_moisture": 30.0, "air_temp": 15.0, "air_humidity": 60.0, "rain_status": "clear"}
    return p


def build_soil_profile(lat, lon):
    lat, lon = float(lat), float(lon)
    location = reverse_geocode(lat, lon)
    try:
        soil = fetch_soilgrids(lat, lon)
        soil["source"] = "ISRIC SoilGrids v2.0 (0-5 cm)"
        soil["texture"] = usda_texture(soil["sand"], soil["silt"], soil["clay"])
        soil["fallback"] = False
    except Exception as exc:
        print(f"[SOIL] SoilGrids unavailable, using latitude fallback: {exc}")
        soil = fallback_profile(lat)
        texture = {"Tropical": "Clay Loam", "Temperate": "Loam", "Sub-boreal": "Sandy Loam"}[soil["zone"]]
        soil["texture"] = texture
        soil["source"] = f"Regional fallback profile ({soil.pop('zone')})"
        soil["fallback"] = True
    return {"latitude": lat, "longitude": lon, "location": location, "soil": soil}


def soil_reading_from_profile(soil, air_temp=None, air_humidity=None, rain_status=None):
    """Derive a farmer-editable soil reading from a detected soil profile.
    Soil moisture/air temp/humidity/rain status are defaults the farmer can override."""
    return {
        "soil_moisture": soil.get("soil_moisture", 38.0),
        "soil_temp": soil.get("air_temp", 28.0),
        "soil_ph": soil.get("ph", 6.5),
        "nitrogen": soil.get("nitrogen", 1.1),
        "phosphorus": round(soil.get("organic_carbon", 12.0) * 10, 1),  # rough regional P proxy
        "potassium": round(soil.get("bulk_density", 1.38) * 100, 1) + 20,  # rough regional K proxy
        "air_temp": air_temp if air_temp is not None else soil.get("air_temp", 28.0),
        "air_humidity": air_humidity if air_humidity is not None else soil.get("air_humidity", 72.0),
        "rain_status": rain_status if rain_status is not None else soil.get("rain_status", "clear"),
    }
