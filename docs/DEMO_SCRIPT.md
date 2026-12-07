# 3-minute demo script (and backup video)

A click path to record once as a backup video and follow live on 8 Dec 2026. Every number said aloud is on screen at
that moment, or on the "How risk is worked out" page. Times are cumulative.

The demo runs in the **simulator**: a historical storm replay of 23 Aug 2026, with the MCG risk engine run on the rain
NASA's satellites recorded then. Say "replay", never "forecast", while it is on.

## Before you record (10 minutes ahead)

- [ ] Open https://agrim-api.onrender.com/health and wait for `"ok": true` (up to a minute if it was asleep).
- [ ] Open https://agrim-two.vercel.app in a clean window, 1440 px wide. If "Connecting to the live server" shows, wait.
- [ ] Simulator **On** (masthead pill; it is on by default). The banner says "Historical storm replay: 23 Aug 2026".
- [ ] Sign in to the MCG desk with a test account and open it. If an earlier run left a box ticked, untick it.
- [ ] Screen recorder: full window, microphone on.

## 0:00–0:20 · The problem (Home)

> "Every monsoon the same Gurugram spots go under water. MCG lists them, 155 of them, and watches them round the clock,
> but it learns which ones flooded after the water arrives. Agrim rates every spot on MCG's list for the next 24 hours
> and the 24 hours after, with one flood-risk engine, and says what to do."

Point at the board, "Historical storm replay · 23 Aug 2026": **24 h from 08:30: 131 Low, 26 Unavailable (grey).** The line
under it: **The 24 h after: 59 High, 55 Moderate.**

> "This is 23 August, replayed on the rain that actually fell. The storm came on the second day, and the engine picks
> it up there, not before. Grey means no assessment, never safe: those spots' locations aren't verified yet."

## 0:20–1:00 · The map and a hotspot card

**Click: Map → "The 24 h after".** Orange and yellow points appear.

**Click: Suncity main entrance and B-Block** (ward 21; or any orange point).

> "High risk. 33 mm of rain recorded in the 24 hours, highest risk around 7:30 am on the 25th. Why: heavy bursts, about
> 11 mm in three hours; rain more unusual than 98% of monsoon hours; and a known low-lying spot that takes runoff from
> higher ground. What to do: avoid it around the peak time, or take another road."

Open **Technical details** for a second:

> "The numbers are here for engineers: hazard times vulnerability, the warning matrix, the K-Means profile. They're
> indices, not chances of flooding."

## 1:00–1:30 · Trip check and Agrim Sathi

**Check a trip** (on the map): from **Rajiv Chowk** to **Sohna Road** (or two places near orange points) → **Show routes**.

> "Real road routes, the time each takes, and the MCG spots on each that the engine rates Moderate or worse. Agrim
> recommends the safer one."

**Agrim Sathi**: ask *"Will Subhash Chowk be waterlogged tomorrow?"*

> "Subhash Chowk isn't on MCG's list, so Sathi finds it on the map and answers from the nearest MCG spots, for the
> window that covers tomorrow, 24 August. Same engine, same levels."

(Sathi needs the server's GROQ_API_KEY. If it says it isn't switched on, skip it and stay on the map.)

## 1:30–2:15 · The MCG desk (Exercise)

**Click: MCG desk → "The 24 h after".**

- Point at the headline: the spots to prepare, by level, and the **SOP timeline** (T-24 orders, T-12 inlets and pumps,
  T-3 pumps running at Severe spots, T+24 field reports).
- Tick **Inlets cleared** on one spot; the timeline moves.
- Open **Crew SMS** (next to the order sheet): "one SMS per spot for its crew, 160 characters at most, with the engine's
  own action for each level."
- Citizen alerts:

> "Citizen SMS go out only for Severe spots, after an officer approves, in Hindi and English. This storm had no Severe
> spot, so the panel says there's nothing to send: the High spots get crew orders instead."

## 2:15–2:45 · Live, and honest about it

**Turn the simulator Off.**

> "This is today: forecasts from ECMWF, GFS and ICON, run through the same engine. [If dry:] No rain is forecast, so
> the rated spots are Low. The live outlook is experimental: it hasn't been validated against enough real flooding
> yet. If the forecast is older than 14 hours, every spot goes grey, never green."

**Click: About → How risk is worked out.** Point at the evaluation:

> "Replayed on recorded rain, the engine had an Orange or Red warning on 11 of 12 probable waterlogging cases, 91.7%,
> against 50% for the engine's earlier ERA5 model. That's alignment with past storms on a small, unverified sample, not
> forecast accuracy. What it needs next is MCG's post-storm records."

## 2:45–3:00 · Close

> "One engine, one set of levels, everywhere: the map, the card, routes, Sathi, the desk and the alerts. Agrim runs on
> public data today and gets better the day MCG shares its records."

## After recording

Simulator **On** again (the default). On the MCG desk, untick anything you ticked.

## If something breaks live

| Problem | Do this |
|---|---|
| "Connecting to the live server" banner | Keep talking; the replay opens from the stored copy and live data follows within a minute |
| Live mode all grey ("Risk unavailable") | Say why: no forecast newer than 14 h. Run the **Forecast** workflow on GitHub; stay in the simulator |
| Map tiles don't load | Talk over the home board and the card; the story holds |
| Wi-Fi down | Play the backup video |
