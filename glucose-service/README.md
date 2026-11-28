# Milestone 1: glucose service

Pulls your Libre readings into `glucose.db` on your PC every 5 minutes. Not tested yet: it was
written from pylibrelinkup's docs, so expect a small fix on the first run.

## 1. Set up LibreLinkUp (once, about 5 minutes)
LibreLinkUp is Abbott's app for followers. The service signs in as a follower of you.
1. Pick a second email address you own (a follower account is separate from your Libre account).
2. In your Libre app on your phone, send a LibreLinkUp invite to that email. Abbott's FAQ says the
   invite is sent from the Libre app but doesn't name the menu.
3. Install **LibreLinkUp** on any phone or tablet, sign up with the second email, and accept the invite.
   Accept its terms there, or the service can't read data.
4. Keep your phone's Libre app online, since readings go up from there.

## 2. Install on the PC
Needs Python 3.11 or newer and Git. Until pull request 1 is merged, the code is on its branch:
```
git clone https://github.com/nikhilgs817/thali-glucose-lens
cd thali-glucose-lens
git checkout milestone-1-glucose-service
cd glucose-service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Open `.env` and fill in the follower email, password and your region (US unless you're elsewhere).

## 3. Run
```
python glucose_service.py --once
python peek_chart.py
```
The first line should end with your latest reading. The chart should match your Libre app.
Then run it without `--once` to keep it going every 5 minutes.

## 4. Start with Windows
Task Scheduler › Create Task › Trigger: At log on › Action: start
`.venv\Scripts\pythonw.exe` with argument `glucose_service.py` and "Start in" set to this folder.

## If it fails
- `TermsOfUseError` or `PrivacyPolicyError`: open LibreLinkUp on the phone and accept.
- "follows nobody yet": the invite isn't accepted.
- `AuthenticationError`: check the email, password and region in `.env`.
- Rate limited: the service waits and tries again by itself.
Every attempt is logged in the `service_log` table.
