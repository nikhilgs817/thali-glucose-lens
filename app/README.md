# Plate & Pulse: install and use

About 20 minutes on your Windows PC, then 2 minutes on your iPhone.

## 1. Get the tools (once)

1. **Python 3.11 or newer** from https://www.python.org/downloads/. In the installer, tick
   **Add python.exe to PATH**.
2. **The app's files.** Either install Git from https://git-scm.com and run:
   ```
   git clone https://github.com/nikhilgs817/thali-glucose-lens.git
   cd thali-glucose-lens
   git checkout milestone-1-glucose-service
   ```
   or, on GitHub, switch to the `milestone-1-glucose-service` branch, choose **Code > Download ZIP**
   and unzip it somewhere you'll keep it, like `Documents`.

## 2. Install

1. Open the `app` folder and double-click **install.bat**.
2. It sets up a private Python folder and installs what the app needs (a minute or two).
3. Notepad opens `.env`. Put in the **LibreLinkUp follower** email and password (not your LibreLink
   account), and your region (`US` unless you're elsewhere). Save and close. You can skip this and
   do it later; the app logs meals and insulin without it.
4. Answer **Y** if you want it to start quietly whenever you sign in to Windows.
5. The Plate & Pulse window opens. If Windows asks about the firewall, allow **Private networks**
   so your iPhone can reach it.

From then on, use the **Plate & Pulse** icon on your desktop.

## 3. Pair your iPhone

1. On the PC, open **Settings** (gear, top right). It shows a QR code.
2. Make sure the iPhone is on the same Wi-Fi as the PC, then scan the code with the Camera app.
3. In Safari, tap **Share > Add to Home Screen**. Open it from the home screen from now on.

## 4. Every day

- **Eat:** tap the yellow button on the iPhone and snap the plate. Or drag photos onto the PC window.
  No photo? Use **Log without a photo**.
- **Pick the dish:** tap one of the suggestions, or search. New dish? Type it and add its carbs once;
  it remembers. Adjust the portion if you ate more or less.
- **Your dose:** confirm the Humalog you took, or tap **No insulin for this**.
- **Glucose:** the card watches the next 3 hours and shows the rise and peak.
- **Tresiba, coffee, chai, water:** one tap each, on the PC or the iPhone.
- **Insights:** the second page shows your day, week or month, with patterns to try and things to
  raise with your doctor.
- **Ask:** the round button bottom right. It answers from your own log, and never about doses.

## Libre

- The app checks LibreLinkUp every 5 minutes. The pill at the top says if it's connected.
- To change the account, edit `app\.env` and restart (run **stop.bat**, then the desktop icon).

## Extras

- **demo.bat** opens the app with a made-up month of data, so you can try everything. Your real log
  isn't touched.
- **stop.bat** stops the app if it's running in the background.
- **Settings > Export meals as CSV** saves each meal with its carbs, protein, Humalog, rise and peak time.
- Your data lives in `app\data`: the log `plate-pulse.db`, your photos, and `plate-pulse.log` if
  something goes wrong. Back up that folder.

## If something breaks

Send Claude the last lines of `app\data\plate-pulse.log`, or a photo of what's on screen.

Not a medical device. Don't use it for dosing decisions.
