# MCG pre-event checklist

How the **MCG desk** maps to the monsoon SOP. The levels come from the MCG risk engine, the same levels as the map
and every other page (docs/MODEL.md); the desk adds the deadlines and the ticks. Timings come from the project brief;
check them against MCG's own monsoon SOP and edit `api/orders.py` if they differ.

## What each level asks for

The engine's own operational action for each level (`flood_ml_engine/config/risk_engine_config.json`), printed on the
order sheet and in each crew SMS:

| Level | Action |
|---|---|
| Severe (Red) | Respond: pumps running at the hotspot; field team on site; coordinate traffic diversion and GMDA trunk-drain status; public advisory for the ward |
| High (Orange) | Prepare: pre-position dewatering pump and crew at the hotspot; clear inlets; alert Traffic Police for diversions; ward JE/AE on call |
| Moderate (Yellow) | Watch: confirm pump and crew availability; check drain inlets/grates at the hotspot; monitor rain updates |
| Low (Green) | Routine operations; no rainfall-driven action |
| Information unavailable (grey) | No assessment. **Not an all-clear**: check the listed spots as usual |

## The timeline

| When | Step | Who | In Agrim |
|------|------|-----|----------|
| T-24 h | Orders issued per zone: every spot at Moderate or worse, Severe first | Zone control room | Order sheet and crew SMS (copy); "Mark orders as issued" |
| T-12 h | High and Severe: inlets cleared, pump and crew in place. Moderate: pump and crew availability confirmed | Zone JE and crews | "Inlets cleared", "Pump and crew in place" / "Pump and crew confirmed" ticks |
| T-3 h | Pumps running at Severe spots | Pump operators | "Pumps running" tick |
| T 0 | The spot reaches Moderate or worse | – | The first such hour in the engine's hourly levels ("onset") |
| T+24 h | Report each spot: flooded? how deep? how long? | Zone JE | Field check form |

**When is T 0?** For the live outlook, it's the first hour the engine rates the spot Moderate or worse, in the window
on screen (the next 24 h, or the 24 h after). For an exercise on the simulator's storm replay, the times are history,
so the drill treats the rain as starting 24 h after the orders are issued: a standard T-24 drill. If a deadline has
already passed, the orders say **NOW**.

**Ticks** belong to one cycle: the live outlook's date, or the exercise. Live ticks need an officer (`ops:write`);
exercises need any desk role, so trainees can practise. Every tick records who made it.

**No manual levels.** Officers don't change a spot's level: every page shows the engine's level, and the desk adds
deadlines and ticks only. What the crew sees on the ground goes into the T+24 field report, which records the
engine's level at the time next to the crew's answer, so the two can be compared later.

## Citizen alerts

For each **Severe** spot the desk drafts a short SMS in Hindi and English ("Agrim pilot: Severe risk of waterlogging
at …, from 1 pm today, worst around 7 pm today. …") and a mock voice-call (IVR) script. An officer reviews, chooses and
approves; only then is anything sent. The server re-creates the text itself and sends only through its configured
channel: `console` by default (the server log), or the Twilio sandbox to the test numbers set on the server. Every send
is logged with the approving officer; numbers are masked. Messages say "Agrim pilot" and never claim to be from MCG.
Exercise alerts are marked EXERCISE / अभ्यास. High spots don't get citizen SMS: they get crew orders, and appear on the
public "roads to avoid" list with Severe spots.

When no spot is Severe, the panel says so and there is nothing to send. When the engine has no assessment (grey), no
alert is drafted and the desk says the view is not an all-clear.

**All-clear.** Each alert comes with its all-clear text, Hindi then English ("All clear at …. The waterlogging risk has
passed and the spot has been checked."). An officer sends it after the rain, once the spot has been checked; it is
never sent automatically. (Sending it from the desk is a next step; today the officer copies it.)

## Field reports (T+24)

Crews report each spot after the rain with the field check form: flooded or not, depth, duration and an optional photo
(EXIF stripped; no names or phone numbers). Each report stores the engine's level for the nearest MCG point at the
time. Approved reports are the start of the ground truth the engine still lacks (docs/DATA_REQUIREMENTS.md, D2).

## Storage

Neon Postgres (`DATABASE_URL` in `.env`); tables are created automatically on first use (`api/db.py`): the checklist,
the alert log and the saved live forecast. Field reports have their own store (`FIELD_REPORTS_DB`).
