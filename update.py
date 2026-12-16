#!/usr/bin/env python3
"""Rebuilds the job tables in this repository from the public JobsJobsJobs search.

Runs once a day (see .github/workflows/update.yml). Standard library only.
Usage: python3 update.py            writes README.md and INTERNSHIPS-OTHER-FIELDS.md
"""
import datetime as dt
import json
import re
import sys
import time
import urllib.parse
import urllib.request

SITE = "https://jobsjobsjobs.app"
SEARCH = SITE + "/api/v1/jobs/search"
TAG = "utm_source=github&utm_medium=list&utm_campaign=canada-jobs"
SPONSORS = {"countries": "ca"}
MAX_AGE_DAYS = 120
PAGE = 100
DEEPEST = 1000  # the search does not page further than this
# "both": a direct link to the employer's posting plus a link to the job on JobsJobsJobs.
# "site": only the link to the job on JobsJobsJobs.
LINKS = "both"

INTERN = re.compile(r"\b(intern|interns|internship|internships|co-?op|apprentice(ship)?|stagiaire|summer (analyst|associate))\b|\bsummer 20\d\d\b", re.I)
GRAD = re.compile(r"\b(new ?grad\w*|20\d\d grads?|(university|college|recent) grad\w*|graduate (program|scheme|engineer|developer|analyst|rotational)|early[- ]career|entry[- ]level|campus hire)\b", re.I)
TOO_SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|lead|manager|director|head of|vp|vice president|architect|ii|iii|iv|[2-5])\b", re.I)
INTERN_STAFF = re.compile(r"\b(program|programme|coordinator|recruit\w*|manager|director|supervisor)\b", re.I)
SKIP_COMPANIES = {"jobgether", "confidential", "jobs for humanity"}
# Staffing and "training and placement" firms: career offices warn students about them (war room, 2026-12-10).
PLACEMENT_TITLE = re.compile(r"training\s*(and|&)\s*placement|placement (opportunit|program)|\b(opt|cpt)\b|\bbench\b|fresher|training (and|&) project", re.I)
PLACEMENT_COMPANY = re.compile(r"infotech|infotek|staffing|talent network|integrated resources|\bit excel\b|"
                               r"kgs technology|horizon technologies|\bsa technologies\b|atria group|ettain|"
                               r"miracle software|q analysts|i-link solutions|m&s consulting|paradigm infotech|mthree|collabera|"
                               r"system canada technologies|ace it careers|employbridge|hirehawk|sapsol", re.I)
# Not tech jobs, whatever the tag says; and places outside the list's country that look like local ones.
NOT_TECH_TITLE = re.compile(r"\b(cashier|clerk|checkout|grocery|clinic|store associate|merchandis\w*)\b", re.I)
WRONG_PLACE = re.compile(r"\b(Monterrey|Guadalajara|Ciudad de|Bogot|Bangalore|Bengaluru|Hyderabad|Manila)\b", re.I)
# US places written the Workday/Ashby way, e.g. "US-GA-Atlanta", which the search can tag as Canada too.
US_CODED = re.compile(r"^\s*US-[A-Z]{2}\b")
SKIP_SOURCES = {"himalayas"}  # listings copied from other job boards, not the employer's own site
TECH_FIELDS = {
    "software_engineering", "backend", "frontend", "fullstack", "mobile", "embedded", "devops", "sre",
    "ai_engineering", "ml_ai", "machine_learning", "data_science", "data_analytics", "data_engineering",
    "security", "qa", "network_engineering", "solutions_engineering", "architecture", "support", "it",
    "hardware", "business_analysis",
}
TECH_TITLE = re.compile(r"\b(software|developer|programmer|engineer(ing)?|data|machine learning|ai|ml|cyber\w*|"
                        r"security|devops|cloud|network|systems?|sql|database|firmware|fpga|asic|it)\b", re.I)
HARDWARE_TITLE = re.compile(r"engineer|fpga|asic|silicon|circuit|firmware|electrical|hardware (design|test|intern)", re.I)

FIELDS = {
    "software_engineering": "Software", "backend": "Software", "frontend": "Software", "fullstack": "Software",
    "mobile": "Software", "embedded": "Embedded", "devops": "Infrastructure", "sre": "Infrastructure",
    "ai_engineering": "AI / ML", "machine_learning": "AI / ML", "ml_ai": "AI / ML",
    "network_engineering": "Networking", "solutions_engineering": "Solutions", "architecture": "Architecture",
    "technical_writing": "Writing", "creative": "Creative", "engineering_design": "Engineering",
    "social_services": "Social services", "recruiting": "HR", "customer_success": "Customer success",
    "administration": "Administration", "data_science": "Data", "data_analytics": "Data",
    "data_engineering": "Data", "security": "Security", "qa": "QA", "hardware": "Hardware", "design": "Design",
    "product": "Product", "project_management": "Project mgmt", "business_analysis": "Business analysis",
    "support": "IT support", "it": "IT", "industrial_engineering": "Engineering", "manufacturing": "Manufacturing",
    "finance": "Finance", "accounting": "Finance", "marketing": "Marketing", "sales": "Sales", "hr": "HR",
    "healthcare": "Healthcare", "legal": "Legal", "operations": "Operations", "logistics": "Logistics",
    "skilled_trades": "Trades", "occupational_safety": "Safety", "research": "Research", "science": "Science",
    "education": "Education", "retail": "Retail", "customer_service": "Customer service",
}


def fetch(params):
    rows, offset, total = [], 0, 0
    while offset < DEEPEST:
        query = dict(params, limit=PAGE, offset=offset)
        req = urllib.request.Request(SEARCH + "?" + urllib.parse.urlencode(query),
                                     headers={"User-Agent": "Mozilla/5.0 (job list updater)"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    body = json.load(resp)
                break
            except Exception as err:  # noqa: BLE001
                if attempt == 3:
                    raise
                print(f"retry {attempt + 1}: {err}", file=sys.stderr)
                time.sleep(5 * (attempt + 1))
        page = body.get("data") or []
        total = (body.get("meta") or {}).get("total", 0)
        rows += page
        offset += PAGE
        if not page or offset >= total:
            break
        time.sleep(0.25)
    return rows, total


def age_days(job, now):
    seen = dt.datetime.fromisoformat(job["created_at"].replace("Z", "+00:00"))
    return max(0, (now - seen).days)


def age_label(days):
    return f"{days}d" if days < 60 else f"{days // 30}mo"


def clean(text):
    text = re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip(" ,;-")
    return text.replace("[", "(").replace("]", ")")


STATES = "AB BC MB NB NL NS NT NU ON PE QC SK YT".split()
STATE_NAMES = ("Alberta|British Columbia|Manitoba|New Brunswick|Newfoundland and Labrador|Newfoundland|Nova Scotia|"
               "Ontario|Prince Edward Island|Quebec|Québec|Saskatchewan|Northwest Territories|Nunavut|Yukon")
CITY = r"([A-Z][A-Za-z.']+(?: [A-Z][A-Za-z.']+){0,3})"
CITY_ST = re.compile(CITY + r",? (" + "|".join(STATES) + r")\b")
CITY_STATE = re.compile(CITY + r",? (" + STATE_NAMES + r")\b")
ABROAD = re.compile(r"\b(Brazil|United Kingdom|UK|United States|USA|India|China|Germany|France|Mexico|Philippines|Singapore|"
                    r"Ireland|Japan|Australia|Poland|Spain|Netherlands|Israel|Korea)\b")


def tidy_place(text, cities):
    raw = clean(text)
    raw = re.sub(r"\b([A-Z])([A-Z]{3,})\b", lambda m: m.group(1) + m.group(2).lower(), raw)
    raw = re.sub(r",(?=\S)", ", ", raw)
    remote = bool(re.search(r"\bremote\b|teleworker", raw, re.I))
    found = CITY_ST.search(raw) or CITY_STATE.search(raw)
    if found and not re.fullmatch(r"(?i)remote|canada", found.group(1)):
        loc = f"{found.group(1)}, {found.group(2)}"
    else:
        loc = re.sub(r"\s*\(.*?\)", "", raw)
        loc = re.sub(r",? ?\b(Canada|CAN|CA|ca)$", "", loc).strip(" ,")
        city = next((c for c in cities if c.lower() in loc.lower()), None)
        if re.fullmatch(STATE_NAMES, loc) or (re.fullmatch(r"[A-Za-z.' ]+", loc) and len(loc) <= 28 and (city or not cities)
                                              and not re.search(r"(?i)office|headquarters|works|center|remote", loc)):
            pass
        else:
            loc = city or ""
    if remote:
        return f"{loc} (remote)" if loc else "Remote"
    return loc or "Canada"


CA_CITIES = re.compile(r"\b(Toronto|Montr[eé]al|Vancouver|Ottawa|Calgary|Edmonton|Waterloo|Kitchener|Mississauga|Burnaby|"
                       r"Winnipeg|Halifax|Qu[eé]bec City|Markham|Longueuil|Laval|Victoria|Saskatoon|Regina|Hamilton|"
                       r"Richmond Hill|Oakville|Brampton|Kanata|Fredericton|Moncton|Guelph|Surrey|Kelowna|Gatineau)\b")


def in_canada(text):
    return bool(CITY_ST.search(text) or CITY_STATE.search(text) or CA_CITIES.search(text) or re.search(STATE_NAMES, text))


def place(job):
    cities = [c for c in (job.get("cities") or []) if c]
    parts = [p.strip() for p in re.split(r";| \| ", job.get("location") or "") if p.strip()]
    if len(parts) > 1:
        home = next((p for p in parts if in_canada(p)), None)
        first = tidy_place(home, cities) if home else "Canada"
        if not in_canada(first):
            first = "Canada"
        return f"{first} +{len(parts) - 1} more" if len(first) > 3 and first != "Canada" else f"{len(parts)} locations"
    where = tidy_place(job.get("location"), cities)
    return where if in_canada(where) or "emote" in where else "Canada"


def is_tech(job):
    cat = (job.get("enrichment") or {}).get("category")
    title = job["title"]
    if job.get("is_tech") != "tech":
        return False
    if cat == "hardware":
        return bool(HARDWARE_TITLE.search(title))
    if cat in TECH_FIELDS:
        return True
    return cat is None and bool(TECH_TITLE.search(title))


def field(job):
    cat = (job.get("enrichment") or {}).get("category")
    if cat is None and job.get("is_tech") == "tech":
        return "IT" if re.search(r"\bIT\b", job["title"]) else "Software"
    return FIELDS.get(cat, (cat or "Other").replace("_", " ").capitalize())


def usable(job, now):
    if (job.get("company") or "").strip().lower() in SKIP_COMPANIES or job.get("source") in SKIP_SOURCES:
        return False
    if PLACEMENT_TITLE.search(job.get("title") or "") or PLACEMENT_COMPANY.search(job.get("company") or ""):
        return False
    if job.get("closed_at") or not job.get("public_slug") or not job.get("title"):
        return False
    if ABROAD.search(job.get("location") or "") and not CITY_ST.search(job.get("location") or ""):
        return False
    if (job.get("reality") or {}).get("fake_freshness"):
        return False
    title = job.get("title") or ""
    if US_CODED.search(job.get("location") or ""):
        return False
    if NOT_TECH_TITLE.search(title) or WRONG_PLACE.search(job.get("location") or ""):
        return False
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", title)]
    if years and (max(years) < now.year or (max(years) == now.year and now.month >= 9
                                            and re.search(r"\b(spring|summer)\b", title, re.I))):
        return False  # a season that has already started or passed
    return age_days(job, now) <= MAX_AGE_DAYS


OFF_TOPIC = {"healthcare", "skilled_trades", "social_services", "retail", "public_safety", "occupational_safety",
             "customer_service", "education", "hospitality", "food_service"}


def is_internship(job):
    title = job["title"]
    if job.get("is_tech") != "tech" and ((job.get("enrichment") or {}).get("category") in OFF_TOPIC
                                         or re.search(r"\bapprentice|\bdriver\b|\bnurs", title, re.I)):
        return False
    return bool(INTERN.search(title)) and not INTERN_STAFF.search(title) and not re.search(r"\b(senior|sr\.?|director)\b", title, re.I)


def is_new_grad(job):
    title = job["title"]
    if INTERN.search(title) or TOO_SENIOR.search(title) or title.count("/") >= 3:
        return False
    years = (job.get("enrichment") or {}).get("experience_years_min")
    if years is not None and years > 2:
        return False
    return True


def merge(jobs, now):
    """One row per employer and title; the newest posting carries the links."""
    groups = {}
    for job in sorted(jobs, key=lambda j: j["created_at"], reverse=True):
        key = (job["company"].strip().lower(), re.sub(r"\W+", " ", job["title"].lower()).strip())
        groups.setdefault(key, []).append(job)
    rows = []
    for same in groups.values():
        first = same[0]
        where = place(first)
        if len(same) > 1 and "more" not in where and "locations" not in where:
            where = f"{where} +{len(same) - 1} more"
        rows.append({"job": first, "where": where, "age": age_days(first, now)})
    return rows


def table(rows, with_field):
    head = "| Company | Role | " + ("Field | " if with_field else "") + "Location | Links | Age |"
    rule = "|---|---|" + ("---|" if with_field else "") + "---|---|---|"
    out, last = [head, rule], None
    for row in rows:
        job = row["job"]
        company = clean(job["company"])
        if re.fullmatch(r"[a-z]+\d*", company):                          # a careers-site id used as the name
            company = re.sub(r"\d+$", "", company).capitalize()
        shown = "↳" if company == last else f"**{company}**"
        last = company
        ours = f"{SITE}/jobs/{job['public_slug']}?{TAG}"
        theirs = job.get("application_url") or job.get("url")
        links = f"[Apply]({theirs})&nbsp;·&nbsp;[Auto\u2011apply]({ours})" if LINKS == "both" and theirs else f"[Apply]({ours})"
        cells = [shown, clean(job["title"])] + ([field(job)] if with_field else []) + [row["where"], links, age_label(row["age"])]
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def collect(now):
    seen, interns, grads = set(), [], []
    slices = [
        dict(SPONSORS, employment_type="internship", is_tech="tech"),
        dict(SPONSORS, employment_type="internship", is_tech="non_tech"),
        dict(SPONSORS, seniority="intern", is_tech="tech"),
        dict(SPONSORS, seniority="intern", is_tech="non_tech"),
        dict(SPONSORS, seniority="junior", is_tech="tech"),
    ]
    for params in slices:
        rows, total = fetch(params)
        print(f"{params}: {len(rows)} of {total}", file=sys.stderr)
        for job in rows:
            if job["public_slug"] in seen or not usable(job, now):
                continue
            seen.add(job["public_slug"])
            if is_internship(job):
                interns.append(job)
            elif is_tech(job) and is_new_grad(job) and (
                    params.get("seniority") == "junior" or GRAD.search(job["title"])):
                grads.append(job)
    tech = [j for j in interns if is_tech(j)]
    other = [j for j in interns if not is_tech(j)]
    return merge(tech, now), merge(grads, now), merge(other, now)


INTRO = """# Internships, co-ops and new-grad tech jobs in Canada

Open internships, co-op terms and entry-level tech jobs in Canada, read from the employers' own
career sites and rebuilt every day.

**Updated {day}** · {n_tech} tech internships and co-ops · {n_grad} entry-level tech jobs · [{n_other} internships in other fields](INTERNSHIPS-OTHER-FIELDS.md)

## How to read it

- **Apply** opens the posting on the employer's own site. **Auto-apply** opens the same job on
  [JobsJobsJobs](https://jobsjobsjobs.app/?{tag}), which can fill in the employer's form for you. Auto-apply is free.
- **Interview coming up?** Sign up with [code GITHUB](https://jobsjobsjobs.app/?code=GITHUB&{tag}) for 500 free credits,
  about 30 minutes of live help during an interview.
- **Age** is how long ago the posting was first seen. Rows are newest first, and postings older
  than {max_age} days are dropped.
- Found a closed or mislabeled job? [Open an issue](../../issues/new) and it gets fixed at the source.

## Tech internships and co-ops

{tech}

## Entry-level tech jobs

Roles marked junior or new-grad that ask for two years of experience or less.

{grad}

## More

- [Internships in other fields](INTERNSHIPS-OTHER-FIELDS.md): engineering, finance, marketing, operations and more ({n_other}).
- [Internships and new-grad jobs at H-1B sponsors](https://github.com/Jobs-Jobs-Jobs/H1B-Sponsor-Jobs), the same list for the United States.
- [Every open job in Canada]({site}/jobs?countries=ca&{tag}), searchable by title, place and field.

---

Maintained by [JobsJobsJobs]({site}/?{tag}).
"""

OTHER = """# Internships in other fields in Canada

Open internships and co-op terms in Canada outside software and IT. Tech internships and
entry-level tech jobs are in the [main list](README.md).

**Updated {day}** · {n_other} internships

{other}

---

Maintained by [JobsJobsJobs]({site}/?{tag}).
"""


def main():
    now = dt.datetime.now(dt.timezone.utc)
    tech, grad, other = collect(now)
    if len(tech) < 20 or len(grad) < 20:
        sys.exit(f"too few rows (tech {len(tech)}, entry-level {len(grad)}); keeping yesterday's list")
    values = dict(day=now.strftime("%B %-d, %Y"), n_tech=len(tech), n_grad=len(grad), n_other=len(other),
                  tech=table(tech, False), grad=table(grad, False), other=table(other, True),
                  tag=TAG, site=SITE, max_age=MAX_AGE_DAYS)
    with open("README.md", "w", encoding="utf-8") as fh:
        fh.write(INTRO.format(**values))
    with open("INTERNSHIPS-OTHER-FIELDS.md", "w", encoding="utf-8") as fh:
        fh.write(OTHER.format(**values))
    print(f"tech internships {len(tech)}, entry-level {len(grad)}, other internships {len(other)}", file=sys.stderr)


if __name__ == "__main__":
    main()
