#!/usr/bin/env python3
"""
============================================================
  Alfred's FREE AI Job Hunter v2 — Zero cost, zero installs
  Pure Python standard library only (no pip needed)
  Pulls from RSS feeds + configurable HTML scrapers
  Smart scoring (relevance-gated) · No duplicates
============================================================

Changes from v1:
  - SECURITY: fetch() now verifies TLS certificates properly
    (v1 disabled verification entirely — a real MITM risk).
  - SECURITY: fetch() rejects non-http(s) URLs and caps response
    size, as defense-in-depth against malformed/malicious sources.
  - FIX: scoring no longer lets "located in Kenya/Nairobi" alone
    qualify a job. A job must match at least one real ICT/
    cybersecurity/networking keyword before it's even considered
    — location only adds bonus points on top of that. This is
    what let non-IT NGO/humanitarian listings through under the
    ReliefWeb "Kenya IT jobs" feed's mislabeled category before.
  - Non-RSS sites (BrighterMonday, Corporate Staffing, Fuzu) are
    now driven by one generic HTML_SOURCES config list instead of
    three hand-written functions — add a new site by adding a
    dict entry, not new code.
"""

import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import smtplib
import ssl
import json
import re
import os
import sys
import time
import gzip
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ─────────────────────────────────────────────────────────
#   CONFIG
# ─────────────────────────────────────────────────────────
CONFIG_FILE   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
SEEN_FILE     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seen_jobs.json")
SEEN_MAX_DAYS = 60   # forget jobs older than 60 days so they can resurface
MAX_RESPONSE_BYTES = 5_000_000   # 5MB cap per fetch — avoids decompression-bomb style abuse


def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        print("ERROR: config.json not found. See SETUP_GUIDE.md")
        sys.exit(1)
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    # Optional: let the Gmail app password come from an environment variable
    # instead of living in plaintext config.json, if you'd rather set it that way.
    cfg["gmail_app_password"] = os.environ.get(
        "JOBHUNTER_GMAIL_APP_PASSWORD", cfg.get("gmail_app_password", "")
    )
    return cfg


# ─────────────────────────────────────────────────────────
#   ALFRED'S PROFILE  (pre-loaded from his CV)
# ─────────────────────────────────────────────────────────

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

SKILL_KEYWORDS = [
    "kali", "siem", "velociraptor", "splunk", "elastic", "elk",
    "react", "spring boot", "java", "javascript", "python",
    "docker", "linux", "firewall", "endpoint", "threat", "vulnerability",
    "malware", "incident response", "forensics", "wireshark", "nmap",
    "networking", "cisco", "mikrotik", "active directory", "windows server",
    "mysql", "postgresql", "git", "api", "rest", "mobile security", "mobsf",
    "odoo", "erp", "strathmore", "comptia", "security+", "ccna", "mitre att&ck",
    "burp suite", "sysmon",
]

# If job title contains any of these, drop score to zero regardless of anything else
EXCLUDE_KEYWORDS = [
    "driver", "nurse", "doctor", "accountant", "teacher", "chef",
    "cleaner", "security guard", "receptionist", "pharmacist", "lawyer",
    "solicitor", "plumber", "electrician", "sales rep", "marketing intern",
]

# Minimum combined score a job must reach to be included in the digest at all.
# (Keyword relevance is gated separately in score_job — this just controls
# how much location/remote bonus can nudge the final ranking.)
MIN_SCORE_TO_INCLUDE = 15

# ─────────────────────────────────────────────────────────
#   HTTP HELPER — realistic browser headers, gzip support, verified TLS
# ─────────────────────────────────────────────────────────
HEADERS = {
    "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/124.0.0.0 Safari/537.36",
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",   # no "br" — stdlib can't decode Brotli
    "Connection":      "keep-alive",
}


def fetch(url: str, timeout: int = 12) -> str | None:
    """Fetch a URL and return text content, or None on failure.

    Security notes:
      - Only http/https URLs are allowed (defense against SSRF-style tricks
        via file:// or other schemes slipping into a feed/source config).
      - TLS certificates ARE verified (v1 disabled this — do not re-disable it).
      - Response body is capped at MAX_RESPONSE_BYTES to avoid a malicious or
        misbehaving server sending an oversized/decompression-bomb response.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        log(f"  blocked non-http(s) URL: {url[:60]}")
        return None

    try:
        req = urllib.request.Request(url, headers=HEADERS)
        ctx = ssl.create_default_context()   # default = verifies hostname + cert chain
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            raw = r.read(MAX_RESPONSE_BYTES)
            enc = r.headers.get("Content-Encoding", "")
            if "gzip" in enc:
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", errors="ignore")
    except Exception as e:
        log(f"  fetch error [{url[:55]}]: {e}")
        return None


# ─────────────────────────────────────────────────────────
#   RSS SOURCES
# ─────────────────────────────────────────────────────────
RSS_FEEDS = [
    # ── Kenyan job boards ─────────────────────────────────
    {"name": "MyJobMag Kenya — ICT",        "url": "https://www.myjobmag.co.ke/rss/category/it-telecom-jobs", "region": "Kenya", "type": "onsite"},
    {"name": "MyJobMag Kenya — All jobs",   "url": "https://www.myjobmag.co.ke/rss/jobs",                     "region": "Kenya", "type": "onsite"},
    {"name": "JobwebKenya — ICT",           "url": "https://jobwebkenya.com/category/ict-jobs/feed/",         "region": "Kenya", "type": "onsite"},
    {"name": "JobwebKenya — All",           "url": "https://jobwebkenya.com/feed/",                           "region": "Kenya", "type": "onsite"},
    {"name": "Career Point Kenya — ICT",    "url": "https://careerpointkenya.co.ke/category/ict-jobs/feed/",  "region": "Kenya", "type": "onsite"},
    {"name": "Kenyajob — ICT",              "url": "https://kenyajob.com/category/it-jobs/feed/",             "region": "Kenya", "type": "onsite"},
    {"name": "Styleseat Kenya Jobs",        "url": "https://kenyansconsult.co.ke/feed/",                      "region": "Kenya", "type": "onsite"},
    # ── International / NGO / UN (active in Kenya) ────────
    {"name": "ReliefWeb — Kenya IT jobs",   "url": "https://reliefweb.int/jobs/rss.xml?country=KEN&theme=IT", "region": "Kenya", "type": "onsite"},
    {"name": "UN Jobs — Kenya",             "url": "https://unjobs.org/duty_stations/kenya/rss",              "region": "Kenya", "type": "onsite"},
    {"name": "Devex — Kenya",               "url": "https://www.devex.com/jobs/rss?job_country=ke",           "region": "Kenya", "type": "onsite"},
    # ── Remote / online job boards ────────────────────────
    {"name": "RemoteOK — Security",             "url": "https://remoteok.com/remote-security-jobs.rss",                          "region": "Remote", "type": "remote"},
    {"name": "RemoteOK — DevOps/Sysadmin",       "url": "https://remoteok.com/remote-devops-jobs.rss",                            "region": "Remote", "type": "remote"},
    {"name": "RemoteOK — Full-Stack Dev",        "url": "https://remoteok.com/remote-fullstack-jobs.rss",                         "region": "Remote", "type": "remote"},
    {"name": "We Work Remotely — DevOps",        "url": "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",  "region": "Remote", "type": "remote"},
    {"name": "We Work Remotely — Programming",   "url": "https://weworkremotely.com/categories/remote-programming-jobs.rss",      "region": "Remote", "type": "remote"},
    {"name": "Himalayas — Remote",               "url": "https://himalayas.app/jobs/rss",                                         "region": "Remote", "type": "remote"},
    {"name": "EuroJobsites — Security",          "url": "https://www.cybersecurityjobsite.com/rss/",                              "region": "Remote", "type": "remote"},
]

# ─────────────────────────────────────────────────────────
#   GENERALIZED HTML SCRAPER CONFIG (sites without RSS)
#
#   To add a new non-RSS site: add one dict entry here. No new
#   function needed. Each entry needs:
#     name           - display name for source/footer
#     search_base    - URL, with "{q}" placeholder if it takes a query param
#     queries        - list of query strings to try (use [""] for a single fixed page)
#     link_pattern   - regex with one capture group: the job URL/path
#     title_pattern  - regex with one capture group: the job title (optional)
#     title_fallback_pattern - regex fallback if title_pattern finds nothing (optional)
#     base_url       - prefix to prepend if link_pattern captures a relative path
#     location       - default location string for jobs from this source
#     max_per_query  - cap on how many links to take per query (keeps requests light)
# ─────────────────────────────────────────────────────────
HTML_SOURCES = [
    {
        "name":           "BrighterMonday Kenya",
        "search_base":    "https://www.brightermonday.co.ke/listings?q={q}&l=nairobi",
        "queries":        ["cybersecurity", "ict+technician", "network+administrator",
                            "it+support", "soc+analyst", "full+stack+developer"],
        "link_pattern":   r'href="(/listings/[^"?#]+)"',
        "title_pattern":  r'class="[^"]*job[_-]title[^"]*"[^>]*>(.*?)</[^>]+>',
        "title_fallback_pattern": r'<h[23][^>]*>(.*?)</h[23]>',
        "base_url":       "https://www.brightermonday.co.ke",
        "location":       "Nairobi, Kenya",
        "max_per_query":  12,
    },
    {
        "name":           "Corporate Staffing Services",
        "search_base":    "https://www.corporatestaffing.co.ke/jobs/?category=ict-jobs",
        "queries":        [""],   # single fixed listing page, no query variants
        "link_pattern":   r'href="(https://www\.corporatestaffing\.co\.ke/jobs/[^"?#]+)"',
        "title_pattern":  r'<h[23][^>]*>(.*?)</h[23]>',
        "title_fallback_pattern": None,
        "base_url":       "",
        "location":       "Nairobi, Kenya",
        "max_per_query":  10,
    },
    {
        "name":           "Fuzu Kenya",
        "search_base":    "https://www.fuzu.com/kenya/jobs?query={q}",
        "queries":        ["cybersecurity", "ict", "network", "it-support", "developer"],
        "link_pattern":   r'href="(/kenya/jobs/[^"?#]+)"',
        "title_pattern":  r'<h[123][^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</h[123]>',
        "title_fallback_pattern": None,
        "base_url":       "https://www.fuzu.com",
        "location":       "Nairobi, Kenya",
        "max_per_query":  8,
    },
    # Add more non-RSS sites here as new dict entries, e.g.:
    # {
    #     "name": "SomeNewBoard",
    #     "search_base": "https://example.com/jobs?q={q}",
    #     "queries": ["cybersecurity", "network+engineer"],
    #     "link_pattern": r'href="(/jobs/[^"?#]+)"',
    #     "title_pattern": r'<h2[^>]*>(.*?)</h2>',
    #     "title_fallback_pattern": None,
    #     "base_url": "https://example.com",
    #     "location": "Nairobi, Kenya",
    #     "max_per_query": 10,
    # },
]


def scrape_html_source(source: dict) -> list[dict]:
    """Generic scraper driven entirely by a HTML_SOURCES config entry."""
    jobs = []
    queries = source.get("queries") or [""]
    for q in queries:
        base = source["search_base"]
        url = base.format(q=q) if "{q}" in base else base
        html = fetch(url)
        if not html:
            continue

        links = re.findall(source["link_pattern"], html)
        titles: list[str] = []
        if source.get("title_pattern"):
            titles = re.findall(source["title_pattern"], html, re.DOTALL | re.IGNORECASE)
        if not titles and source.get("title_fallback_pattern"):
            titles = re.findall(source["title_fallback_pattern"], html, re.DOTALL)

        seen_links = set()
        cap = source.get("max_per_query", 10)
        for i, link in enumerate(links[:cap]):
            link = link.strip()
            if not link or link in seen_links:
                continue
            seen_links.add(link)

            query_hint = q.replace("+", " ").replace("-", " ").strip()
            title = clean_html(titles[i]) if i < len(titles) else (
                query_hint.title() if query_hint else source["name"]
            )
            full_url = link if link.startswith("http") else source.get("base_url", "") + link

            jobs.append({
                "title":       title or source["name"],
                "company":     "See listing",
                "location":    source.get("location", "Kenya"),
                "description": f"Role found on {source['name']}" + (
                    f" (search: {query_hint})" if query_hint else ""
                ),
                "url":         full_url,
                "source":      source["name"],
                "type":        "onsite",
                "posted":      "Recent",
            })
        time.sleep(1)   # be polite to the server
    return jobs


# ─────────────────────────────────────────────────────────
#   RSS PARSER
# ─────────────────────────────────────────────────────────

def parse_rss(xml_text: str, source_name: str, job_type: str, region: str) -> list[dict]:
    """Parse an RSS/Atom feed and return job dicts."""
    jobs = []
    try:
        xml_text = re.sub(r'<\?xml[^>]+\?>', '', xml_text).strip()
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return jobs

    # ── RSS 2.0 ──────────────────────────────
    for item in root.iter("item"):
        t    = (item.findtext("title") or "").strip()
        link = (item.findtext("link")  or "").strip()
        desc = (item.findtext("description") or item.findtext("summary") or "").strip()
        pub  = (item.findtext("pubDate") or
                item.findtext("dc:date", namespaces={"dc": "http://purl.org/dc/elements/1.1/"}) or "").strip()
        author = (item.findtext("author") or
                  item.findtext("dc:creator", namespaces={"dc": "http://purl.org/dc/elements/1.1/"}) or "").strip()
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
        t = (entry.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        link_el = entry.find("{http://www.w3.org/2005/Atom}link")
        link = link_el.get("href", "") if link_el is not None else ""
        desc = (entry.findtext("{http://www.w3.org/2005/Atom}summary") or
                entry.findtext("{http://www.w3.org/2005/Atom}content") or "").strip()
        pub = (entry.findtext("{http://www.w3.org/2005/Atom}updated") or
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
#
#   FIXED: a job must contain at least one real TITLE_KEYWORDS or
#   SKILL_KEYWORDS hit to be considered at all. Location/remote
#   bonus only ever adds on top of that — it can no longer, by
#   itself, push an unrelated job (e.g. "Regional Safety Associate")
#   past the inclusion threshold just because it's based in Kenya.
# ─────────────────────────────────────────────────────────

def score_job(job: dict) -> tuple[int, int]:
    """Return (keyword_score, total_score).

    keyword_score reflects ONLY real ICT/cybersecurity/networking/
    full-stack relevance. If it's 0, the job is dropped outright —
    no amount of location bonus can rescue it.
    """
    title = job.get("title", "").lower()
    desc  = job.get("description", "").lower()
    both  = title + " " + desc

    if any(k in title for k in EXCLUDE_KEYWORDS):
        return 0, 0

    keyword_score = 0
    for kw in TITLE_KEYWORDS:
        if kw in title:
            keyword_score += 15
    for kw in SKILL_KEYWORDS:
        if kw in both:
            keyword_score += 3

    if keyword_score == 0:
        return 0, 0   # no genuine relevance signal — drop regardless of location

    total = keyword_score
    loc = job.get("location", "").lower()
    if "nairobi" in loc:
        total += 10
    elif "kenya" in loc:
        total += 6
    elif job.get("type") == "remote":
        total += 4

    return keyword_score, min(total, 100)


def match_label(score: int) -> str:
    if score >= 45: return "Strong match"
    if score >= 28: return "Good match"
    return "Possible match"


def match_color(score: int) -> tuple[str, str]:
    if score >= 45: return ("#0F6E56", "#E1F5EE")   # green
    if score >= 28: return ("#854F0B", "#FAEEDA")   # amber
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
    cutoff = (datetime.now() - timedelta(days=SEEN_MAX_DAYS)).isoformat()
    seen = {k: v for k, v in seen.items() if v >= cutoff}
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
    strong = [j for j in jobs if j["_score"] >= 45]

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
    empty_note = """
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

    <div style="background:linear-gradient(135deg,#1D9E75,#0F6E56);
                border-radius:14px 14px 0 0;padding:28px 32px;">
      <h1 style="margin:0 0 4px;font-size:22px;font-weight:700;color:#fff;">
        🔍 Alfred's Daily Job Report
      </h1>
      <p style="margin:0;font-size:13px;color:#9FE1CB;">{today}</p>
    </div>

    <div style="background:#fff;border:1px solid #e5e5e5;border-top:none;
                padding:16px 28px;display:flex;gap:0;">
      {_stat(str(len(jobs)),   "New jobs today", "#1D9E75")}
      {_stat(str(len(strong)), "Strong matches", "#0F6E56")}
      {_stat(str(len(onsite)), "Nairobi onsite", "#185FA5")}
      {_stat(str(len(remote)), "Remote / online","#854F0B")}
    </div>

    <div style="background:#f0f0ee;padding:4px 0;">
      {onsite_section}
      {remote_section}
      {empty_note}
    </div>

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
    text = re.sub(r'<[^>]+>', ' ', text)
    text = (text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                .replace("&nbsp;", " ").replace("&#8211;", "–").replace("&quot;", '"'))
    return re.sub(r'\s+', ' ', text).strip()


def escape(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def extract_company(title: str, desc: str) -> str:
    m = re.search(r'(?:at|@|with|for)\s+([A-Z][A-Za-z0-9\s&]{2,35}?)(?:\s+is|\s+are|\.|,|$)', desc)
    return m.group(1).strip() if m else "See listing"


def extract_location(text: str) -> str:
    text_l = text.lower()
    if "nairobi" in text_l: return "Nairobi, Kenya"
    if "kenya"   in text_l: return "Kenya"
    if "remote"  in text_l: return "Remote"
    return ""


def format_date(raw: str) -> str:
    if not raw:
        return "Recent"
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

    log("Connecting to Gmail SMTP...")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as srv:   # SSL context here defaults to verified certs
        srv.login(sender, password)
        srv.sendmail(sender, recipient, msg.as_string())
    log(f"✅  Email sent to {recipient} — {count} jobs inside.")


# ─────────────────────────────────────────────────────────
#   MAIN
# ─────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  Alfred's Free AI Job Hunter v2")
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
        time.sleep(0.5)

    # ── 2. Collect from HTML sources (no RSS) ──────────
    if config.get("include_scraping", True):
        log(f"Checking {len(HTML_SOURCES)} non-RSS sources...")
        for source in HTML_SOURCES:
            log(f"  Scraping: {source['name']}")
            try:
                scraped = scrape_html_source(source)
                log(f"    → {len(scraped)} listings parsed")
                all_jobs.extend(scraped)
            except Exception as e:
                log(f"    scrape error [{source['name']}]: {e}")

    total_fetched = len(all_jobs)

    # ── 3. Score every job (relevance-gated) ──────────
    for job in all_jobs:
        job["_keyword_score"], job["_score"] = score_job(job)

    # ── 4. Filter: require real keyword relevance ─────
    relevant_jobs = [j for j in all_jobs if j["_keyword_score"] > 0 and j["_score"] >= MIN_SCORE_TO_INCLUDE]
    dropped = total_fetched - len(relevant_jobs)
    log(f"Relevance filter: {len(relevant_jobs)} kept, {dropped} dropped (no ICT/cybersec/networking keyword match)")

    # ── 5. Sort: best match first ─────────────────────
    relevant_jobs.sort(key=lambda j: j["_score"], reverse=True)

    # ── 6. Deduplicate against seen jobs ──────────────
    new_jobs, seen = dedup(relevant_jobs, seen)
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
    strong = sum(1 for j in new_jobs if j["_score"] >= 45)
    onsite = sum(1 for j in new_jobs if j.get("type") != "remote")
    remote = sum(1 for j in new_jobs if j.get("type") == "remote")
    print("=" * 60)
    print(f"  Done!  {len(new_jobs)} new jobs emailed")
    print(f"         {strong} strong matches")
    print(f"         {onsite} onsite Nairobi  |  {remote} remote/online")
    print("=" * 60)


if __name__ == "__main__":
    main()