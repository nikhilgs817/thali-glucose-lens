# Food + glucose desktop app: one page, CarPlay Sync style

Same look and motion as YouTube CarPlay Sync (MainWindow.cs, SongList.cs, Ui.cs): soft grey
neumorphic cards, slate text, one accent colour for the running step, a five-step track per item.
Everything is on one page. No settings window in the normal flow.

## The page, top to bottom
1. **Header**: app name, one line of what it does, a status pill (LIBRE CONNECTED / LIBRE SIGNED OUT,
   like TOOLS READY), info and settings icons.
2. **Glucose strip** (new, replaces a separate chart page): current mg/dL, trend arrow, and a live
   sparkline of the last 6 hours with the 70 to 180 band. The line draws in smoothly as readings land.
3. **Drop zone** (replaces the paste box): "Drop food photos, or they arrive from your iPhone".
   Snap from the desktop camera button too.
4. **Banner** for anything stuck, with the cause and the fix (LibreLinkUp signed out, iPhone not seen).
5. **Meals**: "1 working · 2 waiting for you · 4 watched today", then one card per meal.
6. **Bottom bar**: "2 meals need you. Confirm the dose." with **Confirm (2)**.

## One card per meal (like a song card)
- Left: the meal photo in a round plate (where the vinyl was). It slowly turns while the meal is
  being worked on, and stops when it waits for you or is done.
- Title: the dish ("Rajma chawal"), then "Lunch · 62 g carbs · 18 g protein · 6 u rapid".
- Status pill: WORKING, YOUR TURN, WATCHING, DONE.
- Five steps, each with a node: **Photo → Dish → Nutrition → Your turn → Glucose**.
  - The running step pulses the accent colour, and the groove leading into it flows (as in SongList).
  - **Dish**: shows the model's guess; if it is unsure, the card asks with 2 or 3 tappable dishes.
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

## Build choice
Reuse CarPlay Sync's C# WinForms code for the page (Theme, SongList painting, ProgressLine, banner),
so it looks and moves the same. The model runs in C# through ONNX Runtime. Python stays for what it
is best at: the LibreLinkUp poller (milestone 1) and model training with MLflow. Both sides share one
SQLite file.

## Milestones
1. Glucose service (Python) filling SQLite, plus the header pill and glucose strip on the page.
2. Meal cards with photos from a folder, steps up to Your turn, dose confirm.
3. Glucose step: the 3-hour window, ring and mini curve, per-meal numbers.
4. Your own dish model (train, MLflow, ONNX), corrections feed retraining.
5. iPhone capture app sending photos to the PC.
