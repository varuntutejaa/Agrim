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
3. **Header:** the flag, "Agrim" in navy, the subtitle, and when the forecast
   was last updated (saffron when it is old or a stored copy).
4. **Navigation band:** Home, Map, MCG desk, About, each with an icon, white on
   navy. A saffron marker slides to the current page. Map and About have
   dropdowns (`NavMenu.tsx`): the Map's views (Live forecast, Drainage,
   Simulator, X-factor heatmap, each with a line of explanation and a tick when
   on) and the six About pages; click, Enter or Down opens, arrows move, Escape
   closes. The forecast's status sits on the right (green pulsing "Live", or
   saffron "Old forecast" / "Stored copy", with the time). On phones the band
   scrolls sideways without the dropdowns, and the status is a short pill in
   the header.
5. **Footer** (Home, MCG desk, About): what Agrim is, useful links, the
   disclaimer and the forecast's last update.

## Tokens

`web/src/tokens.css` holds the system; `web/src/index.css` adds Agrim's data
colours and the shared components. MapLibre can't read CSS variables, so
`web/src/mapColors.ts` holds copies for the map. Change both together.

| Token | Value | Use |
|-------|-------|-----|
| `paper` / `paper-2` / `paper-3` | #ffffff / #f4f6f9 / #eaeff5 | Page / utility bar, panels, wells / raised surfaces |
| `ink` / `ink-2` / `muted` | #1a1f29 / #3b4452 / #5e6878 | Text / secondary text / labels and captions (4.5:1 or more on white) |
| `rule`, `field-edge` | #d6dce4, #8792a2 | Hairlines / the edge of an input (3:1 on white) |
| `accent` (navy) | #0b3d91 | Buttons, links, focus ring, page titles, the navigation band |
| `accent-2` (saffron) | #ff9933 | The current-page underline, notices, Exercise and Assumption tags |
| `india-green` | #138808 | The tricolour band |
| `risk-red` / `risk-amber` / `risk-green` | #c62828 / #b45309 / #2e7d32 | Risk words and pill borders (darker, for contrast on white) |
| `dot-red` / `dot-amber` / `dot-green` | #d32f2f / #f59e0b / #2e9e4f | Risk dots and swatches, the same as the map |
| `water`, `drain`, `canal` | blues, teal, brown | Rain, flow lines, mapped drains |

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
- `.status--red|amber|green`: the risk word with its dot in a tinted pill.
- `.tag`: a saffron tag (Exercise / अभ्यास, Proposed, Assumption).
- `.notice`: a saffron edge on light saffron, for an old forecast or a failed request.
- `.field`, `.check`, `.link`, `.row-btn`, `.agrim-range`: inputs,
  checkboxes, text links, whole-row buttons, sliders. Every control has
  hover, focus (3px navy outline), active and disabled states.

## Rules

- Lead with a sentence that answers the question, then the numbers, then the list.
- Colour is never the only signal: every risk colour sits next to a word.
- Red, amber and green stay for risk; saffron and green appear only in the
  tricolour band and the saffron signals, never as risk colours.
- Anything simulated carries the **Exercise / अभ्यास** band (light saffron
  with a saffron rule and tag), on the panel and on the map.
- The map is satellite imagery (Esri World Imagery) with only the place and
  road names on top, in white with a dark halo. Hotspot names are bold white;
  drainage lines use the bright `LINES` colours in `mapColors.ts`, and the key
  shows them on a dark chip. `BASEMAP = "light"` brings back the pale street
  map.
- **Home** is the one page with motion. The hero carries an original drawing
  (`home/HeroScene.tsx`: rain over the skyline, water rising in an underpass,
  pulsing risk pins, a pump squad driving in) behind the headline and today's
  board; the board's counts count up and each row opens that hotspot on the
  Map. Below: a numbers strip that counts up on scroll, **See how it works**
  (`home/Tour.tsx`: five steps with real screenshots in `web/public/img/`,
  auto-advancing, paused on hover or focus, stopped once a step is picked),
  cards that lift on hover, and sections that slide in (`home/motion.tsx`).
  All of it stops under prefers-reduced-motion. Retake the screenshots when
  the app changes (they are plain JPEGs of the map area at 1440 px).
- **Map** (nav label; the `forecast` view, address `#/map`) merges the old
  Forecast and Drainage pages. It is the map alone, full width. Clicking a
  hotspot opens its details on the left (`PlacePanel.tsx`, with its drainage
  facts once drainage has loaded); Close, Escape or a click on empty map closes
  it. One control on the map, the **Layers** box (`LayerBox.tsx`): Show drainage
  (layers, key, and the drainage lists on the left: Hotspot links, Critical
  points), the X-factor heatmap (the city's top quarter only), OSM drains and
  culverts, water bodies built over since 1984, underpasses, and Satellite /
  Street map. Each row's swatch matches the map, so there is no separate key.
  The place panel adds the hotspot's X-factor and its top three reasons.
  Old `#/drainage` links open the Map with drainage on. Built for desktop.
- **Simulator** is a mode of the Map (Live forecast / Simulator at the top of the
  Layers box; old `#/simulator` links open it). The left panel shows **Pump
  squads** first (2/4/6/8; each sent to one of the riskiest hotspots from the
  nearest base by road, `SquadPanel.tsx`, `squads.ts`), then the storm controls.
  Routes are yellow with a dark casing; bases navy; squad numbers are dark discs
  with a yellow ring. Always under the Exercise band.
- Language: the public Map page and the page frame switch between
  English and Hindi (`web/src/i18n.ts`); officer tools stay in English. Have a
  native speaker review the Hindi (docs/HINDI_REVIEW.md).
