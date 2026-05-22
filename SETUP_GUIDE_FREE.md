# Freeco's FREE AI Job Hunter — Setup Guide
## Zero cost · No API keys · Pure Python

---

## What this does
Every day it automatically:
1. Checks **15+ job boards** (RSS feeds + web scraping) for ICT/cybersecurity/networking jobs
2. **Scores each job** against your CV profile — strong matches go to the top
3. **Removes duplicates** — you never see the same job twice
4. **Emails you** a clean report with up to 30 new jobs and direct apply links

**Job sources included:**
- MyJobMag Kenya (ICT category + all jobs)
- JobwebKenya (ICT category + all jobs)
- Career Point Kenya
- BrighterMonday Kenya (scraped)
- Corporate Staffing Services Kenya (scraped)
- Fuzu Kenya (scraped)
- ReliefWeb Kenya (UN/NGO tech jobs)
- UN Jobs Kenya
- RemoteOK (security + devops + fullstack)
- We Work Remotely (devops + programming)
- Himalayas (remote jobs)
- Devex Kenya

**Total cost: KES 0 / month. Forever.**

---

## STEP 1 — Install Python

1. Go to https://www.python.org/downloads/
2. Download **Python 3.11** or newer (click the big yellow button)
3. Run the installer — IMPORTANT: check **"Add Python to PATH"** before clicking Install
4. Verify it worked — open Command Prompt and type:
   ```
   python --version
   ```
   You should see something like: `Python 3.11.x`

---

## STEP 2 — Create your folder

Create a folder directly on your **C: drive** (NOT on Desktop or OneDrive — this avoids sync issues):

Open Command Prompt and type:
```
mkdir C:\JobHunter
```

Then put these 2 files inside `C:\JobHunter`:
- `free_job_hunter.py`
- `config.json`

```
C:\
  JobHunter\
    free_job_hunter.py   ← main script
    config.json          ← your settings
```

> **Why C:\JobHunter and not Desktop?**
> Windows Desktops are often synced to OneDrive. If OneDrive is full or offline,
> your script will fail silently. C:\JobHunter is safe, local, and always available.

---

## STEP 3 — Set up Gmail App Password

Gmail requires a special app password for scripts. Your normal Gmail password will NOT work.

1. Go to: **https://myaccount.google.com**
2. Click **"Security"** in the left sidebar
3. Find **"2-Step Verification"** — turn it ON if it is off (takes 2 minutes)
4. Once 2FA is on, search for **"App Passwords"** in the Security page
5. Click "App Passwords"
6. Under "Select app" choose **Mail**
7. Under "Select device" choose **Windows Computer**
8. Click **"Generate"**
9. Google gives you a 16-character password like: `abcd efgh ijkl mnop`
10. Copy it and **remove all spaces** so it looks like: `abcdefghijklmnop`
11. Open `config.json` in Notepad and paste it replacing `YOUR_GMAIL_APP_PASSWORD_HERE`

Your config.json should look like this when done:
```json
{
  "gmail_address":      "freecomwaniki@gmail.com",
  "gmail_app_password": "abcdefghijklmnop",
  "recipient_email":    "freecomwaniki@gmail.com",
  "include_scraping":   true
}
```

---

> ## ⚠️ WARNING — CRITICAL SECURITY NOTICE ⚠️
>
> # 🔴 NEVER SHARE YOUR config.json FILE WITH ANYONE 🔴
>
> ## THIS FILE CONTAINS YOUR GMAIL APP PASSWORD.
> ## IF SOMEONE GETS THIS FILE, THEY CAN SEND EMAILS FROM YOUR GMAIL ACCOUNT.
>
> - ❌ DO NOT upload config.json to GitHub
> - ❌ DO NOT send it to anyone on WhatsApp, email, or any platform
> - ❌ DO NOT save it to OneDrive, Google Drive, or any cloud storage
> - ✅ Keep it ONLY on your computer at C:\JobHunter\config.json
>
> **If you ever accidentally share it — immediately go to your Google Account
> and revoke the App Password, then generate a new one.**

---

## STEP 4 — Test it manually first

1. Open Command Prompt
2. Type:
   ```
   cd C:\JobHunter
   ```
3. Then type:
   ```
   python free_job_hunter.py
   ```
4. You should see output like:
   ```
   [07:01:03] Checking 16 RSS feeds...
   [07:01:03]   Fetching: MyJobMag Kenya — ICT
   [07:01:05]     → 12 listings parsed
   ...
   [07:01:45] Total after scoring + dedup: 47 new jobs
   [07:01:46] Connecting to Gmail SMTP...
   [07:01:48] ✅  Email sent to freecomwaniki@gmail.com — 30 jobs inside.
   ```
5. Check your Gmail inbox — the report should arrive within seconds!

---

## STEP 5 — Schedule it to run every day automatically (Option B — Run anytime laptop is on)

This setup means:
- ✅ If your laptop is ON at 7AM → runs at 7AM
- ✅ If your laptop was OFF at 7AM and you switch it on at 10AM, 2PM, any time → **runs immediately when you log in**
- ✅ Works on battery AND on charger
- ✅ Retries automatically if something goes wrong

---

### Part 1 — Create the basic task

1. Press **Windows key**, type **Task Scheduler**, press Enter
2. On the right side panel, click **"Create Basic Task..."**
3. Fill in:
   - **Name:** `FREECO'S JOB HUNTER`
   - **Description:** `Daily ICT jobs search email alert`
   - Click **Next**
4. Select **Daily** → click **Next**
5. Set:
   - **Start time:** `07:00:00 AM`
   - **Recur every:** `1` days
   - Click **Next**
6. Select **"Start a program"** → click **Next**
7. Fill in the three boxes:
   - **Program/script:** Find your Python path by opening Command Prompt and typing:
     ```
     py -c "import sys; print(sys.executable)"
     ```
     Copy the result (e.g. `C:\Python311\python.exe`) and paste it here
   - **Add arguments:** `free_job_hunter.py`
   - **Start in:** `C:\JobHunter`
8. Click **Next**

---

### Part 2 — Tick "Open Properties" before clicking Finish

On the Summary/Finish screen you will see a checkbox at the bottom:

> ☐ **"Open the Properties dialog for this task when I click Finish"**

**Tick that box**, then click **Finish**.

The Properties window will open automatically.

---

### Part 3 — Properties window: General tab

The Properties window opens on the **General** tab.
**Do not change anything here.** Leave it exactly as it is.

---

### Part 4 — Properties window: Settings tab

Click the **"Settings"** tab at the top of the Properties window.

Tick these two boxes (they are unticked by default):

> ☐ **"Run task as soon as possible after a scheduled start is missed"** ← TICK THIS

> ☐ **"If the task fails, restart every:"** ← TICK THIS
> - Leave the time as **1 minute**
> - Leave "Attempt to restart up to" as **3 times**

Leave everything else on this tab exactly as it is.

---

### Part 5 — Properties window: Conditions tab

Click the **"Conditions"** tab at the top.

Under the **Power** section you will see two boxes that are ticked by default.
**Untick both of them:**

> ☑ **"Start the task only if the computer is on AC power"** ← UNTICK THIS

> ☑ **"Stop if the computer switches to battery power"** ← UNTICK THIS (greys out automatically)

> **Why:** If you leave these ticked, the script will not run when your laptop
> is on battery — which means it would fail every time you open your laptop away
> from a charger.

---

### Part 6 — Save everything

Click **OK** to close the Properties window.

Your task is now fully configured. ✅

---

### Part 7 — Test the task immediately

In Task Scheduler, find **FREECO'S JOB HUNTER** in the list.
Right-click it → click **"Run"**.

A black Command Prompt window will flash briefly — that means it is running.
Wait 60 seconds then check your Gmail inbox for the job report.

---

## Customising — how to change what jobs you get

Open `config.json` in Notepad:

- **`include_scraping`**
  - `true` — also scrapes BrighterMonday, Corporate Staffing, Fuzu (more results)
  - `false` — only RSS feeds (faster, fewer results)

To add extra job title keywords, open `free_job_hunter.py` in Notepad and find:
```python
# Keywords that score HIGH if found in a job TITLE
TITLE_KEYWORDS = [
```
Add your extra keywords inside that list, each one in quotes with a comma.

---

## Troubleshooting

| What you see | What to do |
|---|---|
| `python is not recognized` | Re-install Python and check "Add to PATH" |
| `FileNotFoundError: config.json` | Make sure config.json is inside C:\JobHunter |
| `SMTPAuthenticationError` | Your Gmail App Password is wrong — redo Step 3 |
| `No new jobs this run` | Normal if you ran it twice today — deduplication is working |
| `0 listings parsed` on all feeds | Check your internet connection and try again |
| Task runs but no email arrives | Check your spam/junk folder in Gmail |

---

> ## ⚠️ REMINDER — SECURITY ⚠️
> # 🔴 NEVER SHARE config.json WITH ANYONE 🔴
> ## IT CONTAINS YOUR GMAIL APP PASSWORD.

---

*Freeco Mwaniki — Free AI Job Hunter v2.0*
*Zero cost · Pure Python · 15+ Kenyan & remote job sources*
