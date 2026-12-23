# Plate & Pulse: design (frozen November 28, 2026)

Same look and motion as YouTube CarPlay Sync (MainWindow.cs, SongList.cs, Ui.cs): soft grey
neumorphic cards, slate text, one accent colour for the running step, a five-step track per item.
Two pages, **Today** and **Insights**, switched by a pill tab like the preview's view switcher.
No settings window in the normal flow. The clickable preview is `docs/ui-preview.html`.

This design is frozen until milestone 1 runs on the PC. New ideas go under Version 2 at the end.

## Today page, top to bottom
1. **Header**: app name, one line of what it does, a status pill (LIBRE CONNECTED / LIBRE SIGNED OUT,
   like TOOLS READY), info and settings icons.
2. **Glucose strip** (new, replaces a separate chart page): current mg/dL, trend arrow, and a live
   sparkline of the last 6 hours with the 70 to 180 band. The line draws in smoothly as readings land.
3. **Insulin panel** and **coffee and water** taps (below).
4. **Drop zone** (replaces the paste box): "Drop food photos, or they arrive from your iPhone".
   Snap from the desktop camera button too.
5. **Banner** for anything stuck, with the cause and the fix (LibreLinkUp signed out, iPhone not seen).
6. **Meals**: "1 working · 2 waiting for you · 4 watched today", then one card per meal.
7. **Bottom bar**: "2 meals need you. Confirm the dose." with **Confirm (2)**.

## One card per meal (like a song card)
- Left: the meal photo in a round plate (where the vinyl was). It slowly turns while the meal is
  being worked on, and stops when it waits for you or is done.
- Title: the dish ("Rajma chawal"), then "Lunch · 62 g carbs · 18 g protein · 6 u rapid".
- Status pill: WORKING, YOUR TURN, WATCHING, DONE.
- Five steps, each with a node: **Photo → Dish → Nutrition → Your turn → Glucose**.
  - The running step pulses the accent colour, and the groove leading into it flows (as in SongList).
  - **Dish**: you tap the dish from suggestions for that meal, or search. Later the model's guess fills this in.
  - **Your turn**: one tap. Your usual dose is pre-filled; confirm or nudge it.
  - **Glucose**: the 3-hour window after the meal fills as a progress ring (as the download ring
    does), and a mini curve grows on the card. At the end it shows rise, peak time and back-in-range.
- Finished steps fill in slate.

## Accent: Libre yellow
Your pick: a FreeStyle Libre style yellow, about #FFC700 (a close match, not an official Abbott
value; tune it by eye). Yellow is too light for text on the grey canvas, so:
- Yellow #FFC700 for shapes: the pulsing running step, the 3-hour ring, the plate rim, focus rings.
- Buttons: yellow fill with slate #3D4B63 text (about 8:1 contrast), a touch darker on hover.
- Text that needs the accent: dark amber #8A5A00 (about 5:1 on the canvas).
- Status colours (high, low, in range) stay separate from the accent and always come with a word.

## Insulin panel (Today page)
- Two tiles: **Humalog** (fast acting) and **Tresiba** (long acting, once a day). Each shows the last dose
  and how long ago it was.
- **Log Humalog / Log Tresiba** opens a units stepper (pre-filled with your last dose of that insulin),
  a "when" choice (Now, 15 min, 30 min, 1 h ago) and one Log button. A toast confirms with Undo.
- Doses you confirm on a meal card are logged as Humalog automatically.
- "Today's insulin" lists every dose with its time and source, plus the day's Humalog total.
- Each dose shows on the glucose strip as a small marker (yellow for Humalog, slate for Tresiba).
- The app only records what you took. It never suggests a dose.

## Coffee and water (Today page)
- **Coffee and chai** tile: cups today, caffeine in mg, the last one and how long ago. Buttons
  **+ Filter coffee** (80 mg) and **+ Chai** (40 mg); the mg per cup is a setting.
- **Water** tile: glasses against a goal of 8 (250 ml each), shown as drops. One **+ Glass of water** button.
- Each tap shows a toast with Undo. The iPhone app has the same three taps under the snap button.
- Chai or coffee spotted in a meal photo counts here too, so it isn't tapped twice.

## Insights page
One Day / Week / Month switch at the top drives every section.
- **Coach** (below).
- **Carbs and protein**: totals and a per-day average. Day shows bars per meal, Week per day,
  Month the average per day for each week. Month adds the carbs to protein ratio and its trend.
- **What you ate**: Breakfast, Lunch, Dinner and Snacks columns. Day lists each meal with its carbs and
  the glucose rise after it. Week and Month count how often each dish was eaten (bar plus "x3") and its
  average rise, red at +60 or more, green under +40.
- **Coffee and water**: cups, caffeine a day, days with coffee or chai after 4 PM, water a day and days the
  goal was hit. Day shows a timeline of when each cup and glass happened; Week and Month show bars,
  with the water goal as a dashed line.

## Ask (floating chat)
- A launcher pill with the app icon and an "Ask" label, in the bottom right. Drag it anywhere; it keeps
  its place. Click opens a chat panel next to it.
- Animated like Ask Phoenix (`phoenix.css` .px-mark): the icon beats with a yellow glow and a ripple ring
  every 1.6 s, beats faster (0.7 s) while answering, and rings once after the chat closes or the page changes.
- Questions like "white rice spiked me, what can I eat instead?" are answered from his own log: dish rises,
  meal counts, drinks and glucose stats, with a line saying what the answer is based on.
- Build order: first a fixed set of question types answered by SQL over the shared SQLite file (no model),
  then a small local model that can only call those same queries and reword their results.
- Same limits as the coach: food swaps and patterns only. It never suggests an insulin dose, ratio or timing;
  dosing questions get "bring this to your diabetes care team".

## Coach (daily, weekly, monthly)
The first section of the Insights page. Daily review at 10 PM, weekly on Sunday,
monthly on the 1st.
- **Numbers**: time in range (70 to 180 mg/dL) with a below/in/above bar, average, lows under 70,
  biggest rise; monthly adds GMI (3.31 + 0.02392 x average mg/dL) and variability (CV%, steady under 36%).
- **Keep doing** and **Try changing**: 2 or 3 points each, from patterns in your own data: which dishes
  and times spike or stay steady, walks after meals, late dinners, late or missed Tresiba, logging gaps.
- **For your doctor**: anything that points at insulin doses or ratios (night lows after a dinner dose,
  Tresiba timing drift) is flagged to raise with your diabetes care team, never turned into a dose tip.
- How: rules over SQLite (meal windows, rises, time in range by period), each with a minimum number of
  meals before it can fire, so one odd day doesn't become advice. A local LLM may reword the findings,
  but only the rules decide what is said.

## Build choice
Changed on Nov 28 so everything could be ready for one install session:
- **One Python app** (`app/`): FastAPI and SQLite, with the LibreLinkUp poller running inside it, so
  there is one thing to install and start. The desktop window is Edge in app mode, showing the same
  screens and motion as the preview. Milestone 1's `glucose-service/` is still there but optional.
- **iPhone**: a web page the PC serves over your home Wi-Fi, saved to the home screen. A native app
  would need a Mac and Xcode. Pairing is a QR code in Settings with a private key.
- **Dish step**: for now you tap the dish from a list of about 80 Indian dishes (or add your own) and
  the carbs fill in. Your own dish model comes after a few weeks of logging gives it labelled photos;
  it will slot in as a first guess on the same step. Training stays in Python with MLflow.
- **Command Center** (Dec 2026): the app follows the app standard. Command Center installs and
  updates it from GitHub releases and controls it through `/mcp` (cc/1). Any AI feature added later
  goes through AI Bridge, never straight to a provider. See the standard table in the README.

## Milestones
1. Glucose service (Python) filling SQLite. Done, now built into the app.
2. Meal cards, steps up to Your turn, dose confirm. Done.
3. Glucose step, insulin panel, coffee and water. Done.
3b. Insights page with the coach reviews. Done.
3c. Ask: fixed question types over SQLite. Done. A small local model on top comes later.
4. Your own dish model (train, MLflow, ONNX), from the photos and dishes you log.
5. iPhone capture page. Done, as a home-screen web app.

## Name and icon

The app is called **Plate & Pulse**. The icon is a plate with a glucose curve across it, on Libre yellow. Files are in `assets/icon/`: `plate-pulse.svg` (source), `app.ico` (Windows, 16 to 256 px), `ios-1024.png` (iPhone, full square, iOS rounds the corners) and `plate-pulse-512.png`. The repo keeps its name, thali-glucose-lens.

## Version 2
Ideas that come up before milestone 1 runs go here, not into the design above.
