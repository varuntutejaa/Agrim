"""One shape for the MCG flood-risk engine's results, live and in the simulator.

Agrim has one risk system: the MCG flood-risk engine (flood_ml_engine/). Both of its uses give every
MCG hotspot the same fields, so the map, the hotspot card, the home page, the MCG desk, alerts, route
checks and Agrim Sathi all read the same thing:

  live       api/engine_live.py: the engine's ERA5 model on forecast rain (ECMWF, GFS, ICON)
  simulator  api/engine.py: a replay of the IMERG satellite rain recorded then (not a forecast)

Each hotspot, for each 24 h window (next_24h, day_2):
  level     GREEN / YELLOW / ORANGE / RED from the engine's hazard x vulnerability warning matrix, or
            UNAVAILABLE (grey): not assessable, or no usable weather data. Missing data is never GREEN.
  label     Low / Moderate / High / Severe risk, or Information unavailable (English and Hindi); with the
            level's travel advice for residents and MCG's action, once per level in the result's "levels"
  onset_at  the first hour at YELLOW or above in the window; peak_at the hour of the highest risk
            (both only when the level is above GREEN)
  rain      rain at the hotspot's weather cell in the window: total and wettest hour
  reasons   plain-language reasons: the rain components that drove the hazard at the peak hour, then
            the place (MCG's documented cause, the terrain / land-cover driver, its vulnerability quartile)
  details   hazard, vulnerability V, risk = hazard x (floor + (1 - floor) x V/100), the hazard components,
            the K-Means vulnerability profile, flags (and, live, every weather model's level)
Risk and hazard indices are relative severity, NOT probabilities of waterlogging.
"""
import math

LEVELS = ["GREEN", "YELLOW", "ORANGE", "RED"]
ALL_LEVELS = LEVELS + ["UNAVAILABLE"]
RANK = {k: i for i, k in enumerate(LEVELS)}

LABEL = {
    "GREEN": {"en": "Low risk", "hi": "कम जोखिम"},
    "YELLOW": {"en": "Moderate risk", "hi": "मध्यम जोखिम"},
    "ORANGE": {"en": "High risk", "hi": "उच्च जोखिम"},
    "RED": {"en": "Severe risk", "hi": "गंभीर जोखिम"},
    "UNAVAILABLE": {"en": "Information unavailable", "hi": "जानकारी उपलब्ध नहीं"},
}

ADVICE = {
    "GREEN": {"en": "Low risk from the rain in this window. Travel as usual, but take care in any sudden heavy shower.",
              "hi": "इस समय की बारिश से जोखिम कम है। सामान्य रूप से यात्रा करें, पर अचानक तेज़ बारिश में सावधानी रखें।"},
    "YELLOW": {"en": "Some water on the road is possible in heavy rain. Allow extra time and don't drive through standing water.",
               "hi": "तेज़ बारिश में सड़क पर पानी भर सकता है। ज़्यादा समय लेकर चलें और भरे पानी में गाड़ी न चलाएँ।"},
    "ORANGE": {"en": "High risk of waterlogging around the peak time. Avoid this spot then if you can, or take another road.",
               "hi": "सबसे ज़्यादा जोखिम के समय जलभराव का ख़तरा ज़्यादा है। हो सके तो उस समय यह जगह टालें या दूसरा रास्ता लें।"},
    "RED": {"en": "Severe waterlogging risk. Avoid this spot during and after the heavy rain; never drive or walk through "
                  "water whose depth you can't see.",
            "hi": "गंभीर जलभराव का ख़तरा। तेज़ बारिश के दौरान और बाद में यह जगह टालें; जिस पानी की गहराई न दिखे, "
                  "उसमें न गाड़ी चलाएँ, न पैदल जाएँ।"},
    "UNAVAILABLE": {"en": "No risk assessment for this spot right now. That does not mean it is safe: check conditions before you go.",
                    "hi": "इस जगह का अभी कोई आकलन नहीं है। इसका मतलब यह नहीं कि जगह सुरक्षित है: जाने से पहले हालात देख लें।"},
}

# MCG's documented causes (flood_ml_engine cause_category), in plain words.
CAUSE = {
    "low_lying": ("low-lying spot", "निचला इलाका"),
    "silted_drain": ("silted drains", "गाद से भरी नालियाँ"),
    "drain_blockage": ("blocked drain line", "नाली में रुकावट"),
    "no_drainage": ("no storm-water drain", "बरसाती नाली नहीं"),
    "gmda_drain_overflow": ("GMDA trunk drain overflows", "GMDA का मुख्य नाला उफनता है"),
    "external_runoff": ("runoff from higher ground", "ऊँचाई से बहकर आता पानी"),
}
# The engine's K-Means vulnerability profiles (cluster_name), in plain words.
PROFILE = {
    "low-lying old-city, dense built-up, high documented drainage deficit":
        ("low-lying old city, dense, with documented drainage problems", "निचला पुराना शहर, घनी बसावट, दर्ज नाली समस्याएँ"),
    "mid-elevation, mixed cover, lighter documented deficit":
        ("mid-elevation, mixed land cover, fewer documented drainage problems", "मध्यम ऊँचाई, मिली-जुली ज़मीन, कम दर्ज नाली समस्याएँ"),
    "upland south/east, open / peri-urban":
        ("higher ground in the south and east, open or peri-urban", "दक्षिण और पूर्व की ऊँची ज़मीन, खुला या शहर-किनारे का इलाका"),
}
TIER = {
    "Q1 lowest": ("among the least vulnerable quarter of MCG's listed spots", "MCG की सूची की सबसे कम संवेदनशील चौथाई जगहों में"),
    "Q2": ("below-median vulnerability among MCG's listed spots", "MCG की सूची में औसत से कम संवेदनशील"),
    "Q3": ("above-median vulnerability among MCG's listed spots", "MCG की सूची में औसत से ज़्यादा संवेदनशील"),
    "Q4 highest": ("among the most vulnerable quarter of MCG's listed spots", "MCG की सूची की सबसे संवेदनशील चौथाई जगहों में"),
    "provisional (cause unknown)": ("vulnerability provisional: MCG gives no cause", "संवेदनशीलता अस्थायी: MCG ने कारण नहीं दिया"),
}
UNAVAILABLE_WHY = {
    "not_scored_unverified_coordinates": ("MCG's coordinates for this spot aren't verified, so the engine can't place it on the weather grid.",
                                          "इस जगह के MCG निर्देशांक सत्यापित नहीं हैं, इसलिए इंजन इसे मौसम ग्रिड पर नहीं रख सकता।"),
    "not_scored_missing_coordinates": ("MCG's list gives no location for this spot, so the engine can't assess it.",
                                       "MCG की सूची में इस जगह की लोकेशन नहीं है, इसलिए इंजन इसका आकलन नहीं कर सकता।"),
    "no_weather": ("No usable weather data for this window, so no assessment.", "इस समय के लिए उपयोगी मौसम डेटा नहीं, इसलिए आकलन नहीं।"),
    "no_forecast": ("No recent forecast could be loaded, so no assessment.", "हाल का पूर्वानुमान नहीं मिल सका, इसलिए आकलन नहीं।"),
    "not_linked": ("This map point isn't linked to a record in the engine.", "यह बिंदु इंजन के किसी रिकॉर्ड से नहीं जुड़ा है।"),
}


def num(x, nd: int = 1):
    """A rounded float, or None for missing values."""
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else round(x, nd)


def _txt(code: str, en: str, hi: str) -> dict:
    return {"code": code, "en": en, "hi": hi}


def weather_reasons(c: dict, basis: str) -> list[dict]:
    """Why the hazard was what it was at the peak hour, from the engine's components.
    c: c_intensity, c_accumulation, c_anomaly_wet, c_wetness, anomaly_pct, rain_3h_mm, rain_24h_mm.
    basis: "forecast" or "recorded" (which rain the numbers are)."""
    tag_en, tag_hi = ("forecast", "पूर्वानुमान") if basis == "forecast" else ("recorded", "दर्ज")
    parts = []
    ci, ca, cn = (c.get(k) or 0.0 for k in ("c_intensity", "c_accumulation", "c_anomaly_wet"))
    r3, r24, pct = c.get("rain_3h_mm"), c.get("rain_24h_mm"), c.get("anomaly_pct")
    if ci > 0 and r3 is not None:
        parts.append((0.45 * ci, _txt("burst", f"Heavy bursts of rain: about {r3:.0f} mm within 3 hours ({tag_en})",
                                      f"तेज़ बौछारें: 3 घंटे में लगभग {r3:.0f} मिमी बारिश ({tag_hi})")))
    if ca > 0 and r24 is not None:
        parts.append((0.35 * ca, _txt("long_rain", f"A lot of rain over the day: about {r24:.0f} mm in 24 hours ({tag_en})",
                                      f"दिन भर में भारी बारिश: 24 घंटे में लगभग {r24:.0f} मिमी ({tag_hi})")))
    if cn > 0 and pct is not None:
        p = math.floor(pct * 100)
        parts.append((0.20 * cn, _txt("unusual", f"Unusual rain pattern: more extreme than {p}% of monsoon hours in 2023-25 "
                                                 "(the engine's anomaly model)",
                                      f"असामान्य बारिश: 2023-25 के मानसून के {p}% घंटों से ज़्यादा असामान्य (इंजन का एनॉमली मॉडल)")))
    out = [t for w, t in sorted(parts, key=lambda x: -x[0]) if w >= 0.03][:2]
    if out and (c.get("c_wetness") or 0) >= 0.5:
        out.append(_txt("wet_ground", "The ground is already wet, so less water soaks in",
                        "ज़मीन पहले से गीली है, इसलिए पानी कम सोखा जाएगा"))
    if not out:
        out.append(_txt("little_rain", f"Little or no heavy rain {tag_en} here in this window",
                        f"इस समय यहाँ तेज़ बारिश कम या नहीं ({tag_hi})"))
    return out


def place_reasons(v: dict) -> list[dict]:
    """What makes the place itself vulnerable (the engine's static vulnerability table)."""
    out = []
    causes = [x for x in str(v.get("cause") or "").split(";") if x in CAUSE]
    if causes:
        out.append(_txt("cause", "Known waterlogging spot: " + ", ".join(CAUSE[x][0] for x in causes) + " (MCG's list)",
                        "जानी-पहचानी जलभराव जगह: " + ", ".join(CAUSE[x][1] for x in causes) + " (MCG सूची)"))
    else:
        out.append(_txt("cause", "Known waterlogging spot on MCG's list (cause not documented)",
                        "MCG की सूची की जलभराव जगह (कारण दर्ज नहीं)"))
    built = v.get("builtup_pct")
    if v.get("top_driver") == "imperviousness" and built is not None:
        out.append(_txt("paved", f"Mostly paved and built-up around it ({built:.0f}% within 250 m), so rain runs off quickly",
                        f"आसपास ज़्यादातर पक्की ज़मीन और इमारतें (250 मी में {built:.0f}%), इसलिए पानी जल्दी बहकर जमा होता है"))
    tier = TIER.get(v.get("tier") or "")
    if tier:
        out.append(_txt("tier", tier[0][0].upper() + tier[0][1:], tier[1]))
    return out


def static_info(r) -> dict:
    """The static vulnerability fields Agrim shows, from a row of the engine's vulnerability table."""
    g = lambda k: getattr(r, k, None)                                # noqa: E731
    ok = lambda x: x is not None and x == x                          # noqa: E731  (not NaN)
    prof = g("cluster_name")
    return {
        "ward": int(g("ward")) if ok(g("ward")) else None, "zone": int(g("zone")) if ok(g("zone")) else None,
        "V": num(g("static_vulnerability_index")), "tier": g("relative_vulnerability_tier") if ok(g("relative_vulnerability_tier")) else None,
        "rank": int(g("vulnerability_rank")) if ok(g("vulnerability_rank")) else None,
        "rank_stability": g("rank_stability") if ok(g("rank_stability")) else None,
        "profile": prof if ok(prof) else None, "profile_text": dict(zip(("en", "hi"), PROFILE[prof])) if prof in PROFILE else None,
        "top_driver": g("top_driver") if ok(g("top_driver")) else None, "cause": g("cause_category") if ok(g("cause_category")) else None,
        "builtup_pct": num(g("builtup_pct_250m"), 0), "status": g("vulnerability_status"),
    }


def assessed_row(base: dict, level: str, *, onset_at, peak_at, rain: dict, comp: dict, risk: dict,
                 basis: str, flags: list[str], extra: dict | None = None) -> dict:
    """A hotspot with an engine level for the window. Its label, advice and MCG action are the level's
    (the envelope's "levels"; label() / advice() here)."""
    st = base["static"]
    above = level in ("YELLOW", "ORANGE", "RED")
    return {
        "hotspot_id": base["hotspot_id"], "name": base["name"], "mcg_ids": base["mcg_ids"],
        "ward": st["ward"], "zone": st["zone"], "level": level,
        "onset_at": onset_at if above else None, "peak_at": peak_at if above else None, "rain": rain,
        "reasons": weather_reasons(comp, basis) + place_reasons(st),
        "details": {
            **risk, "V": st["V"], "tier": st["tier"], "rank": st["rank"], "rank_stability": st["rank_stability"],
            "profile": st["profile"], "profile_text": st["profile_text"], "top_driver": st["top_driver"], "cause": st["cause"],
            "components": {k: num(comp.get(src), 3) for k, src in (("intensity", "c_intensity"), ("accumulation", "c_accumulation"),
                                                                     ("anomaly", "c_anomaly_wet"), ("wetness", "c_wetness"),
                                                                     ("anomaly_pct", "anomaly_pct"))},
            "inputs": {k: num(comp.get(k), 3 if k == "soil_moisture" else 1) for k in ("rain_3h_mm", "rain_24h_mm", "soil_moisture")},
            "flags": flags, **(extra or {}),
        },
    }


def unavailable_row(base: dict, why: str, flags: list[str] | None = None, extra: dict | None = None) -> dict:
    """A hotspot without an assessment: grey, never green."""
    st = base.get("static") or {}
    en, hi = UNAVAILABLE_WHY.get(why, UNAVAILABLE_WHY["no_weather"])
    return {
        "hotspot_id": base["hotspot_id"], "name": base["name"], "mcg_ids": base["mcg_ids"],
        "ward": st.get("ward"), "zone": st.get("zone"), "level": "UNAVAILABLE",
        "onset_at": None, "peak_at": None, "rain": None, "reasons": [_txt(why, en, hi)],
        "details": {"V": st.get("V"), "tier": st.get("tier"), "profile": st.get("profile"), "profile_text": st.get("profile_text"),
                    "top_driver": st.get("top_driver"), "cause": st.get("cause"), "flags": flags or [], "unavailable": why, **(extra or {})},
    }


def counts(rows: list[dict]) -> dict:
    return {k: sum(1 for r in rows if r["level"] == k) for k in ALL_LEVELS}


def order_rows(rows: list[dict]) -> list[dict]:
    """Most serious first: level, then risk; unavailable last."""
    return sorted(rows, key=lambda r: (-(RANK.get(r["level"], -1)), -(r["details"].get("risk") or 0), r["name"] or ""))


def level_meta(actions: dict) -> dict:
    """What each level means, for legends and the desk."""
    return {k: {"label": LABEL[k], "advice": ADVICE[k], "action": actions.get(k)} for k in ALL_LEVELS}


def label(level: str, lang: str = "en") -> str:
    return LABEL.get(level, LABEL["UNAVAILABLE"])[lang]


def advice(level: str, lang: str = "en") -> str:
    return ADVICE.get(level, ADVICE["UNAVAILABLE"])[lang]
