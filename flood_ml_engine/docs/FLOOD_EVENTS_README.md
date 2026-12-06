# historical_flood_events.csv: method and label definitions

The searches were run on 6 Dec 2026 and cover the June–September monsoon of 2023, 2024, 2025 and 2026. The file has 219 rows covering 16 rainfall events, from 28 public sources. Each row is one place named in one source for one rainfall event.

## Sources

- **Reports quoting the agencies:** news coverage quoting the MCG, GMDA, the Deputy Commissioner (DC) of Gurugram and Gurugram Traffic Police.
- **Independent news reports:** The Tribune, ThePrint, Business Today, Hindustan Times and others.
- **Wire copy:** IANS and PTI stories as republished by other outlets.

**Gaps:**
- No raw MCG or GMDA complaint logs, Swachhta app records or helpline data were publicly available.
- Official X posts were used only where a news article quotes them.
- Searches were run in English only. Hindi-language local coverage, such as Amar Ujala and Dainik Bhaskar, could add more locations.

## How places were matched to hotspots

| `location_match_confidence` | Rule |
|---|---|
| `high` | The source names the same road or landmark as one inventory hotspot. For example, "Sheetla Mata (Mandir) Road" matches #150 "Sheetla Mandir Road". |
| `medium` | A locality or junction that clearly corresponds to one or two hotspots: Rosewood City, CRPF Chowk, Vatika Chowk, Shivaji Nagar, district courts, Sarhaul, New Colony, Madanpuri, and Sector-4 Market. |
| `low` | Only a sector or large locality is named. One row is written for each hotspot in that area, and none of them is confirmed. |
| `unmatched_not_in_inventory` | A named place that isn't in the MCG list, such as Narsinghpur/NH-48, Subhash Chowk, Hero Honda Chowk, Rajiv Chowk or Basai Chowk. These rows are kept as context. |
| `city_level` | One row per rainfall event recording the date, the city rainfall and the source. |

**Place names that look like hotspots but aren't:**
- **Subhash Chowk** is on Sohna Road. It is not hotspot #122, Subhash Nagar.
- **Basai Chowk** is not the Basai Village hotspots, #20 and #21.

## Label classes (`label_class`)

| Class | Meaning | Rows | Hotspots | Rainfall events |
|---|---|---|---|---|
| `verified_positive` | A high-confidence match, waterlogging explicitly reported, and the date known to the day | 9 | 1 (#150) | 9 |
| `probable_positive_needs_verification` | A medium-confidence match | 12 | 12 (11 distinct places, because #129 and #130 are duplicate entries) | 5 |
| `candidate_positive_needs_verification` | A sector-level match, or a source using recycled wire text | 100 | 48 | 9 |
| `unknown` | The source mixes traffic and waterlogging, for example "heavy traffic/waterlogging" | 3 | 3 | 1 |
| `verified_negative` | A source explicitly says the place was not waterlogged | **0** | 0 | 0 |
| `outside_inventory_context` / `city_level_event_context` | Not labels for hotspots | 79 + 16 | – | – |

**Absence of a report is not a negative label.** Every hotspot and event combination that is missing from this file is unknown. The only explicit non-waterlogging statement found is ThePrint's report for 28 Jul 2026 that water didn't stay long at SPR, AIT Chowk and Narsinghpur. That is a partial negative, and those places aren't in the inventory.

## Quality problems found

1. **Recycled wire text.**
   - The IANS story for 9 Jul 2023 lists a set of places. Much of the same list appears again, word for word, in IANS stories for 11 Aug 2024 and 6 Sep 2024, which also repeats the 2023 "knee-deep water" line.
   - PTI's sector list for 10 Jul 2025, "Sectors 30, 31, 40, 45, 47, 51, 22, 23, 4, 5, 12, 13 and 48", is identical to IANS's list for 11 Aug 2024.
   - These rows have `possible_recycled_text = TRUE` and are never counted as verified.
2. **One date is inferred.** For 7 Aug 2026, the source only says "Friday". The date was worked out from the publication date of 8 Aug, and `date_basis` records this.
3. **Times are city-wide.** Where a source gives a time, it is for the rain over the whole city, such as 19:30–21:00 IST on 9 Jul 2025. No source gives the time a particular hotspot flooded, and the `event_time_if_available` column says so in every row.
4. **Few depths are tied to inventory places.** Water depths are reported for only five places:
   - New Colony, about 3 ft (#156)
   - Chauma Road in Rajendra Park, about 2 ft. This is a candidate for the Rajendra Park hotspots, but Chauma Road isn't one of them.
   - Subhash Chowk, about 2.5 ft (not in the inventory)
   - Narsinghpur, 3–4 ft (not in the inventory)
   - Hero Honda Chowk to Umang Bhardwaj Chowk, about 1.5 ft (not in the inventory)
5. **The best-labelled hotspot has no geo or weather features.** Hotspot #150 has 9 of the 9 verified events, but its coordinates were copied from #151 in the MCG PDF. It was excluded from geo and weather extraction and needs a verified GPS point first.

## Out of scope

The pre-monsoon events of 24 May 2025 (74 mm) and May 2026 were not included, because they fall outside the June–September window.
