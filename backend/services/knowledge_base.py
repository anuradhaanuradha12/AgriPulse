"""Agronomic knowledge base for crops, diseases and pests (software-only edition)."""

# ---------------- Crops: profiles, windows, fertilizer, common diseases ----------------
CROPS = {
    "rice": {
        "name": "Rice (Paddy)", "season": "Kharif (Jun-Nov)", "duration_days": 120,
        "sowing_windows": {"kharif": "June-July", "rabi": "Nov-Dec"},
        "harvest": "115-135 days after transplanting",
        "water_need": "High (1200-1500 mm)", "target_moisture": 85,
        "fertilizer": {"urea": 50, "dap": 50, "mop": 30},   # kg/acre
        "spacing": "20x15 cm transplanting",
        "diseases": ["blast", "blight", "rust", "leaf_spot", "powdery_mildew", "root_rot"],
        "stages": [("Sowing / transplanting", 0), ("Tillering", 30), ("Panicle initiation", 60),
                   ("Flowering", 85), ("Grain filling", 100), ("Maturity", 120)],
        "yield_t_ha": (3.0, 6.0), "ideal_ph": (5.5, 7.0),
        "varieties": {
            "bpt_5204": {"name": "BPT 5204 (Swarna Masuri)", "duration_days": 120, "yield_range_t_ha": (4.0, 6.0)},
            "krishna_hamsa": {"name": "Krishna Hamsa", "duration_days": 125, "yield_range_t_ha": (4.5, 6.5)},
            "mtu1010": {"name": "MTU 1010", "duration_days": 135, "yield_range_t_ha": (5.0, 7.0)},
        },
    },
    "maize": {
        "name": "Maize", "season": "Kharif / Rabi / Summer", "duration_days": 100,
        "sowing_windows": {"kharif": "June-July", "rabi": "Oct-Nov", "summer": "Jan-Feb"},
        "harvest": "90-110 days after sowing",
        "water_need": "Medium (500-800 mm)", "target_moisture": 60,
        "fertilizer": {"urea": 55, "dap": 55, "mop": 25},
        "spacing": "60x20 cm",
        "diseases": ["blight", "rust", "leaf_spot", "powdery_mildew", "root_rot"],
        "stages": [("Sowing", 0), ("Knee-high", 25), ("Tasseling", 50), ("Silking", 60),
                   ("Grain filling", 80), ("Maturity", 100)],
        "yield_t_ha": (2.5, 6.0), "ideal_ph": (5.8, 7.5),
        "varieties": {
            "prochondri": {"name": "PROCHENDRI", "duration_days": 100, "yield_range_t_ha": (3.5, 6.0)},
            "hyb_9001": {"name": "Hybrid 9001", "duration_days": 95, "yield_range_t_ha": (4.5, 7.0)},
        },
    },
    "tomato": {
        "name": "Tomato", "season": "Year-round (avoid peak monsoon)", "duration_days": 120,
        "sowing_windows": {"kharif": "Jun-Jul", "rabi": "Oct-Nov", "summer": "Jan-Feb"},
        "harvest": "60-75 days after transplanting (multiple pickings)",
        "water_need": "Medium (600 mm)", "target_moisture": 65,
        "fertilizer": {"urea": 50, "dap": 70, "mop": 60},
        "spacing": "60x45 cm on raised beds",
        "diseases": ["early_blight", "late_blight", "leaf_mold", "powdery_mildew", "leaf_curl", "bacterial_wilt"],
        "stages": [("Nursery / sowing", 0), ("Transplanting", 25), ("Vegetative", 40),
                   ("Flowering", 55), ("Fruiting", 75), ("Harvest window", 95)],
        "yield_t_ha": (15.0, 35.0), "ideal_ph": (6.0, 7.0),
        "varieties": {
            "arpit": {"name": "Arpit", "duration_days": 90, "yield_range_t_ha": (15.0, 30.0)},
            "ns_523": {"name": "NS 523", "duration_days": 110, "yield_range_t_ha": (20.0, 35.0)},
        },
    },
    "cotton": {
        "name": "Cotton", "season": "Kharif", "duration_days": 160,
        "sowing_windows": {"kharif": "May-June"},
        "harvest": "150-180 days (multiple pickings)",
        "water_need": "Medium-High (700-1000 mm)", "target_moisture": 55,
        "fertilizer": {"urea": 65, "dap": 45, "mop": 30},
        "spacing": "90x60 cm",
        "diseases": ["bacterial_wilt", "leaf_curl", "powdery_mildew", "root_rot"],
        "stages": [("Sowing", 0), ("Squaring", 45), ("Flowering", 70), ("Boll formation", 95),
                   ("Boll opening", 130), ("Pickings", 155)],
        "yield_t_ha": (1.5, 3.0), "ideal_ph": (6.0, 8.0),
    },
    "sugarcane": {
        "name": "Sugarcane", "season": "Annual", "duration_days": 330,
        "sowing_windows": {"early": "Oct-Nov", "main": "Jan-Feb"},
        "harvest": "10-12 months after planting",
        "water_need": "Very High (1800-2200 mm)", "target_moisture": 75,
        "fertilizer": {"urea": 180, "dap": 75, "mop": 55},
        "spacing": "90-120 cm rows, 3-bud setts",
        "diseases": ["rust", "leaf_spot", "root_rot", "powdery_mildew"],
        "stages": [("Planting", 0), ("Germination", 20), ("Tillering", 60), ("Grand growth", 120),
                   ("Maturity", 300), ("Harvest", 330)],
        "yield_t_ha": (60.0, 100.0), "ideal_ph": (6.0, 7.5),
    },
    "ragi": {
        "name": "Finger Millet (Ragi)", "season": "Kharif / Rabi", "duration_days": 110,
        "sowing_windows": {"kharif": "Jun-Jul", "rabi": "Sep-Oct"},
        "harvest": "100-115 days after sowing",
        "water_need": "Low-Medium (400-500 mm)", "target_moisture": 50,
        "fertilizer": {"urea": 30, "dap": 35, "mop": 25},
        "spacing": "22x10 cm drill",
        "diseases": ["blast", "leaf_spot", "rust"],
        "stages": [("Sowing", 0), ("Tillering", 25), ("Panicle initiation", 50),
                   ("Flowering", 70), ("Grain filling", 90), ("Maturity", 110)],
        "yield_t_ha": (1.5, 3.5), "ideal_ph": (5.5, 7.5),
    },
    "chickpea": {
        "name": "Chickpea (Chana)", "season": "Rabi", "duration_days": 105,
        "sowing_windows": {"rabi": "Oct-Nov"},
        "harvest": "100-110 days after sowing",
        "water_need": "Low (residual moisture)", "target_moisture": 40,
        "fertilizer": {"urea": 8, "dap": 55, "mop": 20},
        "spacing": "30x10 cm",
        "diseases": ["powdery_mildew", "root_rot", "leaf_spot"],
        "stages": [("Sowing", 0), ("Vegetative", 25), ("Flowering", 45), ("Podding", 65),
                   ("Maturity", 95), ("Harvest", 105)],
        "yield_t_ha": (0.8, 1.8), "ideal_ph": (6.0, 8.0),
    },
    "pigeonpea": {
        "name": "Pigeon Pea (Tur)", "season": "Kharif", "duration_days": 160,
        "sowing_windows": {"kharif": "Jun-Jul"},
        "harvest": "140-180 days after sowing",
        "water_need": "Low-Medium", "target_moisture": 45,
        "fertilizer": {"urea": 10, "dap": 55, "mop": 20},
        "spacing": "75x20 cm",
        "diseases": ["powdery_mildew", "leaf_spot", "root_rot", "bacterial_wilt"],
        "stages": [("Sowing", 0), ("Vegetative", 35), ("Flowering", 80), ("Podding", 110),
                   ("Maturity", 150), ("Harvest", 165)],
        "yield_t_ha": (0.8, 2.0), "ideal_ph": (5.5, 7.5),
    },
    "groundnut": {
        "name": "Groundnut", "season": "Kharif / Summer", "duration_days": 110,
        "sowing_windows": {"kharif": "Jun-Jul", "summer": "Jan-Feb"},
        "harvest": "100-115 days after sowing",
        "water_need": "Medium (500-600 mm)", "target_moisture": 50,
        "fertilizer": {"urea": 10, "dap": 60, "mop": 35},
        "spacing": "30x10 cm",
        "diseases": ["leaf_spot", "rust", "root_rot"],
        "stages": [("Sowing", 0), ("Vegetative", 25), ("Flowering", 40), ("Pegging", 55),
                   ("Pod filling", 80), ("Maturity", 110)],
        "yield_t_ha": (1.2, 2.5), "ideal_ph": (6.0, 7.5),
    },
    "banana": {
        "name": "Banana", "season": "Year-round", "duration_days": 330,
        "sowing_windows": {"main": "Jun-Jul", "secondary": "Oct-Nov"},
        "harvest": "11-14 months after planting (bunches)",
        "water_need": "High (1800-2000 mm)", "target_moisture": 75,
        "fertilizer": {"urea": 160, "dap": 55, "mop": 180},
        "spacing": "1.8x1.8 m",
        "diseases": ["leaf_spot", "powdery_mildew", "root_rot", "bacterial_wilt"],
        "stages": [("Planting", 0), ("Vegetative", 90), ("Shooting", 180), ("Bunch filling", 240),
                   ("Maturity", 300), ("Harvest", 330)],
        "yield_t_ha": (25.0, 40.0), "ideal_ph": (6.0, 7.5),
    },
    "coffee": {
        "name": "Coffee (Arabica/Robusta)", "season": "Plantation crop", "duration_days": 250,
        "sowing_windows": {"nursery": "Sep-Oct", "planting": "Jun-Aug"},
        "harvest": "Nov-Jan picking season",
        "water_need": "Medium-High (1250 mm, needs shade)", "target_moisture": 65,
        "fertilizer": {"urea": 45, "dap": 55, "mop": 40},
        "spacing": "2x2 m (Arabica)",
        "diseases": ["leaf_rust", "leaf_spot", "root_rot"],
        "stages": [("Blossom", 0), ("Berry set", 45), ("Marble stage", 120), ("Expansion", 180),
                   ("Cherry ripening", 230), ("Picking", 250)],
        "yield_t_ha": (0.8, 1.8), "ideal_ph": (5.5, 6.5),
    },
    "mango": {
        "name": "Mango", "season": "Perennial", "duration_days": 300,
        "sowing_windows": {"planting": "Jul-Aug"},
        "harvest": "Apr-Jun (varies by variety)",
        "water_need": "Medium (irrigation till fruiting)", "target_moisture": 45,
        "fertilizer": {"urea": 35, "dap": 35, "mop": 35},
        "spacing": "10x10 m",
        "diseases": ["powdery_mildew", "anthracnose", "leaf_spot"],
        "stages": [("Flowering", 0), ("Fruit set", 40), ("Pea stage", 80), ("Marble stage", 120),
                   ("Harvest maturity", 280), ("Harvest", 300)],
        "yield_t_ha": (6.0, 12.0), "ideal_ph": (5.5, 7.5),
    },
}

# ---------------- Disease & pest knowledge base ----------------
DISEASES = {
    "early_blight": {
        "name": "Early Blight", "pathogen": "Alternaria solani", "type": "fungal",
        "symptoms": "Dark brown concentric-ring (target) spots on older leaves, starting from the bottom.",
        "conditions": "Warm (24-29°C), humid weather with wet leaves",
        "severity_range": (0.2, 0.8),
        "prevention": [
            "Remove and destroy affected lower leaves; do not compost them",
            "Mulch to prevent soil splash onto leaves",
            "Water at the base in the morning so leaves dry quickly",
            "Spray chlorothalonil 2 g/L or copper oxychloride 2.5 g/L at 7-day intervals",
            "Rotate with non-solanaceous crops for 2-3 seasons",
        ],
    },
    "late_blight": {
        "name": "Late Blight", "pathogen": "Phytophthora infestans", "type": "oomycete",
        "symptoms": "Water-soaked greasy patches with white fungal growth on leaf undersides; rapid blackening.",
        "conditions": "Cool nights (<15°C), high humidity, fog or drizzle",
        "severity_range": (0.3, 0.95),
        "prevention": [
            "Spray cymoxanil + mancozeb 3 g/L or metalaxyl + mancozeb 2.5 g/L immediately",
            "Improve airflow; avoid overhead irrigation",
            "Destroy volunteer plants and infected debris",
            "Scout the field every 2-3 days during cool, humid spells",
        ],
    },
    "leaf_mold": {
        "name": "Leaf Mold", "pathogen": "Passalora fulva", "type": "fungal",
        "symptoms": "Pale yellowish upper spots with olive-grey fuzzy growth underneath.",
        "conditions": "Humidity above 85% in polyhouses and dense canopies",
        "severity_range": (0.15, 0.6),
        "prevention": [
            "Ventilate and dehumidify; prune lower leaves",
            "Spray chlorothalonil 2 g/L; keep 7-day schedule",
            "Space plants for airflow; drip-irrigate only at the base",
        ],
    },
    "leaf_rust": {
        "name": "Leaf Rust (Coffee)", "pathogen": "Hemileia vastatrix", "type": "fungal",
        "symptoms": "Yellow-orange powdery patches on leaf undersides; premature leaf drop.",
        "conditions": "Warm, wet weather; shaded dense canopy",
        "severity_range": (0.2, 0.7),
        "prevention": [
            "Spray copper fungicide (bordeaux mixture 1%) before monsoon onset",
            "Prune the canopy; regulate shade",
            "Collect and burn fallen infected leaves",
        ],
    },
    "blast": {
        "name": "Blast", "pathogen": "Pyricularia oryzae", "type": "fungal",
        "symptoms": "Diamond-shaped grey lesions with brown margins on leaves or neck nodes.",
        "conditions": "Humid, cloudy spells with cool nights and excess nitrogen",
        "severity_range": (0.2, 0.85),
        "prevention": [
            "Spray tricyclazole 0.6 g/L or carbendazim 1 g/L at first sign",
            "Avoid excess nitrogen; keep fields drained where possible",
            "Use blast-tolerant varieties next season",
        ],
    },
    "rust": {
        "name": "Rust", "pathogen": "Puccinia / Phakospora spp.", "type": "fungal",
        "symptoms": "Raised reddish-brown pustules that rupture and powder the leaf surface.",
        "conditions": "Warm days, high humidity, dense foliage",
        "severity_range": (0.2, 0.7),
        "prevention": [
            "Spray propiconazole 1 ml/L or tebuconazole 1 ml/L",
            "Improve spacing and airflow",
            "Remove heavily infected plants at the edges first",
        ],
    },
    "leaf_spot": {
        "name": "Leaf Spot", "pathogen": "Cercospora / Septoria spp.", "type": "fungal",
        "symptoms": "Small circular brown-black spots with yellow halos, merging into larger patches.",
        "conditions": "Warm, wet weather with splashing rain",
        "severity_range": (0.1, 0.65),
        "prevention": [
            "Spray mancozeb 2.5 g/L at 10-day intervals",
            "Avoid overhead watering; mulch against soil splash",
            "Practice crop rotation and remove old infected leaves",
        ],
    },
    "powdery_mildew": {
        "name": "Powdery Mildew", "pathogen": "Erysiphe / Oidium spp.", "type": "fungal",
        "symptoms": "White talc-like powder coating the upper leaf surface; leaves yellow and drop.",
        "conditions": "Dry days with cool, humid nights; dense growth",
        "severity_range": (0.1, 0.6),
        "prevention": [
            "Spray wettable sulphur 2 g/L or hexaconazole 1 ml/L",
            "Avoid water stress; prune for light and airflow",
            "Do not apply sulphur above 32°C to avoid scorching",
        ],
    },
    "leaf_curl": {
        "name": "Leaf Curl (viral)", "pathogen": "Begomovirus (whitefly-transmitted)", "type": "viral",
        "symptoms": "Upward curling, puckering, vein thickening and stunted new growth.",
        "conditions": "Whitefly pressure in warm, dry seasons",
        "severity_range": (0.25, 0.85),
        "prevention": [
            "No cure for virus: uproot and destroy infected plants immediately",
            "Control the whitefly vector: yellow sticky traps + imidacloprid 0.3 ml/L",
            "Cover seedlings with fine insect netting; plant refugia",
        ],
    },
    "bacterial_wilt": {
        "name": "Bacterial Wilt", "pathogen": "Ralstonia solanacearum", "type": "bacterial",
        "symptoms": "Sudden wilt starting with top leaves; milky ooze from cut stem; no leaf yellowing first.",
        "conditions": "Warm, wet soils; injured roots",
        "severity_range": (0.4, 0.95),
        "prevention": [
            "No chemical cure: uproot and burn infected plants",
            "Drench soil with copper oxychloride 3 g/L around healthy plants",
            "Long rotation with maize or paddy; raise beds for drainage",
        ],
    },
    "root_rot": {
        "name": "Root / Collar Rot", "pathogen": "Rhizoctonia / Fusarium / Phytophthora spp.", "type": "fungal",
        "symptoms": "Yellowing from the bottom, wilting in the afternoon, brown rotten roots or collar.",
        "conditions": "Waterlogged or poorly drained soils",
        "severity_range": (0.3, 0.9),
        "prevention": [
            "Stop irrigation; open drainage channels immediately",
            "Drench with metalaxyl + mancozeb 3 g/L or carbendazim 2 g/L",
            "Seed treatment with Trichoderma viride 4-5 g/kg next sowing",
        ],
    },
    "anthracnose": {
        "name": "Anthracnose", "pathogen": "Colletotrichum spp.", "type": "fungal",
        "symptoms": "Sunken dark lesions on leaves, twigs and fruits with pink spore masses when wet.",
        "conditions": "Warm, wet weather, especially on panicles and fruits",
        "severity_range": (0.2, 0.8),
        "prevention": [
            "Spray carbendazim 1 g/L or chlorothalonil 2 g/L during flowering and fruit set",
            "Prune and burn infected twigs",
            "Pre-harvest sanitation of orchard floor",
        ],
    },
}

PESTS = {
    "aphids": {
        "name": "Aphids", "type": "sucking_pest",
        "symptoms": "Clusters on tender shoots; sticky honeydew, sooty mould, curled leaves.",
        "management": [
            "Spray neem oil 5 ml/L or imidacloprid 0.3 ml/L on colonies",
            "Install yellow sticky traps at 10/acre",
            "Conserve ladybird beetles and lacewings",
        ],
    },
    "whitefly": {
        "name": "Whitefly", "type": "sucking_pest",
        "symptoms": "Tiny white insects fly up when disturbed; yellowing leaves; virus spread.",
        "management": [
            "Yellow sticky traps; avoid excessive nitrogen",
            "Spray neem oil 5 ml/L alternating with diafenthiuron 1 g/L",
            "Uproot virus-infected plants promptly to reduce spread",
        ],
    },
    "thrips": {
        "name": "Thrips", "type": "sucking_pest",
        "symptoms": "Silvery streaks and speckling on leaves; distorted buds; black specks of frass.",
        "management": [
            "Blue sticky traps at 10/acre",
            "Spray spinosad 0.35 ml/L or neem oil 5 ml/L",
            "Avoid planting near flowering weeds",
        ],
    },
    "borer": {
        "name": "Stem / Fruit Borer", "type": "borer",
        "symptoms": "Entry holes with frass; wilting shoots; bored fruits with tunnelling.",
        "management": [
            "Remove and destroy affected shoots and fruits",
            "Install pheromone traps at 5/acre",
            "Spray emamectin benzoate 0.4 g/L at economic threshold",
        ],
    },
    "caterpillar": {
        "name": "Caterpillar (Helicoverpa / Spodoptera)", "type": "chewing_pest",
        "symptoms": "Irregular holes in leaves; larvae hiding under leaves or in soil by day.",
        "management": [
            "Hand-pick larvae in small plots; install bird perches",
            "Spray Bacillus thuringiensis (Bt) 2 g/L or indoxacarb 0.5 ml/L",
            "Light traps / pheromone traps for moth monitoring",
        ],
    },
    "mites": {
        "name": "Mites", "type": "sucking_pest",
        "symptoms": "Fine speckling, bronzing of leaf underside, webbing in severe cases.",
        "management": [
            "Spray wettable sulphur 2 g/L or abamectin 0.4 ml/L",
            "Maintain humidity; avoid water-stressed plants",
            "Do not repeat the same acaricide in consecutive sprays",
        ],
    },
}


def crop_info(crop):
    return CROPS.get((crop or "").lower())


def disease_info(key):
    return DISEASES.get(key)


def pest_info(key):
    return PESTS.get(key)
