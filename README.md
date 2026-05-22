# 🔍 Freeco's Free AI Job Hunter

**Automated daily ICT, Networking & Cybersecurity job alerts for Nairobi, Kenya**

Built by [Freeco Mwaniki](https://github.com/FreecoMwaniki) — ICT Technician | Blue Team Analyst | Full-Stack Developer

---

## What is this?

This is a free, fully automated job hunting tool built in pure Python.

Every day when you switch on your laptop, it automatically:
1. Searches **15+ Kenyan and international job boards**
2. Scores every job against a personalised keyword profile
3. Removes jobs you have already seen (no duplicates ever)
4. Sends a clean, formatted email report straight to your inbox

**Cost: KES 0. No subscriptions. No API keys. No paid services. Ever.**

---

## How it works — simple explanation

The tool has four main parts working together:

---

### 1. RSS Feeds — the main job source

**What is RSS?**
RSS (Really Simple Syndication) is a feature that many websites offer.
It is basically a live list of their latest posts or job listings in a standard format
that any program can read automatically — like a newspaper that updates itself every hour.

**Which job boards does this tool read via RSS?**

| Platform | What it covers |
|---|---|
| MyJobMag Kenya | ICT category + all Kenya jobs |
| JobwebKenya | ICT category + all Kenya jobs |
| Career Point Kenya | Kenya jobs |
| ReliefWeb Kenya | UN and NGO tech jobs in Kenya |
| UN Jobs Kenya | United Nations jobs based in Kenya |
| Devex Kenya | International development tech jobs |
| RemoteOK | Remote security, devops, fullstack jobs |
| We Work Remotely | Remote devops and programming jobs |
| Himalayas | Remote tech jobs worldwide |

The tool fetches all of these feeds simultaneously, parses the XML data,
and pulls out the job title, company, location, description, date, and apply link.

---

### 2. HTML Scrapers — for platforms without RSS

Some job boards do not offer RSS feeds. For those, the tool visits the website
directly, reads the HTML (the raw code of the webpage), and extracts job listings
from it automatically.

**Platforms scraped this way:**
- **BrighterMonday Kenya** — searches for cybersecurity, ICT, network admin, IT support, SOC analyst, full-stack developer
- **Corporate Staffing Services Kenya** — reads their ICT jobs category page
- **Fuzu Kenya** — searches for cybersecurity, ICT, network, IT support, developer

**How does it avoid getting blocked?**
Websites can block simple programs that visit them too fast or look like robots.
This tool solves that by sending **realistic browser headers** with every request —
specifically pretending to be a real person using Google Chrome on Windows:

```python
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    ...
}
```

This is called **User-Agent spoofing** — it makes the tool look like a real Chrome
or Firefox browser visiting the site, not a script. The tool also waits 1 second
between requests to each site (called **rate limiting**) so it does not overwhelm
any server.

---

### 3. Keyword Scoring — how jobs are ranked

Not every job found is relevant. The tool scores each job from 0 to 100
based on how well it matches the target profile.

**Title Keywords — highest score (15 points each if found in the job title)**

These are the roles being targeted:
```
soc analyst, blue team, cybersecurity, cyber security,
information security, infosec, network admin, network administrator,
ict technician, ict officer, it support, it technician,
systems administrator, sysadmin, dfir, security analyst,
security engineer, full stack, devops, cloud security,
penetration tester, helpdesk, erp, odoo, network engineer
```

**Skill Keywords — medium score (3 points each if found anywhere in the listing)**

These are technical skills that indicate a relevant role:
```
kali, siem, velociraptor, splunk, elastic, react, spring boot,
java, javascript, python, docker, linux, firewall, endpoint,
threat, vulnerability, malware, incident response, forensics,
wireshark, nmap, networking, cisco, mikrotik, active directory,
windows server, mysql, git, odoo, erp, comptia, security+, ccna
```

**Location bonus**
- Job in Nairobi → +10 points
- Job in Kenya → +6 points
- Remote job → +4 points

**Exclude Keywords — score drops to 0 if found in the title**

Jobs in completely unrelated fields are automatically removed:
```
driver, nurse, doctor, accountant, teacher, chef, cleaner,
security guard, receptionist, pharmacist, lawyer, plumber,
electrician, sales rep, marketing intern
```

After scoring, jobs are sorted from highest to lowest score.
The top 30 new jobs are included in each daily email.

---

### 4. Deduplication — never see the same job twice

Every time a job is emailed, its URL is saved to a local file called `seen_jobs.json`.

The next time the tool runs, it checks every new job against this file.
If the URL is already there, the job is silently skipped — you will never
receive the same job listing twice.

Jobs automatically expire from this list after **60 days**, so if a position
is re-posted much later, it can appear again.

```python
# Simplified example of how deduplication works
def dedup(jobs, seen):
    new_jobs = []
    for job in jobs:
        url = job["url"]
        if url not in seen:        # not seen before
            seen[url] = today      # mark as seen
            new_jobs.append(job)   # add to email
    return new_jobs, seen
```

---

## Project structure

```
C:\JobHunter\
│
├── free_job_hunter.py   # Main script — all the logic lives here
├── config.json          # Your personal settings (never share this)
├── seen_jobs.json       # Auto-created — tracks jobs already emailed
├── README.md            # This file
└── SETUP_GUIDE_FREE.md  # Step-by-step setup instructions
```

---

## Quick setup

1. Install Python 3.11+ from https://www.python.org/downloads/
2. Put `free_job_hunter.py` and `config.json` in `C:\JobHunter\`
3. Fill in your Gmail App Password in `config.json`
4. Run: `python free_job_hunter.py`
5. Schedule it in Windows Task Scheduler to run daily

**Full detailed instructions → see [SETUP_GUIDE_FREE.md](SETUP_GUIDE_FREE.md)**

---

## Configuration

Edit `config.json` to personalise your search:

```json
{
  "gmail_address":      "your@gmail.com",
  "gmail_app_password": "your-app-password-here",
  "recipient_email":    "your@gmail.com",
  "include_scraping":   true
}
```

> ⚠️ **NEVER upload config.json to GitHub.**
> It contains your Gmail App Password.
> The `.gitignore` file in this repo already excludes it automatically.

---

## Sharing this project — how to protect your password

This repository is set up with a `.gitignore` file that **automatically excludes
`config.json` from being uploaded to GitHub.**

If you clone or fork this project, you will need to create your own `config.json`
using `config.example.json` as a template — your real password is never stored here.

---

## Target roles

This tool is configured to find roles in:
- SOC Analysis / Blue Team / DFIR
- Cybersecurity / Information Security
- ICT Support / Network Administration
- Full-Stack Development (React, Spring Boot)
- ERP Administration (Odoo)
- Remote tech roles open to Kenya

**Location priority:** Nairobi, Kenya (onsite) → Kenya (anywhere) → Remote (worldwide)

---

## Requirements

- Python 3.11 or newer
- No external libraries — 100% Python standard library
- A Gmail account with App Password enabled
- Internet connection when the script runs

---

## Author

**Alfred Mwaniki Ndahi (Freeco)**
- GitHub: [@FreecoMwaniki](https://github.com/FreecoMwaniki)
- Focus: ICT · Networking · Cybersecurity (Blue Team) · Full-Stack Development
- Location: Nairobi, Kenya

---

*Free AI Job Hunter v2.0 — Zero cost · Pure Python · Built for Kenya's ICT job market*
