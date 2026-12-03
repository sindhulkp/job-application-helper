"""JD Analyzer: extract a job description into structured fields,
and fetch a posting page from a pasted job link.

Live mode: ask the LLM for JSON, validate it, fall back to the
rule-based extract if the JSON is invalid or incomplete. Mock mode:
rule-based extract only.

Link fetch: 10 s timeout, 1 MB cap, at most 3 redirects, http/https
only, tags and scripts stripped to plain text. A fetch failure is a
clean JobFetchError, never a crash. Some pages (notably LinkedIn and
Indeed posting pages) block plain HTTP fetches behind a login or bot
wall — that comes back as a clear error, and the user pastes the
description text instead. That is the honest fallback, not a bug.
"""

import html
import json
import os
import re
import ssl
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from .. import llm
from .resume import _SKILL_KEYWORDS

FETCH_TIMEOUT = 10.0
FETCH_MAX_BYTES = 1024 * 1024  # 1 MB
FETCH_MAX_REDIRECTS = 3
USER_AGENT = "JobApplicationHelper/1.0 (+https://github.com/sindhulkp/job-application-helper)"


class JobFetchError(Exception):
    """A job link could not be fetched and read as posting text."""


def _http_client() -> httpx.Client:
    # Same construction as llm._client(): the plain httpx default reads
    # proxy env vars, and some runtimes ship a NO_PROXY list with
    # bracketed IPv6 entries that httpx cannot parse, which breaks
    # client construction outright. Passing the egress proxy directly
    # with trust_env=False is equivalent here.
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    return httpx.Client(
        proxy=proxy or None,
        trust_env=False,
        timeout=FETCH_TIMEOUT,
        max_redirects=FETCH_MAX_REDIRECTS,
        verify=ssl.create_default_context(),
        headers={"User-Agent": USER_AGENT},
    )


class _TextExtractor(HTMLParser):
    """Collect visible text; drop script/style/noscript entirely."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3",
                     "h4", "h5", "h6", "section", "article"):
            self._parts.append("\n")

    def handle_endtag(self, tag) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag in ("p", "div", "li", "tr", "h1", "h2", "h3",
                     "h4", "h5", "h6", "section", "article"):
            self._parts.append("\n")

    def handle_data(self, data) -> None:
        if self._skip == 0:
            self._parts.append(data)

    def text(self) -> str:
        raw = "".join(self._parts)
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        return "\n".join(line for line in lines if line)


def fetch_job_text(url: str) -> str:
    """Fetch a job posting page and return its plain text.

    Raises JobFetchError with a plain-words reason on any failure.
    """
    url = (url or "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise JobFetchError("That link does not look like a web address (http/https expected)")
    try:
        with _http_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()
                if "html" not in content_type and "text" not in content_type:
                    raise JobFetchError(
                        "That link did not return a readable web page "
                        f"(got {content_type or 'an unknown format'})"
                    )
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes(65536):
                    total += len(chunk)
                    if total > FETCH_MAX_BYTES:
                        raise JobFetchError("That page is larger than 1 MB")
                    chunks.append(chunk)
                body = b"".join(chunks)
    except JobFetchError:
        raise
    except httpx.TooManyRedirects:
        raise JobFetchError("That link redirected too many times (over 3)")
    except httpx.TimeoutException:
        raise JobFetchError("That page took too long to load (over 10 seconds)")
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status in (401, 403):
            raise JobFetchError(
                "That page needs a login or blocked the request — "
                "paste the job description text instead"
            ) from exc
        if status == 404:
            raise JobFetchError("That link no longer exists (page not found)")
        raise JobFetchError(f"That page returned an error (status {status})") from exc
    except httpx.HTTPError as exc:
        raise JobFetchError(f"Could not reach that link ({type(exc).__name__})") from exc

    text = body.decode("utf-8", errors="replace")
    if "html" in content_type:
        extractor = _TextExtractor()
        extractor.feed(text)
        text = extractor.text()
    else:
        text = html.unescape(text)
    text = text.strip()
    if len(text) < 50:
        raise JobFetchError(
            "That page had almost no readable text — it may load its "
            "content with JavaScript, so paste the description instead"
        )
    return text


# --- rule-based extraction ---------------------------------------------------

_REQUIREMENT_HINTS = (
    "require", "must", "experience", "proficiency", "proficient",
    "knowledge of", "familiar", "ability to", "skilled", "strong",
    "years of", "bachelor", "master", "degree", "certification",
)

_SECTION_HEADERS = (
    "requirements", "qualifications", "what you'll need", "what you need",
    "must have", "must-have", "must-haves", "required", "responsibilities",
    "what you'll do", "about the role", "job description",
)


def _clean_lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _is_section_header(line: str) -> bool:
    head = line.strip().rstrip(":").lower()
    return head in _SECTION_HEADERS


def _looks_like_requirement(line: str) -> bool:
    lowered = line.lower()
    if line.startswith(("•", "-", "*")):
        return True
    return any(hint in lowered for hint in _REQUIREMENT_HINTS)


def _scan_keywords(text: str) -> list[str]:
    lowered = (text or "").lower()
    found = []
    for kw in _SKILL_KEYWORDS:
        if re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", lowered):
            found.append(kw)
    found.sort(key=lambda kw: lowered.find(kw))
    return found[:20]


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


def _rule_based_extract(description: str) -> dict:
    lines = _clean_lines(description)
    requirements: list[str] = []
    must_haves: list[str] = []
    in_req_section = False
    in_must_section = False
    for line in lines:
        if _is_section_header(line):
            head = line.strip().rstrip(":").lower()
            in_must_section = head in ("must have", "must-have", "must-haves")
            in_req_section = head in (
                "requirements", "qualifications", "what you'll need",
                "what you need", "must have", "must-have", "must-haves",
                "required",
            )
            continue
        bullet = line.lstrip("•-*–— ").strip()
        if not bullet:
            continue
        if in_req_section or _looks_like_requirement(line):
            requirements.append(bullet)
        lowered = bullet.lower()
        if (in_must_section
                or "must have" in lowered or "must-have" in lowered
                or lowered.startswith(("must ", "required", "minimum"))
                or "required" in lowered):
            must_haves.append(bullet)
    requirements = _dedupe(requirements)[:15]
    must_haves = _dedupe(must_haves)[:8]
    # A short description with no bullet structure: treat its sentences
    # as the requirements so the matcher still has something to work with.
    if not requirements and lines:
        requirements = [line for line in lines[:5]]
    keywords = _scan_keywords(description)
    # Summary: the first lines before the requirements section, or the
    # first couple of lines of the text.
    summary_lines = []
    for line in lines:
        if _is_section_header(line):
            break
        summary_lines.append(line)
        if len(summary_lines) >= 3:
            break
    summary = " ".join(summary_lines)[:500] or (lines[0][:500] if lines else "")
    return {
        "requirements": requirements,
        "must_haves": must_haves,
        "keywords": keywords,
        "summary": summary,
    }


def _validate_extracted(data) -> dict | None:
    if not isinstance(data, dict):
        return None
    requirements = data.get("requirements")
    must_haves = data.get("must_haves")
    keywords = data.get("keywords")
    summary = data.get("summary")
    if not isinstance(requirements, list) or not isinstance(keywords, list):
        return None
    if not isinstance(must_haves, list):
        must_haves = []
    if not isinstance(summary, str):
        summary = ""
    return {
        "requirements": [str(r) for r in requirements][:15],
        "must_haves": [str(m) for m in must_haves][:8],
        "keywords": [str(k) for k in keywords][:20],
        "summary": summary[:500],
    }


def extract_job(description: str, url: str | None = None) -> dict:
    """Extract requirements, must-haves, keywords and a summary.

    LLM in live mode, rule-based in mock mode. Never raises on odd
    input; returns the empty-shape dict at worst.
    """
    description = (description or "").strip()
    if llm.MODE == "live":
        system = (
            "You read job descriptions and return ONLY a JSON object "
            "with keys: requirements (list of strings, each one thing "
            "the job asks for), must_haves (list of strings, the "
            "non-negotiable requirements), keywords (list of strings, "
            "skills and tools named in the posting), summary (one short "
            "string describing the role). Quote the posting; do not "
            "invent requirements that are not in it."
        )
        user = description
        if url:
            user = f"Job link: {url}\n\n{description}"
        try:
            raw = llm.complete(system, user, json_mode=True)
            parsed = _validate_extracted(json.loads(raw))
            if parsed is not None and (parsed["requirements"] or parsed["keywords"]):
                return parsed
        except (llm.LLMError, json.JSONDecodeError, ValueError):
            pass  # fall through to the rule-based extract
    return _rule_based_extract(description)
