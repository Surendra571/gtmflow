import re
from urllib.parse import urlparse

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_LEGAL_SUFFIXES = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|co|gmbh|plc)\b\.?",
    re.IGNORECASE,
)

COUNTRY_ALIASES: dict[str, str] = {
    "us": "United States",
    "usa": "United States",
    "u.s.": "United States",
    "u.s.a.": "United States",
    "united states of america": "United States",
    "united states": "United States",
    "uk": "United Kingdom",
    "u.k.": "United Kingdom",
    "gb": "United Kingdom",
    "great britain": "United Kingdom",
    "united kingdom": "United Kingdom",
    "ca": "Canada",
    "canada": "Canada",
    "de": "Germany",
    "deutschland": "Germany",
    "germany": "Germany",
    "fr": "France",
    "france": "France",
    "au": "Australia",
    "australia": "Australia",
    "in": "India",
    "india": "India",
}

INDUSTRY_ALIASES: dict[str, str] = {
    "saas": "B2B SaaS",
    "b2b saas": "B2B SaaS",
    "software as a service": "B2B SaaS",
    "cybersecurity": "Cybersecurity",
    "cyber security": "Cybersecurity",
    "infosec": "Cybersecurity",
    "fintech": "FinTech",
    "financial technology": "FinTech",
    "devops": "DevOps & DevTools",
    "devtools": "DevOps & DevTools",
    "devops automation": "DevOps & DevTools",
    "supply chain": "Supply Chain & Logistics",
    "supply chain saas": "Supply Chain & Logistics",
    "logistics": "Supply Chain & Logistics",
    "transportation": "Supply Chain & Logistics",
}


def normalize_company_name(name: str) -> str:
    """Trim, collapse whitespace, lowercase, and strip common legal suffixes."""
    cleaned = _LEGAL_SUFFIXES.sub("", name.strip())
    cleaned = re.sub(r"[,]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    return cleaned or name.strip().lower()


def normalize_domain(value: str | None) -> str | None:
    """Extract and lowercase canonical domain (e.g. 'https://www.Acme.com/about' -> 'acme.com')."""
    if value is None:
        return None
    raw = value.strip().lower()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = (parsed.hostname or "").strip().lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or not _DOMAIN_RE.match(host):
        raise ValueError(f"Invalid company domain: '{value}'")
    return host


def validate_website_url(value: str | None) -> str | None:
    """Validate website URL scheme and host."""
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Website URL must use http or https scheme.")
    host = (parsed.hostname or "").lower()
    if not host or not _DOMAIN_RE.match(host.removeprefix("www.")):
        raise ValueError(f"Invalid website URL: '{value}'")
    return raw


def validate_and_normalize_email(value: str | None) -> str | None:
    """Validate email syntax and return trimmed lowercase email."""
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if not _EMAIL_RE.match(cleaned):
        raise ValueError(f"Invalid email address: '{value}'")
    return cleaned


def normalize_phone(value: str | None) -> str | None:
    """Normalize phone number to compact digits with optional leading '+'."""
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    has_plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError(f"Invalid phone number: '{value}'")
    return f"+{digits}" if has_plus else digits


def normalize_country(value: str | None) -> str | None:
    """Normalize country codes and aliases to canonical English country names."""
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value.strip())
    if not cleaned:
        return None
    return COUNTRY_ALIASES.get(cleaned.lower(), cleaned.title())


def normalize_industry(value: str | None) -> str | None:
    """Normalize industry labels to canonical B2B categories."""
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value.strip())
    if not cleaned:
        return None
    return INDUSTRY_ALIASES.get(cleaned.lower(), cleaned.title())


def normalize_employee_range(
    employee_count: int | None = None,
    raw_range: str | None = None,
) -> str | None:
    """Normalize employee count or raw range string into standard buckets."""
    if employee_count is not None:
        if employee_count < 50:
            return "1-49"
        if employee_count <= 250:
            return "50-250"
        if employee_count <= 500:
            return "251-500"
        if employee_count <= 1000:
            return "501-1000"
        return "1001+"

    if raw_range is None:
        return None
    cleaned = re.sub(r"\s+", "", raw_range.strip()).replace("–", "-")
    if not cleaned:
        return None
    match = re.match(r"^(\d+)-(\d+)$", cleaned)
    if match:
        upper = int(match.group(2))
        return normalize_employee_range(employee_count=upper)
    if cleaned.endswith("+"):
        num = re.sub(r"\D", "", cleaned)
        if num:
            return normalize_employee_range(employee_count=int(num))
    return cleaned


def normalize_job_title(value: str | None) -> str | None:
    """Trim, collapse whitespace, and normalize common executive/title abbreviations."""
    if value is None:
        return None
    cleaned = re.sub(r"\s+", " ", value.strip())
    if not cleaned:
        return None
    replacements = [
        (r"\bvp\b\.?", "VP"),
        (r"\bsvp\b\.?", "SVP"),
        (r"\bdir\.?(?=\s|$)", "Director"),
        (r"\bmgr\.?(?=\s|$)", "Manager"),
        (r"\bceo\b", "CEO"),
        (r"\bcto\b", "CTO"),
        (r"\bcro\b", "CRO"),
        (r"\bcfo\b", "CFO"),
        (r"\bcoo\b", "COO"),
    ]
    result = cleaned
    for pattern, repl in replacements:
        result = re.sub(pattern, repl, result, flags=re.IGNORECASE)
    return result


def infer_department_and_seniority(
    title: str | None,
    department: str | None = None,
    seniority: str | None = None,
) -> tuple[str | None, str | None]:
    """Normalize or infer department and seniority from a contact's job title."""
    norm_dept = department.strip().title() if department and department.strip() else None
    norm_sen = seniority.strip() if seniority and seniority.strip() else None

    t = (title or "").lower()
    if norm_sen is None and t:
        if any(k in t for k in ("chief ", "ceo", "cto", "cro", "cfo", "coo")):
            norm_sen = "C-Level"
        elif any(k in t for k in ("svp", "vp ", "vice president")):
            norm_sen = "VP"
        elif any(k in t for k in ("director", "head of")):
            norm_sen = "Director"
        elif "manager" in t or "lead" in t:
            norm_sen = "Manager"
        else:
            norm_sen = "Individual Contributor"

    if norm_dept is None and t:
        if any(k in t for k in ("revenue", "sales", "account executive", "sdr", "bdr", "cro")):
            norm_dept = "Revenue"
        elif any(k in t for k in ("marketing", "growth", "demand")):
            norm_dept = "Marketing"
        elif any(k in t for k in ("engineer", "technology", "cto", "it ", "devops", "software")):
            norm_dept = "Engineering"
        elif any(k in t for k in ("ops", "operations")):
            norm_dept = "Operations"
        elif any(k in t for k in ("ceo", "chief", "founder", "president")):
            norm_dept = "Executive"

    return norm_dept, norm_sen
