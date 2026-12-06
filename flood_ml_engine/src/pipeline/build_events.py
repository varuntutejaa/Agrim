"""Builds historical_flood_events.csv from manually reviewed public sources (searched 6 Dec 2026).
Every row traces to a source URL. Nothing is inferred beyond what the source states; where a date is
derived from a weekday + publication date this is recorded in date_basis."""
import pandas as pd
from pathlib import Path as _P
ROOT = _P(__file__).resolve().parents[2]   # package root (flood_ml_engine/)


S = {
 "T23a": ("https://www.tribuneindia.com/news/haryana/65-mm-rain-has-gurugram-waterlogged-522791", "news_report"),
 "L23":  ("https://www.lokmattimes.com/national/gurugram-roads-turn-into-rivers-after-heavy-rain/amp", "news_wire_IANS"),
 "J23":  ("https://www.thedailyjagran.com/india/gurugram-waterlogging-traffic-snarls-in-several-areas-as-torrential-rain-continues-check-routes-to-avoid-10086753", "official_traffic_police_via_news"),
 "I23":  ("https://www.india.com/webstories/news/india/north-india-rains-weather-imd-issues-red-alert-for-several-states-delhi-gurugram-noida-faridabad-himachal-pradesh-haryana-jammu-and-kashmir-west-bengal-6157239/", "news_report"),
 "H23":  ("https://www.magzter.com/ja/stories/newspaper/Hindustan-Times/7-YEARS-AFTER-GURUJAM-FEW-LESSONS-LEARNT-MESS-GROWS", "news_report_resident_accounts"),
 "D24":  ("https://deccanherald.com/amp/story/india%2Fharyana%2Fgurugram-residents-face-heavy-waterlogging-traffic-woes-as-rains-lash-city-3085274", "official_GMDA_via_news"),
 "T24":  ("https://www.tribuneindia.com/news/haryana/heavy-rains-bring-ggram-to-a-standstill", "news_report"),
 "L24a": ("https://www.lokmattimes.com/national/heavy-rain-causes-waterlogging-in-gurugram-traffic-disrupted/amp/", "news_wire_IANS"),
 "L24b": ("https://www.lokmattimes.com/national/heavy-rainfall-causes-waterlogging-in-gurugram-vehicular-movement-affected/amp", "news_wire_IANS"),
 "L24c": ("https://www.lokmattimes.com/national/civic-agencies-claims-fall-flat-as-rain-inundates-gurugram-roads/amp", "news_wire_IANS"),
 "T24c": ("https://tribuneindia.com/news/third-rain-spell-in-a-week-leaves-gurugram-residents-in-despair", "news_report"),
 "N25":  ("https://www.newsdrum.in/national/after-heavy-rain-gurugram-issues-work-from-home-advisory-for-offices-to-avoid-traffic-congestion-9480973", "official_DC_and_traffic_police_posts_via_news"),
 "T25":  ("https://www.tribuneindia.com/news/haryana/its-jalgram-again-millennium-city-flooded-after-three-hour-downpour", "news_report"),
 "P25":  ("https://theprint.in/india/heavy-rain-brings-gurugram-to-a-standstill-roads-flooded-traffic-crawls/2685520", "news_wire_PTI"),
 "A25":  ("https://newsable.asianetnews.com/india/gurugram-hit-by-heavy-rainfall-orange-alert-issued-work-from-home-advised-gcw-articleshow-z0mmeko", "news_report"),
 "P25b": ("https://theprint.in/india/gurugram-rains-severe-waterlogging-leaves-roads-inundated-stranding-helpless-commuters/2709543", "news_report"),
 "B25":  ("https://www.businesstoday.in/india/story/gurugram-may-face-bangalores-fate-netizens-as-heavy-rains-waterlogging-mar-normal-life-492055-2025-09-02", "news_report"),
 "K25":  ("https://www.khaleejtimes.com/world/asia/india-gurugram-massive-traffic-jam-video", "official_GMDA_via_news"),
 "BS25": ("https://www.business-standard.com/india-news/heavy-rain-causes-waterlogging-in-gurugram-schools-shift-to-online-classes-125090200048_1.html", "news_report"),
 "X26":  ("https://www.newsx.com/india/gurugram-weather-today-police-advise-wfh-after-heavy-rain-triggers-waterlogging-gurugram-traffic-nh-48-route-check-whats-open-whats-closed-in-gurugram-246032/", "news_report"),
 "P26a": ("https://theprint.in/india/gurugram-flooded-after-heavy-rain-traffic-chaos-leaves-commuters-stranded/2981420/", "news_wire_PTI"),
 "P26b": ("https://theprint.in/india/gurugram-brief-spell-of-heavy-rain-douses-zero-waterlogging-claims-traffic-jams-halt-city/2999419/", "news_wire_PTI"),
 "P26c": ("https://theprint.in/india/governance/gurugrams-no-waterlogging-promise-sinks-rain-traps-even-cm-sainis-convoy/3006056/", "news_report"),
 "T26":  ("https://www.tribuneindia.com/news/haryana/97mm-rainfall-floods-millennium-city-again-old-gurugram-areas-worst-hit/", "news_report"),
 "TT26": ("https://telanganatoday.com/heavy-rain-triggers-waterlogging-traffic-chaos-in-delhi-ncr-flights-diverted", "news_wire_IANS"),
 "P26d": ("https://theprint.in/india/70-mm-rainfall-over-short-span-inundates-gurugram-road-cave-ins-unending-jams-compound-woes/3024709/", "news_wire_PTI"),
 "O26":  ("https://www.oneindia.com/india/gurugram-rain-nh-48-near-narsinghpur-waterlogged-traffic-slows-as-imd-issues-heavy-rain-warning-8196513.html", "news_report_PTI_video"),
 "DP26": ("https://dailypioneer.com/news/slug-lite/gurugram-drenched-in-hour-long-downpour-waterlogging-hits-key-routes-traffic-crawls?year=2026", "news_report"),
}

# rainfall events: id -> (date, city-level time, temporal precision, date basis, rainfall note)
EV = {
 "R2023-07-04": ("2023-07-04", "", "day", "stated (dateline 4 Jul; 'today')", "65 mm (Tribune)"),
 "R2023-07-09": ("2023-07-09", "06:00-08:00 IST (city gauge window)", "day", "stated", "71 mm Gurugram city 06:00-08:00; Wazirabad 149 mm"),
 "R2024-06-28": ("2024-06-28", "rain to 07:30 IST", "day", "stated", "30 mm Gurugram, 82 mm Sohna till 07:30"),
 "R2024-08-11": ("2024-08-11", "overnight to 08:30 IST", "part_of_day", "stated", "53 mm city till 08:30; >200 mm Wazirabad area"),
 "R2024-09-04": ("2024-09-04", "", "day", "stated (IANS 4 Sep 2024)", "not stated"),
 "R2024-09-06": ("2024-09-06", "from ~06:45 IST for ~3 h; gauge 05:00-10:00", "hour", "stated", "28 mm city 05:00-10:00"),
 "R2025-07-09": ("2025-07-09", "19:30-21:00 IST intense spell (103 mm); 19:00-07:00 total 133 mm", "hour", "stated (DC Gurugram advisory)", "133 mm in 12 h; 103 mm 19:30-21:00"),
 "R2025-07-31": ("2025-07-31", "", "day", "stated ('Thursday', ThePrint 31 Jul)", "66 mm city; 122 mm Kadipur/Harsaru"),
 "R2025-09-01": ("2025-09-01", "through Monday evening", "part_of_day", "stated", ">100 mm till Monday evening"),
 "R2026-07-07": ("2026-07-07", "afternoon; NH-48 cave-in 15:00-16:00 IST", "part_of_day", "stated (Tuesday; published 8 Jul)", "~82 mm"),
 "R2026-07-28": ("2026-07-28", "afternoon, ~40 min burst", "part_of_day", "stated", "35 mm in ~40 min"),
 "R2026-08-04": ("2026-08-04", "late afternoon, ~16:00 IST (approx., from linked post)", "part_of_day", "stated", "not stated (~1 h of rain)"),
 "R2026-08-07": ("2026-08-07", "", "day_inferred", "inferred: 'Friday' + publication 8 Aug 2026", "~97 mm"),
 "R2026-08-24": ("2026-08-24", "", "day", "stated (IANS 24 Aug 2026)", "not stated"),
 "R2026-08-25": ("2026-08-25", "evening; 70 mm in ~35 min", "part_of_day", "stated", "~70 mm in 35 min"),
 "R2026-09-05": ("2026-09-05", "afternoon; ~1 h downpour", "part_of_day", "stated (Saturday; PTI video 5 Sep 2026)", "~36 mm in one hour"),
}

rows = []
def add(ev, loc, hids, conf, confirmed, sev, depth, src, evidence, template=False, note=""):
    hids = hids if hids else [None]
    for h in hids:
        rows.append(dict(rain_event_id=ev, hotspot_id=h, reported_location=loc, confidence=conf,
                         confirmed=confirmed, severity=sev, depth=depth, src=src, evidence=evidence,
                         template=template, note=note))

CITY = "Gurugram (city-wide)"
U = "unmatched_not_in_inventory"
# ---------------- 2023
add("R2023-07-04", CITY, None, "city_level", "yes", "massive waterlogging; old Gurugram waterlogged for hours", "", "T23a", "65 mm rain caused widespread waterlogging and a 4 km jam on the expressway.")
add("R2023-07-04", "Rosewood City", [55, 56], "medium", "yes", "waterlogged (no depth)", "", "T23a", "Rosewood City listed among areas that stayed waterlogged.", note="locality match; inventory has C and D blocks only")
add("R2023-07-04", "Sector 31", [44], "low", "yes", "waterlogged", "", "T23a", "Sector 31 listed as waterlogged.", note="sector-level mention")
add("R2023-07-04", "Sector 17", [104, 105], "low", "yes", "waterlogged", "", "T23a", "Sector 17 listed as waterlogged.", note="sector-level; inventory has 17A and 17B")
for loc in ["Narsinghpur", "Signature Tower underpass", "Sohna Road", "Udyog Vihar", "Malibu Town", "MG Road", "Greenwood City, Sector 45"]:
    add("R2023-07-04", loc, None, U, "yes", "waterlogged", "", "T23a", f"{loc} named among waterlogged places.")

add("R2023-07-09", CITY, None, "city_level", "yes", "severe; WFH advisory issued by DC", "", "L23", "Heavy rain caused waterlogging at many junctions; DC advised work from home.")
add("R2023-07-09", "Sheetla Mata (Mandir) Road", [150], "high", "yes", "waterlogged; traffic affected", "", "J23", "Gurugram Traffic Police listed Sheetla Mata Mandir Road among waterlogged areas.", note="name match to 'Sheetla Mandir Road'; also listed by IANS")
add("R2023-07-09", "Sector 15", [42, 43, 45], "low", "yes", "waterlogging at junction", "", "L23", "Sector-15 listed among waterlogged junctions.", note="sector-level; 3 inventory points in Sector 15 Part II")
add("R2023-07-09", "Sector 31", [44], "low", "yes", "waterlogging at junction", "", "L23", "Sector-31 listed among waterlogged junctions.", note="sector-level")
add("R2023-07-09", "Sector 40", [46], "low", "yes", "waterlogging at junction", "", "L23", "Sector-40 listed among waterlogged junctions.", note="sector-level")
add("R2023-07-09", "Sector 10", [27, 28, 29], "low", "yes", "streets flooded, water entered some houses", "", "L23", "Sector 10 listed with flooded internal streets.", note="sector-level")
add("R2023-07-09", "Sector 10A", [30, 31, 32], "low", "yes", "streets flooded", "", "L23", "Sector 10A listed with flooded internal streets.", note="sector-level")
add("R2023-07-09", "Sector 39", [38, 39, 40], "low", "yes", "streets flooded", "", "L23", "Sector 39 listed with flooded internal streets.", note="sector-level")
add("R2023-07-09", "Sector 47", [36], "low", "yes", "streets flooded", "", "L23", "Sector 47 listed with flooded internal streets.", note="sector-level")
add("R2023-07-09", "Palam Vihar", [14, 15, 16], "low", "yes", "streets flooded", "", "L23", "Palam Vihar listed with flooded streets; also cited by india.com.", note="locality with 3 inventory blocks")
add("R2023-07-09", "Sector 4 / Sector 5 (low-lying houses)", [129, 130, 142, 143, 149], "low", "yes", "waterlogging in low-lying houses", "", "I23", "Low-lying houses in Sectors 4 and 5 reported waterlogged.", note="sector-level")
add("R2023-07-09", "DLF Phase 1 (low-lying houses)", [97], "low", "yes", "waterlogging in low-lying houses", "", "I23", "Low-lying houses in DLF phases 1 and 3 waterlogged.", note="hotspot 97 is near DLF-I; weak match")
add("R2023-07-09", "District courts", [114], "medium", "yes", "waterlogging (resident accounts)", "", "H23", "Residents reported waterlogging near the district courts on 9 July.", note="'Court road' hotspot; source is resident accounts in HT")
add("R2023-07-09", "Shivaji Nagar", [154], "medium", "yes", "waterlogging (resident accounts)", "", "H23", "Shivaji Nagar named among new waterlogging spots on 9 July.", note="locality match to 'Beri wala Bagh, Shivaji Nagar'")
add("R2023-07-09", "Sector 57", [50, 90], "low", "yes", "waterlogging (resident accounts)", "", "H23", "Sector 57 named among new waterlogging spots.", note="sector-level")
add("R2023-07-09", "Sector 51", [51], "low", "yes", "waterlogging (resident accounts)", "", "H23", "Sector 51 named among new waterlogging spots.", note="sector-level")
for loc, d, s in [("Narsinghpur service road / expressway", "knee-deep (~0.5 m)", "L23"), ("Rajiv Chowk underpass", "", "I23"),
                  ("Hero Honda Chowk", "", "L23"), ("Subhash Chowk (Sohna Road)", "", "J23"), ("Basai Chowk", "", "L23"),
                  ("Khandsa", "", "L23"), ("Sohna Road", "", "J23"), ("Bus Stand Road", "", "L23"), ("Police Line", "", "L23"),
                  ("Sadar Police Station area", "", "J23")]:
    add("R2023-07-09", loc, None, U, "yes", "knee-deep water" if d else ("underpass closed" if "underpass" in loc else "waterlogged"), d, s,
        f"{loc} reported waterlogged.", note="Subhash Chowk is NOT the Subhash Nagar hotspot (#122)" if "Subhash" in loc else ("Basai Chowk is not the Basai village hotspots (#20, #21)" if "Basai" in loc else ""))

# ---------------- 2024
add("R2024-06-28", CITY, None, "city_level", "yes", "waterlogging on expressway service road", "", "D24", "Heavy rain waterlogged parts of the city; GMDA reported clearing several stretches.")
add("R2024-06-28", "Sector 23/23A dividing road", [17], "low", "yes", "waterlogged, later cleared (GMDA)", "", "D24", "GMDA said waterlogging along the Sector 23/23A dividing road had been cleared.", note="hotspot 17 is 'Sec 23 near Ansal Plaza'; road-level vs point-level")
for loc in ["Signature Tower", "Gold Souq", "Delhi-Gurugram Expressway service road"]:
    add("R2024-06-28", loc, None, U, "yes", "waterlogged, later cleared", "", "D24", f"{loc} waterlogging reported/cleared.")

add("R2024-08-11", CITY, None, "city_level", "yes", "severe; houses and cars damaged in places", "", "T24", "Over 200 mm in the Wazirabad area flooded roads, underpasses and homes.")
add("R2024-08-11", "Sheetla Mata Mandir Road", [150], "high", "yes", "among worst-affected", "", "T24", "Tribune named Sheetla Mata Mandir Road among the worst-affected areas.")
add("R2024-08-11", "Sushant Lok", [93, 94, 98, 48], "low", "yes", "worst affected; houses and cars damaged", "", "T24", "Sushant Lok described as worst affected.", note="locality with phases 1-3; inventory points in SL-1 and SL-3")
add("R2024-08-11", "Sector 10 internal roads", [27, 28, 29], "low", "yes", "deluged", "", "T24", "Internal roads of Sector 10 deluged.", note="sector-level")
add("R2024-08-11", "Sector 15 internal roads", [42, 43, 45], "low", "yes", "deluged", "", "T24", "Internal roads of Sector 15 deluged.", note="sector-level")
add("R2024-08-11", "Sector 31 internal roads", [44], "low", "yes", "deluged", "", "T24", "Internal roads of Sector 31 deluged.", note="sector-level")
add("R2024-08-11", "Sector 23 (drain breach)", [17], "low", "yes", "stormwater drain breach", "", "T24", "A drain breach in Sector 23 affected nearby sectors.", note="sector-level")
for loc, hs in [("Palam Vihar", [14, 15, 16]), ("Sector 39", [38, 39, 40]), ("Sector 47", [36]), ("Sector 51", [51]), ("Sector 45", [100]),
                ("Sector 22", [13]), ("Sector 4", [129, 130]), ("Sector 5", [142, 143, 149]), ("Sector 40", [46])]:
    add("R2024-08-11", loc, hs, "low", "yes", "listed as waterlogged", "", "L24a", f"{loc} appears in the IANS list of waterlogged areas.", template=True,
        note="IANS list largely repeats its 9 Jul 2023 wording; treat as unconfirmed")
for loc in ["Narsinghpur (NH-8)", "Golf Course Road", "Huda Metro Road", "Khandsa Chowk", "Rajiv Chowk", "Medanta underpass (shut, pumps failed)"]:
    add("R2024-08-11", loc, None, U, "yes", "waterlogged", "", "T24", f"{loc} named among worst-affected places.")

add("R2024-09-04", CITY, None, "city_level", "yes", "waterlogging; GMDA activated pumps", "", "L24b", "Heavy rain waterlogged many points; GMDA deployed pumps.")
add("R2024-09-04", "Sheetla Mata Road", [150], "high", "yes", "most affected; GMDA pumps activated", "", "L24b", "Listed among most affected points; GMDA said pumps were running at Sheetla Mata Road.")
add("R2024-09-04", "Sarhaul", [6], "medium", "yes", "most affected point", "", "L24b", "Sarhaul listed among the most affected points.", note="hotspot 6 'Sarhol mod sector-18 T point'; village-level name")
add("R2024-09-04", "Sector 17-18 road", [104, 105, 7, 8], "low", "yes", "most affected point", "", "L24b", "Sector-17-18 road listed among most affected points.", note="road between sectors; 4 candidate points")
add("R2024-09-04", "Civil Lines", [115], "low", "yes", "most affected point", "", "L24b", "Civil Lines listed among most affected points.", note="hotspot 115 is 'Women Hostel, Civil Line'")
for loc in ["Rajiv Chowk underpass", "Hanuman Chowk", "Sohna Chowk", "Narsinghpur", "Jharsa crossing", "Ram Chowk", "Udyog Vihar", "Mahaveer Chowk", "Sanjay Gram Road"]:
    add("R2024-09-04", loc, None, U, "yes", "most affected point", "", "L24b", f"{loc} listed among most affected points.")

add("R2024-09-06", CITY, None, "city_level", "yes", "waterlogging in old Gurugram markets", "", "T24c", "Three hours of morning rain waterlogged several roads; MCG pumped water at key junctions.")
add("R2024-09-06", "Sector 4-5 Road", [129, 130, 142, 143, 149], "low", "yes", "waterlogged", "", "L24c", "Sector 4-5 Road listed as waterlogged.", note="road-level; second half of this IANS story repeats 2023 text and was NOT used")
for loc in ["Old Gurugram main markets", "NH-48", "Narsinghpur Chowk", "Mahavir Chowk", "HUDA Complex", "Railway Road", "New Railway Road"]:
    add("R2024-09-06", loc, None, U, "yes", "waterlogged", "", "L24c", f"{loc} listed as waterlogged.")
for loc in ["Rajiv Chowk", "Khandsa", "Hero Honda Chowk", "Millennium City Centre", "Subhash Chowk", "Pataudi Road"]:
    add("R2024-09-06", loc, None, U, "yes", "MCG deployed pumps", "", "T24c", f"MCG deployed men and machinery to pump water at {loc}.")

# ---------------- 2025
add("R2025-07-09", CITY, None, "city_level", "yes", "extremely intense spell; WFH advisory", "", "N25", "DC Gurugram reported 133 mm in 12 h incl. 103 mm in 90 minutes.")
add("R2025-07-09", "Sheetla Mata Mandir", [150], "high", "yes", "severe waterlogging", "", "N25", "Gurugram Traffic Police post listed Sheetla Mata Mandir among severely waterlogged areas on 9 July.")
add("R2025-07-09", "CRPF Chowk", [108], "medium", "yes", "severe waterlogging", "", "N25", "Traffic Police post listed CRPF Chowk among severely waterlogged areas.", note="name match to 'CRPF camp chowk'; distinct from CRPF Camp road Kadarpur (#81)")
add("R2025-07-09", "Vatika Chowk", [69], "medium", "yes", "waterlogging", "", "A25", "Vatika Chowk named as an area that saw waterlogging.", note="hotspot 69 is 'behind Shamshan ghat' near Vatika Chowk")
add("R2025-07-09", "Sector 10", [27, 28, 29], "low", "yes", "submerged", "", "T25", "Sector 10 listed among submerged roads.", note="sector-level")
add("R2025-07-09", "Sectors 30,31,40,45,47,51,22,23,4,5,12,13,48 (PTI list)", [44, 46, 100, 36, 51, 13, 17, 129, 130, 142, 143, 149], "low", "yes", "listed as waterlogged", "", "P25",
    "PTI repeated a sector list identical to the 11 Aug 2024 IANS list.", template=True, note="identical list across years; unconfirmed")
for loc, d in [("Subhash Chowk", "~2.5 ft (~0.76 m)"), ("Narsinghpur / NH-48 (7-8 km queue)", ""), ("Hero Honda Chowk", ""), ("Sector 37", ""),
               ("Sadar Bazaar", ""), ("Bus Adda road", ""), ("Golf Course Extension Road", ""), ("Palam Vihar-Kapashera border stretch", "")]:
    add("R2025-07-09", loc, None, U, "yes", "waterlogged", d, "P25" if loc in ("Subhash Chowk", "Narsinghpur / NH-48 (7-8 km queue)", "Sadar Bazaar", "Bus Adda road", "Golf Course Extension Road") else ("N25" if loc in ("Hero Honda Chowk", "Sector 37") else "T25"),
        f"{loc} reported waterlogged.")

add("R2025-07-31", CITY, None, "city_level", "yes", "knee-deep on key stretches; civil hospital waterlogged", "", "P25b", "66 mm on Thursday inundated roads; water drained within an hour in many places.")
add("R2025-07-31", "Sector 56 Road", [80], "low", "yes", "vehicles stuck / road almost submerged", "", "P25b", "Sector 56 Road named among stretches where vehicles were stuck.", note="hotspot 80 'E Block (Near Creek) Sec-55/56 Road'")
for loc, d in [("Narsinghpur NH-48 service lane", "3-4 ft (~0.9-1.2 m)"), ("Subhash Chowk", ""), ("Dwarka Expressway service lane near Sector 104", ""),
               ("Hero Honda Chowk", ""), ("Sohna Road", ""), ("Rajiv Chowk", ""), ("Golf Course Extension Road", ""), ("Udyog Vihar", ""), ("Old Gurugram-Delhi road", "")]:
    add("R2025-07-31", loc, None, U, "yes", "waterlogged", d, "P25b", f"{loc} reported waterlogged or nearly submerged.")

add("R2025-09-01", CITY, None, "city_level", "yes", "severe; 7 km jam; up to ~3 ft in some localities", "", "BS25", ">100 mm by Monday evening caused waterlogging and hours-long NH-48 jams.")
add("R2025-09-01", "Sheetla Mata Mandir road", [150], "high", "yes", "remained waterlogged", "", "B25", "Sheetla Mata Mandir road reported as remaining waterlogged.")
for loc, s, src in [("NH-48 main carriageway", "waterlogged, cleared by GMDA", "K25"), ("Narsinghpur service road", "storm water receding (GMDA)", "K25"),
                    ("Hero Honda Chowk", "severe flooding", "B25"), ("Sohna Road", "severe flooding", "B25"), ("Rajiv Chowk", "waterlogged streets", "BS25"),
                    ("Millennium City Centre", "waterlogged ('Sink City' protest)", "BS25")]:
    add("R2025-09-01", loc, None, U, "yes", s, "", src, f"{loc}: {s}.")

# ---------------- 2026
add("R2026-07-07", CITY, None, "city_level", "yes", "severe; road cave-in on NH-48; WFH advisory", "", "P26a", "First heavy spell (~82 mm) caused waterlogging, cave-ins and long jams.")
add("R2026-07-07", "Vatika Chowk", [69], "low", "unclear", "listed under 'heavy traffic/waterlogging'", "", "X26", "Vatika Chowk listed under roads with heavy traffic or waterlogging.", note="source does not separate traffic from waterlogging")
add("R2026-07-07", "Basai", [20, 21], "low", "unclear", "listed under 'heavy traffic/waterlogging'", "", "X26", "Basai listed under roads with heavy traffic or waterlogging.", note="village name only")
add("R2026-07-07", "NH-48 near Narsinghpur", None, U, "yes", "two lanes closed after cave-in", "", "X26", "Two lanes near Narsinghpur closed after a cave-in between 15:00 and 16:00.")

add("R2026-07-28", CITY, None, "city_level", "yes", ">50 areas waterlogged", "", "P26b", "35 mm in about 40 minutes waterlogged more than 50 areas.")
add("R2026-07-28", "New Colony", [156], "medium", "yes", "most severe; many roads submerged", "~3 ft (~0.9 m), locality-level", "P26b", "Many New Colony roads were under about three feet of water.", note="hotspot 156 'New Colony near Gaba Kothi'; depth is for the locality, not the exact point")
add("R2026-07-28", "Madanpuri", [118, 119], "medium", "yes", "water entered shops and homes", "", "P26b", "Madanpuri residents reported water entering shops and homes.", note="locality with 2 inventory points")
add("R2026-07-28", "Sector-4 Market", [129, 130], "medium", "yes", "water entered shops", "", "P26b", "Sector-4 Market named among waterlogged areas.", note="matches 'Huda Market near ICICI Bank, Sector-04' (129/130 are duplicate entries)")
add("R2026-07-28", "Chauma Road, Rajendra Park", [131, 132, 133, 134, 135, 136], "low", "yes", "several vehicles stalled", "~2 ft (~0.6 m) on Chauma Road", "P26b", "About two feet of water on Chauma Road in Rajendra Park.", note="Chauma Road is not one of the 6 Rajendra Park galis; depth applies to Chauma Road")
add("R2026-07-28", "Sector 5", [142, 143, 149], "low", "yes", "water entered shops/homes", "", "P26b", "Sector 5 named among affected areas.", note="sector-level")
add("R2026-07-28", "Sector 9A", [24, 25], "low", "yes", "water entered shops/homes", "", "P26b", "Sector 9A named among affected areas.", note="sector-level")
add("R2026-07-28", "Sector 10", [27, 28, 29], "low", "yes", "water entered shops/homes", "", "P26b", "Sector 10 named among affected areas.", note="sector-level")
add("R2026-07-28", "Sector 47", [36], "low", "yes", "water entered shops/homes", "", "P26b", "Sector 47 named among affected areas.", note="sector-level")
for loc, d in [("Hero Honda Chowk to Umang Bhardwaj Chowk", "~1.5 ft (~0.46 m)"), ("Daulatabad flyover service lanes", ""), ("Railway Road", ""), ("New Palam Vihar", "")]:
    add("R2026-07-28", loc, None, U, "yes", "waterlogged", d, "P26b", f"{loc} reported waterlogged.")
add("R2026-07-28", "SPR, AIT Chowk, Narsinghpur", None, U, "no_prolonged", "water did not stagnate for long (attributed to drainage works)", "", "P26b",
    "Report says drainage work prevented prolonged stagnation at these points.", note="partial negative; not inventory hotspots")

add("R2026-08-04", CITY, None, "city_level", "yes", "about 1 h of rain; CM convoy caught in waterlogged snarl", "", "P26c", "An hour of late-afternoon rain caused waterlogging; CM convoy stuck near Sheetla Mata temple.")
add("R2026-08-04", "Near Sheetla Mata temple", [150], "high", "yes", "waterlogged stretch; CM convoy stuck", "", "P26c", "CM convoy was caught on a waterlogged stretch near Sheetla Mata temple.")
add("R2026-08-07", CITY, None, "city_level", "yes", "old Gurugram worst hit; WFH advisory", "", "T26", "Nearly 97 mm flooded old Gurugram for a second day.")
add("R2026-08-07", "Sheetla Mata Road", [150], "high", "yes", "worst-affected stretch", "", "T26", "Sheetla Mata Road called the city's worst-affected stretch.")
add("R2026-08-24", CITY, None, "city_level", "yes", "massive waterlogging; WFH and online classes", "", "TT26", "Heavy rain caused waterlogging; offices told to work from home.")
add("R2026-08-24", "Sheetla Mata Road", [150], "high", "yes", "among worst affected", "", "TT26", "Sheetla Mata Road among the worst-affected locations.")
add("R2026-08-25", CITY, None, "city_level", "yes", "roads and underpasses submerged; 2 cave-ins", "", "P26d", "About 70 mm in 35 minutes inundated several areas.")
add("R2026-08-25", "Subhash Chowk", None, U, "yes", "15 vehicles incl. 9 school buses stranded", "", "P26d", "School buses with children stranded in waterlogging at Subhash Chowk.")
add("R2026-09-05", CITY, None, "city_level", "yes", "waterlogging on key routes", "", "DP26", "About 36 mm in an hour caused waterlogging and slow traffic.")
add("R2026-09-05", "Sheetla Mata Temple area", [150], "high", "yes", "significant waterlogging (PTI video)", "", "O26", "PTI video showed waterlogging around the Sheetla Mata Temple area.")
add("R2026-09-05", "NH-48 near Narsinghpur", None, U, "yes", "waterlogged; traffic slowed", "", "O26", "NH-48 near Narsinghpur reported waterlogged.")

# ---------------- assemble
d = pd.DataFrame(rows)
static = pd.read_csv(ROOT / "data/hotspots/hotspots_enriched_final.csv")
names = static.set_index("hotspot_id")
d["hotspot_id"] = d.hotspot_id.astype("Int64")
d["matched_hotspot_name"] = d.hotspot_id.map(lambda h: names.at[h, "hotspot_name_clean"] if pd.notna(h) else "")
d["hotspot_geo_eligible"] = d.hotspot_id.map(lambda h: bool(names.at[h, "geo_extraction_eligible"]) if pd.notna(h) else pd.NA)

def label(r):
    if r.confidence == "city_level": return "city_level_event_context"
    if r.confidence == U: return "outside_inventory_context"
    if r.confirmed != "yes": return "unknown"
    if r.template: return "candidate_positive_needs_verification"
    if r.confidence == "high": return "verified_positive"
    if r.confidence == "medium": return "probable_positive_needs_verification"
    return "candidate_positive_needs_verification"
d["label_class"] = d.apply(label, axis=1)

d["event_date"] = d.rain_event_id.map(lambda e: EV[e][0])
d["event_time_if_available"] = d.rain_event_id.map(lambda e: (EV[e][1] + " [city-level timing, not location-specific]") if EV[e][1] else "")
d["temporal_precision"] = d.rain_event_id.map(lambda e: EV[e][2])
d["date_basis"] = d.rain_event_id.map(lambda e: EV[e][3])
d["city_rainfall_reported"] = d.rain_event_id.map(lambda e: EV[e][4])
d["source_url"] = d.src.map(lambda s: S[s][0])
d["source_type"] = d.src.map(lambda s: S[s][1])
d["needs_manual_verification"] = ~d.label_class.isin(["verified_positive", "city_level_event_context", "outside_inventory_context"])
d["possible_recycled_text"] = d.template
d = d.rename(columns=dict(confirmed="waterlogging_confirmed", severity="reported_severity", depth="flood_depth_if_available",
                          evidence="supporting_evidence", confidence="location_match_confidence", note="match_notes"))
d = d.sort_values(["event_date", "location_match_confidence", "hotspot_id"], key=lambda s: s if s.name != "location_match_confidence"
                  else s.map({"city_level": 0, "high": 1, "medium": 2, "low": 3, U: 4}), na_position="last").reset_index(drop=True)
d.insert(0, "event_id", [f"EV{i:04d}" for i in range(1, len(d) + 1)])
cols = ["event_id", "hotspot_id", "reported_location", "event_date", "event_time_if_available", "waterlogging_confirmed",
        "reported_severity", "flood_depth_if_available", "source_url", "source_type", "supporting_evidence",
        "location_match_confidence", "temporal_precision",
        "label_class", "needs_manual_verification", "rain_event_id", "matched_hotspot_name", "hotspot_geo_eligible",
        "match_notes", "possible_recycled_text", "date_basis", "city_rainfall_reported"]
d[cols].to_csv(ROOT / "data/events/historical_flood_events.csv", index=False)

# ---------------- summary
print(len(d), "rows;", d.rain_event_id.nunique(), "rainfall events")
print(d.label_class.value_counts().to_string())
hs = d[d.hotspot_id.notna()]
for lab in ["verified_positive", "probable_positive_needs_verification", "candidate_positive_needs_verification"]:
    x = hs[hs.label_class == lab]
    print(f"\n{lab}: rows={len(x)} unique hotspots={x.hotspot_id.nunique()} events={x.rain_event_id.nunique()} pairs={x[['hotspot_id','rain_event_id']].drop_duplicates().shape[0]}")
    print(sorted(x.hotspot_id.unique().tolist()))
rel = hs[hs.label_class.isin(["verified_positive", "probable_positive_needs_verification"])]
print("\nhigh+medium: hotspots", rel.hotspot_id.nunique(), "events", rel.rain_event_id.nunique(), "pairs", rel[['hotspot_id','rain_event_id']].drop_duplicates().shape[0])
print("geo-eligible among high+medium:", rel.drop_duplicates('hotspot_id').hotspot_geo_eligible.value_counts().to_dict())
print(rel.groupby('hotspot_id').rain_event_id.nunique().sort_values(ascending=False).to_string())
print("\nunmatched named locations:", d[d.location_match_confidence == U].reported_location.nunique())
print("verified negatives:", (d.waterlogging_confirmed == "no").sum())
