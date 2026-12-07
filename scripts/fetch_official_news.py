#!/usr/bin/env python3
"""Official Party-building media news fetcher.

Fetches latest Party-building news headlines from configured official portals
(e.g., cpc.people.com.cn, www.12371.cn, www.qstheory.cn) using Python 3.9+
standard library only, and writes a clean JSON cache for static site generation.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import gzip
import html
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import time
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request
import zlib

BEIJING_TZ = timezone(timedelta(hours=8))

DEFAULT_MAX_TOTAL_ITEMS = 6
DEFAULT_TIMEOUT_SECONDS = 12
DEFAULT_SOURCE_MAX_ITEMS = 3
MAX_RESPONSE_BYTES = 4 * 1024 * 1024  # 4 MiB safety cap
POLITE_DELAY_SECONDS = 0.25

MIN_TITLE_LEN = 10
MAX_TITLE_LEN = 80
MIN_CJK_CHARS = 5

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)

REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Cache-Control": "no-cache",
    "Connection": "close",
}

ALLOWED_DOMAINS = (
    "people.com.cn",
    "people.cn",
    "12371.cn",
    "qstheory.cn",
    "news.cn",
    "xinhuanet.com",
    "gov.cn",
)

EXCLUDED_EXACT_TITLES = {
    "更多",
    "首页",
    "分享",
    "登录",
    "注册",
    "详情",
    "全文",
    "阅读全文",
    "上一页",
    "下一页",
    "末页",
    "尾页",
    "返回顶部",
    "回到顶部",
    "视频播报",
}

EXCLUDED_TITLE_SUBSTRINGS = (
    "关于我们",
    "版权所有",
    "版权声明",
    "版权归属",
    "联系我们",
    "联系方式",
    "专题首页",
    "网站首页",
    "栏目首页",
    "网站地图",
    "隐私政策",
    "隐私声明",
    "隐私权政策",
    "免责声明",
    "法律声明",
    "服务条款",
    "用户协议",
    "ICP备",
    "icp备",
    "公网安备",
    "新闻信息服务许可证",
    "视听节目许可证",
    "网络文化经营许可证",
    "下载客户端",
    "客户端下载",
    "分享到",
    "返回顶部",
    "回到顶部",
    "视频播报",
    "违法和不良信息举报",
    "举报电话",
    "投稿须知",
    "广告服务",
    "招聘英才",
    "友情链接",
    "扫码关注",
    "微信扫一扫",
    "无障碍浏览",
    "关怀版",
    "繁体版",
    "忘记密码",
    "账号登录",
    "用户登录",
    "马上登录",
    "立即登录",
    "点击登录",
    "登录/注册",
    "登录注册",
    "免费注册",
    "点击进入",
    "查看更多",
    "进入专题",
    "人民网股份有限公司",
    "互联网新闻信息服务",
    "信息网络传播视听",
)

EXCLUDED_URL_EXTENSIONS = (
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".bmp",
    ".svg",
    ".webp",
    ".ico",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".rar",
    ".7z",
    ".mp4",
    ".mp3",
    ".avi",
    ".mov",
    ".flv",
    ".m3u8",
    ".css",
    ".js",
    ".json",
    ".xml",
    ".rss",
    ".apk",
    ".exe",
)

EXCLUDED_URL_PATH_FRAGMENTS = (
    "/login",
    "/logout",
    "/register",
    "/signin",
    "/signup",
    "/search",
    "/about",
    "/copyright",
    "/sitemap",
    "/contact",
    "/privacy",
    "/download",
    "/feedback",
    "/comment",
)

INDEX_BASENAMES = {
    "index.html",
    "index.htm",
    "index.shtml",
    "default.html",
    "default.htm",
    "default.shtml",
    "more.html",
    "more.htm",
    "more.shtml",
    "list.html",
    "list.htm",
    "list.shtml",
}

TRACKING_QUERY_KEYS = {
    "from",
    "spm",
    "share",
    "ref",
    "source",
    "v",
    "_t",
    "isappinstalled",
}

ANTI_BOT_TITLE_MARKERS = (
    "安全验证",
    "访问验证",
    "人机验证",
    "verify you are human",
    "just a moment",
    "attention required",
    "access denied",
)

COMMON_CHINESE_CHARS = frozenset(
    "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无军很情者最立代想已通并提直题党习近书记央委团闻网"
)

VOID_HTML_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

SKIP_SUBTREE_TAGS = frozenset(
    {"script", "style", "noscript", "template", "svg", "iframe", "footer"}
)

ITEM_BOUNDARY_TAGS = frozenset({"li", "tr", "article", "dd", "dt", "section"})
INLINE_BREAK_TAGS = frozenset({"br", "p", "div", "h1", "h2", "h3", "h4", "h5", "h6"})

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WHITESPACE_RE = re.compile(r"[\s\u3000\xa0]+")
LEADING_DECOR_RE = re.compile(r"^[·•▪●◆■▶▷►—\-_|｜\s]+")
TRAILING_DECOR_RE = re.compile(r"[\s|｜]+$")
TITLE_NORM_RE = re.compile(r"[^\u4e00-\u9fffa-z0-9]+")

HEADER_CHARSET_RE = re.compile(r"charset\s*=\s*[\"']?\s*([a-zA-Z0-9_\-]+)", re.IGNORECASE)
META_CHARSET_RE = re.compile(
    r"<meta[^>]+charset\s*=\s*[\"']?\s*([a-zA-Z0-9_\-]+)", re.IGNORECASE
)
HTML_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

URL_DATE_PATTERNS = (
    re.compile(r"/n\d+/(20\d{2})/(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])/"),
    re.compile(r"/(20\d{2})/(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/"),
    re.compile(r"/(20\d{2})-(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/"),
    re.compile(r"/(20\d{2})(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/"),
    re.compile(r"/(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])/"),
    re.compile(r"/t(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])_\d+"),
    re.compile(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?!\d)"),
)

FULL_TEXT_DATE_RE = re.compile(
    r"(?<!\d)(20\d{2})\s*[-/.年]\s*(0?[1-9]|1[0-2])\s*[-/.月]\s*(0?[1-9]|[12]\d|3[01])\s*日?(?!\d)"
)
MONTH_DAY_DATE_RE = re.compile(
    r"(?:^|[\s\[\(（【|·\-])(0?[1-9]|1[0-2])\s*[-/月]\s*(0?[1-9]|[12]\d|3[01])\s*日?(?:$|[\s\]\)）】|·\-])"
)

TRAILING_GLUED_DATE_RE = re.compile(
    r"[\s\[\(（【]*"
    r"(20\d{2})\s*[-/.年]\s*(0?[1-9]|1[0-2])\s*[-/.月]\s*(0?[1-9]|[12]\d|3[01])\s*日?"
    r"(?:\s*\d{1,2}:\d{2}(?::\d{2})?)?"
    r"[\s\]\)）】]*$"
)
LEADING_GLUED_DATE_RE = re.compile(
    r"^[\s\[\(（【]*"
    r"(20\d{2})\s*[-/.年]\s*(0?[1-9]|1[0-2])\s*[-/.月]\s*(0?[1-9]|[12]\d|3[01])\s*日?"
    r"(?:\s*\d{1,2}:\d{2}(?::\d{2})?)?"
    r"[\s\]\)）】:\-—·]+"
)

INDEX_BASENAME_RE = re.compile(
    r"^(?:index|default|more|list)[_\-]?\d*\.s?html?$", re.IGNORECASE
)

STRONG_ARTICLE_URL_PATTERNS = (
    re.compile(r"/n\d+/\d{4}/\d{4}/c\d+-\d+\.s?html?$", re.IGNORECASE),
    re.compile(r"/\d{4}/\d{2}/\d{2}/[A-Za-z]{4}[A-Za-z0-9_-]+\.s?html?$", re.IGNORECASE),
    re.compile(r"/\d{8}/[0-9a-f\-]{8,}/c\.s?html?$", re.IGNORECASE),
    re.compile(r"/\d{4}-\d{2}/\d{2}/c_\d+\.s?html?$", re.IGNORECASE),
    re.compile(r"/content_\d+\.s?html?$", re.IGNORECASE),
    re.compile(r"/t\d{8}_\d+\.s?html?$", re.IGNORECASE),
    re.compile(r"/c_\d+\.s?html?$", re.IGNORECASE),
    re.compile(r"/article/\d+", re.IGNORECASE),
)

MEDIUM_ARTICLE_URL_PATTERNS = (
    re.compile(r"/n\d+/", re.IGNORECASE),
    re.compile(r"/ARTI", re.IGNORECASE),
    re.compile(r"/c/", re.IGNORECASE),
    re.compile(r"/20[12]\d"),
)


@dataclass
class RawLink:
    href: str
    text: str
    title_attr: str
    before_text: str
    after_text: str
    dom_index: int


@dataclass
class ArticleCandidate:
    title: str
    url: str
    canonical_url: str
    norm_title: str
    source: str
    source_id: str
    date: str
    score: int
    dom_index: int


def now_beijing() -> datetime:
    return datetime.now(BEIJING_TZ).replace(microsecond=0)


def format_beijing_iso(dt: Optional[datetime] = None) -> str:
    return (dt or now_beijing()).replace(microsecond=0).isoformat()


def clean_whitespace(text: str) -> str:
    return WHITESPACE_RE.sub(" ", html.unescape(text)).strip()


def normalize_charset(charset: str) -> str:
    cleaned = charset.strip().lower().replace("_", "-")
    if cleaned in ("gb2312", "gbk", "gb-2312", "gb2312-80", "cp936", "x-gbk", "gb18030"):
        return "gb18030"
    if cleaned in ("utf8", "utf-8"):
        return "utf-8"
    if cleaned in ("utf-8-sig",):
        return "utf-8-sig"
    return cleaned


def extract_header_charset(content_type: Optional[str]) -> Optional[str]:
    if not content_type:
        return None
    match = HEADER_CHARSET_RE.search(content_type)
    if not match:
        return None
    return normalize_charset(match.group(1))


def extract_meta_charset(raw_bytes: bytes) -> Optional[str]:
    head = raw_bytes[:8192].decode("ascii", errors="ignore")
    match = META_CHARSET_RE.search(head)
    if not match:
        return None
    return normalize_charset(match.group(1))


def _chinese_text_score(text: str) -> int:
    common_hits = sum(1 for ch in text if ch in COMMON_CHINESE_CHARS)
    replacement_penalty = text.count("\ufffd") * 5
    return common_hits - replacement_penalty


def decode_html(raw_bytes: bytes, content_type: Optional[str] = None) -> tuple[str, str]:
    """Decode HTML bytes with smart UTF-8 / GB2312 / GBK / GB18030 detection."""
    if not raw_bytes:
        return "", "utf-8"

    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        try:
            return raw_bytes.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeDecodeError:
            pass

    meta_enc = extract_meta_charset(raw_bytes)
    header_enc = extract_header_charset(content_type)

    # Ignore legacy ISO-8859-1 defaults until real Chinese encodings are tried.
    ignored_defaults = {"iso-8859-1", "latin-1", "latin1", "ascii"}
    if meta_enc in ignored_defaults:
        meta_enc = None
    if header_enc in ignored_defaults:
        header_enc = None

    declared_is_gb = meta_enc == "gb18030" or (meta_enc is None and header_enc == "gb18030")

    utf8_strict: Optional[str] = None
    try:
        utf8_strict = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        utf8_strict = None

    gb_strict: Optional[str] = None
    if declared_is_gb or utf8_strict is None:
        try:
            gb_strict = raw_bytes.decode("gb18030", errors="strict")
        except UnicodeDecodeError:
            gb_strict = None

    # Handle pages declaring GB2312/GBK while checking for stale meta tags on UTF-8 pages.
    if declared_is_gb:
        if gb_strict is not None and utf8_strict is None:
            return gb_strict, "gb18030"
        if gb_strict is not None and utf8_strict is not None:
            if _chinese_text_score(utf8_strict) >= _chinese_text_score(gb_strict) + 3:
                return utf8_strict, "utf-8"
            return gb_strict, "gb18030"
        if utf8_strict is not None:
            return utf8_strict, "utf-8"
    else:
        if utf8_strict is not None:
            return utf8_strict, "utf-8"
        if gb_strict is not None:
            return gb_strict, "gb18030"

    # Try any other explicit encoding (e.g., big5, utf-16).
    for enc in (meta_enc, header_enc):
        if enc and enc not in ("utf-8", "gb18030"):
            try:
                return raw_bytes.decode(enc, errors="strict"), enc
            except (LookupError, UnicodeDecodeError):
                continue

    # Last-resort lenient comparison between utf-8 and gb18030.
    utf8_lenient = raw_bytes.decode("utf-8", errors="replace")
    gb_lenient = raw_bytes.decode("gb18030", errors="replace")
    if _chinese_text_score(gb_lenient) > _chinese_text_score(utf8_lenient) + 5:
        return gb_lenient, "gb18030(replace)"
    return utf8_lenient, "utf-8(replace)"


def decompress_body(raw_bytes: bytes, content_encoding: Optional[str]) -> bytes:
    enc = (content_encoding or "").lower()
    if "gzip" in enc or raw_bytes[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw_bytes)
        except OSError:
            return raw_bytes
    if "deflate" in enc:
        try:
            return zlib.decompress(raw_bytes)
        except zlib.error:
            try:
                return zlib.decompress(raw_bytes, -zlib.MAX_WBITS)
            except zlib.error:
                return raw_bytes
    return raw_bytes


def is_antibot_page(html_text: str) -> bool:
    head = html_text[:4096]
    match = HTML_TITLE_RE.search(head)
    if match:
        title_lower = clean_whitespace(match.group(1)).lower()
        if any(marker in title_lower for marker in ANTI_BOT_TITLE_MARKERS):
            return True
    if len(html_text) < 2000:
        lower = html_text.lower()
        if any(marker in lower for marker in ("captcha", "人机验证", "访问验证", "verify you are human")):
            return True
    return False


def fetch_url_html(url: str, timeout: float) -> tuple[str, str, str]:
    """Fetch a public HTML page politely and return (html_text, final_url, encoding)."""
    req = urllib.request.Request(url, headers=REQUEST_HEADERS, method="GET")
    ssl_ctx = ssl.create_default_context()

    with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
        status = getattr(resp, "status", None) or resp.getcode()
        if status and status >= 400:
            raise urllib.error.HTTPError(url, status, f"HTTP {status}", resp.headers, None)

        final_url = resp.geturl() or url
        content_type = resp.headers.get("Content-Type", "")
        content_encoding = resp.headers.get("Content-Encoding", "")

        chunks: list[bytes] = []
        total = 0
        while total < MAX_RESPONSE_BYTES:
            chunk = resp.read(min(65536, MAX_RESPONSE_BYTES - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)

    raw_bytes = decompress_body(b"".join(chunks), content_encoding)
    html_text, encoding = decode_html(raw_bytes, content_type=content_type)
    if is_antibot_page(html_text):
        raise RuntimeError("目标页面返回访问验证提示，已遵守规范跳过")
    return html_text, final_url, encoding


class OfficialLinkParser(HTMLParser):
    """Extract <a> links together with visible text and nearby date context."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[RawLink] = []
        self._depth = 0
        self._skip_stack: list[str] = []

        self._in_a = False
        self._a_href = ""
        self._a_title_attr = ""
        self._a_text_parts: list[str] = []
        self._a_before_text = ""
        self._a_container_depth = 0
        self._link_counter = 0

        self._before_parts: list[str] = []
        self._pending_link: Optional[RawLink] = None
        self._pending_container_depth = 0
        self._pending_after_parts: list[str] = []
        self._pending_after_len = 0

    def _finalize_pending(self) -> None:
        if self._pending_link is not None:
            self._pending_link.after_text = clean_whitespace(" ".join(self._pending_after_parts))
            self.links.append(self._pending_link)
            self._pending_link = None
            self._pending_after_parts = []
            self._pending_after_len = 0

    def _append_before(self, text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        self._before_parts.append(cleaned)
        # Keep only the recent tail of text before the next link.
        if len(self._before_parts) > 8:
            self._before_parts = self._before_parts[-8:]

    def _append_after(self, text: str) -> None:
        if self._pending_after_len >= 120:
            return
        cleaned = text.strip()
        if not cleaned:
            return
        self._pending_after_parts.append(cleaned)
        self._pending_after_len += len(cleaned) + 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        is_void = tag_lower in VOID_HTML_TAGS

        if self._skip_stack:
            if tag_lower in SKIP_SUBTREE_TAGS and not is_void:
                self._skip_stack.append(tag_lower)
            if not is_void:
                self._depth += 1
            return

        if tag_lower in SKIP_SUBTREE_TAGS and not is_void:
            self._finalize_pending()
            self._skip_stack.append(tag_lower)
            self._depth += 1
            return

        if tag_lower in ITEM_BOUNDARY_TAGS:
            self._finalize_pending()
            self._before_parts = []

        if not is_void:
            self._depth += 1

        if tag_lower == "a":
            self._finalize_pending()
            attr_map = {k.lower(): (v or "") for k, v in attrs if k}
            href = attr_map.get("href", "").strip()
            title_attr = attr_map.get("title", "").strip()
            self._in_a = True
            self._a_href = href
            self._a_title_attr = title_attr
            self._a_text_parts = []
            self._a_before_text = clean_whitespace(" ".join(self._before_parts))[-120:]
            self._before_parts = []
            # Grandparent depth allows sibling date nodes inside the same item card.
            self._a_container_depth = max(0, self._depth - 2)
        elif self._in_a and tag_lower in INLINE_BREAK_TAGS:
            self._a_text_parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        if self._in_a and tag_lower == "br":
            self._a_text_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in VOID_HTML_TAGS:
            return

        if self._depth > 0:
            self._depth -= 1

        if self._skip_stack:
            if tag_lower in self._skip_stack:
                while self._skip_stack:
                    popped = self._skip_stack.pop()
                    if popped == tag_lower:
                        break
            return

        if tag_lower == "a" and self._in_a:
            visible_text = clean_whitespace("".join(self._a_text_parts))
            self._in_a = False
            if self._a_href and visible_text:
                self._link_counter += 1
                self._pending_link = RawLink(
                    href=self._a_href,
                    text=visible_text,
                    title_attr=self._a_title_attr,
                    before_text=self._a_before_text,
                    after_text="",
                    dom_index=self._link_counter,
                )
                self._pending_container_depth = self._a_container_depth
                self._pending_after_parts = []
                self._pending_after_len = 0
            self._a_href = ""
            self._a_title_attr = ""
            self._a_text_parts = []
            self._a_before_text = ""
            return

        if self._in_a and tag_lower in INLINE_BREAK_TAGS:
            self._a_text_parts.append(" ")
            return

        if tag_lower in ITEM_BOUNDARY_TAGS:
            self._finalize_pending()
            self._before_parts = []
        elif tag_lower == "p" and self._pending_link is not None and self._pending_after_parts:
            self._finalize_pending()
            self._before_parts = []
        elif self._pending_link is not None and self._depth < self._pending_container_depth:
            self._finalize_pending()
            self._before_parts = []

    def handle_data(self, data: str) -> None:
        if self._skip_stack or not data:
            return
        if self._in_a:
            self._a_text_parts.append(data)
        elif self._pending_link is not None:
            self._append_after(data)
        else:
            self._append_before(data)

    def close(self) -> None:
        super().close()
        if self._in_a:
            visible_text = clean_whitespace("".join(self._a_text_parts))
            self._in_a = False
            if self._a_href and visible_text:
                self._link_counter += 1
                self.links.append(
                    RawLink(
                        href=self._a_href,
                        text=visible_text,
                        title_attr=self._a_title_attr,
                        before_text=self._a_before_text,
                        after_text="",
                        dom_index=self._link_counter,
                    )
                )
        self._finalize_pending()


def validate_date(year: int, month: int, day: int, max_year: int) -> Optional[str]:
    if year < 2012 or year > max_year:
        return None
    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    return parsed.strftime("%Y-%m-%d")


def extract_date_from_url(url: str, today: date) -> str:
    max_year = today.year + 1
    parsed = urllib.parse.urlsplit(url)
    path = parsed.path or ""
    for pattern in URL_DATE_PATTERNS:
        match = pattern.search(path)
        if match:
            validated = validate_date(
                int(match.group(1)), int(match.group(2)), int(match.group(3)), max_year
            )
            if validated:
                return validated
    return ""


def extract_date_from_text(text: str, today: date, allow_month_day: bool = True) -> str:
    if not text:
        return ""
    max_year = today.year + 1
    match = FULL_TEXT_DATE_RE.search(text)
    if match:
        validated = validate_date(
            int(match.group(1)), int(match.group(2)), int(match.group(3)), max_year
        )
        if validated:
            return validated

    if allow_month_day:
        md_match = MONTH_DAY_DATE_RE.search(text)
        if md_match:
            month = int(md_match.group(1))
            day = int(md_match.group(2))
            year = today.year
            try:
                candidate = date(year, month, day)
            except ValueError:
                return ""
            # Handle December news seen in early January.
            if candidate > today + timedelta(days=30):
                try:
                    candidate = date(year - 1, month, day)
                except ValueError:
                    return ""
            return candidate.strftime("%Y-%m-%d")
    return ""


def strip_glued_date(title: str, today: date) -> tuple[str, str]:
    """Strip a date accidentally glued to the start/end of link text and return it."""
    max_year = today.year + 1
    extracted = ""

    trail = TRAILING_GLUED_DATE_RE.search(title)
    if trail:
        candidate = validate_date(
            int(trail.group(1)), int(trail.group(2)), int(trail.group(3)), max_year
        )
        if candidate:
            extracted = candidate
            title = title[: trail.start()].strip()

    lead = LEADING_GLUED_DATE_RE.search(title)
    if lead:
        candidate = validate_date(
            int(lead.group(1)), int(lead.group(2)), int(lead.group(3)), max_year
        )
        if candidate:
            if not extracted:
                extracted = candidate
            title = title[lead.end() :].strip()

    return title, extracted


def clean_title(visible_text: str, title_attr: str, today: date) -> tuple[str, str]:
    """Clean visible link text, expanding truncated ellipsis from title attr when valid."""
    text = clean_whitespace(visible_text)
    attr = clean_whitespace(title_attr)

    if attr and (text.endswith("...") or text.endswith("…") or text.endswith("..")):
        prefix = text.rstrip(".… ").strip()
        if len(prefix) >= 6 and attr.startswith(prefix) and len(attr) <= MAX_TITLE_LEN:
            text = attr

    text, embedded_date = strip_glued_date(text, today)
    text = LEADING_DECOR_RE.sub("", text)
    text = TRAILING_DECOR_RE.sub("", text)
    text = clean_whitespace(text)
    return text, embedded_date


def is_valid_title(title: str) -> bool:
    if not title:
        return False
    if not (MIN_TITLE_LEN <= len(title) <= MAX_TITLE_LEN):
        return False
    if len(CJK_RE.findall(title)) < MIN_CJK_CHARS:
        return False
    if title in EXCLUDED_EXACT_TITLES:
        return False

    lower = title.lower()
    if "http://" in lower or "https://" in lower or "www." in lower or "@" in title:
        return False
    for bad in EXCLUDED_TITLE_SUBSTRINGS:
        if bad in title or bad.lower() in lower:
            return False
    return True


def normalize_title(title: str) -> str:
    return TITLE_NORM_RE.sub("", title.lower())


def is_allowed_domain(host: str) -> bool:
    clean_host = host.lower().strip(".")
    if not clean_host:
        return False
    for domain in ALLOWED_DOMAINS:
        if clean_host == domain or clean_host.endswith("." + domain):
            return True
    return False


def canonicalize_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    port = parts.port
    if port and not (
        (parts.scheme == "http" and port == 80) or (parts.scheme == "https" and port == 443)
    ):
        netloc = f"{host}:{port}"
    else:
        netloc = host

    path = re.sub(r"/{2,}", "/", parts.path or "/")
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    query_pairs = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_KEYS
    ]
    query_pairs.sort()
    query = urllib.parse.urlencode(query_pairs)
    # Ignore http vs https difference for deduplication.
    return f"{netloc}{path}" + (f"?{query}" if query else "")


def score_article_url(url: str) -> int:
    """Return >0 if URL looks like an official article page, else 0."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return 0

    if parts.scheme not in ("http", "https"):
        return 0
    if not is_allowed_domain(parts.hostname or ""):
        return 0

    path = parts.path or "/"
    path_lower = path.lower()
    if path_lower in ("", "/"):
        return 0

    if any(path_lower.endswith(ext) for ext in EXCLUDED_URL_EXTENSIONS):
        return 0
    if any(frag in path_lower for frag in EXCLUDED_URL_PATH_FRAGMENTS):
        return 0

    basename = path_lower.rsplit("/", 1)[-1]
    if basename in INDEX_BASENAMES or INDEX_BASENAME_RE.match(basename):
        return 0

    for pattern in STRONG_ARTICLE_URL_PATTERNS:
        if pattern.search(path):
            return 3

    has_html_ext = path_lower.endswith((".html", ".htm", ".shtml"))
    has_medium_hint = any(pattern.search(path) for pattern in MEDIUM_ARTICLE_URL_PATTERNS)

    if has_html_ext and has_medium_hint:
        return 2
    if has_html_ext:
        # Exclude shallow section landing pages like /GB/64162.html if they have no article slug.
        segments = [seg for seg in path.split("/") if seg]
        if len(segments) >= 2 and re.search(r"\d{4,}", basename):
            return 2
        if len(segments) >= 2 and not path_lower.startswith("/special/"):
            return 1
        return 0
    if has_medium_hint and not path_lower.endswith("/"):
        return 1
    return 0


def extract_articles_from_html(
    html_text: str,
    base_url: str,
    source_id: str,
    source_name: str,
    today: Optional[date] = None,
) -> list[ArticleCandidate]:
    """Parse listing HTML and return deduplicated, scored article candidates."""
    ref_today = today or now_beijing().date()
    parser = OfficialLinkParser()
    parser.feed(html_text)
    parser.close()

    by_canonical: dict[str, ArticleCandidate] = {}
    by_norm_title: dict[str, ArticleCandidate] = {}

    for raw in parser.links:
        href_lower = raw.href.lower()
        if (
            not raw.href
            or href_lower.startswith(("javascript:", "mailto:", "tel:", "data:", "#"))
        ):
            continue

        try:
            resolved_url = urllib.parse.urljoin(base_url, raw.href)
            parsed = urllib.parse.urlsplit(resolved_url)
            resolved_url = urllib.parse.urlunsplit(
                (parsed.scheme, parsed.netloc, parsed.path, parsed.query, "")
            )
        except ValueError:
            continue

        score = score_article_url(resolved_url)
        if score <= 0:
            continue

        title, embedded_date = clean_title(raw.text, raw.title_attr, ref_today)
        if not is_valid_title(title):
            continue

        url_date = extract_date_from_url(resolved_url, ref_today)
        after_full = extract_date_from_text(raw.after_text, ref_today, allow_month_day=False)
        before_full = extract_date_from_text(raw.before_text, ref_today, allow_month_day=False)
        after_any = after_full or extract_date_from_text(
            raw.after_text, ref_today, allow_month_day=True
        )
        before_any = before_full or extract_date_from_text(
            raw.before_text, ref_today, allow_month_day=True
        )

        article_date = (
            url_date
            or embedded_date
            or after_full
            or before_full
            or after_any
            or before_any
        )

        canon_url = canonicalize_url(resolved_url)
        norm_title = normalize_title(title)
        if not norm_title:
            continue

        candidate = ArticleCandidate(
            title=title,
            url=resolved_url,
            canonical_url=canon_url,
            norm_title=norm_title,
            source=source_name,
            source_id=source_id,
            date=article_date,
            score=score,
            dom_index=raw.dom_index,
        )

        existing = by_canonical.get(canon_url) or by_norm_title.get(norm_title)
        if existing is not None:
            # Prefer candidate with a valid date, higher score, or cleaner/longer title.
            existing_rank = (bool(existing.date), existing.date, existing.score, len(existing.title))
            new_rank = (bool(candidate.date), candidate.date, candidate.score, len(candidate.title))
            if new_rank > existing_rank:
                by_canonical.pop(existing.canonical_url, None)
                by_norm_title.pop(existing.norm_title, None)
                by_canonical[canon_url] = candidate
                by_norm_title[norm_title] = candidate
            continue

        by_canonical[canon_url] = candidate
        by_norm_title[norm_title] = candidate

    candidates = list(by_canonical.values())
    candidates.sort(
        key=lambda item: (
            0 if item.date else 1,
            "" if not item.date else _invert_date_sort_key(item.date),
            -item.score,
            item.dom_index,
        )
    )
    return candidates


def _invert_date_sort_key(date_str: str) -> str:
    """Invert YYYY-MM-DD digits so ascending tuple sort orders newest dates first."""
    return "".join(chr(ord("9") - (ord(ch) - ord("0"))) if ch.isdigit() else ch for ch in date_str)


def fetch_source_articles(
    source: dict[str, Any],
    timeout: float,
    today: date,
) -> tuple[list[ArticleCandidate], Optional[str]]:
    """Try primary URL and fallback URLs for one source; return (articles, error_or_none)."""
    source_id = str(source.get("id", "")).strip() or "unknown_source"
    source_name = str(source.get("name", "")).strip() or source_id

    candidate_urls: list[str] = []
    primary = source.get("url")
    if isinstance(primary, str) and primary.strip():
        candidate_urls.append(primary.strip())
    fallbacks = source.get("fallback_urls")
    if isinstance(fallbacks, list):
        for fb in fallbacks:
            if isinstance(fb, str) and fb.strip() and fb.strip() not in candidate_urls:
                candidate_urls.append(fb.strip())

    if not candidate_urls:
        return [], "配置中未提供有效的抓取地址"

    errors: list[str] = []
    for idx, target_url in enumerate(candidate_urls):
        if idx > 0:
            time.sleep(POLITE_DELAY_SECONDS)
        label = "主地址" if idx == 0 else f"备用地址#{idx}"
        print(f"  -> [{source_name}] 尝试{label}: {target_url}")
        try:
            html_text, final_url, encoding = fetch_url_html(target_url, timeout=timeout)
            articles = extract_articles_from_html(
                html_text=html_text,
                base_url=final_url,
                source_id=source_id,
                source_name=source_name,
                today=today,
            )
            if articles:
                print(
                    f"  ✅ [{source_name}] 成功解析 {len(articles)} 条有效文章"
                    f"（编码: {encoding}）"
                )
                return articles, None
            msg = f"{label}未提取到符合条件的文章链接（编码: {encoding}）"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)
        except urllib.error.HTTPError as exc:
            msg = f"{label} HTTP {exc.code}: {exc.reason}"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)
        except urllib.error.URLError as exc:
            msg = f"{label} 网络请求失败: {exc.reason}"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)
        except (socket.timeout, TimeoutError):
            msg = f"{label} 请求超时（>{timeout:g}s）"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)
        except ssl.SSLError as exc:
            msg = f"{label} SSL证书校验异常: {exc}"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)
        except Exception as exc:  # noqa: BLE001 — guarantee per-source isolation
            msg = f"{label} 抓取或解析异常: {exc}"
            print(f"  ⚠️ [{source_name}] {msg}")
            errors.append(msg)

    return [], "；".join(errors) if errors else "未知错误"


def select_diverse_items(
    per_source_results: list[tuple[int, list[ArticleCandidate]]],
    max_total_items: int,
) -> list[dict[str, str]]:
    """Select deduplicated items round-robin across sources, then sort newest-dated first."""
    if max_total_items <= 0 or not per_source_results:
        return []

    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    selected: list[tuple[int, ArticleCandidate]] = []

    source_cursors = [0] * len(per_source_results)
    source_counts = [0] * len(per_source_results)

    while len(selected) < max_total_items:
        picked_in_round = False
        for src_idx, (src_cap, candidates) in enumerate(per_source_results):
            if len(selected) >= max_total_items:
                break
            if source_counts[src_idx] >= src_cap:
                continue

            cursor = source_cursors[src_idx]
            while cursor < len(candidates):
                cand = candidates[cursor]
                cursor += 1
                if cand.canonical_url in seen_urls or cand.norm_title in seen_titles:
                    continue
                seen_urls.add(cand.canonical_url)
                seen_titles.add(cand.norm_title)
                selected.append((len(selected), cand))
                source_counts[src_idx] += 1
                picked_in_round = True
                break
            source_cursors[src_idx] = cursor

        if not picked_in_round:
            break

    # Order final diverse selection with newest-dated items first (stable for ties).
    selected.sort(
        key=lambda pair: (
            0 if pair[1].date else 1,
            "" if not pair[1].date else _invert_date_sort_key(pair[1].date),
            pair[0],
        )
    )

    return [
        {
            "title": cand.title,
            "url": cand.url,
            "source": cand.source,
            "date": cand.date,
            "summary": "",
        }
        for _, cand in selected
    ]


def load_existing_cache(output_path: Path) -> Optional[dict[str, Any]]:
    if not output_path.is_file():
        return None
    try:
        data = json.loads(output_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"⚠️ 读取历史缓存失败（将忽略旧缓存）: {exc}")
        return None


def extract_preserved_items(
    cache_data: Optional[dict[str, Any]],
    limit: Optional[int] = None,
) -> list[dict[str, str]]:
    if not isinstance(cache_data, dict):
        return []
    raw_items = cache_data.get("items")
    if not isinstance(raw_items, list):
        return []

    items: list[dict[str, str]] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", "")).strip()
        url = str(entry.get("url", "")).strip()
        if not title or not url:
            continue
        items.append(
            {
                "title": title,
                "url": url,
                "source": str(entry.get("source", "")).strip(),
                "date": str(entry.get("date", "")).strip(),
                "summary": str(entry.get("summary", "")).strip(),
            }
        )

    if limit is not None:
        return items[: max(0, limit)]
    return items


def write_cache_atomic(output_path: Path, payload: dict[str, Any]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f".{output_path.name}.tmp.{os.getpid()}")
    serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    try:
        tmp_path.write_text(serialized, encoding="utf-8")
        os.replace(tmp_path, output_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def load_config(project_root: Path) -> tuple[dict[str, Any], Optional[str]]:
    config_path = project_root / "data" / "config.json"
    if not config_path.is_file():
        return {}, f"未找到配置文件: {config_path}"
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"读取或解析配置文件失败: {exc}"
    if not isinstance(data, dict):
        return {}, "配置文件顶层结构不是有效的 JSON 对象"
    return data, None


def build_arg_parser() -> argparse.ArgumentParser:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="抓取党建官媒最新要闻并生成本地 JSON 缓存（纯标准库，容错退出）"
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=default_root,
        help=f"项目根目录路径（默认: {default_root}）",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="离线模式：跳过全部网络请求，保留已有缓存或输出空列表",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="覆盖配置中的 max_total_items，限制最终输出条数",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="缓存 JSON 输出路径（默认: <project-root>/data/latest_news_cache.json）",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    project_root = args.project_root.expanduser().resolve()
    output_path = (
        args.output.expanduser().resolve()
        if args.output is not None
        else project_root / "data" / "latest_news_cache.json"
    )
    now_dt = now_beijing()
    fetched_at = format_beijing_iso(now_dt)

    if args.limit is not None and args.limit < 0:
        print("⚠️ --limit 参数为负数，已自动重置为 0。")
        args.limit = 0

    existing_cache = load_existing_cache(output_path)

    # 1. Offline mode: zero network calls, preserve existing items if present.
    if args.offline:
        preserved = extract_preserved_items(existing_cache, limit=args.limit)
        if preserved:
            preserved_fetched_at = (
                str(existing_cache.get("fetched_at", "")).strip()
                if isinstance(existing_cache, dict)
                else ""
            ) or fetched_at
            preserved_succeeded = (
                [str(s) for s in existing_cache.get("sources_succeeded", [])]
                if isinstance(existing_cache, dict)
                and isinstance(existing_cache.get("sources_succeeded"), list)
                else []
            )
            preserved_failed = (
                existing_cache.get("sources_failed", [])
                if isinstance(existing_cache, dict)
                and isinstance(existing_cache.get("sources_failed"), list)
                else []
            )
            payload = {
                "fetched_at": preserved_fetched_at,
                "offline_mode": True,
                "sources_succeeded": preserved_succeeded,
                "sources_failed": preserved_failed,
                "items": preserved,
            }
            write_cache_atomic(output_path, payload)
            print(
                f"📴 离线模式：已保留历史缓存中的 {len(preserved)} 条官媒党建速递 -> {output_path}"
            )
        else:
            payload = {
                "fetched_at": fetched_at,
                "offline_mode": True,
                "sources_succeeded": [],
                "sources_failed": [],
                "items": [],
            }
            write_cache_atomic(output_path, payload)
            print(f"📴 离线模式：无历史缓存，已写入空列表 -> {output_path}")
        return 0

    # 2. Load configuration cleanly (never crash CI even on config hiccup).
    config, config_err = load_config(project_root)
    if config_err:
        print(f"⚠️ {config_err}")
        preserved = extract_preserved_items(existing_cache, limit=args.limit)
        payload = {
            "fetched_at": fetched_at,
            "offline_mode": False,
            "sources_succeeded": [],
            "sources_failed": [{"id": "config", "name": "配置文件读取", "error": config_err}],
            "items": preserved,
        }
        write_cache_atomic(output_path, payload)
        print(f"⚠️ 已安全降级写入缓存（保留 {len(preserved)} 条历史内容）-> {output_path}")
        return 0

    news_settings = config.get("news_settings")
    if not isinstance(news_settings, dict):
        news_settings = {}

    raw_max_total = news_settings.get("max_total_items", DEFAULT_MAX_TOTAL_ITEMS)
    max_total_items = (
        args.limit
        if args.limit is not None
        else (
            raw_max_total
            if isinstance(raw_max_total, int)
            and not isinstance(raw_max_total, bool)
            and raw_max_total >= 0
            else DEFAULT_MAX_TOTAL_ITEMS
        )
    )

    raw_timeout = news_settings.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
    try:
        timeout_seconds = max(3.0, min(60.0, float(raw_timeout)))
    except (TypeError, ValueError):
        timeout_seconds = float(DEFAULT_TIMEOUT_SECONDS)

    raw_sources = config.get("news_sources")
    sources = raw_sources if isinstance(raw_sources, list) else []

    print(
        f"📰 开始抓取官媒党建速递（北京时间 {fetched_at}，上限 {max_total_items} 条，超时 {timeout_seconds:g}s）"
    )

    sources_succeeded: list[str] = []
    sources_failed: list[dict[str, str]] = []
    per_source_results: list[tuple[int, list[ArticleCandidate]]] = []

    enabled_count = 0
    for idx, source in enumerate(sources):
        if not isinstance(source, dict):
            continue
        source_id = str(source.get("id", f"source_{idx + 1}")).strip() or f"source_{idx + 1}"
        source_name = str(source.get("name", source_id)).strip() or source_id

        if not source.get("enabled", True):
            print(f"  ⏭️ [{source_name}] 配置为未启用，已跳过")
            continue

        if enabled_count > 0:
            time.sleep(POLITE_DELAY_SECONDS)
        enabled_count += 1

        raw_cap = source.get("max_items", DEFAULT_SOURCE_MAX_ITEMS)
        source_cap = (
            raw_cap
            if isinstance(raw_cap, int) and not isinstance(raw_cap, bool) and raw_cap > 0
            else DEFAULT_SOURCE_MAX_ITEMS
        )

        articles, error_msg = fetch_source_articles(
            source=source,
            timeout=timeout_seconds,
            today=now_dt.date(),
        )
        if articles:
            sources_succeeded.append(source_id)
            per_source_results.append((source_cap, articles))
        else:
            sources_failed.append(
                {
                    "id": source_id,
                    "name": source_name,
                    "error": error_msg or "未获取到有效文章",
                }
            )

    items = select_diverse_items(per_source_results, max_total_items=max_total_items)

    # 3. Bulletproof fallback when every source fails or yields 0 items.
    if not items and not sources_succeeded:
        preserved = extract_preserved_items(existing_cache, limit=max_total_items)
        payload = {
            "fetched_at": fetched_at,
            "offline_mode": False,
            "sources_succeeded": [],
            "sources_failed": sources_failed,
            "items": preserved,
        }
        write_cache_atomic(output_path, payload)
        if preserved:
            print(
                f"⚠️ 所有启用的官媒信源（{enabled_count} 个）本次抓取均失败，"
                f"已保留历史缓存 {len(preserved)} 条并安全退出 -> {output_path}"
            )
        else:
            print(
                f"⚠️ 所有启用的官媒信源（{enabled_count} 个）本次抓取均失败，"
                f"无历史缓存可保留，已写入空列表并安全退出 -> {output_path}"
            )
        return 0

    payload = {
        "fetched_at": fetched_at,
        "offline_mode": False,
        "sources_succeeded": sources_succeeded,
        "sources_failed": sources_failed,
        "items": items,
    }
    write_cache_atomic(output_path, payload)

    print(
        f"✅ 抓取完成：成功 {len(sources_succeeded)} 个信源，失败 {len(sources_failed)} 个信源，"
        f"最终精选 {len(items)} 条官媒党建速递 -> {output_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
