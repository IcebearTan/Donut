"""External structured source adapters (arXiv + RSS/Atom) with strict SSRF protection."""
from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

ADAPTER_TYPES = ("arxiv", "rss")
ARXIV_API_URL = "https://export.arxiv.org/api/query"
HTTP_TIMEOUT_SECONDS = 12
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB hard cap for 4 GB cloud host
MAX_REDIRECTS = 3
MAX_SUMMARY_CHARS = 600
USER_AGENT = "DonutPortal-SourceFetcher/1.0 (+https://icebear-yearning.fun)"

_ARXIV_ID_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([A-Za-z0-9.\-/]+?)(?:v\d+)?(?:\.pdf)?$", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


class SourceFetchError(RuntimeError):
    """Raised when a source URL is unsafe, unreachable, or unparseable."""


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate an external URL against SSRF (scheme, credentials, private/loopback IPs)."""
    clean = (url or "").strip()
    if not clean or len(clean) > 1000:
        raise SourceFetchError("信源 URL 不能为空且长度不能超过 1000 字符")
    parsed = urllib.parse.urlsplit(clean)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise SourceFetchError("仅支持 http / https 协议的外部信源链接")
    if parsed.username or parsed.password:
        raise SourceFetchError("信源 URL 不允许携带内嵌账号密码")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise SourceFetchError("禁止访问本机或内网域名")
    try:
        port = parsed.port
    except ValueError as exc:
        raise SourceFetchError("信源 URL 端口格式无效") from exc
    if port is not None and (port < 1 or port > 65535):
        raise SourceFetchError("信源 URL 端口超出范围")

    # Fast literal-IP check before DNS
    try:
        ipaddress.ip_address(host)
        if _is_forbidden_ip(host):
            raise SourceFetchError("禁止访问私有、回环或链路本地 IP 地址")
        return clean
    except ValueError:
        pass

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except OSError as exc:
            raise SourceFetchError(f"无法解析信源域名：{host}") from exc
        if not infos:
            raise SourceFetchError(f"信源域名未返回可用地址：{host}")
        for info in infos:
            sockaddr = info[4]
            if not sockaddr or _is_forbidden_ip(str(sockaddr[0])):
                raise SourceFetchError(f"信源域名 {host} 解析到受限内网地址，已拦截")
    return clean


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self) -> None:
        self._hops = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._hops += 1
        if self._hops > MAX_REDIRECTS:
            raise SourceFetchError("信源重定向次数过多")
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_public_url(resolved, resolve_dns=True)
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def safe_http_get(url: str) -> bytes:
    """Fetch an external URL safely with SSRF checks, timeout, and 2 MB body cap."""
    safe_url = validate_public_url(url, resolve_dns=True)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(
        safe_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
        },
        method="GET",
    )
    try:
        with opener.open(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
            final_url = resp.geturl()
            if final_url and final_url != safe_url:
                validate_public_url(final_url, resolve_dns=True)
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = resp.read(65536)
                if not buf:
                    break
                total += len(buf)
                if total > MAX_RESPONSE_BYTES:
                    raise SourceFetchError("信源响应超过 2 MB 大小限制")
                chunks.append(buf)
            return b"".join(chunks)
    except SourceFetchError:
        raise
    except urllib.error.HTTPError as exc:
        raise SourceFetchError(f"信源返回 HTTP {exc.code}") from exc
    except Exception as exc:
        raise SourceFetchError(f"抓取信源失败：{exc}") from exc


def _clean_text(raw: str, max_len: int = MAX_SUMMARY_CHARS) -> str:
    if not raw:
        return ""
    stripped = _HTML_TAG_RE.sub(" ", raw)
    unescaped = html.unescape(stripped)
    collapsed = _WS_RE.sub(" ", unescaped).strip()
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max(1, max_len - 1)].rstrip() + "…"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, names: tuple[str, ...]) -> str:
    for child in elem:
        if _local_name(child.tag) in names:
            text = "".join(child.itertext()).strip()
            if text:
                return text
    return ""


def _parse_xml_root(xml_bytes: bytes) -> ET.Element:
    if not xml_bytes or not xml_bytes.strip():
        raise SourceFetchError("信源返回内容为空")
    try:
        return ET.fromstring(xml_bytes)
    except ET.ParseError:
        try:
            text = xml_bytes.decode("utf-8", errors="replace").lstrip("\ufeff")
            return ET.fromstring(text.encode("utf-8"))
        except ET.ParseError as exc:
            raise SourceFetchError(f"XML/Feed 格式解析失败：{exc}") from exc


def build_arxiv_query_url(config: dict[str, Any], limit: int = 15) -> str:
    """Build official export.arxiv.org Atom API query URL from structured config."""
    raw_query = str(config.get("raw_query") or "").strip()
    if raw_query:
        search_query = raw_query
    else:
        parts: list[str] = []
        cats = [str(c).strip() for c in (config.get("categories") or []) if str(c).strip()]
        kws = [str(k).strip() for k in (config.get("keywords") or []) if str(k).strip()]
        if cats:
            cat_expr = " OR ".join(f"cat:{c}" for c in cats[:8])
            parts.append(f"({cat_expr})" if len(cats) > 1 else cat_expr)
        if kws:
            kw_expr = " OR ".join(f'all:"{k.replace(chr(34), "")}"' for k in kws[:8])
            parts.append(f"({kw_expr})" if len(kws) > 1 else kw_expr)
        if not parts:
            raise SourceFetchError("arXiv 信源至少需要配置分类（categories）或关键词（keywords）")
        search_query = " AND ".join(parts)

    max_results = max(1, min(30, int(config.get("max_results") or limit or 15)))
    sort_by = str(config.get("sort_by") or "submittedDate").strip()
    if sort_by not in {"submittedDate", "lastUpdatedDate", "relevance"}:
        sort_by = "submittedDate"
    qs = urllib.parse.urlencode(
        {
            "search_query": search_query,
            "start": 0,
            "max_results": max_results,
            "sortBy": sort_by,
            "sortOrder": "descending",
        }
    )
    return f"{ARXIV_API_URL}?{qs}"


def parse_arxiv_xml(
    xml_bytes: bytes,
    *,
    source_id: str,
    source_name: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Parse arXiv Atom API XML into NormalizedItem dicts."""
    root = _parse_xml_root(xml_bytes)
    items: list[dict[str, Any]] = []
    for entry in root:
        if _local_name(entry.tag) != "entry":
            continue
        raw_id = _child_text(entry, ("id",))
        title = _clean_text(_child_text(entry, ("title",)), max_len=240)
        if not title:
            continue
        match = _ARXIV_ID_RE.search(raw_id)
        arxiv_core_id = match.group(1).strip() if match else ""
        if arxiv_core_id:
            fingerprint = f"arxiv:{arxiv_core_id}"
            abs_url = f"https://arxiv.org/abs/{arxiv_core_id}"
            pdf_url = f"https://arxiv.org/pdf/{arxiv_core_id}"
        else:
            digest = hashlib.sha256((raw_id or title).encode("utf-8")).hexdigest()[:24]
            fingerprint = f"arxiv:{digest}"
            abs_url = raw_id
            pdf_url = ""
        authors: list[str] = []
        for child in entry:
            if _local_name(child.tag) == "author":
                name = _child_text(child, ("name",))
                if name:
                    authors.append(_clean_text(name, max_len=60))
        published = _child_text(entry, ("published", "updated"))
        summary = _clean_text(_child_text(entry, ("summary",)), max_len=MAX_SUMMARY_CHARS)
        items.append(
            {
                "source_id": source_id,
                "source_name": source_name,
                "adapter": "arxiv",
                "fingerprint": fingerprint,
                "title": title,
                "authors": authors[:6],
                "published_at": published,
                "url": abs_url,
                "pdf_url": pdf_url,
                "summary": summary,
            }
        )
        if len(items) >= max(1, limit):
            break
    return items


def _extract_atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if _local_name(child.tag) == "link":
            href = (child.attrib.get("href") or "".join(child.itertext())).strip()
            rel = (child.attrib.get("rel") or "alternate").strip().lower()
            if href and rel == "alternate":
                return href
            if href and not fallback:
                fallback = href
    return fallback


def parse_rss_or_atom_xml(
    xml_bytes: bytes,
    *,
    source_id: str,
    source_name: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Parse RSS 2.0 / RDF / Atom 1.0 feeds into NormalizedItem dicts."""
    root = _parse_xml_root(xml_bytes)
    root_name = _local_name(root.tag)
    entries: list[ET.Element] = []
    if root_name == "feed":
        entries = [el for el in root if _local_name(el.tag) == "entry"]
    else:
        for el in root.iter():
            if _local_name(el.tag) == "item":
                entries.append(el)

    items: list[dict[str, Any]] = []
    for entry in entries:
        title = _clean_text(_child_text(entry, ("title",)), max_len=240)
        link = _extract_atom_link(entry) if root_name == "feed" else _child_text(entry, ("link",))
        guid = _child_text(entry, ("id", "guid"))
        if not title and not link:
            continue
        published = _child_text(entry, ("published", "pubdate", "updated", "date"))
        raw_summary = _child_text(entry, ("summary", "description", "encoded", "content"))
        summary = _clean_text(raw_summary, max_len=MAX_SUMMARY_CHARS)
        authors: list[str] = []
        for child in entry:
            cname = _local_name(child.tag)
            if cname == "author":
                author_name = _child_text(child, ("name",)) or "".join(child.itertext()).strip()
                if author_name:
                    authors.append(_clean_text(author_name, max_len=60))
            elif cname == "creator":
                author_name = "".join(child.itertext()).strip()
                if author_name:
                    authors.append(_clean_text(author_name, max_len=60))
        basis = (guid or link or f"{title}|{published}").strip()
        digest = hashlib.sha256(basis.encode("utf-8")).hexdigest()[:24]
        items.append(
            {
                "source_id": source_id,
                "source_name": source_name,
                "adapter": "rss",
                "fingerprint": f"rss:{digest}",
                "title": title or link,
                "authors": authors[:4],
                "published_at": published,
                "url": link,
                "pdf_url": "",
                "summary": summary,
            }
        )
        if len(items) >= max(1, limit):
            break
    return items


def fetch_adapter_items(source: dict[str, Any], *, limit: int = 10) -> list[dict[str, Any]]:
    """Fetch and normalize items for a configured source dict."""
    adapter = str(source.get("adapter") or "").strip().lower()
    source_id = str(source.get("id") or "draft").strip() or "draft"
    source_name = str(source.get("name") or source_id).strip()
    config = source.get("config") if isinstance(source.get("config"), dict) else {}
    safe_limit = max(1, min(20, int(limit or source.get("max_items_per_fetch") or 10)))

    if adapter == "arxiv":
        url = build_arxiv_query_url(config, limit=max(safe_limit, 10))
        raw = safe_http_get(url)
        return parse_arxiv_xml(raw, source_id=source_id, source_name=source_name, limit=safe_limit)
    if adapter == "rss":
        url = str(config.get("url") or "").strip()
        if not url:
            raise SourceFetchError("RSS 信源必须提供有效的订阅链接 url")
        raw = safe_http_get(url)
        return parse_rss_or_atom_xml(raw, source_id=source_id, source_name=source_name, limit=safe_limit)
    raise SourceFetchError(f"不支持的信源适配器类型：{adapter}")
