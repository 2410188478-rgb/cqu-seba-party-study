#!/usr/bin/env python3
"""党务微学堂数据校验脚本（仅依赖 Python 3.9+ 标准库）。

用于校验以下三个核心数据文件的 JSON 语法、字段完整性、类型规范与业务逻辑：
  - data/config.json
  - data/topics.json
  - data/archive.json

用法：
  python3 scripts/validate_data.py [--project-root PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_int(value: Any) -> bool:
    """判断是否为整数（排除 bool，因为 Python 中 bool 是 int 子类）。"""
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: Any) -> bool:
    """判断是否为整数或浮点数（排除 bool）。"""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_non_empty_str(value: Any) -> bool:
    """判断是否为非空字符串（去除首尾空白后长度大于 0）。"""
    return isinstance(value, str) and bool(value.strip())


def is_valid_http_url(value: Any) -> bool:
    """判断是否为合法的 http:// 或 https:// 链接（不含空白字符且具备主机名）。"""
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text or any(ch.isspace() for ch in text):
        return False
    parsed = urlparse(text)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def load_json_file(path: Path, rel_label: str, errors: list[str]) -> Any | None:
    """读取并解析 JSON 文件，失败时记录带行列号的中文错误提示。"""
    if not path.exists():
        errors.append(f"[{rel_label}] 文件不存在：{path}")
        return None
    if not path.is_file():
        errors.append(f"[{rel_label}] 路径不是普通文件：{path}")
        return None

    try:
        raw_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"[{rel_label}] 文件不是有效的 UTF-8 编码：{exc}")
        return None
    except OSError as exc:
        errors.append(f"[{rel_label}] 无法读取文件：{exc}")
        return None

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as exc:
        errors.append(
            f"[{rel_label}] JSON 语法错误（第 {exc.lineno} 行，第 {exc.colno} 列）：{exc.msg}。"
            "常见原因：漏写逗号、末尾多余逗号、使用了中文全角标点（，：“”）或引号未闭合。"
        )
        return None


def validate_config(data: Any, errors: list[str], notices: list[str]) -> None:
    """校验 data/config.json 的结构与字段。"""
    label = "data/config.json"
    if not isinstance(data, dict):
        errors.append(f"[{label}] 顶层必须是 JSON 对象（{{ ... }}）")
        return

    # 1. site
    site = data.get("site")
    if not isinstance(site, dict):
        errors.append(f"[{label}] 缺少 `site` 对象或类型不正确")
    else:
        for field in (
            "site_title",
            "subtitle",
            "branch_name",
            "parent_org",
            "site_url",
            "footer_note",
        ):
            if not is_non_empty_str(site.get(field)):
                errors.append(f"[{label}] `site.{field}` 必须为非空字符串")

        site_url = site.get("site_url")
        if is_non_empty_str(site_url):
            if not is_valid_http_url(site_url):
                errors.append(
                    f"[{label}] `site.site_url` 必须为有效的 http:// 或 https:// 网址，当前值：{site_url!r}"
                )
            elif "<YOUR_GITHUB_USERNAME>" in site_url or "<YOUR_REPO_NAME>" in site_url:
                notices.append(
                    "data/config.json 中 `site.site_url` 仍为占位模板链接；"
                    "上线后建议替换为实际的 GitHub Pages 地址（或在 GitHub Actions 中自动注入）。"
                )

    # 2. schedule
    schedule = data.get("schedule")
    if not isinstance(schedule, dict):
        errors.append(f"[{label}] 缺少 `schedule` 对象或类型不正确")
    else:
        if not isinstance(schedule.get("enabled"), bool):
            errors.append(f"[{label}] `schedule.enabled` 必须为布尔值（true 或 false）")
        if not isinstance(schedule.get("pause_reason"), str):
            errors.append(f"[{label}] `schedule.pause_reason` 必须为字符串（可为空字符串）")
        if "description" in schedule and not isinstance(schedule.get("description"), str):
            errors.append(f"[{label}] `schedule.description` 必须为字符串")

    # 3. news_sources
    news_sources = data.get("news_sources")
    if not isinstance(news_sources, list):
        errors.append(f"[{label}] `news_sources` 必须为数组")
    else:
        seen_source_ids: set[str] = set()
        for idx, src in enumerate(news_sources):
            prefix = f"[{label}] `news_sources[{idx}]`"
            if not isinstance(src, dict):
                errors.append(f"{prefix} 必须为对象")
                continue
            src_id = src.get("id")
            if not is_non_empty_str(src_id):
                errors.append(f"{prefix}.id 必须为非空字符串")
            else:
                if src_id in seen_source_ids:
                    errors.append(f"{prefix}.id 重复：{src_id!r}")
                seen_source_ids.add(src_id)

            if not is_non_empty_str(src.get("name")):
                errors.append(f"{prefix}.name 必须为非空字符串")
            if not is_valid_http_url(src.get("url")):
                errors.append(f"{prefix}.url 必须为有效的 http:// 或 https:// 链接")

            if "fallback_urls" in src:
                fallbacks = src.get("fallback_urls")
                if not isinstance(fallbacks, list):
                    errors.append(f"{prefix}.fallback_urls 必须为字符串数组")
                else:
                    for fb_idx, fb_url in enumerate(fallbacks):
                        if not is_valid_http_url(fb_url):
                            errors.append(
                                f"{prefix}.fallback_urls[{fb_idx}] 必须为有效的 http:// 或 https:// 链接"
                            )

            if not isinstance(src.get("enabled"), bool):
                errors.append(f"{prefix}.enabled 必须为布尔值（true 或 false）")
            if not is_int(src.get("max_items")) or src.get("max_items", 0) <= 0:
                errors.append(f"{prefix}.max_items 必须为正整数")

    # 4. news_settings
    news_settings = data.get("news_settings")
    if not isinstance(news_settings, dict):
        errors.append(f"[{label}] 缺少 `news_settings` 对象或类型不正确")
    else:
        if not is_int(news_settings.get("max_total_items")) or news_settings.get("max_total_items", 0) <= 0:
            errors.append(f"[{label}] `news_settings.max_total_items` 必须为正整数")
        timeout = news_settings.get("timeout_seconds")
        if not is_number(timeout) or timeout <= 0:
            errors.append(f"[{label}] `news_settings.timeout_seconds` 必须为正数")

        portal_links = news_settings.get("portal_links")
        if not isinstance(portal_links, list) or len(portal_links) == 0:
            errors.append(f"[{label}] `news_settings.portal_links` 必须为非空数组")
        else:
            for idx, item in enumerate(portal_links):
                p_prefix = f"[{label}] `news_settings.portal_links[{idx}]`"
                if not isinstance(item, dict):
                    errors.append(f"{p_prefix} 必须为对象")
                    continue
                if not is_non_empty_str(item.get("name")):
                    errors.append(f"{p_prefix}.name 必须为非空字符串")
                if not is_valid_http_url(item.get("url")):
                    errors.append(f"{p_prefix}.url 必须为有效的 http:// 或 https:// 链接")

    # 5. push
    push = data.get("push")
    if not isinstance(push, dict):
        errors.append(f"[{label}] 缺少 `push` 对象或类型不正确")
    else:
        if not isinstance(push.get("enabled"), bool):
            errors.append(f"[{label}] `push.enabled` 必须为布尔值（true 或 false）")
        for field in ("title_prefix", "greeting", "closing"):
            if not is_non_empty_str(push.get(field)):
                errors.append(f"[{label}] `push.{field}` 必须为非空字符串")


def validate_topic_item(topic: Any, prefix: str, errors: list[str]) -> int:
    """校验单个专题对象（可用于 topics.json 及 archive.json 中的 topic_snapshot），返回测验题数。"""
    if not isinstance(topic, dict):
        errors.append(f"{prefix} 必须为对象")
        return 0

    for field in ("id", "title", "subtitle", "category", "summary", "reflection_question"):
        if not is_non_empty_str(topic.get(field)):
            errors.append(f"{prefix}.{field} 必须为非空字符串")

    if not is_int(topic.get("order")) or topic.get("order", 0) <= 0:
        errors.append(f"{prefix}.order 必须为正整数")

    if not is_int(topic.get("read_minutes")) or topic.get("read_minutes", 0) <= 0:
        errors.append(f"{prefix}.read_minutes 必须为正整数")

    # tags
    tags = topic.get("tags")
    if not isinstance(tags, list) or len(tags) == 0:
        errors.append(f"{prefix}.tags 必须为非空字符串数组")
    else:
        for t_idx, tag in enumerate(tags):
            if not is_non_empty_str(tag):
                errors.append(f"{prefix}.tags[{t_idx}] 必须为非空字符串")

    # quote
    quote = topic.get("quote")
    if not isinstance(quote, dict):
        errors.append(f"{prefix}.quote 必须为对象")
    else:
        if not is_non_empty_str(quote.get("text")):
            errors.append(f"{prefix}.quote.text 必须为非空字符串")
        if not is_non_empty_str(quote.get("source")):
            errors.append(f"{prefix}.quote.source 必须为非空字符串")

    # sections
    sections = topic.get("sections")
    if not isinstance(sections, list) or len(sections) == 0:
        errors.append(f"{prefix}.sections 必须为非空数组")
    else:
        for s_idx, sec in enumerate(sections):
            s_prefix = f"{prefix}.sections[{s_idx}]"
            if not isinstance(sec, dict):
                errors.append(f"{s_prefix} 必须为对象")
                continue
            if not is_non_empty_str(sec.get("heading")):
                errors.append(f"{s_prefix}.heading 必须为非空字符串")
            paragraphs = sec.get("paragraphs")
            if not isinstance(paragraphs, list) or len(paragraphs) == 0:
                errors.append(f"{s_prefix}.paragraphs 必须为非空字符串数组")
            else:
                for p_idx, para in enumerate(paragraphs):
                    if not is_non_empty_str(para):
                        errors.append(f"{s_prefix}.paragraphs[{p_idx}] 必须为非空字符串")
            highlights = sec.get("highlights")
            if not isinstance(highlights, list):
                errors.append(f"{s_prefix}.highlights 必须为字符串数组")
            else:
                for h_idx, hl in enumerate(highlights):
                    if not is_non_empty_str(hl):
                        errors.append(f"{s_prefix}.highlights[{h_idx}] 必须为非空字符串")

    # references
    references = topic.get("references")
    if not isinstance(references, list) or len(references) == 0:
        errors.append(f"{prefix}.references 必须为非空数组")
    else:
        for r_idx, ref in enumerate(references):
            r_prefix = f"{prefix}.references[{r_idx}]"
            if not isinstance(ref, dict):
                errors.append(f"{r_prefix} 必须为对象")
                continue
            if not is_non_empty_str(ref.get("title")):
                errors.append(f"{r_prefix}.title 必须为非空字符串")
            if not is_valid_http_url(ref.get("url")):
                errors.append(f"{r_prefix}.url 必须为有效的 http:// 或 https:// 链接")

    # quiz（可选：当前版本暂不启用随堂测验；若后续按需补充非空题库，仍会自动校验完整性）
    quiz = topic.get("quiz")
    quiz_count = 0
    if quiz is not None:
        if not isinstance(quiz, list):
            errors.append(f"{prefix}.quiz 若提供，必须为数组")
        else:
            seen_qids: set[str] = set()
            for q_idx, q in enumerate(quiz):
                q_prefix = f"{prefix}.quiz[{q_idx}]"
                if not isinstance(q, dict):
                    errors.append(f"{q_prefix} 必须为对象")
                    continue
                quiz_count += 1

                qid = q.get("id")
                if not is_non_empty_str(qid):
                    errors.append(f"{q_prefix}.id 必须为非空字符串")
                else:
                    if qid in seen_qids:
                        errors.append(f"{q_prefix}.id 重复：{qid!r}")
                    seen_qids.add(qid)

                qtype = q.get("type")
                if qtype not in ("single", "multiple"):
                    errors.append(f"{q_prefix}.type 必须为 'single' 或 'multiple'，当前值：{qtype!r}")

                if not is_non_empty_str(q.get("question")):
                    errors.append(f"{q_prefix}.question 必须为非空字符串")
                if not is_non_empty_str(q.get("explanation")):
                    errors.append(f"{q_prefix}.explanation 必须为非空字符串")

                options = q.get("options")
                option_keys: list[str] = []
                if not isinstance(options, list) or len(options) < 2:
                    errors.append(f"{q_prefix}.options 必须为至少包含 2 个选项的数组")
                else:
                    seen_opt_keys: set[str] = set()
                    for o_idx, opt in enumerate(options):
                        o_prefix = f"{q_prefix}.options[{o_idx}]"
                        if not isinstance(opt, dict):
                            errors.append(f"{o_prefix} 必须为对象")
                            continue
                        okey = opt.get("key")
                        if not is_non_empty_str(okey):
                            errors.append(f"{o_prefix}.key 必须为非空字符串（如 'A'）")
                        else:
                            if okey in seen_opt_keys:
                                errors.append(f"{o_prefix}.key 重复：{okey!r}")
                            seen_opt_keys.add(okey)
                            option_keys.append(okey)
                        if not is_non_empty_str(opt.get("text")):
                            errors.append(f"{o_prefix}.text 必须为非空字符串")

                answer = q.get("answer")
                if not isinstance(answer, list) or len(answer) == 0:
                    errors.append(f"{q_prefix}.answer 必须为非空字符串数组")
                else:
                    if any(not is_non_empty_str(a) for a in answer):
                        errors.append(f"{q_prefix}.answer 中的每一项都必须为非空字符串")
                    elif len(set(answer)) != len(answer):
                        errors.append(f"{q_prefix}.answer 包含重复选项键：{answer!r}")
                    else:
                        if option_keys:
                            invalid_keys = [a for a in answer if a not in option_keys]
                            if invalid_keys:
                                errors.append(
                                    f"{q_prefix}.answer 包含不存在于 options 中的选项键：{invalid_keys!r}（有效选项：{option_keys!r}）"
                                )
                        if qtype == "single" and len(answer) != 1:
                            errors.append(
                                f"{q_prefix} 为单选题（single），`answer` 必须恰好包含 1 个选项键，当前为 {len(answer)} 个"
                            )
                        elif qtype == "multiple" and len(answer) < 2:
                            errors.append(
                                f"{q_prefix} 为多选题（multiple），`answer` 至少需要包含 2 个选项键，当前为 {len(answer)} 个"
                            )

    return quiz_count


def validate_topics(data: Any, errors: list[str]) -> tuple[int, int]:
    """校验 data/topics.json，返回 (专题数, 测验题总数)。"""
    label = "data/topics.json"
    if not isinstance(data, dict):
        errors.append(f"[{label}] 顶层必须是 JSON 对象（{{ ... }}）")
        return 0, 0

    if not is_int(data.get("schema_version")) or data.get("schema_version", 0) <= 0:
        errors.append(f"[{label}] `schema_version` 必须为正整数")

    topics = data.get("topics")
    if not isinstance(topics, list) or len(topics) == 0:
        errors.append(f"[{label}] `topics` 必须为非空数组")
        return 0, 0

    seen_ids: set[str] = set()
    seen_orders: set[int] = set()
    total_quizzes = 0

    for idx, topic in enumerate(topics):
        tid = topic.get("id") if isinstance(topic, dict) else None
        display_tag = f"{tid}" if is_non_empty_str(tid) else f"第 {idx + 1} 项"
        prefix = f"[{label}] `topics[{idx}]`（{display_tag}）"

        if isinstance(topic, dict):
            if is_non_empty_str(tid):
                if tid in seen_ids:
                    errors.append(f"{prefix} 专题 id 重复：{tid!r}")
                seen_ids.add(tid)
            order = topic.get("order")
            if is_int(order) and order > 0:
                if order in seen_orders:
                    errors.append(f"{prefix} 专题排序号 order 重复：{order}")
                seen_orders.add(order)

        total_quizzes += validate_topic_item(topic, prefix, errors)

    return len(topics), total_quizzes


def validate_archive(data: Any, errors: list[str]) -> int:
    """校验 data/archive.json，返回历史归档期数。"""
    label = "data/archive.json"
    if not isinstance(data, dict):
        errors.append(f"[{label}] 顶层必须是 JSON 对象（{{ ... }}）")
        return 0

    if not is_int(data.get("schema_version")) or data.get("schema_version", 0) <= 0:
        errors.append(f"[{label}] `schema_version` 必须为正整数")

    last_idx = data.get("last_topic_index")
    if not is_int(last_idx) or last_idx < 0:
        errors.append(f"[{label}] `last_topic_index` 必须为大于等于 0 的整数")

    issues = data.get("issues")
    if not isinstance(issues, list):
        errors.append(f"[{label}] `issues` 必须为数组")
        return 0

    seen_issue_nos: set[int] = set()
    seen_issue_codes: set[str] = set()

    for idx, issue in enumerate(issues):
        prefix = f"[{label}] `issues[{idx}]`"
        if not isinstance(issue, dict):
            errors.append(f"{prefix} 必须为对象")
            continue

        issue_no = issue.get("issue_no")
        if not is_int(issue_no) or issue_no <= 0:
            errors.append(f"{prefix}.issue_no 必须为正整数")
        else:
            if issue_no in seen_issue_nos:
                errors.append(f"{prefix}.issue_no 重复：{issue_no}")
            seen_issue_nos.add(issue_no)

        issue_code = issue.get("issue_code")
        if not is_non_empty_str(issue_code):
            errors.append(f"{prefix}.issue_code 必须为非空字符串")
        else:
            if issue_code in seen_issue_codes:
                errors.append(f"{prefix}.issue_code 重复：{issue_code!r}")
            seen_issue_codes.add(issue_code)

        publish_date = issue.get("publish_date")
        if not is_non_empty_str(publish_date) or not DATE_RE.match(publish_date.strip()):
            errors.append(f"{prefix}.publish_date 必须为 YYYY-MM-DD 格式日期字符串")

        for field in ("topic_id", "title", "subtitle", "category", "summary"):
            if not is_non_empty_str(issue.get(field)):
                errors.append(f"{prefix}.{field} 必须为非空字符串")

        tags = issue.get("tags")
        if not isinstance(tags, list) or any(not is_non_empty_str(t) for t in tags):
            errors.append(f"{prefix}.tags 必须为非空字符串组成的数组")

        news_items = issue.get("news_items")
        if not isinstance(news_items, list):
            errors.append(f"{prefix}.news_items 必须为数组")
        else:
            for n_idx, item in enumerate(news_items):
                n_prefix = f"{prefix}.news_items[{n_idx}]"
                if not isinstance(item, dict):
                    errors.append(f"{n_prefix} 必须为对象")
                    continue
                if not is_non_empty_str(item.get("title")):
                    errors.append(f"{n_prefix}.title 必须为非空字符串")
                if not is_valid_http_url(item.get("url")):
                    errors.append(f"{n_prefix}.url 必须为有效的 http:// 或 https:// 链接")
                if not is_non_empty_str(item.get("source")):
                    errors.append(f"{n_prefix}.source 必须为非空字符串")

        snapshot = issue.get("topic_snapshot")
        if snapshot is not None:
            validate_topic_item(snapshot, f"{prefix}.topic_snapshot", errors)
        else:
            errors.append(f"{prefix}.topic_snapshot 不能为空")

    return len(issues)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="校验党务微学堂 data/config.json、data/topics.json 与 data/archive.json 的格式与内容。"
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=default_root,
        help=f"项目根目录路径（默认自动识别为：{default_root}）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    project_root: Path = args.project_root.resolve()
    data_dir = project_root / "data"

    errors: list[str] = []
    notices: list[str] = []

    config_data = load_json_file(data_dir / "config.json", "data/config.json", errors)
    topics_data = load_json_file(data_dir / "topics.json", "data/topics.json", errors)
    archive_data = load_json_file(data_dir / "archive.json", "data/archive.json", errors)

    topic_count = 0
    quiz_count = 0
    issue_count = 0

    if config_data is not None:
        validate_config(config_data, errors, notices)
    if topics_data is not None:
        topic_count, quiz_count = validate_topics(topics_data, errors)
    if archive_data is not None:
        issue_count = validate_archive(archive_data, errors)

    if errors:
        print(f"❌ 数据校验未通过，共发现 {len(errors)} 处错误：", file=sys.stderr)
        for idx, msg in enumerate(errors, start=1):
            print(f"  {idx}. {msg}", file=sys.stderr)
        return 1

    if quiz_count > 0:
        print(
            f"✅ 数据校验通过：共 {topic_count} 个预置专题，{quiz_count} 道随堂测验题，{issue_count} 期历史归档"
        )
    else:
        print(
            f"✅ 数据校验通过：共 {topic_count} 个预置专题，{issue_count} 期历史归档"
        )
    for note in notices:
        print(f"ℹ️ 提示：{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
