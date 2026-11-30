"""Stage 0 deterministic fetcher, URL canonicalizer, deduper, and Survivor Enricher.

Zero LLM tokens are spent here (playbooks/harness-loop-graph.md, 4 Cuts #3):
- Parses RSS 2.0, Atom, GitHub Releases Atom (+ CHANGELOG.md fallback), and HN Algolia JSON.
- Uses incremental `ET.XMLPullParser` with `MAX_FEED_BYTES` (4 MiB) + entity-expansion
  guards so large full-content RSS feeds parse cleanly and stop as soon as `max_items`
  are collected (gracefully surviving trailing truncation if >=1 complete item parsed).
- Canonicalizes URLs (stripping tracking params and percent-encoding Markdown-breaking
  characters), deduplicates across sources by (canonical_url, title_hash, content_hash),
  drops items older than MAX_ITEM_AGE_DAYS, and filters noisy patch-only releases.
- Enriches only Stage 1 survivors that have short feed excerpts, with strict SSRF walls
  (including post-connect peer-IP verification against DNS rebinding) and fail-closed
  handling for paywalls/403s/CAPTCHAs.
"""

from __future__ import annotations

import email.utils
import hashlib
import http.client
import json
import os
import re
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlparse, urlunparse

import yaml

from scripts.radar.config import (
    HTTP_TIMEOUT_SECONDS,
    MAX_FEED_BYTES,
    MAX_HTTP_BYTES,
    MAX_HTTP_REDIRECTS,
    MAX_STAGE1_EXCERPT_CHARS,
    MAX_STAGE2_BODY_CHARS,
    SHORT_BODY_ENRICH_THRESHOLD,
    PipelineConfig,
)
from scripts.radar.models import (
    CandidateItem,
    FeedEntry,
    FeedFetchSummary,
    FeedRegistry,
    SeenState,
    SourceClass,
)
from scripts.radar.security import (
    SSRFError,
    html_to_plain_text,
    is_blocked_ip,
    redact_secrets,
    sanitize_single_line,
    validate_public_https_url,
    validate_xml_no_entities,
)

# Tracking / marketing query parameters removed during URL canonicalization
_TRACKING_PARAMS = frozenset(
    {
        "ref",
        "source",
        "src",
        "fbclid",
        "gclid",
        "dclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "si",
        "s",
        "t",
        "_hsenc",
        "_hsmi",
        "mkt_tok",
    }
)

_SEMVER_RE = re.compile(r"\bv?(\d+)\.(\d+)\.(\d+)(?:[-+][A-Za-z0-9.\-]+)?\b")
_PRERELEASE_SEMVER_RE = re.compile(
    r"\bv?\d+\.\d+\.\d+-[A-Za-z0-9][A-Za-z0-9.\-]*",
    re.IGNORECASE,
)
_PRERELEASE_TAG_RE = re.compile(
    r"-(?:alpha|beta|rc|dev|canary|nightly|preview)(?:[.\-_]?\d+|\b)",
    re.IGNORECASE,
)
_SINGLE_WORD_KW_RE = re.compile(r"^[a-z0-9]+$")

_BOT_WALL_PATTERNS = (
    "verify you are human",
    "attention required! | cloudflare",
    "cf-browser-verification",
    "enable javascript and cookies to continue",
    "g-recaptcha",
    "hcaptcha",
    "just a moment...",
)
_JS_OR_LOGIN_STUB_PATTERNS = (
    "javascript is not available",
    "we've detected that javascript is disabled",
    "we’ve detected that javascript is disabled",
    "please enable javascript",
    "log in to x",
    "sign in to x",
)
_PAYWALL_TRUNCATION_PATTERNS = (
    "sign in to continue reading",
    "log in to continue reading",
    "subscribe to continue reading",
    "this post is for paid subscribers",
    "create an account to read the full story",
    "members-only story",
)
_LOGIN_OR_PAYWALL_PATTERNS = _JS_OR_LOGIN_STUB_PATTERNS + _PAYWALL_TRUNCATION_PATTERNS
_WALL_TITLES = frozenset(
    {
        "just a moment...",
        "attention required! | cloudflare",
        "javascript is not available",
        "javascript is not available.",
        "log in to x",
        "sign in",
        "login",
        "verify you are human",
    }
)
_INTERSTITIAL_THIN_CHARS = 1_500
_INTERSTITIAL_THIN_WORDS = 250

MIN_FAST_LANE_CHARS = 600
MIN_FAST_LANE_WORDS = 100
MAX_PLAN_B_FETCHES = 3
_X_STATUS_DOMAINS = frozenset({"x.com", "twitter.com", "mobile.twitter.com"})
_X_RESERVED_PATHS = frozenset(
    {
        "i",
        "intent",
        "search",
        "home",
        "explore",
        "hashtag",
        "share",
        "compose",
        "messages",
        "notifications",
        "settings",
        "login",
        "signup",
        "tos",
        "privacy",
    }
)
_GITHUB_RESERVED_PREFIXES = frozenset(
    {
        "topics",
        "explore",
        "trending",
        "collections",
        "events",
        "features",
        "marketplace",
        "search",
        "settings",
        "orgs",
        "enterprise",
        "pricing",
        "about",
        "login",
        "signup",
        "pulls",
        "issues",
        "notifications",
        "sponsors",
    }
)
_GIST_RESERVED_PREFIXES = frozenset(
    {"discover", "starred", "forked", "search", "login", "join"}
)
_DEVTO_RESERVED_PATHS = frozenset(
    {
        "t",
        "top",
        "latest",
        "tags",
        "search",
        "listings",
        "podcasts",
        "videos",
        "about",
        "contact",
        "faq",
        "enter",
        "settings",
        "readinglist",
        "notifications",
        "dashboard",
        "feed",
    }
)
_ONE_OFF_ARTIFACT_HOSTS = frozenset(
    {
        "raw.githubusercontent.com",
        "gist.github.com",
        "news.ycombinator.com",
        "arxiv.org",
        "youtube.com",
        "m.youtube.com",
        "youtu.be",
        "youtube-nocookie.com",
        "music.youtube.com",
        "x.com",
        "twitter.com",
        "mobile.twitter.com",
    }
)
_YOUTUBE_VIDEO_HOSTS = frozenset(
    {"youtube.com", "m.youtube.com", "youtu.be", "youtube-nocookie.com"}
)
_YOUTUBE_ALL_HOSTS = _YOUTUBE_VIDEO_HOSTS | frozenset({"music.youtube.com"})
_YT_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
_YT_CHANNEL_ID_LOWER_RE = re.compile(r"^uc[a-z0-9_-]{22}$")
_YT_HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{1,64}$")
_UNSCOPED_SHARED_HOSTS = frozenset({"medium.com", "substack.com", "dev.to"})
_MARKDOWN_DOC_EXTENSIONS = frozenset({".md", ".markdown", ".mdx", ".txt"})
_FEED_MIME_TYPES = frozenset(
    {
        "application/rss+xml",
        "application/atom+xml",
        "application/feed+json",
    }
)
_BINARY_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".bmp",
        ".ico",
        ".svg",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".mp3",
        ".mp4",
        ".mov",
        ".avi",
        ".mkv",
        ".wav",
        ".ogg",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".bin",
        ".wasm",
        ".pyc",
        ".class",
        ".jar",
        ".dmg",
        ".iso",
        ".sqlite",
        ".db",
        ".parquet",
        ".arrow",
        ".pt",
        ".pth",
        ".onnx",
        ".safetensors",
    }
)
_X_INTERNAL_DOMAINS = frozenset(
    {
        "x.com",
        "twitter.com",
        "mobile.twitter.com",
        "publish.twitter.com",
        "help.twitter.com",
        "support.twitter.com",
        "developer.twitter.com",
        "business.twitter.com",
        "pbs.twimg.com",
        "abs.twimg.com",
        "video.twimg.com",
        "pic.twitter.com",
    }
)
_GENERIC_STUB_TITLES = frozenset(
    {
        "",
        "x",
        "twitter",
        "x / ?",
        "javascript is not available",
        "javascript is not available.",
        "log in to x",
        "sign in",
        "login",
        "just a moment...",
    }
)
_PLAIN_HTTPS_URL_RE = re.compile(r"https://[^\s\"'<>)\]]+")
_UNSAFE_URL_CHARS_RE = re.compile(r"[\s()\[\]<>\"'`\\]")
_GZIP_MAGIC = b"\x1f\x8b"


class FetchIncompleteError(ValueError):
    """Raised when fast-lane Plan B resolution fails the content-sufficiency gate (`FETCH_INCOMPLETE`)."""

    def __init__(
        self,
        message: str,
        *,
        url: str = "",
        canonical_url: str = "",
        title: str = "",
        body_chars: int = 0,
        word_count: int = 0,
        reason: str = "",
    ) -> None:
        super().__init__(message)
        self.url = url
        self.canonical_url = canonical_url
        self.title = title
        self.body_chars = body_chars
        self.word_count = word_count
        self.reason = reason or message


def decompress_if_gzipped(data: bytes, max_bytes: int = MAX_FEED_BYTES) -> bytes:
    """Safely decompress gzip payloads (e.g. Google Frontend CDN) with a hard byte cap."""
    if not data.startswith(_GZIP_MAGIC):
        return data
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = decompressor.decompress(data, max_bytes)
    return out


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Disable automatic redirects so every redirect hop passes SSRF validation."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _SSRFSafeHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection that verifies the connected socket peer IP before TLS/HTTP traffic.

    Eliminates DNS-rebinding TOCTOU between `validate_public_https_url` and socket connect.
    """

    def connect(self) -> None:
        super().connect()
        if self.sock is not None:
            try:
                peer_ip = self.sock.getpeername()[0]
            except OSError:
                peer_ip = ""
            if peer_ip and is_blocked_ip(peer_ip):
                self.close()
                raise SSRFError(f"Connected socket peer IP {peer_ip} is blocked (DNS rebinding guard)")


class _SSRFSafeHTTPSHandler(urllib.request.HTTPSHandler):
    """HTTPSHandler using _SSRFSafeHTTPSConnection when no HTTP(S)_PROXY is active."""

    def https_open(self, req: urllib.request.Request):
        if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
            return super().https_open(req)
        return self.do_open(
            _SSRFSafeHTTPSConnection,
            req,
            context=ssl.create_default_context(),
        )


def _encode_markdown_unsafe_chars(text: str) -> str:
    return _UNSAFE_URL_CHARS_RE.sub(lambda m: quote(m.group(0), safe=""), text)


def is_youtube_host(url: str) -> bool:
    """Return True if `url` points to a YouTube host (including `youtu.be` and `music.youtube.com`)."""
    return extract_domain(url) in _YOUTUBE_ALL_HOSTS


def extract_youtube_video_id(url: str) -> str | None:
    """Extract a case-preserved 11-char Base64url YouTube video ID from public video URLs.

    Supports `youtube.com/watch?v=`, `m.youtube.com/watch?v=`, `youtu.be/`, `live/`,
    `shorts/`, `embed/`, `youtube-nocookie.com/embed/`, and `v/`. Rejects `music.youtube.com`,
    non-HTTPS URLs, non-standard ports, userinfo, and non-video YouTube paths.
    """
    raw = url.strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        return None
    if parsed.username or parsed.password:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port not in (None, 443):
        return None

    host = extract_domain(raw)
    if host not in _YOUTUBE_VIDEO_HOSTS:
        return None

    segs = [s for s in (parsed.path or "").split("/") if s]
    candidate = ""
    if host == "youtu.be":
        if len(segs) == 1:
            candidate = segs[0]
    elif host == "youtube-nocookie.com":
        if len(segs) == 2 and segs[0].lower() == "embed":
            candidate = segs[1]
    elif host in ("youtube.com", "m.youtube.com"):
        if len(segs) == 1 and segs[0].lower() == "watch":
            for k, v in parse_qsl(parsed.query, keep_blank_values=False):
                if k == "v" and v:
                    candidate = v
                    break
        elif len(segs) == 2 and segs[0].lower() in ("live", "shorts", "embed", "v"):
            candidate = segs[1]

    if candidate and _YT_VIDEO_ID_RE.fullmatch(candidate):
        return candidate
    return None


def extract_youtube_channel_feed_url(url_or_channel_id: str) -> str:
    """Return a case-preserved YouTube channel Atom URL when a valid `UC...` channel ID is present."""
    raw = url_or_channel_id.strip()
    if not raw:
        return ""
    if _YT_CHANNEL_ID_RE.fullmatch(raw):
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={raw}"
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        return ""
    host = extract_domain(raw)
    if host not in ("youtube.com", "m.youtube.com"):
        return ""
    segs = [s for s in (parsed.path or "").split("/") if s]
    if len(segs) >= 2 and segs[0].lower() == "channel" and _YT_CHANNEL_ID_RE.fullmatch(segs[1]):
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={segs[1]}"
    if len(segs) >= 2 and segs[0].lower() == "feeds" and segs[1].lower() == "videos.xml":
        for k, v in parse_qsl(parsed.query, keep_blank_values=False):
            if k == "channel_id" and _YT_CHANNEL_ID_RE.fullmatch(v):
                return f"https://www.youtube.com/feeds/videos.xml?channel_id={v}"
    return ""


def _is_scoped_youtube_source_key(source_key: str) -> bool:
    """Return True for lowercase YouTube channel keys (`youtube.com/@...`, `youtube.com/channel/uc...`)."""
    norm = normalize_source_key(source_key)
    if norm.startswith("youtube.com/@"):
        handle = norm.removeprefix("youtube.com/")
        return bool(_YT_HANDLE_RE.fullmatch(handle))
    if norm.startswith("youtube.com/channel/"):
        cid = norm.removeprefix("youtube.com/channel/")
        return bool(_YT_CHANNEL_ID_LOWER_RE.fullmatch(cid))
    return False


def canonicalize_url(url: str) -> str:
    """Normalize a URL deterministically so cross-posted links dedupe and never break Markdown."""
    raw = url.strip()
    yt_video_id = extract_youtube_video_id(raw)
    if yt_video_id is not None:
        return f"https://www.youtube.com/watch?v={yt_video_id}"

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower() or "https"
    hostname = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port
    if (scheme == "https" and port == 443) or (scheme == "http" and port == 80):
        netloc = hostname
    elif port is not None:
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    path = _encode_markdown_unsafe_chars(path)

    filtered_qs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    filtered_qs.sort(key=lambda pair: (pair[0], pair[1]))
    query = _encode_markdown_unsafe_chars(urlencode(filtered_qs, doseq=True))
    return urlunparse((scheme, netloc, path, "", query, ""))


def make_item_id(canonical_url: str) -> str:
    """Return deterministic 12-char hex ID derived from canonical URL."""
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:12]


def normalize_title_hash(title: str) -> str:
    """Normalize title into a short hash to collapse cross-posted identical stories."""
    norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def make_content_hash(text: str) -> str:
    """Hash normalized text body for content-level dedupe."""
    norm = re.sub(r"\s+", " ", text.lower()).strip()[:4000]
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]


def extract_domain(url: str) -> str:
    """Extract normalized lowercase domain (without leading www.)."""
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_source_key(key: str) -> str:
    """Normalize a canonical source key or domain string."""
    cleaned = key.strip().lower().rstrip("/")
    if cleaned.startswith("www."):
        cleaned = cleaned[4:]
    return cleaned


def extract_source_key(url: str) -> str:
    """Extract canonical scoped source key from any URL ($0 LLM, 0 HTTP).

    Scopes shared hosts (`github.com`, `raw.githubusercontent.com`, `gist.github.com`,
    `x.com`/`twitter.com`, `youtube.com`, `medium.com`, `substack.com`, `dev.to`) to
    owner/repo, channel, or author.
    """
    raw = url.strip()
    parsed = urlparse(raw)
    host = extract_domain(raw)
    if not host:
        return ""
    segs = [s for s in (parsed.path or "").split("/") if s]

    if host in ("github.com", "raw.githubusercontent.com"):
        if len(segs) >= 2 and segs[0].lower() not in _GITHUB_RESERVED_PREFIXES:
            owner = segs[0].lower()
            repo = segs[1].lower().removesuffix(".git") or segs[1].lower()
            return f"github.com/{owner}/{repo}"
        return "github.com"

    if host == "gist.github.com":
        if len(segs) >= 1 and segs[0].lower() not in _GIST_RESERVED_PREFIXES:
            return f"gist.github.com/{segs[0].lower()}"
        return "gist.github.com"

    if host in _X_STATUS_DOMAINS:
        if len(segs) >= 1:
            handle = segs[0].lstrip("@").lower()
            if handle and handle not in _X_RESERVED_PATHS:
                return f"x.com/@{handle}"
        return "x.com"

    if host in ("youtube.com", "m.youtube.com"):
        if len(segs) >= 1 and _YT_HANDLE_RE.fullmatch(segs[0]):
            return f"youtube.com/{segs[0].lower()}"
        if len(segs) >= 2 and segs[0].lower() == "channel" and _YT_CHANNEL_ID_RE.fullmatch(segs[1]):
            return f"youtube.com/channel/{segs[1].lower()}"
        if len(segs) >= 2 and segs[0].lower() == "feeds" and segs[1].lower() == "videos.xml":
            for k, v in parse_qsl(parsed.query, keep_blank_values=False):
                if k == "channel_id" and _YT_CHANNEL_ID_RE.fullmatch(v):
                    return f"youtube.com/channel/{v.lower()}"
        return "youtube.com"

    if host in ("youtu.be", "youtube-nocookie.com"):
        return "youtube.com"

    if host == "medium.com":
        if len(segs) >= 1 and segs[0].startswith("@") and len(segs[0]) > 1:
            return f"medium.com/{segs[0].lower()}"
        if len(segs) >= 2 and segs[0].lower() == "feed" and segs[1].startswith("@") and len(segs[1]) > 1:
            return f"medium.com/{segs[1].lower()}"
        return "medium.com"

    if host == "substack.com":
        if len(segs) >= 1 and segs[0].startswith("@") and len(segs[0]) > 1:
            return f"substack.com/{segs[0].lower()}"
        return "substack.com"

    if host == "dev.to":
        if (
            len(segs) >= 2
            and segs[0].lower() == "feed"
            and segs[1].lower() not in _DEVTO_RESERVED_PATHS
        ):
            return f"dev.to/{segs[1].lower()}"
        if len(segs) >= 1 and segs[0].lower() not in _DEVTO_RESERVED_PATHS:
            return f"dev.to/{segs[0].lower()}"
        return "dev.to"

    return host


def classify_source(url: str) -> SourceClass:
    """Classify a URL deterministically as `serial_publisher` or `one_off_artifact`."""
    raw = url.strip()
    parsed = urlparse(raw)
    host = extract_domain(raw)
    segs = [s for s in (parsed.path or "").split("/") if s]

    if host == "github.com":
        if (
            len(segs) >= 3
            and segs[0].lower() not in _GITHUB_RESERVED_PREFIXES
            and (segs[2].lower() == "releases" or segs[2].lower().startswith("releases."))
        ):
            return "serial_publisher"
        return "one_off_artifact"

    if host in ("youtube.com", "m.youtube.com"):
        if _is_scoped_youtube_source_key(extract_source_key(raw)):
            return "serial_publisher"
        return "one_off_artifact"

    if host in _ONE_OFF_ARTIFACT_HOSTS:
        return "one_off_artifact"

    if extract_source_key(raw) in _UNSCOPED_SHARED_HOSTS:
        return "one_off_artifact"

    return "serial_publisher"


def classify_source_key(source_key: str, canonical_url: str = "") -> SourceClass:
    """Classify a source key, preserving scoped YouTube channel keys over bare watch URLs."""
    norm = normalize_source_key(source_key)
    if canonical_url:
        if _is_scoped_youtube_source_key(norm) and extract_source_key(canonical_url) == "youtube.com":
            return "serial_publisher"
        return classify_source(canonical_url)
    if _is_scoped_youtube_source_key(norm):
        return "serial_publisher"
    host = norm.split("/", 1)[0]
    if host == "github.com" or host in _ONE_OFF_ARTIFACT_HOSTS or norm in _UNSCOPED_SHARED_HOSTS:
        return "one_off_artifact"
    return "serial_publisher"


def _is_youtube_metadata_endpoint(url: str) -> bool:
    """Return True for non-HTML YouTube metadata/feed endpoints (`/oembed`, `/feeds/videos.xml`)."""
    parsed = urlparse(url.strip())
    host = extract_domain(url)
    if host not in ("youtube.com", "m.youtube.com"):
        return False
    path = (parsed.path or "").rstrip("/").lower()
    return path in ("/oembed", "/feeds/videos.xml")


def resolve_candidate_source(canonical_url: str, domain: str = "") -> tuple[str, SourceClass]:
    """Resolve `(source_key, source_class)` preferring a scoped same-host `domain` over an unscoped URL host."""
    norm_domain = normalize_source_key(domain)
    url_key = extract_source_key(canonical_url) if canonical_url else ""
    if norm_domain and not url_key:
        return norm_domain, classify_source_key(norm_domain)
    if (
        norm_domain
        and url_key
        and "/" not in url_key
        and norm_domain.startswith(f"{url_key}/")
        and (url_key != "youtube.com" or _is_scoped_youtube_source_key(norm_domain))
    ):
        return norm_domain, classify_source_key(norm_domain)
    if url_key:
        return url_key, classify_source(canonical_url)
    return "", "one_off_artifact"


def resolve_feed_hint(source_key: str, discovered_feed_url: str = "") -> str:
    """Return discovered HTML feed URL, or a deterministic fallback feed hint when applicable."""
    if discovered_feed_url and discovered_feed_url.strip():
        return discovered_feed_url.strip()
    norm = normalize_source_key(source_key)
    if norm.startswith("medium.com/@"):
        author = norm.removeprefix("medium.com/")
        return f"https://medium.com/feed/{author}"
    parts = norm.split("/")
    if len(parts) == 3 and parts[0] == "github.com" and parts[1] and parts[2]:
        return f"https://github.com/{parts[1]}/{parts[2]}/releases.atom"
    return ""


def subscribed_source_keys(registry: FeedRegistry) -> set[str]:
    """Return the normalized set of subscribed source keys and configured `source_domains`."""
    keys: set[str] = set()
    for feed in registry.feeds:
        feed_key = extract_source_key(feed.url)
        if feed_key:
            keys.add(feed_key)
        for alias in feed.source_domains:
            norm_alias = normalize_source_key(alias)
            if norm_alias:
                keys.add(norm_alias)
    return keys


def is_source_subscribed(source_key: str, subscribed: set[str]) -> bool:
    """Return True if `source_key` matches an already-subscribed feed or alias."""
    norm = normalize_source_key(source_key)
    return bool(norm) and norm in subscribed


def parse_timestamp(raw: str | None) -> datetime | None:
    """Parse ISO-8601 or RFC-2822 timestamps into UTC datetimes."""
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(text)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def is_patch_only_semver(text: str) -> bool:
    """Return True if a release title/tag represents a patch release (z > 0)."""
    m = _SEMVER_RE.search(text)
    if not m:
        return False
    return int(m.group(3)) > 0


def is_prerelease_version(title: str, url: str = "") -> bool:
    """Return True if a release title or GitHub release tag represents a pre-release."""
    stripped = title.strip()
    if _PRERELEASE_SEMVER_RE.search(stripped):
        return True
    if stripped and not any(ch.isspace() for ch in stripped) and _PRERELEASE_TAG_RE.search(stripped):
        return True
    if url:
        parts = [p for p in (urlparse(url).path or "").split("/") if p]
        if len(parts) >= 2 and parts[-2].lower() == "tag":
            tag = unquote(parts[-1])
            if _PRERELEASE_SEMVER_RE.search(tag) or _PRERELEASE_TAG_RE.search(tag):
                return True
    return False


def matches_keywords(text: str, keywords: list[str]) -> bool:
    """Case-insensitive keyword match using exact word boundaries for single-word tokens."""
    if not keywords:
        return True
    haystack = text.lower()
    for kw in keywords:
        token = kw.strip().lower()
        if not token:
            continue
        if _SINGLE_WORD_KW_RE.match(token):
            if re.search(rf"\b{re.escape(token)}\b", haystack):
                return True
        elif token in haystack:
            return True
    return False


def load_feed_registry(feeds_path: Path) -> FeedRegistry:
    """Load and validate radar/feeds.yaml."""
    raw = yaml.safe_load(feeds_path.read_text(encoding="utf-8"))
    return FeedRegistry.model_validate(raw or {})


def safe_http_get(
    url: str,
    *,
    user_agent: str = "upskilling-radar/0.1",
    timeout: float = HTTP_TIMEOUT_SECONDS,
    max_bytes: int = MAX_HTTP_BYTES,
    max_redirects: int = MAX_HTTP_REDIRECTS,
    resolver: Callable[[str], list[str]] | None = None,
    stop_on_youtube_redirect: bool = False,
) -> tuple[str, bytes]:
    """Fetch a public HTTPS URL with per-hop SSRF validation, peer-IP check, and byte caps."""
    current_url = validate_public_https_url(url, resolver=resolver)
    opener = urllib.request.build_opener(_NoRedirectHandler(), _SSRFSafeHTTPSHandler())

    for _ in range(max_redirects + 1):
        req = urllib.request.Request(
            current_url,
            headers={
                "User-Agent": user_agent,
                "Accept": "application/atom+xml, application/rss+xml, application/json, text/html, text/plain;q=0.9",
                "Accept-Encoding": "gzip, identity",
            },
            method="GET",
        )
        try:
            with opener.open(req, timeout=timeout) as resp:
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    data = data[:max_bytes]
                data = decompress_if_gzipped(data, max_bytes=max_bytes)
                return current_url, data
        except urllib.error.HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                location = exc.headers.get("Location")
                if not location:
                    raise
                next_url = urljoin(current_url, location)
                current_url = validate_public_https_url(next_url, resolver=resolver)
                if (
                    stop_on_youtube_redirect
                    and is_youtube_host(current_url)
                    and not _is_youtube_metadata_endpoint(current_url)
                ):
                    return current_url, b""
                continue
            raise
    raise SSRFError(f"Exceeded max redirects ({max_redirects}) fetching {url}")


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_tag(child.tag) in wanted and child.text:
            return child.text.strip()
    return ""


def _extract_atom_entry(entry: ET.Element) -> dict[str, str] | None:
    title = _child_text(entry, "title")
    link = ""
    author_uri = ""
    media_description = ""
    media_views = ""
    for child in entry:
        tag = _local_tag(child.tag)
        if tag == "link":
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate").lower()
            if href and (rel == "alternate" or not link):
                link = href
        elif tag == "author" and not author_uri:
            author_uri = _child_text(child, "uri")
        elif tag == "group":
            if not media_description:
                media_description = _child_text(child, "description")
            if not media_views:
                for sub in child:
                    if _local_tag(sub.tag) == "community":
                        for stat in sub:
                            if _local_tag(stat.tag) == "statistics":
                                raw_views = stat.attrib.get("views", "").strip()
                                if raw_views:
                                    media_views = raw_views
                                    break
    yt_video_id = _child_text(entry, "videoid")
    if (
        yt_video_id
        and _YT_VIDEO_ID_RE.fullmatch(yt_video_id)
        and (not link or extract_domain(link) in _YOUTUBE_VIDEO_HOSTS)
    ):
        link = f"https://www.youtube.com/watch?v={yt_video_id}"
    yt_channel_id = _child_text(entry, "channelid")
    published = _child_text(entry, "published", "updated")
    content = _child_text(entry, "content", "summary") or media_description
    if title or link:
        result: dict[str, str] = {
            "title": title,
            "url": link,
            "published_at": published,
            "raw_body": content,
        }
        if yt_channel_id:
            result["yt_channel_id"] = yt_channel_id
        if author_uri:
            result["author_uri"] = author_uri
        if media_views:
            result["media_views"] = media_views
        return result
    return None


def _extract_rss_item(item: ET.Element) -> dict[str, str] | None:
    title = _child_text(item, "title")
    link = _child_text(item, "link", "guid")
    published = _child_text(item, "pubdate", "date", "published", "updated")
    content = _child_text(item, "encoded", "description", "summary")
    if title or link:
        return {"title": title, "url": link, "published_at": published, "raw_body": content}
    return None


def parse_rss_or_atom(
    xml_bytes: bytes,
    feed: FeedEntry,
    *,
    max_scan: int | None = None,
) -> list[dict[str, str]]:
    """Incrementally parse RSS 2.0 or Atom XML with DTD/ENTITY guard and early-stop resilience.

    Scans up to `max_scan` (default `max(feed.max_items * 5, 50)`) complete `<item>` or
    `<entry>` blocks so alpha/patch bursts do not push recent stable entries out of the window
    before `fetch_candidates` applies `feed.max_items` to eligible candidates. If a large feed
    is truncated at `MAX_FEED_BYTES` after at least one complete item has been parsed, returns
    the complete items instead of failing the feed.
    """
    xml_bytes = decompress_if_gzipped(xml_bytes, max_bytes=MAX_FEED_BYTES)
    validate_xml_no_entities(xml_bytes)

    scan_limit = max_scan if max_scan is not None else max(feed.max_items * 5, 50)
    pull = ET.XMLPullParser(events=("start", "end"))
    entries: list[dict[str, str]] = []
    root_name = ""
    chunk_size = 65_536

    try:
        for offset in range(0, len(xml_bytes), chunk_size):
            pull.feed(xml_bytes[offset : offset + chunk_size])
            for event, elem in pull.read_events():
                tag = _local_tag(elem.tag)
                if event == "start":
                    if not root_name:
                        root_name = tag
                    continue

                # event == "end"
                if root_name == "feed" and tag == "entry":
                    extracted = _extract_atom_entry(elem)
                    if extracted is not None:
                        entries.append(extracted)
                    elem.clear()
                elif root_name != "feed" and tag == "item":
                    extracted = _extract_rss_item(elem)
                    if extracted is not None:
                        entries.append(extracted)
                    elem.clear()

                if len(entries) >= scan_limit:
                    return entries[:scan_limit]
        pull.close()
    except ET.ParseError:
        if entries:
            return entries[:scan_limit]
        raise

    return entries[:scan_limit]


def parse_hn_algolia(
    json_bytes: bytes,
    feed: FeedEntry,
    *,
    max_scan: int | None = None,
) -> list[dict[str, str]]:
    """Parse HN Algolia search_by_date JSON payload into raw item dicts."""
    payload = json.loads(json_bytes.decode("utf-8", errors="replace"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object from HN Algolia feed, got {type(payload).__name__}")
    hits = payload.get("hits", [])
    if not isinstance(hits, list):
        raise ValueError(f"Expected JSON list for 'hits' in HN Algolia feed, got {type(hits).__name__}")
    scan_limit = max_scan if max_scan is not None else max(feed.max_items * 3, 30)
    entries: list[dict[str, str]] = []
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        raw_points = hit.get("points")
        try:
            points = int(float(raw_points)) if raw_points not in (None, "") else 0
        except (TypeError, ValueError, OverflowError):
            points = 0
        if points < feed.min_points:
            continue
        title = str(hit.get("title") or "").strip()
        url = str(hit.get("url") or "").strip()
        if not url and hit.get("objectID"):
            url = f"https://news.ycombinator.com/item?id={hit['objectID']}"
        published = str(hit.get("created_at") or "").strip()
        story_text = str(hit.get("story_text") or "").strip()
        body = story_text or f"HN discussion ({points} points): {title}"
        if title and url:
            entries.append(
                {"title": title, "url": url, "published_at": published, "raw_body": body}
            )
        if len(entries) >= scan_limit:
            break
    return entries


def extract_changelog_section(changelog_md: str, version_title: str) -> str:
    """Extract the matching version block from a Markdown CHANGELOG.md."""
    m = _SEMVER_RE.search(version_title)
    if not m:
        return ""
    ver = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    pattern = re.compile(rf"^##\s+\[?v?{re.escape(ver)}\]?(?:\s|$)", re.MULTILINE)
    match = pattern.search(changelog_md)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^##\s+", changelog_md[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else min(len(changelog_md), start + 4000)
    return changelog_md[start:end].strip()


def fetch_candidates(
    registry: FeedRegistry,
    seen: SeenState,
    config: PipelineConfig,
    *,
    now: datetime | None = None,
    http_get: Callable[[str], tuple[str, bytes]] | None = None,
) -> tuple[list[CandidateItem], list[FeedFetchSummary]]:
    """Run deterministic Stage 0 across all feeds in `registry`."""
    current_time = now or datetime.now(UTC)
    cutoff = current_time - timedelta(days=config.max_item_age_days)
    getter = http_get or (
        lambda u: safe_http_get(u, user_agent=config.user_agent, max_bytes=MAX_FEED_BYTES)
    )

    seen_urls = {rec.canonical_url for rec in seen.items.values()}
    seen_title_hashes = {rec.title_hash for rec in seen.items.values() if rec.title_hash}
    seen_content_hashes = {rec.content_hash for rec in seen.items.values() if rec.content_hash}

    candidates: list[CandidateItem] = []
    summaries: list[FeedFetchSummary] = []

    for feed in registry.feeds:
        summary = FeedFetchSummary(feed_id=feed.id)
        try:
            _, raw_bytes = getter(feed.url)
            if feed.type == "hn_algolia":
                raw_entries = parse_hn_algolia(raw_bytes, feed)
            else:
                raw_entries = parse_rss_or_atom(raw_bytes, feed)
        except Exception as exc:  # noqa: BLE001
            summary.ok = False
            summary.error = redact_secrets(str(exc))[:240]
            summaries.append(summary)
            continue

        changelog_cache: str | None = None
        summary.raw_count = len(raw_entries)
        effective_keywords = list(feed.keywords)
        if feed.use_default_keywords:
            effective_keywords.extend(registry.default_agentic_keywords)

        for entry in raw_entries:
            if summary.new_count >= feed.max_items:
                break
            raw_url = entry.get("url", "").strip()
            if not raw_url.startswith("https://"):
                summary.filtered_count += 1
                continue
            if is_youtube_host(raw_url) and extract_youtube_video_id(raw_url) is None:
                summary.filtered_count += 1
                continue
            canonical = canonicalize_url(raw_url)
            yt_video_id = extract_youtube_video_id(canonical)
            item_id = make_item_id(canonical)
            title = sanitize_single_line(entry.get("title", ""), max_chars=240)
            if not title:
                summary.filtered_count += 1
                continue

            if yt_video_id is not None:
                raw_views = entry.get("media_views", "").strip()
                if raw_views.isdigit() and int(raw_views) == 0:
                    summary.filtered_count += 1
                    continue

            if feed.filter_prereleases and is_prerelease_version(title, raw_url):
                summary.filtered_count += 1
                continue

            pub_dt = parse_timestamp(entry.get("published_at"))
            if pub_dt is not None and pub_dt < cutoff:
                summary.filtered_count += 1
                continue

            body_text = html_to_plain_text(
                entry.get("raw_body", ""), max_chars=MAX_STAGE2_BODY_CHARS
            )

            if (
                feed.type == "github_releases"
                and feed.changelog_fallback_url
                and len(body_text) < 120
            ):
                if changelog_cache is None:
                    try:
                        _, cl_bytes = getter(feed.changelog_fallback_url)
                        changelog_cache = cl_bytes.decode("utf-8", errors="replace")
                    except Exception:  # noqa: BLE001
                        changelog_cache = ""
                section = extract_changelog_section(changelog_cache, title)
                if section:
                    body_text = html_to_plain_text(section, max_chars=MAX_STAGE2_BODY_CHARS)

            combined_text = f"{title}\n{body_text}"

            if feed.filter_patch_releases and is_patch_only_semver(title) and not matches_keywords(
                combined_text, effective_keywords
            ):
                summary.filtered_count += 1
                continue

            if (
                not feed.filter_patch_releases
                and effective_keywords
                and not matches_keywords(combined_text, effective_keywords)
            ):
                summary.filtered_count += 1
                continue

            if yt_video_id is not None:
                # Stage 0 ID-only dedupe for YouTube: generic titles ("Opening Keynote")
                # and boilerplate descriptions must not collide across distinct videos.
                if item_id in seen.items or canonical in seen_urls:
                    summary.filtered_count += 1
                    continue
                seen_urls.add(canonical)
                title_hash = ""
                content_hash = ""
                domain = "youtube.com"
                discovered_feed_url = ""
                raw_channel_id = entry.get("yt_channel_id", "").strip()
                raw_author_uri = entry.get("author_uri", "").strip()
                if _YT_CHANNEL_ID_RE.fullmatch(raw_channel_id):
                    domain = f"youtube.com/channel/{raw_channel_id.lower()}"
                    discovered_feed_url = extract_youtube_channel_feed_url(raw_channel_id)
                elif raw_author_uri:
                    parsed_author = urlparse(raw_author_uri)
                    author_host = (parsed_author.hostname or "").lower().rstrip(".")
                    if (
                        parsed_author.scheme.lower() == "https"
                        and author_host in ("youtube.com", "www.youtube.com")
                    ):
                        author_key = extract_source_key(raw_author_uri)
                        if _is_scoped_youtube_source_key(author_key):
                            domain = author_key
                            discovered_feed_url = extract_youtube_channel_feed_url(raw_author_uri)
                enrichment_status = "not_needed"
            else:
                title_hash = normalize_title_hash(title)
                content_hash = make_content_hash(body_text) if len(body_text) >= 120 else ""

                if (
                    item_id in seen.items
                    or canonical in seen_urls
                    or title_hash in seen_title_hashes
                    or (content_hash and content_hash in seen_content_hashes)
                ):
                    summary.filtered_count += 1
                    continue

                seen_urls.add(canonical)
                seen_title_hashes.add(title_hash)
                if content_hash:
                    seen_content_hashes.add(content_hash)
                domain = extract_source_key(canonical)
                discovered_feed_url = ""
                enrichment_status = (
                    "feed_sufficient"
                    if len(body_text) >= SHORT_BODY_ENRICH_THRESHOLD
                    else "not_needed"
                )

            excerpt = body_text[:MAX_STAGE1_EXCERPT_CHARS]
            candidate = CandidateItem(
                item_id=item_id,
                feed_id=feed.id,
                feed_name=feed.name,
                title=title,
                url=raw_url,
                canonical_url=canonical,
                domain=domain,
                published_at=pub_dt.isoformat() if pub_dt else None,
                excerpt=excerpt,
                body=body_text,
                title_hash=title_hash,
                content_hash=content_hash,
                enrichment_status=enrichment_status,
                discovered_feed_url=discovered_feed_url,
            )
            candidates.append(candidate)
            summary.new_count += 1

            if len(candidates) >= config.max_items_per_run:
                break

        summaries.append(summary)
        if len(candidates) >= config.max_items_per_run:
            break

    return candidates, summaries


class _PlanBHTMLParser(HTMLParser):
    """Extract og:url, canonical link, alternate feed links, external anchors, and titles from HTML."""

    _SKIP_TAGS = frozenset({"script", "style", "noscript", "template"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self._title_parts: list[str] = []
        self.og_title: str = ""
        self.og_urls: list[str] = []
        self.canonical_urls: list[str] = []
        self.feed_urls: list[str] = []
        self.anchor_urls: list[str] = []
        self.description_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return

        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if t == "title":
            self._in_title = True
        elif t == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "")
            if not content:
                return
            if key in ("og:url", "twitter:url"):
                self.og_urls.append(content)
            elif key in ("og:title", "twitter:title") and not self.og_title:
                self.og_title = content
            elif key in ("og:description", "twitter:description", "description"):
                for match in _PLAIN_HTTPS_URL_RE.findall(content):
                    self.description_urls.append(match.rstrip(".,;:!?"))
        elif t == "link":
            rel_tokens = {tok.lower() for tok in attr_map.get("rel", "").split()}
            href = attr_map.get("href", "")
            link_type = attr_map.get("type", "").split(";", 1)[0].strip().lower()
            if "canonical" in rel_tokens and href:
                self.canonical_urls.append(href)
            if "alternate" in rel_tokens and href and link_type in _FEED_MIME_TYPES:
                self.feed_urls.append(href)
        elif t == "a":
            href = attr_map.get("href", "")
            if href:
                self.anchor_urls.append(href)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and self._in_title:
            self._title_parts.append(data)

    @property
    def title_text(self) -> str:
        return "".join(self._title_parts).strip()


def _validate_fast_lane_ssrf(url: str, *, use_live_dns: bool) -> str:
    """Validate URL against SSRF rules (live DNS in production; deterministic IP/host checks in offline tests)."""
    if use_live_dns:
        return validate_public_https_url(url)
    return validate_public_https_url(url, resolver=lambda _host: ["93.184.216.34"])


def _parse_plan_b_html(raw_html: str) -> _PlanBHTMLParser:
    parser = _PlanBHTMLParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:  # noqa: BLE001
        pass
    return parser


def _extract_html_title(raw_html: str) -> str:
    """Extract `<title>` text safely while ignoring `<script>`, `<noscript>`, and `<template>`."""
    if not raw_html:
        return ""
    parser = _parse_plan_b_html(raw_html)
    return sanitize_single_line(parser.title_text, max_chars=240)


def extract_discovered_feed_url(
    raw_html: str,
    page_url: str,
    *,
    parser: _PlanBHTMLParser | None = None,
) -> str:
    """Passively extract and SSRF-validate `<link rel="alternate">` feed URLs (0 HTTP/DNS calls)."""
    active_parser = parser or _parse_plan_b_html(raw_html)
    for href in active_parser.feed_urls:
        resolved = urljoin(page_url, href.strip())
        if not resolved.lower().startswith("https://"):
            continue
        try:
            _validate_fast_lane_ssrf(resolved, use_live_dns=False)
        except SSRFError:
            continue
        return canonicalize_url(resolved)
    return ""


def detect_content_wall(body_text: str, *, page_title: str = "") -> str | None:
    """Detect paywall truncation banners or thin interstitial/JS/CAPTCHA walls without scanning scripts."""
    lowered_body = body_text.lower()
    if any(pat in lowered_body for pat in _PAYWALL_TRUNCATION_PATTERNS):
        return "Target URL is gated by a login or paywall truncation banner"

    lowered_title = page_title.strip().lower()
    if lowered_title:
        if lowered_title in _WALL_TITLES or any(pat in lowered_title for pat in _BOT_WALL_PATTERNS):
            return "Target URL is gated by a bot-wall, CAPTCHA, or interstitial title"
        if any(pat in lowered_title for pat in _JS_OR_LOGIN_STUB_PATTERNS):
            return "Target URL is gated by a login or JS wall"

    char_count = len(body_text)
    word_count = len(body_text.split())
    is_thin = char_count < _INTERSTITIAL_THIN_CHARS or word_count < _INTERSTITIAL_THIN_WORDS
    if is_thin:
        if any(pat in lowered_body for pat in _BOT_WALL_PATTERNS):
            return "Target URL is gated by a bot-wall or CAPTCHA"
        if any(pat in lowered_body for pat in _JS_OR_LOGIN_STUB_PATTERNS):
            return "Target URL is gated by a login or JS wall"

    return None


def check_content_sufficiency(
    body_text: str,
    raw_html: str = "",
    *,
    page_title: str = "",
) -> tuple[bool, str]:
    """Enforce the fail-closed content-sufficiency gate (`>= 600` chars AND `>= 100` words, no walls)."""
    resolved_title = page_title or (_extract_html_title(raw_html) if raw_html else "")
    wall_reason = detect_content_wall(body_text, page_title=resolved_title)
    if wall_reason:
        return False, wall_reason

    char_count = len(body_text)
    word_count = len(body_text.split())
    if char_count < MIN_FAST_LANE_CHARS or word_count < MIN_FAST_LANE_WORDS:
        return (
            False,
            f"Extracted text below content-sufficiency gate "
            f"({char_count}/{MIN_FAST_LANE_CHARS} chars, {word_count}/{MIN_FAST_LANE_WORDS} words)",
        )
    return True, ""


def _parse_html_metadata(
    raw_html: str,
    current_url: str,
    visited: set[str],
    *,
    use_live_dns: bool,
) -> tuple[str, str, list[str], str]:
    """Extract clean page title, raw `<title>`, SSRF-validated Plan B URLs, and passive feed URL."""
    parser = _parse_plan_b_html(raw_html)

    raw_title = sanitize_single_line(parser.title_text, max_chars=240)
    og_title = sanitize_single_line(parser.og_title, max_chars=240)
    if raw_title and raw_title.lower() not in _GENERIC_STUB_TITLES:
        title = raw_title
    elif og_title and og_title.lower() not in _GENERIC_STUB_TITLES:
        title = og_title
    elif raw_title:
        title = raw_title
    else:
        title = extract_domain(current_url)

    ordered_raw = [
        *parser.og_urls,
        *parser.canonical_urls,
        *parser.anchor_urls,
        *parser.description_urls,
    ]
    candidates: list[str] = []
    for href in ordered_raw:
        resolved = urljoin(current_url, href.strip())
        if not resolved.lower().startswith("https://"):
            continue
        try:
            _validate_fast_lane_ssrf(resolved, use_live_dns=use_live_dns)
        except SSRFError:
            continue
        canon = canonicalize_url(resolved)
        if canon in visited or canon in candidates:
            continue
        if extract_domain(canon) in _X_INTERNAL_DOMAINS:
            continue
        candidates.append(canon)

    discovered_feed = extract_discovered_feed_url(raw_html, current_url, parser=parser)
    return title, raw_title, candidates, discovered_feed


def _github_blob_to_raw_url(url: str) -> tuple[str, str] | None:
    """Convert `https://github.com/<owner>/<repo>/blob/<ref>/<path>` into a raw URL and fallback title."""
    parsed = urlparse(url.strip())
    if extract_domain(url) != "github.com":
        return None
    parts = [p for p in (parsed.path or "").split("/") if p]
    if len(parts) < 5 or parts[2] != "blob":
        return None
    owner, repo = parts[0], parts[1]
    if owner.lower() in _GITHUB_RESERVED_PREFIXES:
        return None
    ref_and_path = "/".join(parts[3:])
    file_path = "/".join(parts[4:])
    if Path(file_path.lower()).suffix in _BINARY_EXTENSIONS:
        return None
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref_and_path}"
    fallback_title = f"{owner}/{repo}/{file_path}"
    return raw_url, fallback_title


def _extract_markdown_h1(text: str) -> str:
    """Return the first Markdown `# H1` heading outside fenced code blocks, if present."""
    in_fence = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = re.match(r"^#\s+(.+?)\s*#*$", stripped)
        if m:
            heading = sanitize_single_line(m.group(1), max_chars=240)
            if heading:
                return heading
    return ""


def _try_fetch_github_blob_raw(
    canonical_url: str,
    *,
    getter: Callable[[str], tuple[str, bytes]],
    use_live_dns: bool,
) -> tuple[str, str] | None:
    """Fetch clean raw text for a GitHub `blob/` URL (SSRF-checked, rejecting NUL-byte binaries)."""
    blob_info = _github_blob_to_raw_url(canonical_url)
    if blob_info is None:
        return None
    raw_url, fallback_title = blob_info
    _validate_fast_lane_ssrf(raw_url, use_live_dns=use_live_dns)
    try:
        final_raw_u, raw_bytes = getter(raw_url)
        _validate_fast_lane_ssrf(final_raw_u, use_live_dns=use_live_dns)
    except SSRFError:
        raise
    except Exception:  # noqa: BLE001
        return None

    if b"\x00" in raw_bytes:
        return None
    decoded = raw_bytes.decode("utf-8", errors="replace")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", decoded).strip()
    if len(cleaned) > MAX_STAGE2_BODY_CHARS:
        cleaned = cleaned[: MAX_STAGE2_BODY_CHARS - 3].rstrip() + "..."
    use_h1 = Path(fallback_title.lower()).suffix in _MARKDOWN_DOC_EXTENSIONS
    title = (_extract_markdown_h1(cleaned) if use_h1 else "") or fallback_title
    return title, cleaned


def fetch_youtube_oembed_metadata(
    canonical_video_url: str,
    *,
    getter: Callable[[str], tuple[str, bytes]],
    use_live_dns: bool,
) -> tuple[str, str, str, int]:
    """Best-effort metadata-only query to `www.youtube.com/oembed`.

    Returns `(title, channel_source_key, discovered_feed_url, http_status)`.
    Never fails closed on HTTP 401/403/404/429/5xx or malformed JSON; propagates `SSRFError`.
    """
    oembed_url = (
        f"https://www.youtube.com/oembed?{urlencode({'url': canonical_video_url, 'format': 'json'})}"
    )
    _validate_fast_lane_ssrf(oembed_url, use_live_dns=use_live_dns)
    try:
        final_u, raw_b = getter(oembed_url)
        _validate_fast_lane_ssrf(final_u, use_live_dns=use_live_dns)
    except SSRFError:
        raise
    except urllib.error.HTTPError as exc:
        return "", "", "", int(exc.code)
    except Exception:  # noqa: BLE001
        return "", "", "", 0

    try:
        payload = json.loads(raw_b.decode("utf-8", errors="replace"))
    except ValueError:
        return "", "", "", 200
    if not isinstance(payload, dict):
        return "", "", "", 200

    title = sanitize_single_line(str(payload.get("title") or ""), max_chars=240)
    channel_key = ""
    discovered_feed = ""
    author_url = str(payload.get("author_url") or "").strip()
    if author_url:
        parsed_author = urlparse(author_url)
        author_host = (parsed_author.hostname or "").lower().rstrip(".")
        try:
            author_port = parsed_author.port
        except ValueError:
            author_port = -1
        if (
            parsed_author.scheme.lower() == "https"
            and author_port in (None, 443)
            and author_host in ("youtube.com", "www.youtube.com")
        ):
            cand_key = extract_source_key(author_url)
            if _is_scoped_youtube_source_key(cand_key):
                channel_key = cand_key
                discovered_feed = extract_youtube_channel_feed_url(author_url)
    return title, channel_key, discovered_feed, 200


def _make_fast_lane_item(
    *,
    original_url: str,
    canonical_url: str,
    title: str,
    body_text: str,
    discovered_feed_url: str = "",
) -> CandidateItem:
    source_key = extract_source_key(canonical_url) or extract_domain(canonical_url)
    return CandidateItem(
        item_id=make_item_id(canonical_url),
        feed_id="fast-lane",
        feed_name="Manual Fast-Lane",
        title=title or source_key,
        url=original_url,
        canonical_url=canonical_url,
        domain=source_key,
        published_at=datetime.now(UTC).isoformat(),
        excerpt=body_text[:MAX_STAGE1_EXCERPT_CHARS],
        body=body_text,
        title_hash=normalize_title_hash(title or source_key),
        content_hash=make_content_hash(body_text),
        enrichment_status="enriched",
        discovered_feed_url=discovered_feed_url,
    )


def _make_youtube_fast_lane_item(
    *,
    original_url: str,
    canonical_url: str,
    title: str = "",
    channel_key: str = "",
    discovered_feed_url: str = "",
) -> CandidateItem:
    yt_id = extract_youtube_video_id(canonical_url) or ""
    resolved_title = sanitize_single_line(title, max_chars=240) or f"YouTube Video ({yt_id})"
    resolved_domain = channel_key if _is_scoped_youtube_source_key(channel_key) else "youtube.com"
    return CandidateItem(
        item_id=make_item_id(canonical_url),
        feed_id="fast-lane",
        feed_name="Manual Fast-Lane",
        title=resolved_title,
        url=original_url,
        canonical_url=canonical_url,
        domain=resolved_domain,
        published_at=datetime.now(UTC).isoformat(),
        excerpt="",
        body="",
        title_hash="",
        content_hash="",
        enrichment_status="not_needed",
        discovered_feed_url=discovered_feed_url,
    )


def build_fast_lane_candidate(
    url: str,
    *,
    config: PipelineConfig,
    http_get: Callable[[str], tuple[str, bytes]] | None = None,
) -> CandidateItem:
    """Create a validated CandidateItem from an owner-supplied URL with SSRF-safe Plan B resolution.

    Plan B resolution sequence for thin/stub pages:
    1. For YouTube URLs (including shortener redirects), bypass watch-page HTML GETs, fail closed
       pre-LLM on non-video YouTube paths (`music.youtube.com`, playlists, channels), and fetch
       best-effort metadata via `www.youtube.com/oembed`.
    2. For GitHub `blob/` URLs, attempt clean raw text via `raw.githubusercontent.com` first
       (preserving the `github.com` canonical URL and falling back to HTML only on fetch/binary error).
    3. Follow SSRF-validated `og:url`, `<link rel="canonical">`, or external article links.
    4. For `x.com` / `twitter.com` status URLs (including redirects), query
       `publish.twitter.com/oembed` and follow any embedded external blog links or extract full
       oEmbed text.
    5. Enforce the fail-closed content-sufficiency gate (`>= 600` chars AND `>= 100` words,
       no login/paywall/CAPTCHA/JS wall) before any LLM call, raising `FetchIncompleteError`.
    """
    use_live_dns = http_get is None
    initial_canonical = canonicalize_url(url)
    _validate_fast_lane_ssrf(initial_canonical, use_live_dns=use_live_dns)

    getter = http_get or (
        lambda u: safe_http_get(
            u,
            user_agent=config.user_agent,
            max_bytes=MAX_HTTP_BYTES,
            stop_on_youtube_redirect=True,
        )
    )

    # Fast path for direct YouTube URLs: never scrape watch-page HTML from datacenter IPs.
    if is_youtube_host(initial_canonical):
        if extract_youtube_video_id(initial_canonical) is None:
            raise FetchIncompleteError(
                f"FETCH_INCOMPLETE: Unsupported non-video YouTube URL (url={initial_canonical})",
                url=url,
                canonical_url=initial_canonical,
                title=extract_domain(initial_canonical),
                reason="Unsupported non-video YouTube URL (only public 11-char video URLs are supported)",
            )
        yt_title, yt_channel_key, yt_feed_url, _ = fetch_youtube_oembed_metadata(
            initial_canonical, getter=getter, use_live_dns=use_live_dns
        )
        return _make_youtube_fast_lane_item(
            original_url=url,
            canonical_url=initial_canonical,
            title=yt_title,
            channel_key=yt_channel_key,
            discovered_feed_url=yt_feed_url,
        )

    def _safe_fetch(target_url: str) -> tuple[str, str]:
        _validate_fast_lane_ssrf(target_url, use_live_dns=use_live_dns)
        final_u, raw_b = getter(target_url)
        _validate_fast_lane_ssrf(final_u, use_live_dns=use_live_dns)
        return canonicalize_url(final_u), raw_b.decode("utf-8", errors="replace")

    visited: set[str] = {initial_canonical}
    resolved_initial_canonical = initial_canonical
    best_canonical = initial_canonical
    best_title = extract_domain(initial_canonical)
    best_body = ""
    last_reason = "Empty response"
    initial_item: CandidateItem | None = None
    plan_b_urls: list[str] = []

    # Fast path for GitHub blob URLs (keeps canonical_url on github.com).
    # If the raw file fetched cleanly as valid UTF-8, treat it as authoritative so thin files
    # fail closed instead of inheriting GitHub HTML chrome.
    raw_blob = _try_fetch_github_blob_raw(
        initial_canonical, getter=getter, use_live_dns=use_live_dns
    )
    if raw_blob is not None:
        blob_title, blob_body = raw_blob
        blob_ok, blob_reason = check_content_sufficiency(blob_body)
        if blob_ok:
            return _make_fast_lane_item(
                original_url=url,
                canonical_url=initial_canonical,
                title=blob_title,
                body_text=blob_body,
            )
        best_title = blob_title
        best_body = blob_body
        last_reason = blob_reason
    else:
        try:
            final_canonical, decoded = _safe_fetch(initial_canonical)
            resolved_initial_canonical = final_canonical
            visited.add(final_canonical)
            if is_youtube_host(final_canonical):
                if extract_youtube_video_id(final_canonical) is None:
                    raise FetchIncompleteError(
                        f"FETCH_INCOMPLETE: Redirected to unsupported non-video YouTube URL (url={final_canonical})",
                        url=url,
                        canonical_url=final_canonical,
                        title=extract_domain(final_canonical),
                        reason="Redirected to unsupported non-video YouTube URL",
                    )
                yt_title, yt_channel_key, yt_feed_url, _ = fetch_youtube_oembed_metadata(
                    final_canonical, getter=getter, use_live_dns=use_live_dns
                )
                return _make_youtube_fast_lane_item(
                    original_url=url,
                    canonical_url=final_canonical,
                    title=yt_title,
                    channel_key=yt_channel_key,
                    discovered_feed_url=yt_feed_url,
                )
            title, raw_title, plan_b_urls, discovered_feed = _parse_html_metadata(
                decoded, final_canonical, visited, use_live_dns=use_live_dns
            )
            body_text = html_to_plain_text(decoded, max_chars=MAX_STAGE2_BODY_CHARS)
            best_canonical = final_canonical
            best_title = title
            best_body = body_text
            is_ok, last_reason = check_content_sufficiency(body_text, decoded, page_title=raw_title)
            if is_ok:
                initial_item = _make_fast_lane_item(
                    original_url=url,
                    canonical_url=final_canonical,
                    title=title,
                    body_text=body_text,
                    discovered_feed_url=discovered_feed,
                )
                # Return immediately unless this is an X/Twitter status page with an embedded external article link
                if not (extract_domain(final_canonical) in _X_STATUS_DOMAINS and plan_b_urls):
                    return initial_item
        except (SSRFError, FetchIncompleteError):
            raise
        except Exception as exc:  # noqa: BLE001
            last_reason = f"Initial HTTP fetch failed: {redact_secrets(str(exc))[:160]}"

    # Plan B Step 1: follow og:url, <link rel="canonical">, or external article links
    extra_fetches = 0

    def _try_plan_b_target(target_url: str) -> CandidateItem | None:
        nonlocal extra_fetches, best_canonical, best_title, best_body, last_reason
        if extra_fetches >= MAX_PLAN_B_FETCHES:
            return None
        visited.add(target_url)

        if is_youtube_host(target_url):
            if extract_youtube_video_id(target_url) is None:
                last_reason = "Skipped unsupported non-video YouTube Plan B link"
                return None
            extra_fetches += 1
            try:
                yt_title, yt_channel_key, yt_feed_url, oembed_status = (
                    fetch_youtube_oembed_metadata(
                        target_url, getter=getter, use_live_dns=use_live_dns
                    )
                )
            except SSRFError:
                return None
            if oembed_status == 404:
                last_reason = "YouTube Plan B target returned oEmbed HTTP 404 (unavailable video)"
                return None
            return _make_youtube_fast_lane_item(
                original_url=url,
                canonical_url=target_url,
                title=yt_title,
                channel_key=yt_channel_key,
                discovered_feed_url=yt_feed_url,
            )

        if _github_blob_to_raw_url(target_url) is not None:
            extra_fetches += 1
            cand_blob = _try_fetch_github_blob_raw(
                target_url, getter=getter, use_live_dns=use_live_dns
            )
            if cand_blob is not None:
                blob_title, blob_body = cand_blob
                blob_ok, blob_reason = check_content_sufficiency(blob_body)
                if blob_ok:
                    return _make_fast_lane_item(
                        original_url=url,
                        canonical_url=target_url,
                        title=blob_title,
                        body_text=blob_body,
                    )
                if len(blob_body) > len(best_body):
                    best_canonical = target_url
                    best_title = blob_title
                    best_body = blob_body
                last_reason = blob_reason
                return None
            if extra_fetches >= MAX_PLAN_B_FETCHES:
                return None

        extra_fetches += 1
        try:
            cand_final, cand_html = _safe_fetch(target_url)
        except Exception:  # noqa: BLE001
            return None
        visited.add(cand_final)
        if is_youtube_host(cand_final):
            if extract_youtube_video_id(cand_final) is None:
                last_reason = "Skipped Plan B redirect to unsupported non-video YouTube URL"
                return None
            yt_title, yt_channel_key, yt_feed_url, oembed_status = "", "", "", 0
            if extra_fetches < MAX_PLAN_B_FETCHES:
                extra_fetches += 1
                try:
                    yt_title, yt_channel_key, yt_feed_url, oembed_status = (
                        fetch_youtube_oembed_metadata(
                            cand_final, getter=getter, use_live_dns=use_live_dns
                        )
                    )
                except SSRFError:
                    return None
                if oembed_status == 404:
                    last_reason = (
                        "YouTube Plan B redirect target returned oEmbed HTTP 404 (unavailable video)"
                    )
                    return None
            return _make_youtube_fast_lane_item(
                original_url=url,
                canonical_url=cand_final,
                title=yt_title,
                channel_key=yt_channel_key,
                discovered_feed_url=yt_feed_url,
            )
        cand_title, cand_raw_title, _, cand_feed = _parse_html_metadata(
            cand_html, cand_final, visited, use_live_dns=use_live_dns
        )
        cand_body = html_to_plain_text(cand_html, max_chars=MAX_STAGE2_BODY_CHARS)
        cand_ok, cand_reason = check_content_sufficiency(
            cand_body, cand_html, page_title=cand_raw_title
        )
        if cand_ok:
            return _make_fast_lane_item(
                original_url=url,
                canonical_url=cand_final,
                title=cand_title,
                body_text=cand_body,
                discovered_feed_url=cand_feed,
            )
        if len(cand_body) > len(best_body):
            best_canonical = cand_final
            best_title = cand_title
            best_body = cand_body
        last_reason = cand_reason
        return None

    for cand_url in plan_b_urls:
        if extra_fetches >= MAX_PLAN_B_FETCHES:
            break
        resolved_item = _try_plan_b_target(cand_url)
        if resolved_item is not None:
            return resolved_item

    # Plan B Step 2: publish.twitter.com/oembed fallback for x.com / twitter.com status URLs
    x_status_url = ""
    for candidate_x in (best_canonical, resolved_initial_canonical, initial_canonical):
        if extract_domain(candidate_x) in _X_STATUS_DOMAINS:
            x_status_url = candidate_x
            break

    if x_status_url and extra_fetches < MAX_PLAN_B_FETCHES:
        extra_fetches += 1
        oembed_candidates = [
            f"https://publish.twitter.com/oembed?{urlencode({'url': x_status_url, 'omit_script': 'true'})}",
            f"https://publish.twitter.com/oembed?{urlencode({'url': x_status_url})}",
            f"https://publish.twitter.com/oembed?url={x_status_url}",
        ]
        oembed_raw: str | None = None
        for oembed_url in oembed_candidates:
            try:
                _, oembed_raw = _safe_fetch(oembed_url)
                break
            except KeyError:
                continue
            except Exception:  # noqa: BLE001
                break

        if oembed_raw:
            try:
                oembed_payload = json.loads(oembed_raw)
            except ValueError:
                oembed_payload = {}
            if isinstance(oembed_payload, dict):
                oembed_html = str(oembed_payload.get("html") or "")
                author_name = sanitize_single_line(
                    str(oembed_payload.get("author_name") or ""), max_chars=80
                )
                _, _, oembed_links, _ = _parse_html_metadata(
                    oembed_html, x_status_url, visited, use_live_dns=use_live_dns
                )
                for olink in oembed_links:
                    if extra_fetches >= MAX_PLAN_B_FETCHES:
                        break
                    resolved_item = _try_plan_b_target(olink)
                    if resolved_item is not None:
                        return resolved_item

                oembed_body = html_to_plain_text(oembed_html, max_chars=MAX_STAGE2_BODY_CHARS)
                oembed_ok, oembed_reason = check_content_sufficiency(oembed_body, oembed_html)
                if oembed_ok:
                    oembed_title = (
                        sanitize_single_line(
                            f"{author_name} on X: {oembed_body[:100]}", max_chars=240
                        )
                        if author_name
                        else best_title
                    )
                    return _make_fast_lane_item(
                        original_url=url,
                        canonical_url=x_status_url,
                        title=oembed_title,
                        body_text=oembed_body,
                    )
                if len(oembed_body) > len(best_body):
                    best_body = oembed_body
                    if author_name and best_title.lower() in _GENERIC_STUB_TITLES:
                        best_title = sanitize_single_line(f"{author_name} on X", max_chars=240)
                last_reason = oembed_reason

    if initial_item is not None:
        return initial_item

    word_count = len(best_body.split())
    raise FetchIncompleteError(
        f"FETCH_INCOMPLETE: {last_reason} "
        f"(url={best_canonical}, body_chars={len(best_body)}, words={word_count})",
        url=url,
        canonical_url=best_canonical,
        title=best_title,
        body_chars=len(best_body),
        word_count=word_count,
        reason=last_reason,
    )


def enrich_survivor_body(
    item: CandidateItem,
    *,
    config: PipelineConfig,
    http_get: Callable[[str], tuple[str, bytes]] | None = None,
) -> CandidateItem:
    """Deterministically fetch readable target-page text ONLY for short-body Stage 1 survivors.

    Short-circuits YouTube video URLs without GETting watch-page HTML (querying metadata-only
    `www.youtube.com/oembed` only when channel `domain` is unscoped), fails closed
    (`enrichment_status='fetch_blocked'`) on SSRF error, HTTP block, paywall, JS wall, or
    CAPTCHA, and passively captures `<link rel="alternate">` RSS/Atom feed URLs.
    """
    use_live_dns = http_get is None
    getter = http_get or (
        lambda u: safe_http_get(
            u,
            user_agent=config.user_agent,
            max_bytes=MAX_HTTP_BYTES,
            stop_on_youtube_redirect=True,
        )
    )

    if is_youtube_host(item.canonical_url):
        if extract_youtube_video_id(item.canonical_url) is None:
            return item.model_copy(update={"enrichment_status": "fetch_blocked"})
        yt_canon = canonicalize_url(item.canonical_url)
        if _is_scoped_youtube_source_key(item.domain):
            return item.model_copy(
                update={"canonical_url": yt_canon, "enrichment_status": "not_needed"}
            )
        try:
            yt_title, yt_channel_key, yt_feed_url, _ = fetch_youtube_oembed_metadata(
                yt_canon, getter=getter, use_live_dns=use_live_dns
            )
        except SSRFError:
            return item.model_copy(update={"enrichment_status": "fetch_blocked"})
        updates: dict[str, object] = {
            "canonical_url": yt_canon,
            "enrichment_status": "not_needed",
        }
        if yt_channel_key:
            updates["domain"] = yt_channel_key
        if yt_feed_url and not item.discovered_feed_url:
            updates["discovered_feed_url"] = yt_feed_url
        if yt_title and not item.title.strip():
            updates["title"] = yt_title
        return item.model_copy(update=updates)

    if len(item.body) >= SHORT_BODY_ENRICH_THRESHOLD:
        return item.model_copy(update={"enrichment_status": "feed_sufficient"})

    try:
        raw_blob = _try_fetch_github_blob_raw(
            item.canonical_url, getter=getter, use_live_dns=use_live_dns
        )
        if raw_blob is not None:
            _, blob_body = raw_blob
            if len(blob_body) >= 120 and detect_content_wall(blob_body) is None:
                return item.model_copy(
                    update={
                        "body": blob_body,
                        "content_hash": make_content_hash(blob_body),
                        "enrichment_status": "enriched",
                    }
                )
            return item.model_copy(update={"enrichment_status": "fetch_blocked"})

        final_url, raw_bytes = getter(item.canonical_url)
        if final_url and is_youtube_host(final_url):
            yt_canon = canonicalize_url(final_url)
            if extract_youtube_video_id(yt_canon) is None:
                return item.model_copy(update={"enrichment_status": "fetch_blocked"})
            yt_title, yt_channel_key, yt_feed_url, _ = fetch_youtube_oembed_metadata(
                yt_canon, getter=getter, use_live_dns=use_live_dns
            )
            yt_updates: dict[str, object] = {
                "canonical_url": yt_canon,
                "enrichment_status": "not_needed",
            }
            if yt_channel_key:
                yt_updates["domain"] = yt_channel_key
            if yt_feed_url and not item.discovered_feed_url:
                yt_updates["discovered_feed_url"] = yt_feed_url
            if yt_title and not item.title.strip():
                yt_updates["title"] = yt_title
            return item.model_copy(update=yt_updates)

        decoded = raw_bytes.decode("utf-8", errors="replace")
        parser = _parse_plan_b_html(decoded)
        page_title = sanitize_single_line(parser.title_text, max_chars=240)
        extracted = html_to_plain_text(decoded, max_chars=MAX_STAGE2_BODY_CHARS)
        if detect_content_wall(extracted, page_title=page_title) is not None:
            return item.model_copy(update={"enrichment_status": "fetch_blocked"})
        if len(extracted) < 120:
            return item.model_copy(update={"enrichment_status": "fetch_blocked"})
        discovered_feed = extract_discovered_feed_url(
            decoded, final_url or item.canonical_url, parser=parser
        )
        return item.model_copy(
            update={
                "body": extracted,
                "content_hash": make_content_hash(extracted),
                "enrichment_status": "enriched",
                "discovered_feed_url": discovered_feed or item.discovered_feed_url,
            }
        )
    except Exception:  # noqa: BLE001
        return item.model_copy(update={"enrichment_status": "fetch_blocked"})
