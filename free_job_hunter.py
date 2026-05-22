#!/usr/bin/env python3
"""
============================================================
  Alfred's FREE AI Job Hunter  — Zero cost, zero installs
  Pure Python standard library only (no pip needed)
  Pulls from 15+ job boards · Smart scoring · No duplicates
============================================================
"""

import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
import smtplib
import ssl
import json
import re
import os
import sys
import time
import gzip
import io
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ─────────────────────────────────────────────────────────
#   CONFIG
# ─────────────────────────────────────────────────────────
CONFIG_FILE   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
SEEN_FILE     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen_jobs.json")
SEEN_MAX_DAYS = 60   # forget jobs older than 60 days so they can resurface

def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        print("ERROR: config.json not found. See SETUP_GUIDE.md"); sys.exit(1)
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)

# ─────────────────────────────────────────────────────────
#   ALFRED'S PROFILE  (pre-loaded from his CV)
# ─────────────────────────────────────────────────────────

# Keywords that score HIGH if found in a job TITLE
TITLE_KEYWORDS = [
    "soc analyst", "blue team", "cybersecurity", "cyber security",
    "information security", "infosec", "network admin", "network administrator",
    "ict technician", "ict officer", "it support", "it technician",
    "it officer", "systems administrator", "sysadmin", "dfir",
    "security analyst", "security engineer", "security officer",
    "full stack", "full-stack", "software developer", "software engineer",
    "devops", "cloud security", "penetration tester", "pen tester",
    "helpdesk", "help desk", "service desk", "erp", "odoo",
    "network engineer", "network technician",
]

# Keywords that score MEDIUM if found anywhere in the listing
SKILL_KEYWORDS = [
    "kali", "siem", "velociraptor", "splunk", "elastic", "elk",
    "react", "spring boot", "java", "javascript", "python",
    "docker", "linux", "firewall", "endpoint", "threat", "vulnerability",
    "malware", "incident response", "forensics", "wireshark", "nmap",
    "networking", "cisco", "mikrotik", "active directory", "windows server",
    "mysql", "postgresql", "git", "api", "rest", "mobile security", "mobsf",
    "odoo", "erp", "strathmore", "comptia", "security+", "ccna", "nairobi",
]

# If job title/desc contains any of these, drop score significantly
EXCLUDE_KEYWORDS = [
    "driver", "nurse", "doctor", "accountant", "teacher", "chef",
    "cleaner", "security guard", "receptionist", "pharmacist", "lawyer",
    "solicitor", "plumber", "electrician", "sales rep", "marketing intern",
]

# ─────────────────────────────────────────────────────────
#   HTTP HELPER — realistic browser headers, gzip support
# ─────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/124.0.0.0 Safari/537.36",
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection":      "keep-alive",
}

def fetch(url: str, timeout: int = 12) -> str | None:
    """Fetch a URL and return text content, or None on failure."""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read()
            # decompress gzip
            enc = r.headers.get("Content-Encoding", "")
            if "gzip" in enc:
                raw = gzip.decompress(raw)
            elif "br" in enc:
                pass  # brotli not in stdlib — just try decode
            return raw.decode("utf-8", errors="ignore")
    except Exception as e:
        log(f"  fetch error [{url[:55]}]: {e}")
        return None

# ─────────────────────────────────────────────────────────
#   RSS SOURCES
# ─────────────────────────────────────────────────────────
RSS_FEEDS = [
    # ── Kenyan job boards ─────────────────────────────────
    {
        "name":   "MyJobMag Kenya — ICT",
        "url":    "https://www.myjobmag.co.ke/rss/category/it-telecom-jobs",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "MyJobMag Kenya — All jobs",
        "url":    "https://www.myjobmag.co.ke/rss/jobs",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "JobwebKenya — ICT",
        "url":    "https://jobwebkenya.com/category/ict-jobs/feed/",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "JobwebKenya — All",
        "url":    "https://jobwebkenya.com/feed/",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "Career Point Kenya — ICT",
        "url":    "https://careerpointkenya.co.ke/category/ict-jobs/feed/",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "Kenyajob — ICT",
        "url":    "https://kenyajob.com/category/it-jobs/feed/",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "Styleseat Kenya Jobs",
        "url":    "https://kenyansconsult.co.ke/feed/",
        "region": "Kenya",
        "type":   "onsite",
    },
    # ── International / NGO / UN (active in Kenya) ────────
    {
        "name":   "ReliefWeb — Kenya IT jobs",
        "url":    "https://reliefweb.int/jobs/rss.xml?country=KEN&theme=IT",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "UN Jobs — Kenya",
        "url":    "https://unjobs.org/duty_stations/kenya/rss",
        "region": "Kenya",
        "type":   "onsite",
    },
    {
        "name":   "Devex — Kenya",
        "url":    "https://www.devex.com/jobs/rss?job_country=ke",
        "region": "Kenya",
        "type":   "onsite",
    },
    # ── Remote / online job boards ────────────────────────
    {
        "name":   "RemoteOK — Security",
        "url":    "https://remoteok.com/remote-security-jobs.rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "RemoteOK — DevOps/Sysadmin",
        "url":    "https://remoteok.com/remote-devops-jobs.rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "RemoteOK — Full-Stack Dev",
        "url":    "https://remoteok.com/remote-fullstack-jobs.rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "We Work Remotely — DevOps",
        "url":    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "We Work Remotely — Programming",
        "url":    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "Himalayas — Remote",
        "url":    "https://himalayas.app/jobs/rss",
        "region": "Remote",
        "type":   "remote",
    },
    {
        "name":   "EuroJobsites — Security",
        "url":    "https://www.cybersecurityjobsite.com/rss/",
        "region": "Remote",
        "type":   "remote",
    },
]

# ─────────────────────────────────────────────────────────
#   HTML SCRAPERS for platforms without RSS
# ─────────────────────────────────────────────────────────

class SimpleTextExtractor(HTMLParser):
    """Pulls all visible text from an HTML page."""
    def __init__(self):
        super().__init__()
        self.texts = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "footer", "head"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "footer", "head"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            t = data.strip()
            if t:
                self.texts.append(t)

    def get_text(self):
        return " ".join(self.texts)


def scrape_brightermonday() -> list[dict]:
    """Scrape BrighterMonday Kenya for ICT jobs."""
    jobs = []
    search_queries = [
        "cybersecurity", "ict+technician", "network+administrator",
        "it+support", "soc+analyst", "full+stack+developer",
    ]
    base = "https://www.brightermonday.co.ke/listings?q={q}&l=nairobi"
    for q in search_queries:
        url = base.format(q=q)
        html = fetch(url)
        if not html:
            continue
        # find job links: /listings/job-slug
        links = re.findall(r'href="(/listings/[^"?#]+)"', html)
        titles = re.findall(
            r'class="[^"]*job[_-]title[^"]*"[^>]*>(.*?)</[^>]+>',
            html, re.DOTALL | re.IGNORECASE
        )
        # fallback: grab h2/h3 near "listings"
        if not titles:
            titles = re.findall(r'<h[23][^>]*>(.*?)</h[23]>', html, re.DOTALL)

        seen_links = set()
        for i, link in enumerate(links[:12]):
            link = link.strip()
            if link in seen_links:
                continue
            seen_links.add(link)
            title = clean_html(titles[i]) if i < len(titles) else q.replace("+", " ").title()
            jobs.append({
                "title":       title or f"{q.replace('+', ' ').title()} — BrighterMonday",
                "company":     "See listing",
                "location":    "Nairobi, Kenya",
                "description": f"ICT/tech role found on BrighterMonday Kenya (search: {q.replace('+', ' ')})",
                "url":         "https://www.brightermonday.co.ke" + link,
                "source":      "BrighterMonday Kenya",
                "type":        "onsite",
                "posted":      "Recent",
            })
        time.sleep(1)   # be polite
    return jobs


def scrape_corporate_staffing() -> list[dict]:
    """Scrape Corporate Staffing Services Kenya."""
    jobs = []
    url  = "https://www.corporatestaffing.co.ke/jobs/?category=ict-jobs"
    html = fetch(url)
    if not html:
        return jobs
    # grab job links and h2 titles
    links  = re.findall(r'href="(https://www\.corporatestaffing\.co\.ke/jobs/[^"?#]+)"', html)
    titles = re.findall(r'<h[23][^>]*>(.*?)</h[23]>', html, re.DOTALL)
    seen   = set()
    for i, link in enumerate(links[:10]):
        if link in seen:
            continue
        seen.add(link)
        title = clean_html(titles[i]) if i < len(titles) else "ICT Role"
        jobs.append({
            "title":       title,
            "company":     "See listing",
            "location":    "Nairobi, Kenya",
            "description": "ICT/tech opportunity via Corporate Staffing Services Kenya.",
            "url":         link,
            "source":      "Corporate Staffing Services",
            "type":        "onsite",
            "posted":      "Recent",
        })
    return jobs


def scrape_fuzu() -> list[dict]:
    """Scrape Fuzu Kenya for ICT jobs."""
    jobs = []
    for q in ["cybersecurity", "ict", "network", "it-support", "developer"]:
        url  = f"https://www.fuzu.com/kenya/jobs?query={q}"
        html = fetch(url)
        if not html:
            continue
        links  = re.findall(r'href="(/kenya/jobs/[^"?#]+)"', html)
        titles = re.findall(r'<h[123][^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h[123]>', html, re.DOTALL | re.IGNORECASE)
        seen   = set()
        for i, link in enumerate(links[:8]):
            if link in seen:
                continue
            seen.add(link)
            title = clean_html(titles[i]) if i < len(titles) else f"{q.title()} role"
            jobs.append({
                "title":       title,
                "company":     "See listing",
                "location":    "Nairobi, Kenya",
                "description": f"Role found on Fuzu Kenya (category: {q})",
                "url":         "https://www.fuzu.com" + link,
                "source":      "Fuzu Kenya",
                "type":        "onsite",
                "posted":      "Recent",
            })
        time.sleep(1)
    return jobs


# ─────────────────────────────────────────────────────────
#   RSS PARSER
# ─────────────────────────────────────────────────────────

def parse_rss(xml_text: str, source_name: str, job_type: str, region: str) -> list[dict]:
    """Parse an RSS/Atom feed and return job dicts."""
    jobs = []
    try:
        # Strip XML declaration issues
        xml_text = re.sub(r'<\?xml[^>]+\?>', '', xml_text).strip()
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return jobs

    ns = {"atom": "http://www.w3.org/2005/Atom"}

    # ── RSS 2.0 ──────────────────────────────
    for item in root.iter("item"):
        t    = (item.findtext("title") or "").strip()
        link = (item.findtext("link")  or "").strip()
        desc = (item.findtext("description") or item.findtext("summary") or "").strip()
        pub  = (item.findtext("pubDate") or item.findtext("dc:date", namespaces={"dc":"http://purl.org/dc/elements/1.1/"}) or "").strip()

        # Author / company hint
        author = (item.findtext("author") or item.findtext("dc:creator", namespaces={"dc":"http://purl.org/dc/elements/1.1/"}) or "").strip()
        desc_clean = clean_html(desc)[:400]

        if t and link:
            jobs.append({
                "title":       clean_html(t),
                "company":     author or extract_company(t, desc_clean),
                "location":    extract_location(t + " " + desc_clean) or region,
                "description": desc_clean,
                "url":         link,
                "source":      source_name,
                "type":        job_type,
                "posted":      format_date(pub),
            })

    # ── Atom ─────────────────────────────────
    for entry in root.iter("{http://www.w3.org/2005/Atom}entry"):
        t    = (entry.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        link_el = entry.find("{http://www.w3.org/2005/Atom}link")
        link = link_el.get("href", "") if link_el is not None else ""
        desc = (entry.findtext("{http://www.w3.org/2005/Atom}summary") or
                entry.findtext("{http://www.w3.org/2005/Atom}content") or "").strip()
        pub  = (entry.findtext("{http://www.w3.org/2005/Atom}updated") or
                entry.findtext("{http://www.w3.org/2005/Atom}published") or "").strip()
        desc_clean = clean_html(desc)[:400]

        if t and link:
            jobs.append({
                "title":       clean_html(t),
                "company":     extract_company(t, desc_clean),
                "location":    extract_location(t + " " + desc_clean) or region,
                "description": desc_clean,
                "url":         link,
                "source":      source_name,
                "type":        job_type,
                "posted":      format_date(pub),
            })

    return jobs


# ─────────────────────────────────────────────────────────
#   SCORING  — how well does each job match Alfred?
# ─────────────────────────────────────────────────────────

def score_job(job: dict) -> int:
    """Return a relevance score 0–100. Higher = better match."""
    title = job.get("title", "").lower()
    desc  = job.get("description", "").lower()
    both  = title + " " + desc

    # Hard exclude — unrelated roles
    if any(k in title for k in EXCLUDE_KEYWORDS):
        return 0

    score = 0

    # Title keyword match: highest weight
    for kw in TITLE_KEYWORDS:
        if kw in title:
            score += 15

    # Skill keyword in description
    for kw in SKILL_KEYWORDS:
        if kw in both:
            score += 3

    # Location bonus
    loc = job.get("location", "").lower()
    if "nairobi" in loc:
        score += 10
    elif "kenya" in loc:
        score += 6
    elif job.get("type") == "remote":
        score += 4

    return min(score, 100)


def match_label(score: int) -> str:
    if score >= 30:  return "Strong match"
    if score >= 15:  return "Good match"
    return "Possible match"

def match_color(score: int) -> tuple[str, str]:
    if score >= 30:  return ("#0F6E56", "#E1F5EE")   # green
    if score >= 15:  return ("#854F0B", "#FAEEDA")   # amber
    return ("#185FA5", "#E6F1FB")                     # blue


# ─────────────────────────────────────────────────────────
#   DEDUPLICATION — never email the same job twice
# ─────────────────────────────────────────────────────────

def load_seen() -> dict:
    if not os.path.exists(SEEN_FILE):
        return {}
    with open(SEEN_FILE, encoding="utf-8") as f:
        return json.load(f)

def save_seen(seen: dict):
    # Expire entries older than SEEN_MAX_DAYS
    cutoff = (datetime.now() - timedelta(days=SEEN_MAX_DAYS)).isoformat()
    seen   = {k: v for k, v in seen.items() if v >= cutoff}
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen, f, indent=2)

def dedup(jobs: list[dict], seen: dict) -> tuple[list[dict], dict]:
    new_jobs = []
    for job in jobs:
        key = job.get("url", "").strip().lower()
        if not key or key in seen:
            continue
        seen[key] = datetime.now().isoformat()
        new_jobs.append(job)
    return new_jobs, seen


# ─────────────────────────────────────────────────────────
#   HTML EMAIL BUILDER
# ─────────────────────────────────────────────────────────

def build_email(jobs: list[dict]) -> str:
    today  = datetime.now().strftime("%A, %d %B %Y")
    onsite = [j for j in jobs if j.get("type") != "remote"]
    remote = [j for j in jobs if j.get("type") == "remote"]
    strong = [j for j in jobs if j["_score"] >= 30]

    def card(job: dict) -> str:
        fg, bg = match_color(job["_score"])
        label  = match_label(job["_score"])
        url    = job.get("url", "#")
        return f"""
        <div style="background:#fff;border:1px solid #e5e5e5;border-radius:10px;
                    padding:18px 20px;margin-bottom:14px;
                    border-left:4px solid {fg};">
          <div style="display:flex;justify-content:space-between;
                      align-items:flex-start;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
            <h3 style="margin:0;font-size:16px;font-weight:600;color:#1a1a1a;flex:1;">
              {escape(job['title'])}
            </h3>
            <span style="background:{bg};color:{fg};font-size:11px;
                         font-weight:700;padding:3px 10px;border-radius:20px;
                         white-space:nowrap;flex-shrink:0;">
              {label}
            </span>
          </div>
          <p style="margin:0 0 4px;font-size:14px;color:#333;font-weight:500;">
            {escape(job.get('company','—'))}
          </p>
          <p style="margin:0 0 10px;font-size:12px;color:#888;line-height:1.6;">
            📍 {escape(job.get('location','Kenya'))} &nbsp;|&nbsp;
            📅 {escape(job.get('posted','Recent'))} &nbsp;|&nbsp;
            🔗 {escape(job.get('source','Job board'))}
          </p>
          <p style="margin:0 0 14px;font-size:13px;color:#555;line-height:1.65;">
            {escape(job.get('description','')[:320])}{"..." if len(job.get('description','')) > 320 else ""}
          </p>
          <a href="{url}"
             style="display:inline-block;background:#1D9E75;color:#fff;
                    font-size:13px;font-weight:600;padding:9px 20px;
                    border-radius:8px;text-decoration:none;">
            View &amp; Apply →
          </a>
        </div>"""

    def section(title_html: str, job_list: list[dict]) -> str:
        if not job_list:
            return ""
        cards = "".join(card(j) for j in job_list)
        return f"""
        <h2 style="font-size:14px;font-weight:700;color:#444;margin:28px 0 12px;
                   padding-bottom:8px;border-bottom:1px solid #e5e5e5;
                   text-transform:uppercase;letter-spacing:.04em;">
          {title_html}
        </h2>
        {cards}"""

    onsite_section = section(f"📍 Nairobi Onsite Jobs ({len(onsite)})", onsite)
    remote_section = section(f"🌍 Remote / Online Jobs ({len(remote)})", remote)
    empty_note     = """
        <div style="text-align:center;padding:40px;color:#999;font-size:14px;">
          No new jobs found in this run. All platforms are checked daily —
          check back tomorrow for fresh listings!
        </div>""" if not jobs else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Alfred's Job Report — {today}</title>
</head>
<body style="margin:0;padding:0;background:#f0f0ee;
             font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
  <div style="max-width:640px;margin:24px auto;padding:0 12px 32px;">

    <!-- Header -->
    <div style="background:linear-gradient(135deg,#1D9E75,#0F6E56);
                border-radius:14px 14px 0 0;padding:28px 32px;">
      <h1 style="margin:0 0 4px;font-size:22px;font-weight:700;color:#fff;">
        🔍 Alfred's Daily Job Report
      </h1>
      <p style="margin:0;font-size:13px;color:#9FE1CB;">{today}</p>
    </div>

    <!-- Stats -->
    <div style="background:#fff;border:1px solid #e5e5e5;border-top:none;
                padding:16px 28px;display:flex;gap:0;">
      {_stat(str(len(jobs)),   "New jobs today", "#1D9E75")}
      {_stat(str(len(strong)), "Strong matches", "#0F6E56")}
      {_stat(str(len(onsite)), "Nairobi onsite", "#185FA5")}
      {_stat(str(len(remote)), "Remote / online","#854F0B")}
    </div>

    <!-- Body -->
    <div style="background:#f0f0ee;padding:4px 0;">
      {onsite_section}
      {remote_section}
      {empty_note}
    </div>

    <!-- Footer -->
    <div style="background:#fff;border:1px solid #e5e5e5;
                border-radius:0 0 14px 14px;
                padding:18px 28px;text-align:center;">
      <p style="font-size:12px;color:#aaa;margin:0 0 10px;">
        Alfred Mwaniki Ndahi · Nairobi, Kenya ·
        ICT · Networking · Cybersecurity · Full-Stack Dev
      </p>
      <div style="display:flex;justify-content:center;flex-wrap:wrap;gap:10px;">
        {_foot_link("MyJobMag",          "https://www.myjobmag.co.ke")}
        {_foot_link("BrighterMonday",    "https://www.brightermonday.co.ke")}
        {_foot_link("JobwebKenya",       "https://jobwebkenya.com")}
        {_foot_link("Corporate Staffing","https://www.corporatestaffing.co.ke")}
        {_foot_link("LinkedIn Kenya",    "https://ke.linkedin.com/jobs")}
        {_foot_link("Fuzu Kenya",        "https://www.fuzu.com/kenya")}
      </div>
      <p style="font-size:11px;color:#ccc;margin:12px 0 0;">
        Free job hunter · No API costs · Powered by Python
      </p>
    </div>

  </div>
</body>
</html>"""


def _stat(value: str, label: str, color: str) -> str:
    return f"""
    <div style="flex:1;text-align:center;padding:12px 4px;
                border-right:1px solid #f0f0ee;">
      <div style="font-size:24px;font-weight:700;color:{color};">{value}</div>
      <div style="font-size:11px;color:#999;margin-top:3px;">{label}</div>
    </div>"""


def _foot_link(label: str, url: str) -> str:
    return f'<a href="{url}" style="font-size:12px;color:#1D9E75;text-decoration:none;">{label}</a>'


# ─────────────────────────────────────────────────────────
#   UTILS
# ─────────────────────────────────────────────────────────

def clean_html(text: str) -> str:
    """Strip HTML tags and decode common entities."""
    text = re.sub(r'<[^>]+>', ' ', text)
    text = text.replace("&amp;","&").replace("&lt;","<").replace("&gt;",">") \
               .replace("&nbsp;"," ").replace("&#8211;","–").replace("&quot;",'"')
    return re.sub(r'\s+', ' ', text).strip()

def escape(text: str) -> str:
    return (text or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def extract_company(title: str, desc: str) -> str:
    """Try to pull company name from description."""
    m = re.search(r'(?:at|@|with|for)\s+([A-Z][A-Za-z0-9\s&]{2,35}?)(?:\s+is|\s+are|\.|,|$)', desc)
    return m.group(1).strip() if m else "See listing"

def extract_location(text: str) -> str:
    """Detect location from job text."""
    text_l = text.lower()
    if "nairobi" in text_l: return "Nairobi, Kenya"
    if "kenya"   in text_l: return "Kenya"
    if "remote"  in text_l: return "Remote"
    return ""

def format_date(raw: str) -> str:
    """Parse and format an RSS date string."""
    if not raw: return "Recent"
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            d = datetime.strptime(raw[:25].strip(), fmt)
            return d.strftime("%d %b %Y")
        except ValueError:
            pass
    return raw[:10] or "Recent"

def log(msg: str):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")


# ─────────────────────────────────────────────────────────
#   SEND EMAIL
# ─────────────────────────────────────────────────────────

def send_email(html: str, config: dict, count: int):
    sender    = config["gmail_address"]
    password  = config["gmail_app_password"]
    recipient = config["recipient_email"]
    today     = datetime.now().strftime("%d %b %Y")
    subject   = f"🔍 {count} New ICT/Cyber Jobs Found — {today} | Alfred's Job Hunter"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"Alfred's Job Hunter <{sender}>"
    msg["To"]      = recipient
    msg.attach(MIMEText(html, "html", "utf-8"))

    log(f"Connecting to Gmail SMTP...")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as srv:
        srv.login(sender, password)
        srv.sendmail(sender, recipient, msg.as_string())
    log(f"✅  Email sent to {recipient} — {count} jobs inside.")


# ─────────────────────────────────────────────────────────
#   MAIN
# ─────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  Alfred's Free AI Job Hunter")
    print(f"  {datetime.now().strftime('%d %B %Y  %H:%M')}")
    print("=" * 60)

    config = load_config()
    seen   = load_seen()
    all_jobs: list[dict] = []

    # ── 1. Collect from RSS feeds ──────────────────────
    log(f"Checking {len(RSS_FEEDS)} RSS feeds...")
    for feed in RSS_FEEDS:
        log(f"  Fetching: {feed['name']}")
        xml = fetch(feed["url"])
        if not xml:
            continue
        jobs = parse_rss(xml, feed["name"], feed["type"], feed["region"])
        log(f"    → {len(jobs)} listings parsed")
        all_jobs.extend(jobs)
        time.sleep(0.5)   # be polite to servers

    # ── 2. Collect from scrapers ───────────────────────
    if config.get("include_scraping", True):
        log("Scraping BrighterMonday Kenya...")
        all_jobs.extend(scrape_brightermonday())

        log("Scraping Corporate Staffing Services...")
        all_jobs.extend(scrape_corporate_staffing())

        log("Scraping Fuzu Kenya...")
        all_jobs.extend(scrape_fuzu())

    # ── 3. Score every job ────────────────────────────
    for job in all_jobs:
        job["_score"] = score_job(job)

    # ── 4. Filter: drop score-0 jobs ─────────────────
    all_jobs = [j for j in all_jobs if j["_score"] > 0]

    # ── 5. Sort: best match first ─────────────────────
    all_jobs.sort(key=lambda j: j["_score"], reverse=True)

    # ── 6. Deduplicate against seen jobs ──────────────
    new_jobs, seen = dedup(all_jobs, seen)
    save_seen(seen)

    log(f"Total after scoring + dedup: {len(new_jobs)} new jobs")

    # ── 7. Limit to top 30 so email isn't overwhelming ─
    new_jobs = new_jobs[:30]

    # ── 8. Build & send email ─────────────────────────
    if not new_jobs:
        log("No new jobs this run — no email sent (nothing new to report).")
        print("=" * 60)
        return

    html = build_email(new_jobs)
    send_email(html, config, len(new_jobs))

    # ── 9. Summary ────────────────────────────────────
    strong = sum(1 for j in new_jobs if j["_score"] >= 30)
    onsite = sum(1 for j in new_jobs if j.get("type") != "remote")
    remote = sum(1 for j in new_jobs if j.get("type") == "remote")
    print("=" * 60)
    print(f"  Done!  {len(new_jobs)} new jobs emailed")
    print(f"         {strong} strong matches")
    print(f"         {onsite} onsite Nairobi  |  {remote} remote/online")
    print("=" * 60)


if __name__ == "__main__":
    main()
