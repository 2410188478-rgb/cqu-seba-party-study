#!/usr/bin/env python3
"""Static HTML generator for 重庆大学经济与工商管理学院本科生第三党支部 Party-affairs learning micro-site.

Python 3.9+ standard library only. Zero external dependencies or CDN assets.
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

BEIJING_TZ = timezone(timedelta(hours=8))

DEFAULT_PORTAL_LINKS: list[dict[str, str]] = [
    {"name": "共产党员网", "url": "https://www.12371.cn/"},
    {"name": "中国共产党新闻网", "url": "https://cpc.people.com.cn/"},
    {"name": "求是网", "url": "https://www.qstheory.cn/"},
]

FAVICON_DATA_URI = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='14' fill='%23A61C1C'/%3E"
    "%3Crect x='5' y='5' width='54' height='54' rx='10' fill='none' stroke='%23E6C77E' stroke-width='2'/%3E"
    "%3Cpolygon points='32,14 36.8,26.6 50.2,27.2 39.7,35.6 43.3,48.6 32,41.1 20.7,48.6 24.3,35.6 13.8,27.2 27.2,26.6' fill='%23F3D88B'/%3E"
    "%3C/svg%3E"
)


def esc(value: Any) -> str:
    """Safely HTML-escape any value."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def safe_url(url: Any, allow_relative: bool = False) -> str:
    """Validate and sanitize URLs to prevent javascript:/data: injection."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https"):
        return raw
    if allow_relative and not parsed.scheme and not raw.startswith("//"):
        return raw
    return ""


def safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> block."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def minify_css(css: str) -> str:
    """Safely strip comments and redundant whitespace from inline CSS."""
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([{};,])\s*", r"\1", text)
    text = text.replace(";}", "}")
    return text.strip()


def normalize_site_url(url: str) -> str:
    """Ensure non-empty site URLs end with a single trailing slash."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    return cleaned.rstrip("/") + "/"


def build_issue_url(site_url: str, issue_code: str) -> str:
    """Construct permanent issue URL from normalized site URL."""
    base = normalize_site_url(site_url)
    if not base:
        return f"issues/issue-{issue_code}.html"
    return f"{base}issues/issue-{issue_code}.html"


def format_cn_date(date_str: str) -> str:
    """Convert YYYY-MM-DD into YYYY年MM月DD日, falling back to input."""
    text = (date_str or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return f"{match.group(1)}年{match.group(2)}月{match.group(3)}日"
    return text or datetime.now(BEIJING_TZ).strftime("%Y年%m月%d日")


def load_json_file(path: Path, required: bool = True, default: Any = None) -> Any:
    """Load UTF-8 JSON file with clear Chinese diagnostics."""
    if not path.exists():
        if required:
            raise FileNotFoundError(f"缺少必要数据文件：{path}")
        return copy.deepcopy(default)
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"JSON 格式错误：{path}（第 {exc.lineno} 行，第 {exc.colno} 列：{exc.msg}）"
        ) from exc


def write_json_file(path: Path, payload: Any) -> None:
    """Write pretty UTF-8 JSON with trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_text(content, encoding="utf-8")


def load_news_cache(cache_path: Path) -> tuple[str, list[dict[str, str]]]:
    """Load optional official news cache cleanly."""
    data = load_json_file(cache_path, required=False, default={})
    if not isinstance(data, dict):
        return "", []
    fetched_at = str(data.get("fetched_at", "") or "").strip()
    raw_items = data.get("items", [])
    if not isinstance(raw_items, list):
        return fetched_at, []

    cleaned: list[dict[str, str]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "") or "").strip()
        url = safe_url(item.get("url", ""))
        if not title or not url:
            continue
        cleaned.append(
            {
                "title": title,
                "url": url,
                "source": str(item.get("source", "") or "权威党建媒体").strip(),
                "date": str(item.get("date", "") or "").strip(),
                "summary": str(item.get("summary", "") or "").strip(),
            }
        )
    return fetched_at, cleaned


def sort_topics(topics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort topics consistently by integer order then topic id."""
    return sorted(
        topics,
        key=lambda t: (
            int(t.get("order", 999999))
            if str(t.get("order", "")).lstrip("-").isdigit()
            else 999999,
            str(t.get("id", "")),
        ),
    )


def extract_quiz_items(topic: dict[str, Any]) -> list[dict[str, Any]]:
    """Return valid quiz items if present; empty list when quiz is omitted."""
    raw_quiz = topic.get("quiz")
    if not isinstance(raw_quiz, list):
        return []
    return [q for q in raw_quiz if isinstance(q, dict) and str(q.get("question", "")).strip()]


def build_issue_entry(
    issue_no: int,
    publish_date: str,
    topic: dict[str, Any],
    news_items: list[dict[str, str]],
) -> dict[str, Any]:
    """Build a canonical archive issue record matching the shared contract."""
    issue_code = f"{issue_no:03d}"
    return {
        "issue_no": issue_no,
        "issue_code": issue_code,
        "publish_date": publish_date,
        "topic_id": str(topic.get("id", "")),
        "title": str(topic.get("title", "")),
        "subtitle": str(topic.get("subtitle", "")),
        "category": str(topic.get("category", "")),
        "tags": [str(tag) for tag in topic.get("tags", []) if str(tag).strip()],
        "summary": str(topic.get("summary", "")),
        "news_items": copy.deepcopy(news_items),
        "topic_snapshot": copy.deepcopy(topic),
    }


def hydrate_issue(
    issue: dict[str, Any],
    topics_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Ensure an archived issue always has complete normalized fields for rendering."""
    hydrated = copy.deepcopy(issue)
    issue_no = int(hydrated.get("issue_no", 1))
    hydrated["issue_no"] = issue_no
    hydrated["issue_code"] = str(hydrated.get("issue_code") or f"{issue_no:03d}")
    hydrated["publish_date"] = str(
        hydrated.get("publish_date") or datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    )

    topic_snapshot = hydrated.get("topic_snapshot")
    if not isinstance(topic_snapshot, dict) or not topic_snapshot:
        fallback = topics_by_id.get(str(hydrated.get("topic_id", "")), {})
        topic_snapshot = copy.deepcopy(fallback)
    hydrated["topic_snapshot"] = topic_snapshot

    hydrated["title"] = str(hydrated.get("title") or topic_snapshot.get("title") or "党务专题学习")
    hydrated["subtitle"] = str(hydrated.get("subtitle") or topic_snapshot.get("subtitle") or "")
    hydrated["category"] = str(hydrated.get("category") or topic_snapshot.get("category") or "专题学习")
    raw_tags = (
        hydrated.get("tags")
        if isinstance(hydrated.get("tags"), list)
        else topic_snapshot.get("tags", [])
    )
    hydrated["tags"] = [str(tag).strip() for tag in raw_tags if str(tag).strip()]
    hydrated["summary"] = str(hydrated.get("summary") or topic_snapshot.get("summary") or "")

    raw_news = hydrated.get("news_items", [])
    clean_news: list[dict[str, str]] = []
    if isinstance(raw_news, list):
        for item in raw_news:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "") or "").strip()
            url = safe_url(item.get("url", ""))
            if not title or not url:
                continue
            clean_news.append(
                {
                    "title": title,
                    "url": url,
                    "source": str(item.get("source", "") or "权威党建媒体").strip(),
                    "date": str(item.get("date", "") or "").strip(),
                    "summary": str(item.get("summary", "") or "").strip(),
                }
            )
    hydrated["news_items"] = clean_news
    return hydrated


def build_wechat_message(
    config: dict[str, Any],
    issue: dict[str, Any],
    site_url: str,
    issue_url: str,
) -> str:
    """Format crisp plain-text WeChat group announcement (zero raw Markdown syntax)."""
    site_cfg = config.get("site", {})
    push_cfg = config.get("push", {})
    topic = issue.get("topic_snapshot", {})

    title_prefix = str(push_cfg.get("title_prefix", "【党务微学堂】") or "").strip()
    site_title = str(site_cfg.get("site_title", "红岩经管 · 党务微学堂") or "").strip()
    branch_name = str(
        site_cfg.get("branch_name", "重庆大学经济与工商管理学院本科生第三党支部") or ""
    ).strip()
    greeting = str(
        push_cfg.get(
            "greeting",
            "各位同志大家好！本期支部党务学习专栏已更新，请大家利用碎片时间认真阅读学习：",
        )
        or ""
    ).strip()
    closing = str(
        push_cfg.get(
            "closing",
            "请各位党员、预备党员、发展对象及入党积极分子按时开展线上自学。",
        )
        or ""
    ).strip()

    issue_code = issue["issue_code"]
    cn_date = format_cn_date(issue["publish_date"])
    topic_title = issue["title"]
    category = issue.get("category", "")
    summary = issue.get("summary", "").strip()
    read_minutes = int(topic.get("read_minutes", 5) or 5)
    news_count = len(issue.get("news_items", []))
    quiz_count = len(extract_quiz_items(topic))

    header_line = (
        f"{title_prefix}{site_title}（第{issue_code}期）"
        if title_prefix and not site_title.startswith(title_prefix)
        else f"{site_title}（第{issue_code}期）"
    )

    news_line = (
        f"· 官媒党建速递：精选 {news_count} 篇权威党建资讯"
        if news_count > 0
        else "· 官媒党建速递：附共产党员网等权威平台直达入口"
    )

    lines: list[str] = [
        header_line,
        f"发布日期：{cn_date}",
        "",
    ]
    if greeting:
        lines.extend([greeting, ""])

    lines.append(f"📌 本期专题：{topic_title}")
    if category:
        lines.append(f"🏷️ 专题栏目：{category}")
    if summary:
        lines.append(f"📝 本期导读：{summary}")

    lines.extend(
        [
            "",
            "📚 本期内容导览：",
            f"· 核心专题精读：预计用时约 {read_minutes} 分钟（含金句摘录、核心要点与青年思考题）",
            news_line,
        ]
    )
    if quiz_count > 0:
        lines.append(f"· 随堂党务微测：共 {quiz_count} 道自测题（提交即生成学习完成凭证）")

    lines.append("")
    if issue_url:
        lines.append(f"🔗 本期直达链接：{issue_url}")
    if site_url and site_url != issue_url:
        lines.append(f"🏠 专栏首页与往期：{site_url}")

    if closing:
        lines.extend(["", closing])

    if branch_name:
        lines.extend(["", f"—— {branch_name}"])

    return "\n".join(lines).strip() + "\n"


def render_star_emblem_svg(size: int = 24, css_class: str = "star-emblem") -> str:
    """Return a dignified, compliant geometric 5-point star emblem SVG."""
    return (
        f'<svg class="{esc(css_class)}" width="{size}" height="{size}" viewBox="0 0 40 40" '
        'fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<circle cx="20" cy="20" r="18" stroke="#E8D2A0" stroke-width="1.4" opacity="0.88"/>'
        '<circle cx="20" cy="20" r="14.5" stroke="#E8D2A0" stroke-width="0.7" stroke-dasharray="2 2" opacity="0.65"/>'
        '<polygon points="20,7.5 23.3,16.1 32.5,16.6 25.3,22.3 27.7,31.2 20,26.1 12.3,31.2 14.7,22.3 7.5,16.6 16.7,16.1" '
        'fill="#F3D992"/>'
        "</svg>"
    )


def render_corner_scroll_svg(position_class: str) -> str:
    """Return subtle geometric scroll-frame corner ornament SVG."""
    return (
        f'<svg class="header-corner {esc(position_class)}" width="46" height="46" viewBox="0 0 48 48" '
        'fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        '<path d="M2 46V12C2 6.477 6.477 2 12 2H46" stroke="#E8D2A0" stroke-width="1.3" opacity="0.45"/>'
        '<path d="M8 46V14C8 10.686 10.686 8 14 8H46" stroke="#E8D2A0" stroke-width="0.9" opacity="0.32"/>'
        '<rect x="5" y="5" width="6" height="6" stroke="#F0D794" stroke-width="1" opacity="0.55"/>'
        "</svg>"
    )


def render_study_section(issue: dict[str, Any]) -> str:
    """Render Section 1: 本期核心专题精读."""
    topic = issue.get("topic_snapshot", {})
    issue_code = issue["issue_code"]
    cn_date = format_cn_date(issue["publish_date"])
    read_minutes = int(topic.get("read_minutes", 5) or 5)
    category = issue.get("category", "")
    title = issue["title"]
    subtitle = issue.get("subtitle", "")
    tags = issue.get("tags", [])
    summary = issue.get("summary", "")

    quote = topic.get("quote") if isinstance(topic.get("quote"), dict) else {}
    quote_text = str(quote.get("text", "") or "").strip()
    quote_source = str(quote.get("source", "") or "").strip()

    sections = topic.get("sections") if isinstance(topic.get("sections"), list) else []
    reflection = str(topic.get("reflection_question", "") or "").strip()
    references = topic.get("references") if isinstance(topic.get("references"), list) else []

    tags_html = ""
    if tags:
        chips = "".join(f'<span class="topic-tag">#{esc(tag)}</span>' for tag in tags)
        tags_html = f'<div class="topic-tags" aria-label="专题标签">{chips}</div>'

    subtitle_html = f'<p class="topic-subtitle">{esc(subtitle)}</p>' if subtitle else ""

    summary_html = ""
    if summary:
        summary_html = (
            '<div class="lead-box">'
            '<div class="lead-box__label">本期导读</div>'
            f'<p class="lead-box__text">{esc(summary)}</p>'
            "</div>"
        )

    quote_html = ""
    if quote_text:
        source_part = (
            f'<footer class="quote-card__source">—— {esc(quote_source)}</footer>'
            if quote_source
            else ""
        )
        quote_html = (
            '<blockquote class="quote-card">'
            '<div class="quote-card__eyebrow">金句摘录</div>'
            f'<p class="quote-card__text">{esc(quote_text)}</p>'
            f"{source_part}"
            "</blockquote>"
        )

    sections_parts: list[str] = []
    for idx, sec in enumerate(sections, start=1):
        if not isinstance(sec, dict):
            continue
        heading = str(sec.get("heading", "") or "").strip()
        paragraphs = sec.get("paragraphs") if isinstance(sec.get("paragraphs"), list) else []
        highlights = sec.get("highlights") if isinstance(sec.get("highlights"), list) else []

        para_html = "".join(
            f'<p class="study-paragraph">{esc(p)}</p>'
            for p in paragraphs
            if str(p or "").strip()
        )
        hl_items = [str(h).strip() for h in highlights if str(h or "").strip()]
        hl_html = ""
        if hl_items:
            li_html = "".join(f"<li>{esc(h)}</li>" for h in hl_items)
            hl_html = (
                '<div class="highlights-box">'
                '<div class="highlights-box__title">核心要点</div>'
                f'<ul class="highlights-list">{li_html}</ul>'
                "</div>"
            )

        heading_html = (
            f'<h3 class="study-heading"><span class="study-heading__idx">{idx:02d}</span>'
            f"<span>{esc(heading)}</span></h3>"
            if heading
            else ""
        )
        sections_parts.append(f'<div class="study-block">{heading_html}{para_html}{hl_html}</div>')

    reflection_html = ""
    if reflection:
        reflection_html = (
            '<div class="reflection-box">'
            '<div class="reflection-box__header">'
            '<span class="reflection-box__badge">经管青年思考</span>'
            '<span class="reflection-box__sub">结合专业学习与支部实践交流感悟</span>'
            "</div>"
            f'<p class="reflection-box__text">{esc(reflection)}</p>'
            "</div>"
        )

    ref_items_html: list[str] = []
    for ref in references:
        if not isinstance(ref, dict):
            continue
        ref_title = str(ref.get("title", "") or "").strip()
        ref_url = safe_url(ref.get("url", ""))
        if not ref_title:
            continue
        if ref_url:
            ref_items_html.append(
                f'<li><a class="ref-link" href="{esc(ref_url)}" target="_blank" '
                f'rel="noopener noreferrer"><span>{esc(ref_title)}</span>'
                '<span class="ext-arrow" aria-hidden="true">↗</span></a></li>'
            )
        else:
            ref_items_html.append(f"<li><span>{esc(ref_title)}</span></li>")

    references_html = ""
    if ref_items_html:
        references_html = (
            '<div class="references-box">'
            '<div class="references-box__title">权威参考资料</div>'
            f'<ul class="references-list">{"".join(ref_items_html)}</ul>'
            "</div>"
        )

    category_pill = f'<span class="meta-pill meta-pill--gold">{esc(category)}</span>' if category else ""

    return (
        '<section id="section-study" class="card study-card" aria-labelledby="study-section-heading">'
        '<div class="card-accent-bar" aria-hidden="true"></div>'
        '<div class="section-kicker"><span class="section-kicker__label">01 · 本期核心专题精读</span></div>'
        '<div class="issue-meta-row">'
        f'<span class="meta-pill meta-pill--crimson">第 {esc(issue_code)} 期</span>'
        f'<span class="meta-text">{esc(cn_date)}</span>'
        '<span class="meta-dot" aria-hidden="true">·</span>'
        f'<span class="meta-text">约 {read_minutes} 分钟</span>'
        f"{category_pill}"
        "</div>"
        f'<h2 id="study-section-heading" class="topic-title">{esc(title)}</h2>'
        f"{subtitle_html}"
        f"{tags_html}"
        f"{summary_html}"
        f"{quote_html}"
        f'<div class="study-content">{"".join(sections_parts)}</div>'
        f"{reflection_html}"
        f"{references_html}"
        "</section>"
    )


def render_news_section(issue: dict[str, Any], portal_links: list[dict[str, str]]) -> str:
    """Render Section 2: 官媒党建速递 with graceful portal fallback."""
    news_items = issue.get("news_items", [])
    valid_portals = [
        {"name": str(p.get("name", "")).strip(), "url": safe_url(p.get("url", ""))}
        for p in portal_links
        if isinstance(p, dict) and str(p.get("name", "")).strip() and safe_url(p.get("url", ""))
    ]
    if not valid_portals:
        valid_portals = list(DEFAULT_PORTAL_LINKS)

    count_text = f"本期收录 {len(news_items)} 篇官媒要闻" if news_items else "权威党建门户直达"

    if news_items:
        cards: list[str] = []
        for item in news_items:
            date_html = (
                f'<span class="news-item__date">{esc(item["date"])}</span>'
                if item.get("date")
                else ""
            )
            summary_html = (
                f'<p class="news-item__summary">{esc(item["summary"])}</p>'
                if item.get("summary")
                else ""
            )
            cards.append(
                '<article class="news-item">'
                '<div class="news-item__meta">'
                f'<span class="news-source-pill">{esc(item["source"])}</span>'
                f"{date_html}"
                "</div>"
                f'<h3 class="news-item__title"><a href="{esc(item["url"])}" '
                f'target="_blank" rel="noopener noreferrer">{esc(item["title"])}</a></h3>'
                f"{summary_html}"
                '<div class="news-item__footer">'
                f'<a class="news-read-link" href="{esc(item["url"])}" '
                'target="_blank" rel="noopener noreferrer">阅读官媒原文 <span aria-hidden="true">↗</span></a>'
                "</div>"
                "</article>"
            )
        portal_strip = "".join(
            f'<a class="portal-chip" href="{esc(p["url"])}" target="_blank" rel="noopener noreferrer">'
            f'{esc(p["name"])} <span aria-hidden="true">↗</span></a>'
            for p in valid_portals
        )
        body_html = (
            f'<div class="news-list">{"".join(cards)}</div>'
            '<div class="portal-bar">'
            '<span class="portal-bar__label">更多权威学习平台：</span>'
            f'<div class="portal-bar__links">{portal_strip}</div>'
            "</div>"
        )
    else:
        portal_cards = "".join(
            f'<a class="portal-card" href="{esc(p["url"])}" target="_blank" rel="noopener noreferrer">'
            f'<span class="portal-card__name">{esc(p["name"])}</span>'
            '<span class="portal-card__action">前往官方门户 ↗</span>'
            "</a>"
            for p in valid_portals
        )
        body_html = (
            '<div class="news-fallback">'
            '<p class="news-fallback__note">'
            "本期页面生成时暂未拉取到实时官媒速递列表（可能处于离线预览模式或官媒源暂时限流）。"
            "您可直接点击下方中央权威党建门户，查阅最新时政与党务要闻："
            "</p>"
            f'<div class="portal-grid">{portal_cards}</div>'
            "</div>"
        )

    return (
        '<section id="section-news" class="card news-card" aria-labelledby="news-section-heading">'
        '<div class="section-header">'
        "<div>"
        '<div class="section-kicker"><span class="section-kicker__label">02 · 官媒党建速递</span></div>'
        '<h2 id="news-section-heading" class="section-title">权威党建动态速览</h2>'
        "</div>"
        f'<span class="section-badge">{esc(count_text)}</span>'
        "</div>"
        f"{body_html}"
        "</section>"
    )


def render_quiz_section(quiz_items: list[dict[str, Any]]) -> str:
    """Render optional Section 3: 随堂党务微测验 (only when topic defines quiz items)."""
    if not quiz_items:
        return ""

    question_blocks: list[str] = []
    for idx, q in enumerate(quiz_items, start=1):
        qid = str(q.get("id") or f"q{idx}")
        qtype = "multiple" if str(q.get("type", "single")).lower() == "multiple" else "single"
        type_label = "多选题" if qtype == "multiple" else "单选题"
        type_cls = "quiz-type--multi" if qtype == "multiple" else "quiz-type--single"
        hint_text = "（可多选，全选对得分）" if qtype == "multiple" else "（单选）"

        options = q.get("options") if isinstance(q.get("options"), list) else []
        opt_html_parts: list[str] = []
        for opt in options:
            if not isinstance(opt, dict):
                continue
            okey = str(opt.get("key", "")).strip().upper()
            otext = str(opt.get("text", "")).strip()
            if not okey or not otext:
                continue
            opt_html_parts.append(
                f'<button type="button" class="quiz-option quiz-option--{qtype}" '
                f'data-qid="{esc(qid)}" data-key="{esc(okey)}" aria-pressed="false">'
                f'<span class="quiz-option__key">{esc(okey)}</span>'
                f'<span class="quiz-option__text">{esc(otext)}</span>'
                '<span class="quiz-option__mark" aria-hidden="true"></span>'
                "</button>"
            )

        question_blocks.append(
            f'<div class="quiz-item" data-qid="{esc(qid)}" data-index="{idx}">'
            '<div class="quiz-item__head">'
            f'<span class="quiz-item__num">第 {idx} 题</span>'
            f'<span class="quiz-type {type_cls}">{type_label}</span>'
            f'<span class="quiz-item__hint">{hint_text}</span>'
            '<span class="quiz-item__status" data-role="status"></span>'
            "</div>"
            f'<p class="quiz-item__question">{esc(q.get("question", ""))}</p>'
            f'<div class="quiz-options" role="group" aria-label="第 {idx} 题选项">{"".join(opt_html_parts)}</div>'
            '<div class="quiz-explanation" data-role="explanation" hidden></div>'
            "</div>"
        )

    total = len(quiz_items)
    return (
        '<section id="section-quiz" class="card quiz-card" aria-labelledby="quiz-section-heading">'
        '<div class="section-header">'
        "<div>"
        '<div class="section-kicker"><span class="section-kicker__label">03 · 随堂党务微测验</span></div>'
        '<h2 id="quiz-section-heading" class="section-title">以测促学 · 即时批改</h2>'
        "</div>"
        f'<span class="section-badge" id="quiz-progress-badge">已答 0 / {total} 题</span>'
        "</div>"
        '<p class="quiz-intro">完成下方全部题目并提交，即可查看权威解析并生成本期「学习完成凭证」（支持本地自动保存与截图留存）。</p>'
        f'<div class="quiz-list" id="quiz-list">{"".join(question_blocks)}</div>'
        '<div class="quiz-alert" id="quiz-alert" role="alert" hidden></div>'
        '<div class="quiz-actions">'
        '<button type="button" class="btn-primary" id="quiz-submit-btn">提交答卷并生成凭证</button>'
        '<button type="button" class="btn-secondary" id="quiz-reset-btn" hidden>重新作答</button>'
        "</div>"
        '<div class="quiz-result-wrap" id="quiz-result-wrap" hidden>'
        '<div class="quiz-score-banner" id="quiz-score-banner"></div>'
        '<div class="cert-card" id="cert-card" aria-label="本期学习完成凭证"></div>'
        "</div>"
        "</section>"
    )


def render_issue_pager(
    current_issue: dict[str, Any],
    issues_asc: list[dict[str, Any]],
    is_issue_page: bool,
) -> str:
    """Render Prev/Next issue navigation links if multiple issues exist."""
    if len(issues_asc) <= 1:
        return ""
    idx = next(
        (i for i, item in enumerate(issues_asc) if item["issue_code"] == current_issue["issue_code"]),
        -1,
    )
    if idx < 0:
        return ""

    prefix = "" if is_issue_page else "issues/"
    prev_issue = issues_asc[idx - 1] if idx > 0 else None
    next_issue = issues_asc[idx + 1] if idx < len(issues_asc) - 1 else None
    if not prev_issue and not next_issue:
        return ""

    prev_html = (
        f'<a class="pager-link pager-link--prev" href="{esc(prefix)}issue-{esc(prev_issue["issue_code"])}.html">'
        '<span class="pager-link__dir">← 上一期</span>'
        f'<span class="pager-link__title">第 {esc(prev_issue["issue_code"])} 期 · {esc(prev_issue["title"])}</span>'
        "</a>"
        if prev_issue
        else '<div class="pager-placeholder"></div>'
    )
    next_html = (
        f'<a class="pager-link pager-link--next" href="{esc(prefix)}issue-{esc(next_issue["issue_code"])}.html">'
        '<span class="pager-link__dir">下一期 →</span>'
        f'<span class="pager-link__title">第 {esc(next_issue["issue_code"])} 期 · {esc(next_issue["title"])}</span>'
        "</a>"
        if next_issue
        else '<div class="pager-placeholder"></div>'
    )
    return f'<nav class="issue-pager" aria-label="期次切换">{prev_html}{next_html}</nav>'


def render_archive_section(
    current_issue: dict[str, Any],
    issues_desc: list[dict[str, Any]],
    is_issue_page: bool,
    section_num: str = "03",
) -> str:
    """Render 往期学习归档与检索 (newest-first, searchable & filterable)."""
    all_tags: list[str] = []
    seen_tags: set[str] = set()
    for item in issues_desc:
        for tag in item.get("tags", []):
            if tag not in seen_tags:
                seen_tags.add(tag)
                all_tags.append(tag)

    tag_chips = [
        '<button type="button" class="tag-chip is-active" data-tag="" aria-pressed="true">全部</button>'
    ]
    for tag in all_tags:
        tag_chips.append(
            f'<button type="button" class="tag-chip" data-tag="{esc(tag)}" aria-pressed="false">{esc(tag)}</button>'
        )

    prefix = "" if is_issue_page else "issues/"
    current_code = current_issue["issue_code"]

    cards_html: list[str] = []
    for item in issues_desc:
        code = item["issue_code"]
        is_current = code == current_code
        href = f"{prefix}issue-{code}.html"
        cn_date = format_cn_date(item["publish_date"])
        tags = item.get("tags", [])
        category = item.get("category", "")
        summary = item.get("summary", "")

        search_blob = " ".join(
            [
                f"第{code}期",
                code,
                item.get("publish_date", ""),
                cn_date,
                item.get("title", ""),
                item.get("subtitle", ""),
                category,
                " ".join(tags),
                summary,
            ]
        ).lower()
        tags_attr = "|".join(tags)

        current_badge = '<span class="archive-current-badge">当前阅读</span>' if is_current else ""
        cat_badge = f'<span class="archive-cat-pill">{esc(category)}</span>' if category else ""
        mini_tags = "".join(f'<span class="archive-mini-tag">#{esc(t)}</span>' for t in tags)
        summary_excerpt = summary[:76] + ("…" if len(summary) > 76 else "") if summary else ""
        summary_html = f'<p class="archive-item__summary">{esc(summary_excerpt)}</p>' if summary_excerpt else ""

        card_cls = "archive-item is-current" if is_current else "archive-item"
        aria_curr = ' aria-current="page"' if is_current else ""

        cards_html.append(
            f'<a class="{card_cls}" href="{esc(href)}"{aria_curr} '
            f'data-search="{esc(search_blob)}" data-tags="{esc(tags_attr)}">'
            '<div class="archive-item__top">'
            '<div class="archive-item__meta">'
            f'<span class="archive-issue-no">第 {esc(code)} 期</span>'
            f'<span class="archive-date">{esc(cn_date)}</span>'
            f"{cat_badge}"
            "</div>"
            f"{current_badge}"
            "</div>"
            f'<h3 class="archive-item__title">{esc(item["title"])}</h3>'
            f"{summary_html}"
            '<div class="archive-item__foot">'
            f'<div class="archive-item__tags">{mini_tags}</div>'
            '<span class="archive-item__go">进入学习 →</span>'
            "</div>"
            "</a>"
        )

    total = len(issues_desc)
    return (
        '<section id="section-archive" class="card archive-card" aria-labelledby="archive-section-heading">'
        '<div class="section-header">'
        "<div>"
        f'<div class="section-kicker"><span class="section-kicker__label">{esc(section_num)} · 往期学习归档与检索</span></div>'
        '<h2 id="archive-section-heading" class="section-title">支部党务专题资料库</h2>'
        "</div>"
        f'<span class="section-badge" id="archive-count">共 {total} 期</span>'
        "</div>"
        '<div class="archive-toolbar">'
        '<div class="search-box">'
        '<span class="search-box__icon" aria-hidden="true">⌕</span>'
        '<input type="search" id="archive-search" class="search-input" '
        'placeholder="搜索专题标题、关键词、分类或标签…" autocomplete="off" aria-label="搜索往期学习专题">'
        '<button type="button" id="archive-search-clear" class="search-clear" aria-label="清空搜索" hidden>×</button>'
        "</div>"
        f'<div class="tag-filter-row" id="archive-tag-filters" role="group" aria-label="按标签筛选">{"".join(tag_chips)}</div>'
        "</div>"
        f'<div class="archive-list" id="archive-list">{"".join(cards_html)}</div>'
        '<div class="archive-empty" id="archive-empty" hidden>'
        "<p>未找到匹配的往期学习专题，试试更换关键词或清除标签筛选。</p>"
        '<button type="button" class="btn-secondary" id="archive-reset-btn">重置筛选条件</button>'
        "</div>"
        "</section>"
    )


CSS_BASE = r"""
:root {
  --bg-paper: #FAF7F2;
  --bg-card: #FFFFFF;
  --bg-tint-red: #FDF4F3;
  --bg-tint-gold: #FBF6EA;
  --bg-tint-muted: #F3EDE3;
  --border-warm: #EAE2D6;
  --border-gold: #DFC896;
  --red-primary: #A61C1C;
  --red-deep: #7F1414;
  --gold-primary: #B8860B;
  --gold-bright: #C99A3B;
  --gold-light: #E8D2A0;
  --ink-main: #262320;
  --ink-body: #332E29;
  --ink-muted: #6B6258;
  --ink-subtle: #8B8073;
  --font-serif: "Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", "SimSun", Georgia, serif;
  --font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue", sans-serif;
  --base-font-size: 16px;
  --radius-lg: 14px;
  --radius-md: 10px;
  --radius-sm: 6px;
}
html[data-font-size="normal"] { --base-font-size: 16px; }
html[data-font-size="large"] { --base-font-size: 18px; }
html[data-font-size="xlarge"] { --base-font-size: 20px; }
*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }
html { scroll-behavior: smooth; -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background-color: var(--bg-paper);
  background-image: radial-gradient(rgba(184, 134, 11, 0.045) 1px, transparent 0);
  background-size: 24px 24px;
  color: var(--ink-main);
  font-family: var(--font-sans);
  font-size: 16px;
  line-height: 1.75;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--red-primary); text-decoration: none; }
a:hover { text-decoration: underline; }
button { font-family: inherit; }

.reading-progress {
  position: fixed; top: 0; left: 0; width: 100%; height: 3px; z-index: 1000;
  background: rgba(127, 20, 20, 0.12);
}
.reading-progress__bar {
  height: 100%; width: 0;
  background: linear-gradient(90deg, var(--red-primary) 0%, var(--gold-bright) 100%);
  transition: width 0.08s linear;
}

.site-header {
  position: relative; overflow: hidden;
  background: linear-gradient(155deg, #861414 0%, #A61C1C 52%, #791111 100%);
  color: #FFFDF8;
  border-bottom: 3px solid var(--gold-bright);
  padding: 22px 16px 18px;
}
.site-header::before {
  content: ""; position: absolute; inset: 0; pointer-events: none;
  background:
    radial-gradient(circle at 85% 18%, rgba(232, 210, 160, 0.14), transparent 46%),
    radial-gradient(circle at 12% 85%, rgba(232, 210, 160, 0.09), transparent 42%);
}
.header-inner {
  position: relative; max-width: 760px; margin: 0 auto;
  padding: 16px 18px 14px;
  border: 1px solid rgba(232, 210, 160, 0.28);
  border-radius: 12px;
  background: rgba(94, 13, 13, 0.22);
}
.header-corner { position: absolute; pointer-events: none; }
.header-corner--tl { top: 6px; left: 6px; }
.header-corner--tr { top: 6px; right: 6px; transform: scaleX(-1); }
.header-org {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  font-size: 13px; letter-spacing: 0.06em; color: var(--gold-light);
  text-align: center; margin-bottom: 10px;
}
.star-emblem { flex-shrink: 0; }
.site-title {
  margin: 0; font-family: var(--font-serif);
  font-size: clamp(24px, 5.4vw, 33px); font-weight: 700;
  letter-spacing: 0.08em; text-align: center; line-height: 1.3;
  color: #FFFDF8; text-shadow: 0 2px 10px rgba(60, 6, 6, 0.35);
}
.site-subtitle {
  margin: 7px 0 0; text-align: center; font-size: 13.5px;
  color: rgba(255, 248, 236, 0.88); letter-spacing: 0.03em;
}
.header-toolbar {
  margin-top: 15px; padding-top: 12px;
  border-top: 1px solid rgba(232, 210, 160, 0.24);
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px;
}
.header-issue-pill {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 11px; border-radius: 999px;
  background: rgba(255, 250, 240, 0.14);
  border: 1px solid rgba(232, 210, 160, 0.35);
  color: #FFF7E6; font-size: 12.5px; font-weight: 500;
}
.font-switcher {
  display: inline-flex; align-items: center; gap: 4px;
  background: rgba(66, 9, 9, 0.34);
  border: 1px solid rgba(232, 210, 160, 0.32);
  border-radius: 999px; padding: 3px 4px 3px 10px;
}
.font-switcher__label { font-size: 12px; color: var(--gold-light); margin-right: 2px; }
.font-btn {
  border: none; background: transparent; color: rgba(255, 250, 240, 0.85);
  font-size: 12px; padding: 4px 9px; min-height: 28px; border-radius: 999px;
  cursor: pointer; transition: background 0.16s ease, color 0.16s ease;
}
.font-btn:hover { background: rgba(255, 255, 255, 0.14); }
.font-btn.is-active { background: #FFFDF8; color: var(--red-deep); font-weight: 600; }

.sticky-nav {
  position: sticky; top: 3px; z-index: 90;
  background: rgba(250, 247, 242, 0.94);
  -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border-warm);
}
.sticky-nav__inner {
  max-width: 760px; margin: 0 auto; padding: 0 10px;
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px;
}
.sticky-nav__inner--four { grid-template-columns: repeat(4, 1fr); }
.nav-link {
  position: relative; display: flex; align-items: center; justify-content: center;
  min-height: 46px; font-size: 14px; font-weight: 500; color: var(--ink-muted);
  text-decoration: none; transition: color 0.16s ease;
}
.nav-link:hover { color: var(--red-primary); text-decoration: none; }
.nav-link.is-active { color: var(--red-primary); font-weight: 700; }
.nav-link.is-active::after {
  content: ""; position: absolute; bottom: 0; left: 22%; right: 22%; height: 3px;
  border-radius: 3px 3px 0 0;
  background: linear-gradient(90deg, var(--red-primary), var(--gold-bright));
}

.container { max-width: 760px; margin: 0 auto; padding: 18px 14px 36px; }
.issue-return-bar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 10px; margin-bottom: 14px; padding: 10px 14px;
  background: var(--bg-tint-gold); border: 1px solid var(--border-gold); border-radius: var(--radius-md);
}
.btn-return-latest {
  display: inline-flex; align-items: center; gap: 6px; padding: 8px 15px; min-height: 40px;
  border-radius: 999px; background: var(--red-primary); color: #FFFFFF;
  font-size: 14px; font-weight: 600; text-decoration: none;
  box-shadow: 0 2px 8px rgba(166, 28, 28, 0.22);
}
.btn-return-latest:hover { background: var(--red-deep); text-decoration: none; }
.issue-page-hint { font-size: 13px; color: var(--ink-muted); }
.preview-banner {
  margin-bottom: 14px; padding: 10px 14px; border-radius: var(--radius-md);
  background: var(--bg-tint-gold); border: 1px dashed var(--border-gold);
  color: #7A5810; font-size: 13.5px;
}

.card {
  position: relative; background: var(--bg-card); border: 1px solid var(--border-warm);
  border-radius: var(--radius-lg); padding: 22px 20px 24px; margin-bottom: 18px;
  box-shadow: 0 3px 16px rgba(38, 35, 32, 0.04); scroll-margin-top: 62px; overflow: hidden;
}
.card-accent-bar {
  position: absolute; top: 0; left: 0; right: 0; height: 4px;
  background: linear-gradient(90deg, var(--red-deep) 0%, var(--red-primary) 55%, var(--gold-bright) 100%);
}
.section-header {
  display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between;
  gap: 10px; margin-bottom: 16px; padding-bottom: 12px; border-bottom: 1px solid var(--border-warm);
}
.section-kicker { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.section-kicker__label { font-size: 12.5px; font-weight: 700; letter-spacing: 0.08em; color: var(--red-primary); }
.section-title { margin: 0; font-family: var(--font-serif); font-size: 21px; line-height: 1.35; color: var(--ink-main); }
.section-badge {
  display: inline-flex; align-items: center; padding: 4px 11px; border-radius: 999px;
  background: var(--bg-tint-muted); color: var(--ink-muted); font-size: 12.5px; font-weight: 600;
}

.study-card, .news-card { font-size: var(--base-font-size); }
.issue-meta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 10px 0 12px; font-size: 13px; }
.meta-pill { display: inline-flex; align-items: center; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600; }
.meta-pill--crimson { background: var(--red-primary); color: #FFFFFF; }
.meta-pill--gold { background: var(--bg-tint-gold); border: 1px solid var(--border-gold); color: #845F08; }
.meta-text { color: var(--ink-muted); }
.meta-dot { color: var(--border-gold); }
.topic-title { margin: 0; font-family: var(--font-serif); font-size: 1.52em; line-height: 1.42; color: var(--ink-main); font-weight: 700; }
.topic-subtitle { margin: 8px 0 0; font-size: 0.94em; color: var(--ink-muted); line-height: 1.65; }
.topic-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.topic-tag { font-size: 12.5px; padding: 2px 9px; border-radius: 999px; background: var(--bg-tint-muted); color: var(--ink-muted); }

.lead-box {
  margin-top: 18px; padding: 14px 16px; border-radius: var(--radius-md);
  background: #FAF6EE; border: 1px solid #EDE2CE; border-left: 4px solid var(--red-primary);
}
.lead-box__label { font-size: 12.5px; font-weight: 700; letter-spacing: 0.08em; color: var(--red-primary); margin-bottom: 5px; }
.lead-box__text { margin: 0; color: var(--ink-body); line-height: 1.8; }

.quote-card {
  position: relative; margin: 20px 0 22px; padding: 18px 18px 16px 20px;
  background: linear-gradient(135deg, #FCF8EE 0%, #FAF3E2 100%);
  border: 1px solid var(--border-gold); border-left: 4px solid var(--gold-primary);
  border-radius: var(--radius-md);
}
.quote-card::after {
  content: "“"; position: absolute; top: 4px; right: 14px; font-family: Georgia, serif;
  font-size: 52px; line-height: 1; color: rgba(184, 134, 11, 0.18); pointer-events: none;
}
.quote-card__eyebrow { font-size: 12px; font-weight: 700; letter-spacing: 0.1em; color: var(--gold-primary); margin-bottom: 6px; }
.quote-card__text { margin: 0; font-family: var(--font-serif); font-size: 1.08em; line-height: 1.85; color: #3A2C16; font-weight: 600; }
.quote-card__source { margin-top: 10px; text-align: right; font-size: 0.86em; color: #7D6026; }

.study-content { margin-top: 18px; }
.study-block { margin-bottom: 24px; }
.study-block:last-child { margin-bottom: 8px; }
.study-heading {
  display: flex; align-items: baseline; gap: 9px; margin: 0 0 12px; padding-bottom: 7px;
  border-bottom: 1px solid #F1EAE0; font-family: var(--font-serif);
  font-size: 1.18em; line-height: 1.45; color: var(--red-deep);
}
.study-heading__idx {
  flex-shrink: 0; font-family: var(--font-sans); font-size: 12px; font-weight: 700;
  padding: 2px 7px; border-radius: 4px; background: var(--bg-tint-red);
  color: var(--red-primary); border: 1px solid #F2D6D4;
}
.study-paragraph { margin: 0 0 12px; color: var(--ink-body); line-height: 1.85; text-align: justify; }
.highlights-box {
  margin-top: 12px; padding: 13px 15px; border-radius: var(--radius-md);
  background: var(--bg-tint-red); border: 1px solid #F3D9D7; border-left: 3.5px solid var(--red-primary);
}
.highlights-box__title { font-size: 13px; font-weight: 700; color: var(--red-primary); letter-spacing: 0.05em; margin-bottom: 7px; }
.highlights-list { margin: 0; padding-left: 0; list-style: none; }
.highlights-list li { position: relative; padding-left: 16px; margin-bottom: 6px; font-size: 0.94em; line-height: 1.75; color: var(--ink-body); }
.highlights-list li:last-child { margin-bottom: 0; }
.highlights-list li::before { content: "◆"; position: absolute; left: 0; top: 2px; font-size: 9px; color: var(--red-primary); }

.reflection-box {
  margin-top: 22px; padding: 16px 17px; border-radius: var(--radius-md);
  background: linear-gradient(180deg, #FBF7EC 0%, #FAF3E3 100%);
  border: 1px solid var(--border-gold);
}
.reflection-box__header { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }
.reflection-box__badge {
  display: inline-block; padding: 2px 10px; border-radius: 999px;
  background: var(--gold-primary); color: #FFFFFF; font-size: 12.5px; font-weight: 700;
}
.reflection-box__sub { font-size: 12.5px; color: #7D6026; }
.reflection-box__text { margin: 0; color: var(--ink-main); line-height: 1.8; font-weight: 500; }

.references-box { margin-top: 18px; padding-top: 15px; border-top: 1px dashed var(--border-warm); }
.references-box__title { font-size: 13px; font-weight: 700; color: var(--ink-muted); margin-bottom: 8px; }
.references-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 7px; }
.ref-link { display: inline-flex; align-items: center; gap: 6px; font-size: 0.9em; color: var(--red-primary); line-height: 1.5; }
.ext-arrow { font-size: 0.9em; opacity: 0.8; }

.news-list { display: flex; flex-direction: column; gap: 12px; }
.news-item {
  padding: 14px 15px; border-radius: var(--radius-md);
  border: 1px solid var(--border-warm); background: #FFFEFC;
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.news-item:hover { border-color: var(--border-gold); box-shadow: 0 3px 12px rgba(166, 28, 28, 0.06); }
.news-item__meta { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 7px; }
.news-source-pill {
  display: inline-block; padding: 2px 9px; border-radius: 999px;
  background: var(--bg-tint-red); color: var(--red-primary); font-size: 12px; font-weight: 600;
}
.news-item__date { font-size: 12.5px; color: var(--ink-subtle); }
.news-item__title { margin: 0; font-size: 1.02em; line-height: 1.55; font-weight: 600; }
.news-item__title a { color: var(--ink-main); }
.news-item__title a:hover { color: var(--red-primary); text-decoration: none; }
.news-item__summary { margin: 6px 0 0; font-size: 0.88em; color: var(--ink-muted); line-height: 1.68; }
.news-item__footer { margin-top: 9px; text-align: right; }
.news-read-link { display: inline-flex; align-items: center; gap: 4px; font-size: 13px; font-weight: 600; color: var(--red-primary); }
.portal-bar {
  margin-top: 15px; padding-top: 13px; border-top: 1px dashed var(--border-warm);
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
}
.portal-bar__label { font-size: 13px; color: var(--ink-muted); }
.portal-bar__links { display: flex; flex-wrap: wrap; gap: 7px; }
.portal-chip {
  display: inline-flex; align-items: center; padding: 4px 11px; border-radius: 999px;
  background: var(--bg-tint-gold); border: 1px solid var(--border-gold);
  color: #7A5508; font-size: 12.5px; font-weight: 600;
}
.portal-chip:hover { background: #F5E9CE; text-decoration: none; }
.news-fallback { padding: 15px; border-radius: var(--radius-md); background: #FCF9F2; border: 1px solid var(--border-warm); }
.news-fallback__note { margin: 0 0 14px; font-size: 0.92em; color: var(--ink-muted); line-height: 1.75; }
.portal-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }
.portal-card {
  display: flex; flex-direction: column; justify-content: space-between; gap: 6px;
  padding: 13px 14px; border-radius: var(--radius-md); background: #FFFFFF;
  border: 1px solid var(--border-gold); text-decoration: none;
  transition: transform 0.12s ease, border-color 0.16s ease;
}
.portal-card:hover { border-color: var(--red-primary); text-decoration: none; transform: translateY(-1px); }
.portal-card__name { font-family: var(--font-serif); font-size: 16px; font-weight: 700; color: var(--ink-main); }
.portal-card__action { font-size: 12.5px; font-weight: 600; color: var(--red-primary); }

.btn-secondary {
  display: inline-flex; align-items: center; justify-content: center; min-height: 44px;
  padding: 9px 20px; border-radius: 999px; font-size: 14.5px; font-weight: 600;
  cursor: pointer; border: 1.5px solid var(--border-gold); background: #FFFFFF; color: var(--ink-main);
}
.btn-secondary:hover { background: var(--bg-tint-gold); }

.issue-pager { display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 18px; }
.pager-link {
  display: flex; flex-direction: column; gap: 4px; padding: 13px 14px;
  border-radius: var(--radius-md); background: var(--bg-card); border: 1px solid var(--border-warm);
  text-decoration: none; transition: border-color 0.16s ease;
}
.pager-link:hover { border-color: var(--red-primary); text-decoration: none; }
.pager-link--next { text-align: right; }
.pager-link__dir { font-size: 12px; font-weight: 700; color: var(--red-primary); }
.pager-link__title {
  font-size: 13.5px; color: var(--ink-main); font-weight: 600; line-height: 1.45;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}

.archive-toolbar { margin-bottom: 14px; }
.search-box { position: relative; display: flex; align-items: center; margin-bottom: 10px; }
.search-box__icon { position: absolute; left: 13px; font-size: 18px; color: var(--ink-subtle); pointer-events: none; }
.search-input {
  width: 100%; min-height: 44px; padding: 9px 38px 9px 36px; border-radius: 999px;
  border: 1.5px solid var(--border-warm); background: #FAF8F5; color: var(--ink-main);
  font-size: 14.5px; outline: none; transition: border-color 0.16s ease, background 0.16s ease;
}
.search-input:focus { border-color: var(--red-primary); background: #FFFFFF; }
.search-clear {
  position: absolute; right: 8px; width: 30px; height: 30px; border: none; border-radius: 50%;
  background: var(--bg-tint-muted); color: var(--ink-muted); font-size: 18px; line-height: 1; cursor: pointer;
}
.tag-filter-row { display: flex; flex-wrap: wrap; gap: 7px; }
.tag-chip {
  border: 1px solid var(--border-warm); background: #FAF8F5; color: var(--ink-muted);
  font-size: 12.5px; padding: 5px 12px; min-height: 32px; border-radius: 999px;
  cursor: pointer; transition: all 0.15s ease;
}
.tag-chip:hover { border-color: var(--red-primary); color: var(--red-primary); }
.tag-chip.is-active { background: var(--red-primary); border-color: var(--red-primary); color: #FFFFFF; font-weight: 600; }

.archive-list { display: flex; flex-direction: column; gap: 11px; }
.archive-item {
  display: block; padding: 14px 15px; border-radius: var(--radius-md);
  border: 1px solid var(--border-warm); background: #FFFEFC; text-decoration: none;
  color: inherit; transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.archive-item:hover { border-color: var(--red-primary); box-shadow: 0 3px 12px rgba(166, 28, 28, 0.07); text-decoration: none; }
.archive-item.is-current { border-color: var(--gold-bright); background: #FCF9F1; }
.archive-item__top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 7px; }
.archive-item__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
.archive-issue-no { font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 4px; background: var(--red-primary); color: #FFFFFF; }
.archive-date { font-size: 12.5px; color: var(--ink-subtle); }
.archive-cat-pill { font-size: 12px; padding: 1px 8px; border-radius: 999px; background: var(--bg-tint-muted); color: var(--ink-muted); }
.archive-current-badge {
  font-size: 12px; font-weight: 700; padding: 2px 9px; border-radius: 999px;
  background: var(--bg-tint-gold); border: 1px solid var(--border-gold); color: #845F08;
}
.archive-item__title { margin: 0; font-family: var(--font-serif); font-size: 16.5px; line-height: 1.48; color: var(--ink-main); }
.archive-item__summary { margin: 6px 0 0; font-size: 13.5px; color: var(--ink-muted); line-height: 1.6; }
.archive-item__foot { margin-top: 10px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.archive-item__tags { display: flex; flex-wrap: wrap; gap: 6px; }
.archive-mini-tag { font-size: 12px; color: var(--ink-subtle); }
.archive-item__go { font-size: 13px; font-weight: 600; color: var(--red-primary); }
.archive-empty { text-align: center; padding: 26px 14px; color: var(--ink-muted); font-size: 14px; }

.site-footer {
  margin-top: 10px; padding: 26px 16px 38px; border-top: 1px solid var(--border-warm);
  background: linear-gradient(180deg, #F5EFE6 0%, #EFE7DA 100%); text-align: center;
}
.footer-inner { max-width: 760px; margin: 0 auto; }
.footer-motto {
  display: inline-flex; align-items: center; gap: 8px; font-family: var(--font-serif);
  font-size: 15px; font-weight: 700; letter-spacing: 0.14em; color: var(--red-deep); margin-bottom: 10px;
}
.footer-branch { margin: 0; font-size: 14px; font-weight: 600; color: var(--ink-main); }
.footer-parent { margin: 4px 0 0; font-size: 12.5px; color: var(--ink-muted); }
.footer-note { margin: 12px 0 0; font-size: 12px; color: var(--ink-subtle); }

.back-to-top {
  position: fixed; right: 16px; bottom: 22px; z-index: 95; width: 44px; height: 44px;
  border-radius: 50%; border: 1px solid var(--border-gold);
  background: rgba(166, 28, 28, 0.92); color: #FFFDF8; font-size: 18px; font-weight: 700;
  cursor: pointer; box-shadow: 0 4px 12px rgba(127, 20, 20, 0.28);
  opacity: 0; pointer-events: none; transform: translateY(8px);
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.back-to-top.is-visible { opacity: 1; pointer-events: auto; transform: translateY(0); }

@media (max-width: 560px) {
  .site-header { padding: 16px 12px 16px; }
  .header-inner { padding: 14px 12px 12px; }
  .header-toolbar { justify-content: center; }
  .card { padding: 18px 15px 20px; }
  .issue-pager { grid-template-columns: 1fr; }
  .nav-link { font-size: 13px; }
}
@media print {
  .reading-progress, .sticky-nav, .font-switcher, .back-to-top, .archive-toolbar { display: none !important; }
  body { background: #FFFFFF; }
  .card { box-shadow: none; break-inside: avoid; }
}
"""

CSS_QUIZ = r"""
:root {
  --ok: #1E6B45; --ok-bg: #EEF7F1; --ok-border: #B7DEC6;
  --err: #B3261E; --err-bg: #FCEEEE; --err-border: #F1B9B6;
}
.quiz-card { font-size: var(--base-font-size); }
.quiz-intro { margin: 0 0 16px; font-size: 0.9em; color: var(--ink-muted); }
.quiz-list { display: flex; flex-direction: column; gap: 16px; }
.quiz-item {
  padding: 16px 15px; border-radius: var(--radius-md);
  border: 1px solid var(--border-warm); background: #FFFEFC; scroll-margin-top: 72px;
}
.quiz-item.is-unanswered { border-color: var(--err); box-shadow: 0 0 0 2px rgba(179, 38, 30, 0.12); }
.quiz-item__head { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin-bottom: 9px; }
.quiz-item__num { font-size: 13px; font-weight: 700; color: var(--ink-main); }
.quiz-type { font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.quiz-type--single { background: var(--bg-tint-red); color: var(--red-primary); }
.quiz-type--multi { background: var(--bg-tint-gold); border: 1px solid var(--border-gold); color: #845F08; }
.quiz-item__hint { font-size: 12px; color: var(--ink-subtle); }
.quiz-item__status { margin-left: auto; font-size: 12.5px; font-weight: 700; }
.quiz-item__status.is-ok { color: var(--ok); }
.quiz-item__status.is-err { color: var(--err); }
.quiz-item__question { margin: 0 0 12px; font-weight: 600; color: var(--ink-main); line-height: 1.68; }
.quiz-options { display: flex; flex-direction: column; gap: 9px; }
.quiz-option {
  display: flex; align-items: flex-start; gap: 10px; width: 100%; min-height: 46px;
  padding: 11px 13px; border-radius: var(--radius-md); border: 1.5px solid var(--border-warm);
  background: #FFFFFF; color: var(--ink-body); font-size: 0.95em; line-height: 1.55;
  text-align: left; cursor: pointer; transition: border-color 0.15s ease, background 0.15s ease;
}
.quiz-option:hover:not(:disabled) { border-color: #D29A9A; background: #FFFBF9; }
.quiz-option__key {
  flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center;
  width: 24px; height: 24px; margin-top: 1px; font-size: 12.5px; font-weight: 700;
  border: 1.5px solid #C9BEB0; color: var(--ink-muted); background: #FAF8F5;
}
.quiz-option--single .quiz-option__key { border-radius: 50%; }
.quiz-option--multiple .quiz-option__key { border-radius: 6px; }
.quiz-option__text { flex: 1; }
.quiz-option__mark { flex-shrink: 0; font-size: 12px; font-weight: 700; align-self: center; }
.quiz-option.is-selected { border-color: var(--red-primary); background: var(--bg-tint-red); }
.quiz-option.is-selected .quiz-option__key { border-color: var(--red-primary); background: var(--red-primary); color: #FFFFFF; }
.quiz-option.is-correct { border-color: var(--ok); background: var(--ok-bg); }
.quiz-option.is-correct .quiz-option__key { border-color: var(--ok); background: var(--ok); color: #FFFFFF; }
.quiz-option.is-correct .quiz-option__mark, .quiz-option.is-missed .quiz-option__mark { color: var(--ok); }
.quiz-option.is-missed { border-color: var(--ok); border-style: dashed; background: #F4FBF6; }
.quiz-option.is-missed .quiz-option__key { border-color: var(--ok); color: var(--ok); }
.quiz-option.is-wrong { border-color: var(--err); background: var(--err-bg); }
.quiz-option.is-wrong .quiz-option__key { border-color: var(--err); background: var(--err); color: #FFFFFF; }
.quiz-option.is-wrong .quiz-option__mark { color: var(--err); }
.quiz-option:disabled { cursor: default; }
.quiz-explanation {
  margin-top: 12px; padding: 12px 14px; border-radius: var(--radius-sm);
  background: #FAF7F0; border: 1px solid #EAE0CC; font-size: 0.89em; line-height: 1.72; color: var(--ink-body);
}
.quiz-explanation__ans { font-weight: 700; color: var(--red-deep); margin-bottom: 4px; }
.quiz-alert {
  margin-top: 14px; padding: 11px 14px; border-radius: var(--radius-sm);
  background: var(--err-bg); border: 1px solid var(--err-border); color: var(--err); font-size: 13.5px; font-weight: 500;
}
.quiz-actions { margin-top: 18px; display: flex; flex-wrap: wrap; gap: 10px; }
.btn-primary {
  display: inline-flex; align-items: center; justify-content: center; min-height: 46px;
  padding: 10px 22px; border-radius: 999px; font-size: 15px; font-weight: 600; cursor: pointer;
  border: none; background: linear-gradient(135deg, var(--red-primary), var(--red-deep));
  color: #FFFFFF; box-shadow: 0 3px 10px rgba(166, 28, 28, 0.24);
}
.btn-primary:hover { background: var(--red-deep); }
.quiz-result-wrap { margin-top: 20px; }
.quiz-score-banner {
  padding: 14px 16px; border-radius: var(--radius-md);
  background: var(--ok-bg); border: 1px solid var(--ok-border); color: #164F33; margin-bottom: 14px;
}
.quiz-score-banner__main { font-size: 17px; font-weight: 700; margin-bottom: 4px; }
.quiz-score-banner__tip { font-size: 13.5px; }
.cert-card {
  position: relative; padding: 20px 18px 18px; border-radius: 12px;
  background: linear-gradient(160deg, #FFFDF8 0%, #FAF3E3 100%);
  border: 2px solid var(--gold-bright);
  box-shadow: inset 0 0 0 4px #FFFDF8, inset 0 0 0 5px rgba(184, 134, 11, 0.35), 0 4px 16px rgba(139, 98, 12, 0.1);
}
.cert-card__head {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding-bottom: 11px; margin-bottom: 12px; border-bottom: 1px solid rgba(184, 134, 11, 0.3);
}
.cert-card__brand { font-family: var(--font-serif); font-size: 17px; font-weight: 700; color: var(--red-deep); letter-spacing: 0.05em; }
.cert-card__seal {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px;
  border-radius: 999px; background: var(--red-primary); color: #FFF8E6; font-size: 12px; font-weight: 700;
}
.cert-grid { display: grid; grid-template-columns: 1fr; gap: 7px; font-size: 13.5px; }
.cert-row { display: flex; gap: 8px; line-height: 1.6; }
.cert-row__k { flex-shrink: 0; width: 72px; color: var(--ink-muted); font-weight: 600; }
.cert-row__v { color: var(--ink-main); font-weight: 500; }
.cert-row__v--score { color: var(--red-primary); font-weight: 700; }
.cert-card__foot {
  margin-top: 13px; padding-top: 10px; border-top: 1px dashed rgba(184, 134, 11, 0.35);
  display: flex; flex-wrap: wrap; justify-content: space-between; gap: 6px; font-size: 12px; color: #7D6026;
}
@media print {
  .quiz-actions { display: none !important; }
}
"""

JS_BASE = r"""
(function () {
  "use strict";
  function getLS(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function setLS(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {} }

  var FONT_KEY = "cqu_seba_font_size";
  var validSizes = { normal: true, large: true, xlarge: true };
  var fontBtns = document.querySelectorAll(".font-btn[data-size]");
  function applyFontSize(size, persist) {
    if (!validSizes[size]) size = "normal";
    document.documentElement.setAttribute("data-font-size", size);
    for (var i = 0; i < fontBtns.length; i++) {
      var active = fontBtns[i].getAttribute("data-size") === size;
      fontBtns[i].classList.toggle("is-active", active);
      fontBtns[i].setAttribute("aria-pressed", active ? "true" : "false");
    }
    if (persist) setLS(FONT_KEY, size);
  }
  applyFontSize(getLS(FONT_KEY) || "normal", false);
  for (var f = 0; f < fontBtns.length; f++) {
    fontBtns[f].addEventListener("click", function () {
      applyFontSize(this.getAttribute("data-size"), true);
    });
  }

  var progressBar = document.getElementById("reading-progress-bar");
  var backBtn = document.getElementById("back-to-top");
  var navLinks = document.querySelectorAll(".sticky-nav .nav-link");
  var sections = [];
  for (var n = 0; n < navLinks.length; n++) {
    var href = navLinks[n].getAttribute("href") || "";
    if (href.charAt(0) === "#") {
      var target = document.getElementById(href.slice(1));
      if (target) sections.push({ id: href.slice(1), el: target, link: navLinks[n] });
    }
  }
  function setActiveNav(id) {
    for (var i = 0; i < sections.length; i++) {
      sections[i].link.classList.toggle("is-active", sections[i].id === id);
    }
  }
  var ticking = false;
  function onScrollUpdate() {
    ticking = false;
    var y = window.pageYOffset || document.documentElement.scrollTop || 0;
    var h = document.documentElement.scrollHeight - window.innerHeight;
    if (progressBar) {
      var pct = h > 0 ? Math.min(100, Math.max(0, (y / h) * 100)) : 0;
      progressBar.style.width = pct.toFixed(2) + "%";
    }
    if (backBtn) backBtn.classList.toggle("is-visible", y > 360);
    if (sections.length) {
      if (h > 0 && y >= h - 40) { setActiveNav(sections[sections.length - 1].id); return; }
      var activeId = sections[0].id;
      for (var i = 0; i < sections.length; i++) {
        if (sections[i].el.getBoundingClientRect().top <= 120) activeId = sections[i].id;
      }
      setActiveNav(activeId);
    }
  }
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(onScrollUpdate); }
  }, { passive: true });
  onScrollUpdate();
  if (backBtn) {
    backBtn.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  var searchInput = document.getElementById("archive-search");
  var searchClear = document.getElementById("archive-search-clear");
  var tagBtns = document.querySelectorAll("#archive-tag-filters .tag-chip");
  var archiveItems = document.querySelectorAll("#archive-list .archive-item");
  var archiveCount = document.getElementById("archive-count");
  var archiveEmpty = document.getElementById("archive-empty");
  var archiveReset = document.getElementById("archive-reset-btn");
  var activeTag = "";

  function filterArchive() {
    var kw = searchInput ? searchInput.value.trim().toLowerCase() : "";
    if (searchClear) searchClear.hidden = kw.length === 0;
    var visible = 0;
    for (var i = 0; i < archiveItems.length; i++) {
      var item = archiveItems[i];
      var blob = item.getAttribute("data-search") || "";
      var tagsStr = item.getAttribute("data-tags") || "";
      var tagList = tagsStr ? tagsStr.split("|") : [];
      var show = (!kw || blob.indexOf(kw) !== -1) && (!activeTag || tagList.indexOf(activeTag) !== -1);
      item.hidden = !show;
      if (show) visible++;
    }
    if (archiveCount) {
      archiveCount.textContent = (kw || activeTag)
        ? ("匹配 " + visible + " / " + archiveItems.length + " 期")
        : ("共 " + archiveItems.length + " 期");
    }
    if (archiveEmpty) archiveEmpty.hidden = visible > 0;
  }
  if (searchInput) searchInput.addEventListener("input", filterArchive);
  if (searchClear) {
    searchClear.addEventListener("click", function () {
      if (searchInput) { searchInput.value = ""; searchInput.focus(); }
      filterArchive();
    });
  }
  for (var t = 0; t < tagBtns.length; t++) {
    tagBtns[t].addEventListener("click", function () {
      activeTag = this.getAttribute("data-tag") || "";
      for (var j = 0; j < tagBtns.length; j++) {
        var on = tagBtns[j] === this;
        tagBtns[j].classList.toggle("is-active", on);
        tagBtns[j].setAttribute("aria-pressed", on ? "true" : "false");
      }
      filterArchive();
    });
  }
  if (archiveReset) {
    archiveReset.addEventListener("click", function () {
      activeTag = "";
      if (searchInput) searchInput.value = "";
      for (var j = 0; j < tagBtns.length; j++) {
        var isAll = (tagBtns[j].getAttribute("data-tag") || "") === "";
        tagBtns[j].classList.toggle("is-active", isAll);
        tagBtns[j].setAttribute("aria-pressed", isAll ? "true" : "false");
      }
      filterArchive();
    });
  }
})();
"""

JS_QUIZ = r"""
(function () {
  "use strict";
  function getLS(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function setLS(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {} }
  function delLS(k) { try { window.localStorage.removeItem(k); } catch (e) {} }

  var dataNode = document.getElementById("page-data");
  if (!dataNode) return;
  var pageData = null;
  try { pageData = JSON.parse(dataNode.textContent || "{}"); } catch (e) { return; }
  if (!pageData || !Array.isArray(pageData.quiz) || !pageData.quiz.length) return;

  var quizData = pageData.quiz;
  var meta = pageData.meta || {};
  var storageKey = "cqu_seba_quiz_v1_" + (meta.issueCode || "001");
  var selections = {};
  var submitted = false;
  var quizById = {};
  for (var qi = 0; qi < quizData.length; qi++) {
    quizById[quizData[qi].id] = quizData[qi];
    selections[quizData[qi].id] = [];
  }

  var progressBadge = document.getElementById("quiz-progress-badge");
  var alertBox = document.getElementById("quiz-alert");
  var submitBtn = document.getElementById("quiz-submit-btn");
  var resetBtn = document.getElementById("quiz-reset-btn");
  var resultWrap = document.getElementById("quiz-result-wrap");
  var scoreBanner = document.getElementById("quiz-score-banner");
  var certCard = document.getElementById("cert-card");
  var optionBtns = document.querySelectorAll(".quiz-option[data-qid]");

  function pad2(n) { return n < 10 ? "0" + n : String(n); }
  function formatNow() {
    var d = new Date();
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) +
      " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
  }
  function createEl(tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }
  function updateProgress() {
    var answered = 0;
    for (var i = 0; i < quizData.length; i++) {
      if ((selections[quizData[i].id] || []).length > 0) answered++;
    }
    if (progressBadge) {
      progressBadge.textContent = submitted ? "已完成测验" : ("已答 " + answered + " / " + quizData.length + " 题");
    }
  }
  function syncOptionUI(qid) {
    var chosen = selections[qid] || [];
    var itemEl = document.querySelector('.quiz-item[data-qid="' + qid + '"]');
    if (itemEl) itemEl.classList.remove("is-unanswered");
    var btns = document.querySelectorAll('.quiz-option[data-qid="' + qid + '"]');
    for (var i = 0; i < btns.length; i++) {
      var isSel = chosen.indexOf(btns[i].getAttribute("data-key")) !== -1;
      btns[i].classList.toggle("is-selected", isSel);
      btns[i].setAttribute("aria-pressed", isSel ? "true" : "false");
    }
  }
  function showAlert(msg) {
    if (!alertBox) return;
    alertBox.hidden = !msg;
    alertBox.textContent = msg || "";
  }
  function renderCertificate(score, total, pct, completedAt) {
    if (!scoreBanner || !certCard || !resultWrap) return;
    var remark = pct === 100
      ? "满分通关！理论掌握扎实，继续保持优良学风！"
      : (pct >= 75 ? "成绩优良！可结合错题解析进一步巩固相关要点。" : "已完成本期自测！建议对照上方答案解析与专题原文查漏补缺。");
    scoreBanner.innerHTML = "";
    scoreBanner.appendChild(createEl("div", "quiz-score-banner__main", "本次随堂测验：答对 " + score + " / " + total + " 题（正确率 " + pct + "%）"));
    scoreBanner.appendChild(createEl("div", "quiz-score-banner__tip", remark));

    certCard.innerHTML = "";
    var head = createEl("div", "cert-card__head");
    head.appendChild(createEl("div", "cert-card__brand", (meta.siteTitle || "党务微学堂") + " · 学习完成凭证"));
    head.appendChild(createEl("span", "cert-card__seal", "★ 已完成"));
    certCard.appendChild(head);

    var grid = createEl("div", "cert-grid");
    var rows = [
      ["所属支部", meta.branchName || "", false],
      ["学习期次", "第 " + (meta.issueCode || "001") + " 期（" + (meta.publishDateCn || "") + "）", false],
      ["本期专题", meta.title || "", false],
      ["测验成绩", "答对 " + score + " / " + total + " 题（正确率 " + pct + "%）", true],
      ["完成时间", completedAt, false]
    ];
    for (var r = 0; r < rows.length; r++) {
      var row = createEl("div", "cert-row");
      row.appendChild(createEl("span", "cert-row__k", rows[r][0]));
      row.appendChild(createEl("span", rows[r][2] ? "cert-row__v cert-row__v--score" : "cert-row__v", rows[r][1]));
      grid.appendChild(row);
    }
    certCard.appendChild(grid);

    var foot = createEl("div", "cert-card__foot");
    foot.appendChild(createEl("span", "", meta.footerNote || ""));
    foot.appendChild(createEl("span", "", "可截图留存作为线上自学打卡凭证"));
    certCard.appendChild(foot);
    resultWrap.hidden = false;
  }
  function gradeQuiz(completedAt, persist) {
    submitted = true;
    showAlert("");
    var score = 0;
    for (var i = 0; i < quizData.length; i++) {
      var q = quizData[i];
      var chosen = (selections[q.id] || []).slice().sort();
      var correct = (q.answer || []).slice().sort();
      var isRight = chosen.length === correct.length && chosen.every(function (v, idx) { return v === correct[idx]; });
      if (isRight) score++;
      var itemEl = document.querySelector('.quiz-item[data-qid="' + q.id + '"]');
      if (!itemEl) continue;
      itemEl.classList.remove("is-unanswered");
      var statusEl = itemEl.querySelector('[data-role="status"]');
      if (statusEl) {
        statusEl.textContent = isRight ? "✓ 回答正确" : "✗ 回答有误";
        statusEl.className = "quiz-item__status " + (isRight ? "is-ok" : "is-err");
      }
      var btns = itemEl.querySelectorAll(".quiz-option");
      for (var b = 0; b < btns.length; b++) {
        var key = btns[b].getAttribute("data-key");
        var inC = chosen.indexOf(key) !== -1;
        var inA = correct.indexOf(key) !== -1;
        var mark = btns[b].querySelector(".quiz-option__mark");
        btns[b].disabled = true;
        btns[b].classList.remove("is-selected", "is-correct", "is-missed", "is-wrong");
        if (inA && inC) { btns[b].classList.add("is-correct"); if (mark) mark.textContent = "✓ 正确"; }
        else if (inA) { btns[b].classList.add("is-missed"); if (mark) mark.textContent = "✓ 正确答案"; }
        else if (inC) { btns[b].classList.add("is-wrong"); if (mark) mark.textContent = "✗ 错选"; }
        else if (mark) { mark.textContent = ""; }
      }
      var expEl = itemEl.querySelector('[data-role="explanation"]');
      if (expEl) {
        expEl.innerHTML = "";
        expEl.appendChild(createEl("div", "quiz-explanation__ans", "正确答案：" + correct.join("、") + "　｜　你的作答：" + (chosen.length ? chosen.join("、") : "未作答")));
        if (q.explanation) expEl.appendChild(createEl("div", "", "答案解析：" + q.explanation));
        expEl.hidden = false;
      }
    }
    var total = quizData.length;
    var pct = Math.round((score / total) * 100);
    var ts = completedAt || formatNow();
    renderCertificate(score, total, pct, ts);
    if (submitBtn) submitBtn.hidden = true;
    if (resetBtn) resetBtn.hidden = false;
    updateProgress();
    if (persist) setLS(storageKey, JSON.stringify({ answers: selections, submitted: true, score: score, total: total, completedAt: ts }));
  }

  for (var oi = 0; oi < optionBtns.length; oi++) {
    optionBtns[oi].addEventListener("click", function () {
      if (submitted) return;
      var qid = this.getAttribute("data-qid");
      var key = this.getAttribute("data-key");
      var q = quizById[qid];
      if (!q) return;
      if (q.type === "multiple") {
        var list = selections[qid] || [];
        var pos = list.indexOf(key);
        if (pos === -1) list.push(key); else list.splice(pos, 1);
        list.sort();
        selections[qid] = list;
      } else {
        selections[qid] = [key];
      }
      syncOptionUI(qid);
      showAlert("");
      updateProgress();
    });
  }
  if (submitBtn) {
    submitBtn.addEventListener("click", function () {
      if (submitted) return;
      var missing = [];
      var firstEl = null;
      for (var i = 0; i < quizData.length; i++) {
        var q = quizData[i];
        var itemEl = document.querySelector('.quiz-item[data-qid="' + q.id + '"]');
        if ((selections[q.id] || []).length === 0) {
          missing.push(i + 1);
          if (itemEl) { itemEl.classList.add("is-unanswered"); if (!firstEl) firstEl = itemEl; }
        } else if (itemEl) {
          itemEl.classList.remove("is-unanswered");
        }
      }
      if (missing.length) {
        showAlert("还有第 " + missing.join("、") + " 题尚未作答，请全部完成后再提交答卷。");
        if (firstEl) firstEl.scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }
      gradeQuiz(formatNow(), true);
      if (resultWrap) resultWrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }
  if (resetBtn) {
    resetBtn.addEventListener("click", function () {
      submitted = false;
      showAlert("");
      delLS(storageKey);
      for (var i = 0; i < quizData.length; i++) {
        var q = quizData[i];
        selections[q.id] = [];
        var itemEl = document.querySelector('.quiz-item[data-qid="' + q.id + '"]');
        if (!itemEl) continue;
        itemEl.classList.remove("is-unanswered");
        var st = itemEl.querySelector('[data-role="status"]');
        if (st) { st.textContent = ""; st.className = "quiz-item__status"; }
        var exp = itemEl.querySelector('[data-role="explanation"]');
        if (exp) { exp.hidden = true; exp.innerHTML = ""; }
        var btns = itemEl.querySelectorAll(".quiz-option");
        for (var b = 0; b < btns.length; b++) {
          btns[b].disabled = false;
          btns[b].classList.remove("is-selected", "is-correct", "is-missed", "is-wrong");
          btns[b].setAttribute("aria-pressed", "false");
          var mark = btns[b].querySelector(".quiz-option__mark");
          if (mark) mark.textContent = "";
        }
      }
      if (resultWrap) resultWrap.hidden = true;
      if (submitBtn) submitBtn.hidden = false;
      if (resetBtn) resetBtn.hidden = true;
      updateProgress();
      var sec = document.getElementById("section-quiz");
      if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }
  var savedRaw = getLS(storageKey);
  if (savedRaw) {
    try {
      var saved = JSON.parse(savedRaw);
      if (saved && saved.submitted && saved.answers && typeof saved.answers === "object") {
        var validAll = true;
        for (var si = 0; si < quizData.length; si++) {
          var qidS = quizData[si].id;
          if (!Array.isArray(saved.answers[qidS])) { validAll = false; break; }
          selections[qidS] = saved.answers[qidS].slice();
          syncOptionUI(qidS);
        }
        if (validAll) gradeQuiz(saved.completedAt || formatNow(), false);
      }
    } catch (e) {}
  } else {
    updateProgress();
  }
})();
"""


def build_quiz_payload(
    config: dict[str, Any],
    issue: dict[str, Any],
    quiz_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build sanitized JSON payload consumed by optional inline quiz script."""
    site_cfg = config.get("site", {})
    quiz_list: list[dict[str, Any]] = []
    for idx, q in enumerate(quiz_items, start=1):
        qid = str(q.get("id") or f"q{idx}")
        qtype = "multiple" if str(q.get("type", "single")).lower() == "multiple" else "single"
        answers = sorted(
            {str(a).strip().upper() for a in q.get("answer", []) if str(a).strip()}
        )
        quiz_list.append(
            {
                "id": qid,
                "type": qtype,
                "answer": answers,
                "explanation": str(q.get("explanation", "") or "").strip(),
            }
        )

    return {
        "meta": {
            "issueCode": issue["issue_code"],
            "publishDateCn": format_cn_date(issue["publish_date"]),
            "title": issue["title"],
            "branchName": str(
                site_cfg.get("branch_name", "重庆大学经济与工商管理学院本科生第三党支部")
            ),
            "siteTitle": str(site_cfg.get("site_title", "红岩经管 · 党务微学堂")),
            "footerNote": str(site_cfg.get("footer_note", "学思想 · 强党性 · 重实践 · 建新功")),
        },
        "quiz": quiz_list,
    }


def render_page_html(
    config: dict[str, Any],
    issue: dict[str, Any],
    issues_asc: list[dict[str, Any]],
    *,
    is_issue_page: bool,
    is_preview: bool = False,
) -> str:
    """Render a complete standalone static HTML page for an issue."""
    site_cfg = config.get("site", {})
    news_cfg = config.get("news_settings", {})

    site_title = str(site_cfg.get("site_title", "红岩经管 · 党务微学堂"))
    subtitle = str(site_cfg.get("subtitle", "重庆大学经济与工商管理学院本科生第三党支部 · 线上学习专栏"))
    branch_name = str(site_cfg.get("branch_name", "重庆大学经济与工商管理学院本科生第三党支部"))
    parent_org = str(site_cfg.get("parent_org", "中共重庆大学经济与工商管理学院委员会"))
    footer_note = str(site_cfg.get("footer_note", "学思想 · 强党性 · 重实践 · 建新功"))
    portal_links = (
        news_cfg.get("portal_links")
        if isinstance(news_cfg.get("portal_links"), list)
        else DEFAULT_PORTAL_LINKS
    )

    topic = issue.get("topic_snapshot", {})
    quiz_items = extract_quiz_items(topic)
    has_quiz = len(quiz_items) > 0

    issue_code = issue["issue_code"]
    cn_date = format_cn_date(issue["publish_date"])
    page_title = f"第{issue_code}期 · {issue['title']} - {site_title}"
    meta_desc = issue.get("summary") or subtitle
    issues_desc = list(reversed(issues_asc))

    return_bar_html = ""
    if is_issue_page:
        return_bar_html = (
            '<div class="issue-return-bar">'
            '<a class="btn-return-latest" href="../index.html">← 返回最新一期</a>'
            f'<span class="issue-page-hint">正在查阅永久归档页 · 第 {esc(issue_code)} 期（{esc(cn_date)}）</span>'
            "</div>"
        )

    preview_banner_html = ""
    if is_preview:
        preview_banner_html = (
            '<div class="preview-banner">'
            "本地预览模式：当前展示预置第 001 期专题内容（尚未正式写入 data/archive.json）。"
            "</div>"
        )

    nav_links_html = (
        '<a class="nav-link is-active" href="#section-study">本期精读</a>'
        '<a class="nav-link" href="#section-news">官媒速递</a>'
        + ('<a class="nav-link" href="#section-quiz">随堂微测</a>' if has_quiz else "")
        + '<a class="nav-link" href="#section-archive">往期归档</a>'
    )
    nav_inner_cls = "sticky-nav__inner sticky-nav__inner--four" if has_quiz else "sticky-nav__inner"

    study_html = render_study_section(issue)
    news_html = render_news_section(issue, portal_links)
    quiz_html = render_quiz_section(quiz_items) if has_quiz else ""
    pager_html = render_issue_pager(issue, issues_asc, is_issue_page=is_issue_page)
    archive_html = render_archive_section(
        issue,
        issues_desc,
        is_issue_page=is_issue_page,
        section_num="04" if has_quiz else "03",
    )

    css_text = minify_css(CSS_BASE + (CSS_QUIZ if has_quiz else ""))
    quiz_scripts_html = ""
    if has_quiz:
        payload_json = safe_json_for_script(build_quiz_payload(config, issue, quiz_items))
        quiz_scripts_html = (
            f'\n<script type="application/json" id="page-data">{payload_json}</script>'
            f"\n<script>{JS_QUIZ.strip()}</script>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-font-size="normal">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#A61C1C">
<meta name="description" content="{esc(meta_desc)}">
<title>{esc(page_title)}</title>
<link rel="icon" type="image/svg+xml" href="{FAVICON_DATA_URI}">
<script>try{{var s=localStorage.getItem("cqu_seba_font_size");if(s==="normal"||s==="large"||s==="xlarge")document.documentElement.setAttribute("data-font-size",s);}}catch(e){{}}</script>
<style>{css_text}</style>
</head>
<body>
<div class="reading-progress" aria-hidden="true"><div class="reading-progress__bar" id="reading-progress-bar"></div></div>

<header class="site-header">
  <div class="header-inner">
    {render_corner_scroll_svg("header-corner--tl")}
    {render_corner_scroll_svg("header-corner--tr")}
    <div class="header-org">
      {render_star_emblem_svg(22, "star-emblem")}
      <span>{esc(branch_name)}</span>
    </div>
    <h1 class="site-title">{esc(site_title)}</h1>
    <p class="site-subtitle">{esc(subtitle)}</p>
    <div class="header-toolbar">
      <div class="header-issue-pill">第 {esc(issue_code)} 期 · {esc(cn_date)}</div>
      <div class="font-switcher" role="group" aria-label="阅读字号调节">
        <span class="font-switcher__label">字号</span>
        <button type="button" class="font-btn is-active" data-size="normal" aria-pressed="true">标准</button>
        <button type="button" class="font-btn" data-size="large" aria-pressed="false">较大</button>
        <button type="button" class="font-btn" data-size="xlarge" aria-pressed="false">大号</button>
      </div>
    </div>
  </div>
</header>

<nav class="sticky-nav" aria-label="页面导航">
  <div class="{nav_inner_cls}">{nav_links_html}</div>
</nav>

<main class="container">
  {return_bar_html}
  {preview_banner_html}
  {study_html}
  {news_html}
  {quiz_html}
  {pager_html}
  {archive_html}
</main>

<footer class="site-footer">
  <div class="footer-inner">
    <div class="footer-motto">
      {render_star_emblem_svg(18, "star-emblem")}
      <span>{esc(footer_note)}</span>
    </div>
    <p class="footer-branch">{esc(branch_name)}</p>
    <p class="footer-parent">{esc(parent_org)}</p>
    <p class="footer-note">本专栏仅供支部内部线上党务学习交流使用 · 轻量化纯静态页面</p>
  </div>
</footer>

<button type="button" class="back-to-top" id="back-to-top" aria-label="返回顶部" title="返回顶部">↑</button>
<script>{JS_BASE.strip()}</script>{quiz_scripts_html}
</body>
</html>
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments according to the shared contract."""
    parser = argparse.ArgumentParser(
        description="生成重庆大学经济与工商管理学院本科生第三党支部静态党务学习微站（零外部依赖）。"
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="项目根目录路径（默认自动定位 scripts/ 的上一级目录）",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--publish-next",
        action="store_true",
        help="发布下一期专题，写入 data/archive.json 并重新生成整站",
    )
    mode_group.add_argument(
        "--rebuild-only",
        action="store_true",
        help="仅根据现有归档重新生成静态页面，不修改 data/archive.json（默认行为）",
    )
    parser.add_argument(
        "--topic-id",
        type=str,
        default="",
        help="可选：指定要发布的专题 ID（例如 topic-003），不推进自动轮换游标",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="强制执行发布，即使 data/config.json 中 schedule.enabled 为 false",
    )
    parser.add_argument(
        "--site-url",
        type=str,
        default="",
        help="可选：覆盖 data/config.json 中的 site.site_url（便于 GitHub Actions 动态注入 Pages 网址）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    project_root = args.project_root.resolve()
    data_dir = project_root / "data"
    dist_dir = project_root / "dist"
    issues_dir = dist_dir / "issues"

    config_path = data_dir / "config.json"
    topics_path = data_dir / "topics.json"
    archive_path = data_dir / "archive.json"
    news_cache_path = data_dir / "latest_news_cache.json"

    try:
        config = load_json_file(config_path, required=True)
        topics_doc = load_json_file(topics_path, required=True)
        archive = load_json_file(
            archive_path,
            required=False,
            default={"schema_version": 1, "last_topic_index": 0, "issues": []},
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"❌ 读取数据失败：{exc}", file=sys.stderr)
        return 1

    raw_topics = topics_doc.get("topics") if isinstance(topics_doc, dict) else None
    if not isinstance(raw_topics, list) or not raw_topics:
        print(f"❌ {topics_path} 中未找到有效专题列表（topics 为空）。", file=sys.stderr)
        return 1

    topics = sort_topics([t for t in raw_topics if isinstance(t, dict)])
    topics_by_id = {str(t.get("id", "")): t for t in topics if t.get("id")}

    if not isinstance(archive, dict):
        archive = {"schema_version": 1, "last_topic_index": 0, "issues": []}
    archive.setdefault("schema_version", 1)
    if not isinstance(archive.get("issues"), list):
        archive["issues"] = []

    raw_last_idx = archive.get("last_topic_index", 0)
    last_topic_index = int(raw_last_idx) if isinstance(raw_last_idx, int) else 0

    site_cfg = config.get("site", {}) if isinstance(config.get("site"), dict) else {}
    schedule_cfg = config.get("schedule", {}) if isinstance(config.get("schedule"), dict) else {}
    schedule_enabled = bool(schedule_cfg.get("enabled", True))
    pause_reason = str(schedule_cfg.get("pause_reason", "") or "").strip()

    override_site_url = (args.site_url or "").strip()
    effective_site_url = normalize_site_url(
        override_site_url if override_site_url else str(site_cfg.get("site_url", "") or "")
    )
    requested_topic_id = (args.topic_id or "").strip()

    _, news_items = load_news_cache(news_cache_path)

    paused = False
    published_new_issue = False
    is_preview = False

    if args.publish_next:
        if not schedule_enabled and not args.force:
            paused = True
            published_new_issue = False
            reason_display = pause_reason or "schedule.enabled 为 false"
            print(f"⏸️  当前处于暂停出刊状态（原因：{reason_display}），未新增期次，仅同步重建现有站点。")
        else:
            if requested_topic_id:
                selected_topic = topics_by_id.get(requested_topic_id)
                if not selected_topic:
                    available = ", ".join(topics_by_id.keys())
                    print(
                        f"❌ 未找到指定专题 ID：{requested_topic_id}。可选 ID：{available}",
                        file=sys.stderr,
                    )
                    return 1
            else:
                selected_topic = topics[last_topic_index % len(topics)]
                archive["last_topic_index"] = last_topic_index + 1

            existing_nos = [
                int(item.get("issue_no", 0))
                for item in archive["issues"]
                if isinstance(item, dict) and str(item.get("issue_no", "")).isdigit()
            ]
            next_issue_no = max(existing_nos, default=0) + 1
            today_bj = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")

            new_issue = build_issue_entry(
                issue_no=next_issue_no,
                publish_date=today_bj,
                topic=selected_topic,
                news_items=news_items,
            )
            archive["issues"].append(new_issue)
            write_json_file(archive_path, archive)
            published_new_issue = True
            print(
                f"🆕 已发布第 {new_issue['issue_code']} 期：{new_issue['title']}（{today_bj}），"
                f"官媒速递 {len(news_items)} 篇。"
            )
    else:
        if not schedule_enabled and not args.force:
            paused = True

    hydrated_issues = [
        hydrate_issue(item, topics_by_id)
        for item in archive["issues"]
        if isinstance(item, dict)
    ]

    if not hydrated_issues:
        is_preview = True
        preview_topic = topics_by_id.get(requested_topic_id) if requested_topic_id else topics[0]
        if not preview_topic:
            preview_topic = topics[0]
        today_bj = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
        preview_issue = hydrate_issue(
            build_issue_entry(
                issue_no=1,
                publish_date=today_bj,
                topic=preview_topic,
                news_items=news_items,
            ),
            topics_by_id,
        )
        hydrated_issues = [preview_issue]
        print("👀 data/archive.json 暂无已归档期次，已自动生成第 001 期非破坏性预览站点。")

    issues_asc = sorted(hydrated_issues, key=lambda x: x["issue_no"])
    latest_issue = issues_asc[-1]

    dist_dir.mkdir(parents=True, exist_ok=True)
    issues_dir.mkdir(parents=True, exist_ok=True)

    # Clean stale issue HTML files from previous builds
    expected_issue_files = {f"issue-{item['issue_code']}.html" for item in issues_asc}
    for old_file in issues_dir.glob("issue-*.html"):
        if old_file.name not in expected_issue_files:
            old_file.unlink()

    # 1. Write dist/index.html (latest issue)
    index_html = render_page_html(
        config,
        latest_issue,
        issues_asc,
        is_issue_page=False,
        is_preview=is_preview,
    )
    (dist_dir / "index.html").write_text(index_html, encoding="utf-8")

    # 2. Write dist/issues/issue-XXX.html for every issue
    for item in issues_asc:
        issue_html = render_page_html(
            config,
            item,
            issues_asc,
            is_issue_page=True,
            is_preview=is_preview,
        )
        (issues_dir / f"issue-{item['issue_code']}.html").write_text(
            issue_html, encoding="utf-8"
        )

    # 3. Write dist/wechat_message.txt
    issue_url = build_issue_url(effective_site_url, latest_issue["issue_code"])
    wechat_message = build_wechat_message(config, latest_issue, effective_site_url, issue_url)
    (dist_dir / "wechat_message.txt").write_text(wechat_message, encoding="utf-8")

    # 4. Write dist/latest_meta.json
    latest_topic = latest_issue.get("topic_snapshot", {})
    quiz_count = len(extract_quiz_items(latest_topic))
    latest_meta = {
        "issue_no": latest_issue["issue_no"],
        "issue_code": latest_issue["issue_code"],
        "publish_date": latest_issue["publish_date"],
        "title": latest_issue["title"],
        "subtitle": latest_issue["subtitle"],
        "category": latest_issue["category"],
        "summary": latest_issue["summary"],
        "news_count": len(latest_issue.get("news_items", [])),
        "quiz_count": quiz_count,
        "site_url": effective_site_url,
        "issue_url": issue_url,
        "wechat_message": wechat_message.strip(),
        "paused": paused,
        "pause_reason": pause_reason,
        "published_new_issue": published_new_issue,
        "branch_name": str(
            site_cfg.get("branch_name", "重庆大学经济与工商管理学院本科生第三党支部")
        ),
        "site_title": str(site_cfg.get("site_title", "红岩经管 · 党务微学堂")),
    }
    write_json_file(dist_dir / "latest_meta.json", latest_meta)

    # 5. Write dist/.nojekyll
    (dist_dir / ".nojekyll").write_text("", encoding="utf-8")

    index_kb = (dist_dir / "index.html").stat().st_size / 1024
    print(
        f"✅ 静态站点构建完成：共生成 {len(issues_asc)} 期页面，"
        f"首页大小 {index_kb:.1f} KB -> {dist_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
