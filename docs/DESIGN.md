# Design notes

Agrim looks like an Indian government portal, in the style of GIGW (the
Guidelines for Indian Government Websites): white pages, a tricolour band, a
navy navigation band, plain bordered cards and clear type in English and
Hindi. It must read as calm and trustworthy, never as a dashboard of tiles.

It must also never look like an *official* site. Every page carries the line
"A SustainX 2026 pilot. Not an official website of MCG or the Government of
India." in the top bar, and the footer repeats it. Agrim does not use the
State Emblem (its use is restricted by law), and no MCG or Government of
India logo or name appears as branding. The national flag appears once,
beside the Agrim name, drawn to the correct proportions and saffron side up.

## Page frame (every page)

1. **Tricolour band:** saffron, white and India green stripes across the top.
2. **Utility bar:** a "Skip to main content" link (shown on keyboard focus),
   the pilot notice, A− A A+ text size, and English / हिन्दी.
3. **Header:** the flag, "Agrim" in navy and the subtitle.
4. **Navigation band:** Home, Map, Community and About, then the MCG staff
   pages once signed in, each with an icon, white on navy. A saffron marker
   slides to the current page. About has a dropdown (`NavMenu.tsx`) with its
   five pages; click, Enter or Down opens, arrows move, Escape closes. The
   **Simulator** switch sits in the band (saffron when on). The risk engine's
   status sits on the right: green pulsing "Live" with the forecast's issue
   time, saffron "Simulator" in the replay, or saffron "Risk unavailable" when
   there is no usable forecast. On phones the band scrolls sideways without the
   dropdown, and the status is a short pill in the header.
5. **Footer** (Home, MCG desk, About): what Agrim is, useful links and the
   disclaimer.

## Tokens

`web/src/tokens.css` holds the system; `web/src/index.css` adds Agrim's own
colours and the shared components. MapLibre can't read CSS variables, so the
five risk levels' map colours are in `web/src/engine.ts` (`COLOR`), next to
their words (`LABEL`, `SHORT`) and pill classes (`STATUS`). Change the pills in
`index.css` and `COLOR` together.

| Token | Value | Use |
|-------|-------|-----|
| `paper` / `paper-2` / `paper-3` | #ffffff / #f4f6f9 / #eaeff5 | Page / utility bar, panels, wells / raised surfaces |
| `ink` / `ink-2` / `muted` | #1a1f29 / #3b4452 / #5e6878 | Text / secondary text / labels and captions (4.5:1 or more on white) |
| `rule`, `field-edge` | #d6dce4, #8792a2 | Hairlines / the edge of an input (3:1 on white) |
| `accent` (navy) | #0b3d91 | Buttons, links, focus ring, page titles, the navigation band |
| `accent-2` (saffron) | #ff9933 | The current-page underline, notices, Exercise and Assumption tags |
| `india-green` | #138808 | The tricolour band |
| `risk-red` / `risk-green` | #c62828 / #2e7d32 | Error and success messages (not risk levels) |
| `dot-green` | #2e9e4f | The pulsing "Live" dot |
| `water`, `drain`, `canal` | blues, teal, brown | Rain, flow lines, mapped drains |

**Risk levels** (one set, everywhere: map, cards, board, desk, alerts, Sathi):

| Level | Word | Map colour | Pill |
|---|---|---|---|
| RED | Severe risk | #b91c1c | `.status--severe` |
| ORANGE | High risk | #f97316 | `.status--high` |
| YELLOW | Moderate risk | #facc15 | `.status--moderate` |
| GREEN | Low risk | #16a34a | `.status--low` |
| UNAVAILABLE | Information unavailable | #9ca3af (grey) | `.status--na` |

## Type

- **Noto Sans** for English and **Noto Sans Devanagari** for Hindi, self-hosted.
- Page titles (`.h-page`) bold navy; panel heads (`.h-panel`, `.h-sub`) bold ink.
- Labels and column heads (`.label`): 13px, semibold, muted, sentence case.
- Figures use tabular numerals and sit a non-breaking space from their unit (`62 mm`).
- A− A A+ scales the reading panels (`.text-scale`, CSS zoom) but not the
  map, whose pointer maths would break under zoom. The choice is remembered.

## Components (`web/src/index.css`, `@layer components`)

- `.btn`, `.btn--primary`, `.btn--sm`, `.btn--lg`: squared buttons. Navy
  primary; the rest outlined in navy.
- `.cells` + `.cell`: tabs as an underlined row; the chosen one navy with a
  saffron underline. `.navband` is the same row in white on navy.
- `.plate`: a white card with a hairline and a soft shadow (the landing
  board, roads to avoid, the scenario box and key on the map, map popups).
- `.status--severe|high|moderate|low|na`: the risk word with its dot in a
  tinted pill. `.status--approved|rejected|pending` are review states of field
  reports, not risk.
- `.tag`: a saffron tag (Exercise / अभ्यास, Proposed, Assumption).
- `.notice`: a saffron edge on light saffron, for missing risk information or a failed request.
- `.field`, `.check`, `.link`, `.row-btn`, `.agrim-range`: inputs,
  checkboxes, text links, whole-row buttons, sliders. Every control has
  hover, focus (3px navy outline), active and disabled states.

## Rules

- Lead with a sentence that answers the question, then the numbers, then the list.
- Colour is never the only signal: every risk colour sits next to a word.
- The five risk colours are only for risk. Saffron and India green appear only
  in the tricolour band and the saffron signals, never as risk colours.
- Grey means no assessment, and always says so in words ("Information
  unavailable"); missing or stale data is never shown green.
- Levels are relative severity, never a probability, and models agreeing is
  never shown as confidence.
- The simulator always says "Historical storm replay" (banner, board, map
  panel and every card); drills on the MCG desk carry the **Exercise / अभ्यास**
  tag.
- The map is satellite imagery (Esri World Imagery, `live/LiveMap.tsx`) with
  labels in white with a dark halo.
- **Home** is the one page with motion. The hero carries an original drawing
  (`home/HeroScene.tsx`: rain over the skyline, traffic, an underpass filling
  with water; decoration only)
  behind the headline and the risk board: points per level for the next 24 h
  (counting up), the 24 h after in one line, and the most serious spots, each
  opening on the Map. Below: live cards, a numbers strip that counts up on
  scroll, **See how it works** (`home/Tour.tsx`: five steps with real
  screenshots in `web/public/img/`, auto-advancing, paused on hover or focus,
  stopped once a step is picked), cards that lift on hover, and sections that
  slide in (`home/motion.tsx`). All of it stops under prefers-reduced-motion.
  Retake the screenshots when the app changes (plain 1440 × 723 JPEGs).
- **Map** (`#/map`, `live/LiveMap.tsx`) is the map alone, full width. The panel
  on the left says where the levels come from (forecast issue time, or the
  replay), has the two windows (Next 24 h / 24–48 h; in the replay "24 h from
  08:30" / "The 24 h after"), and the layers with their counts per level: MCG's
  points, residents' reports, and in the replay IMD's gauge rain. Below that,
  **Check a trip**. Clicking a point or searching a place opens the place panel
  on the right (`live/PlacePanel.tsx`) with the hotspot card
  (`live/RiskCard.tsx`): level, expected rain, highest-risk time, why, what to
  do, and the formula and scores folded under "Technical details". Built for
  desktop.
- **Simulator** is not a separate page: the switch in the navigation band turns
  the whole site (home, map, cards, Sathi, desk) to the historical storm replay
  of 23 Aug 2026, with a saffron banner on every page.
- Language: the public Map page and the page frame switch between
  English and Hindi (`web/src/i18n.ts`); officer tools stay in English. Have a
  native speaker review the Hindi (docs/HINDI_REVIEW.md).
