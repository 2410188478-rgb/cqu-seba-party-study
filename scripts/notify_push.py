#!/usr/bin/env python3
"""党务微学堂 · 支委微信推送提醒脚本（PushPlus / Server酱 Turbo）。

仅使用 Python 3.9+ 标准库，读取 dist/latest_meta.json 与 data/config.json，
在静态网页部署完成后向支委微信推送本期概览、预览链接及可直接复制转发微信群的纯文本公告。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PUSHPLUS_API_URL = "https://www.pushplus.plus/send"
SERVERCHAN_API_TEMPLATE = "https://sctapi.ftqq.com/{sendkey}.send"
DEFAULT_TIMEOUT_SECONDS = 20
USER_AGENT = "CQU-SEBA-PartyStudy-Notifier/1.0 (+https://github.com)"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description="向支委微信推送本期党务微学堂更新提醒（支持 PushPlus / Server酱）"
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=default_root,
        help="项目根目录路径（默认自动定位为 scripts/ 的上级目录）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式：仅在终端打印推送标题、渠道检测、预览内容与微信群文案，不发送网络请求",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="忽略暂停状态与 push.enabled=false 开关，强制执行推送",
    )
    return parser.parse_args(argv)


def load_json_file(path: Path, display_name: str) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"未找到 {display_name}：{path}")
    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{display_name} JSON 格式错误（第 {exc.lineno} 行，第 {exc.colno} 列）：{exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise ValueError(f"{display_name} 顶层必须是 JSON 对象")
    return data


def is_safe_http_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def mask_secret(text: str, secret: str) -> str:
    if not secret:
        return text
    return text.replace(secret, "***")


def get_issue_label(meta: dict[str, Any]) -> str:
    issue_code = str(meta.get("issue_code") or "").strip()
    if issue_code:
        return f"第{issue_code}期"
    issue_no = meta.get("issue_no")
    if isinstance(issue_no, int) and issue_no > 0:
        return f"第{issue_no:03d}期"
    return "本期"


def build_push_title(meta: dict[str, Any], config: dict[str, Any]) -> str:
    push_cfg = config.get("push") if isinstance(config.get("push"), dict) else {}
    prefix = str(push_cfg.get("title_prefix") or "【党务微学堂】").strip()
    issue_label = get_issue_label(meta)
    return f"{prefix}{issue_label}已生成，请审阅转发微信群"


def build_fallback_wechat_message(meta: dict[str, Any], config: dict[str, Any]) -> str:
    push_cfg = config.get("push") if isinstance(config.get("push"), dict) else {}
    site_cfg = config.get("site") if isinstance(config.get("site"), dict) else {}

    branch_name = str(
        meta.get("branch_name")
        or site_cfg.get("branch_name")
        or "重庆大学经济与工商管理学院本科生第三党支部"
    ).strip()
    site_title = str(
        meta.get("site_title")
        or site_cfg.get("site_title")
        or "红岩经管 · 党务微学堂"
    ).strip()
    greeting = str(
        push_cfg.get("greeting")
        or "各位同志大家好！本期支部党务学习专栏已更新，请大家利用碎片时间认真阅读学习："
    ).strip()
    closing = str(
        push_cfg.get("closing")
        or "请各位党员、预备党员、发展对象及入党积极分子按时开展线上自学。"
    ).strip()

    issue_label = get_issue_label(meta)
    publish_date = str(meta.get("publish_date") or "").strip()
    title = str(meta.get("title") or "本期党务专题学习").strip()
    news_count = int(meta.get("news_count") or 0)
    quiz_count = int(meta.get("quiz_count") or 0)
    primary_url = str(meta.get("site_url") or meta.get("issue_url") or "").strip()

    stats_line = f"📰 官媒党建速递：{news_count} 篇"
    if quiz_count > 0:
        stats_line += f"｜📝 随堂党务微测：{quiz_count} 题"

    lines = [
        f"【{site_title}｜{issue_label}】",
        greeting,
        "",
        f"📌 本期专题：{title}",
        f"📅 发布日期：{publish_date or '今日'}",
        stats_line,
    ]
    if primary_url:
        lines.extend(["", f"👉 点击直达学习：{primary_url}"])
    lines.extend(["", closing, f"—— {branch_name}"])
    return "\n".join(lines)


def resolve_wechat_message(meta: dict[str, Any], config: dict[str, Any]) -> str:
    raw = str(meta.get("wechat_message") or "").strip()
    if raw:
        return raw
    return build_fallback_wechat_message(meta, config)


def build_pushplus_html(
    meta: dict[str, Any],
    config: dict[str, Any],
    wechat_message: str,
) -> str:
    site_cfg = config.get("site") if isinstance(config.get("site"), dict) else {}

    site_title = str(
        meta.get("site_title")
        or site_cfg.get("site_title")
        or "红岩经管 · 党务微学堂"
    ).strip()
    branch_name = str(
        meta.get("branch_name")
        or site_cfg.get("branch_name")
        or "重庆大学经济与工商管理学院本科生第三党支部"
    ).strip()
    issue_label = get_issue_label(meta)
    publish_date = str(meta.get("publish_date") or "未注明日期").strip()
    category = str(meta.get("category") or "支部专题学习").strip()
    title = str(meta.get("title") or "本期专题").strip()
    subtitle = str(meta.get("subtitle") or "").strip()
    summary = str(meta.get("summary") or "").strip()
    news_count = int(meta.get("news_count") or 0)
    quiz_count = int(meta.get("quiz_count") or 0)
    published_new = meta.get("published_new_issue")

    stats_html = (
        f'本期专题精读 <strong style="color:#A61C1C;">1</strong> 篇 · '
        f'官媒党建速递 <strong style="color:#A61C1C;">{news_count}</strong> 篇'
    )
    if quiz_count > 0:
        stats_html += f' · 随堂党务微测 <strong style="color:#A61C1C;">{quiz_count}</strong> 题'

    site_url = str(meta.get("site_url") or "").strip()
    issue_url = str(meta.get("issue_url") or "").strip()

    status_badge = "新刊自动发布" if published_new is not False else "网页重建更新"

    e = lambda value: html.escape(str(value), quote=True)

    subtitle_html = (
        f'<div style="font-size:13px;color:#6B6258;margin-top:4px;line-height:1.5;">{e(subtitle)}</div>'
        if subtitle
        else ""
    )
    summary_html = (
        f'<div style="margin-top:10px;padding:10px 12px;background:#FAF7F2;border-left:3px solid #C99A3B;'
        f'border-radius:4px;font-size:13px;line-height:1.65;color:#4A433C;">{e(summary)}</div>'
        if summary
        else ""
    )

    link_blocks: list[str] = []
    if site_url:
        if is_safe_http_url(site_url):
            link_blocks.append(
                f'<div style="margin-bottom:10px;">'
                f'<a href="{e(site_url)}" style="display:block;text-align:center;background:#A61C1C;'
                f'color:#FFFFFF;text-decoration:none;font-size:15px;font-weight:600;padding:11px 14px;'
                f'border-radius:8px;">🌐 打开微学堂首页（最新一期）</a>'
                f'<div style="font-size:12px;color:#6B6258;margin-top:4px;word-break:break-all;">{e(site_url)}</div>'
                f'</div>'
            )
        else:
            link_blocks.append(
                f'<div style="font-size:13px;color:#4A433C;margin-bottom:8px;word-break:break-all;">'
                f'专栏首页：{e(site_url)}</div>'
            )

    if issue_url and issue_url != site_url:
        if is_safe_http_url(issue_url):
            link_blocks.append(
                f'<div>'
                f'<a href="{e(issue_url)}" style="display:block;text-align:center;background:#FDF4F3;'
                f'color:#A61C1C;border:1px solid #E4B9B5;text-decoration:none;font-size:14px;font-weight:600;'
                f'padding:9px 14px;border-radius:8px;">📄 打开本期永久存档页（{e(issue_label)}）</a>'
                f'<div style="font-size:12px;color:#6B6258;margin-top:4px;word-break:break-all;">{e(issue_url)}</div>'
                f'</div>'
            )
        else:
            link_blocks.append(
                f'<div style="font-size:13px;color:#4A433C;word-break:break-all;">'
                f'本期存档：{e(issue_url)}</div>'
            )

    if not link_blocks:
        link_blocks.append(
            '<div style="font-size:13px;color:#8C7E70;">尚未检测到正式站点地址，请确认 GitHub Pages 已开启。</div>'
        )

    links_html = "\n".join(link_blocks)

    return f"""<div style="max-width:640px;margin:0 auto;padding:12px;background:#FAF7F2;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;color:#262320;">
  <div style="background:linear-gradient(135deg,#8E1616 0%,#A61C1C 65%,#B92B27 100%);color:#FFFFFF;border-radius:12px;padding:18px 18px 16px;border-bottom:3px solid #D4AF37;">
    <div style="font-size:12px;letter-spacing:1px;color:#F8E3A3;margin-bottom:6px;">★ {e(branch_name)}</div>
    <div style="font-size:20px;font-weight:700;line-height:1.35;">{e(site_title)}</div>
    <div style="margin-top:10px;font-size:12px;">
      <span style="display:inline-block;background:rgba(255,255,255,0.18);color:#FFFFFF;padding:3px 9px;border-radius:999px;margin-right:6px;">{e(issue_label)}</span>
      <span style="display:inline-block;background:rgba(212,175,55,0.28);color:#FFF4CF;padding:3px 9px;border-radius:999px;margin-right:6px;">{e(publish_date)}</span>
      <span style="display:inline-block;background:rgba(255,255,255,0.14);color:#FFFFFF;padding:3px 9px;border-radius:999px;">{e(status_badge)}</span>
    </div>
  </div>

  <div style="background:#FFFFFF;border:1px solid #EAE2D6;border-radius:10px;padding:15px 16px;margin-top:12px;">
    <div style="font-size:15px;font-weight:700;color:#8E1616;border-bottom:1px solid #F0E8DC;padding-bottom:8px;margin-bottom:10px;">一、本期学习概览</div>
    <table style="width:100%;border-collapse:collapse;font-size:14px;line-height:1.6;">
      <tr>
        <td style="width:84px;color:#6B6258;vertical-align:top;padding:3px 0;">期号日期</td>
        <td style="color:#262320;font-weight:600;padding:3px 0;">{e(issue_label)} · {e(publish_date)}</td>
      </tr>
      <tr>
        <td style="width:84px;color:#6B6258;vertical-align:top;padding:3px 0;">专题栏目</td>
        <td style="color:#262320;padding:3px 0;">{e(category)}</td>
      </tr>
      <tr>
        <td style="width:84px;color:#6B6258;vertical-align:top;padding:3px 0;">核心专题</td>
        <td style="color:#262320;font-weight:600;padding:3px 0;">{e(title)}{subtitle_html}</td>
      </tr>
      <tr>
        <td style="width:84px;color:#6B6258;vertical-align:top;padding:3px 0;">内容配置</td>
        <td style="color:#262320;padding:3px 0;">{stats_html}</td>
      </tr>
    </table>
    {summary_html}
  </div>

  <div style="background:#FFFFFF;border:1px solid #EAE2D6;border-radius:10px;padding:15px 16px;margin-top:12px;">
    <div style="font-size:15px;font-weight:700;color:#8E1616;border-bottom:1px solid #F0E8DC;padding-bottom:8px;margin-bottom:12px;">二、网页直达预览链接</div>
    {links_html}
  </div>

  <div style="background:#FBF6EA;border:1.5px dashed #C99A3B;border-radius:10px;padding:15px 16px;margin-top:12px;">
    <div style="font-size:15px;font-weight:700;color:#8E1616;margin-bottom:8px;">📋 以下文案可直接复制转发至支部微信群</div>
    <div style="background:#FFFFFF;border:1px solid #EAE2D6;border-radius:8px;padding:12px 13px;font-size:14px;line-height:1.75;color:#262320;white-space:pre-wrap;word-break:break-word;user-select:all;-webkit-user-select:all;">{e(wechat_message)}</div>
    <div style="font-size:12px;color:#7A6B56;margin-top:9px;line-height:1.6;">
      💡 支委操作提示：建议先点击上方链接快速核对本期内容无误，再长按复制白框内的纯文本文案，粘贴转发至支部微信群即可（全程约 5 秒）。
    </div>
  </div>

  <div style="text-align:center;font-size:12px;color:#8C7E70;margin-top:14px;line-height:1.6;">
    本提醒由 GitHub Actions 自动生成并发送 · 仅推送至支委审阅
  </div>
</div>"""


def wrap_code_fence(text: str) -> str:
    fence = "```"
    while fence in text:
        fence += "`"
    return f"{fence}text\n{text}\n{fence}"


def build_serverchan_markdown(
    meta: dict[str, Any],
    config: dict[str, Any],
    wechat_message: str,
) -> str:
    site_cfg = config.get("site") if isinstance(config.get("site"), dict) else {}

    site_title = str(
        meta.get("site_title")
        or site_cfg.get("site_title")
        or "红岩经管 · 党务微学堂"
    ).strip()
    branch_name = str(
        meta.get("branch_name")
        or site_cfg.get("branch_name")
        or "重庆大学经济与工商管理学院本科生第三党支部"
    ).strip()
    issue_label = get_issue_label(meta)
    publish_date = str(meta.get("publish_date") or "未注明日期").strip()
    category = str(meta.get("category") or "支部专题学习").strip()
    title = str(meta.get("title") or "本期专题").strip()
    subtitle = str(meta.get("subtitle") or "").strip()
    summary = str(meta.get("summary") or "").strip()
    news_count = int(meta.get("news_count") or 0)
    quiz_count = int(meta.get("quiz_count") or 0)

    site_url = str(meta.get("site_url") or "").strip()
    issue_url = str(meta.get("issue_url") or "").strip()

    stats_md = f"本期专题精读 **1** 篇 · 官媒党建速递 **{news_count}** 篇"
    if quiz_count > 0:
        stats_md += f" · 随堂党务微测 **{quiz_count}** 题"

    lines: list[str] = [
        f"## {site_title} · {issue_label}（{publish_date}）",
        "",
        f"> {branch_name}",
        "",
        "### 一、本期概览",
        f"- **期号日期**：{issue_label}（{publish_date}）",
        f"- **所属栏目**：{category}",
        f"- **本期专题**：{title}" + (f" —— {subtitle}" if subtitle else ""),
        f"- **内容配置**：{stats_md}",
    ]
    if summary:
        lines.append(f"- **导读摘要**：{summary}")

    lines.extend(["", "### 二、网页直达预览链接"])
    if site_url:
        if is_safe_http_url(site_url):
            lines.append(f"- 🌐 [打开微学堂首页（最新一期）]({site_url})  \n  `{site_url}`")
        else:
            lines.append(f"- 🌐 专栏首页：`{site_url}`")
    if issue_url and issue_url != site_url:
        if is_safe_http_url(issue_url):
            lines.append(f"- 📄 [打开本期永久存档页（{issue_label}）]({issue_url})  \n  `{issue_url}`")
        else:
            lines.append(f"- 📄 本期存档：`{issue_url}`")
    if not site_url and not issue_url:
        lines.append("- 尚未检测到正式站点地址，请确认 GitHub Pages 已开启。")

    lines.extend(
        [
            "",
            "---",
            "",
            "### 📋 以下文案可直接复制转发至支部微信群",
            "",
            wrap_code_fence(wechat_message),
            "",
            "> 💡 支委操作提示：请先点击上方预览链接核对页面无误，再复制上方纯文本转发至支部微信群。",
        ]
    )
    return "\n".join(lines)


def send_pushplus(
    token: str,
    title: str,
    html_content: str,
    topic: str = "",
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[bool, str]:
    payload: dict[str, Any] = {
        "token": token,
        "title": title,
        "content": html_content,
        "template": "html",
    }
    mode_desc = "个人单推"
    if topic:
        payload["topic"] = topic
        mode_desc = f"群组一对多推送（topic={topic}）"

    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        PUSHPLUS_API_URL,
        data=body_bytes,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = resp.getcode()
            resp_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        return False, mask_secret(
            f"PushPlus 请求返回 HTTP {exc.code}：{err_body}", token
        )
    except urllib.error.URLError as exc:
        return False, mask_secret(f"PushPlus 网络连接失败：{exc.reason}", token)
    except Exception as exc:  # noqa: BLE001
        return False, mask_secret(f"PushPlus 发送异常：{exc}", token)

    try:
        result = json.loads(resp_text)
    except json.JSONDecodeError:
        return False, f"PushPlus 返回非 JSON 响应（HTTP {status_code}）：{resp_text[:200]}"

    code = result.get("code")
    msg = str(result.get("msg") or "")
    if code == 200:
        return True, f"PushPlus {mode_desc}发送成功（code=200，{msg or 'ok'}）"
    return False, f"PushPlus {mode_desc}发送失败（code={code}，msg={msg}）"


def send_serverchan(
    sendkey: str,
    title: str,
    markdown_content: str,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[bool, str]:
    safe_key = urllib.parse.quote(sendkey, safe="")
    url = SERVERCHAN_API_TEMPLATE.format(sendkey=safe_key)
    encoded_body = urllib.parse.urlencode(
        {"title": title, "desp": markdown_content}
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded_body,
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status_code = resp.getcode()
            resp_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
        return False, mask_secret(
            f"Server酱请求返回 HTTP {exc.code}：{err_body}", sendkey
        )
    except urllib.error.URLError as exc:
        return False, mask_secret(f"Server酱网络连接失败：{exc.reason}", sendkey)
    except Exception as exc:  # noqa: BLE001
        return False, mask_secret(f"Server酱发送异常：{exc}", sendkey)

    try:
        result = json.loads(resp_text)
    except json.JSONDecodeError:
        return False, f"Server酱返回非 JSON 响应（HTTP {status_code}）：{resp_text[:200]}"

    code = result.get("code")
    message = str(result.get("message") or result.get("info") or "")
    if code == 0:
        return True, "Server酱 Turbo 推送发送成功（code=0）"
    return False, f"Server酱 Turbo 推送发送失败（code={code}，message={message}）"


def print_dry_run_preview(
    title: str,
    pushplus_token: str,
    pushplus_topic: str,
    serverchan_sendkey: str,
    html_content: str,
    markdown_content: str,
    wechat_message: str,
) -> None:
    if pushplus_token:
        pp_status = (
            f"已配置（群组一对多，topic={pushplus_topic}）"
            if pushplus_topic
            else "已配置（个人单推）"
        )
    else:
        pp_status = "未配置（未检测到 PUSHPLUS_TOKEN）"

    sc_status = "已配置" if serverchan_sendkey else "未配置（未检测到 SERVERCHAN_SENDKEY）"

    divider = "=" * 64
    sub_divider = "-" * 64
    print(divider)
    print("🧪 [Dry-Run 试运行模式] 仅预览推送内容，不发起任何网络请求")
    print(divider)
    print(f"📌 推送标题：{title}")
    print(f"📡 PushPlus 通道：{pp_status}")
    print(f"📡 Server酱 通道：{sc_status}")
    print(sub_divider)
    print("📋 以下文案可直接复制转发至支部微信群：")
    print(sub_divider)
    print(wechat_message)
    print(sub_divider)
    print("📝 Server酱 Markdown 预览：")
    print(sub_divider)
    print(markdown_content)
    print(sub_divider)
    print(f"🎨 PushPlus HTML 预览（共 {len(html_content)} 字符）：")
    print(sub_divider)
    print(html_content)
    print(divider)
    print("✅ Dry-Run 预览完成（未发送真实推送）。")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    project_root = args.project_root.resolve()
    config_path = project_root / "data" / "config.json"
    meta_path = project_root / "dist" / "latest_meta.json"

    try:
        config = load_json_file(config_path, "配置文件 data/config.json")
        meta = load_json_file(meta_path, "本期元数据 dist/latest_meta.json")
    except (FileNotFoundError, ValueError) as exc:
        print(f"❌ 推送初始化失败：{exc}", file=sys.stderr)
        print("💡 请确认已先执行 python3 scripts/build_site.py 生成 dist/latest_meta.json。", file=sys.stderr)
        return 1

    paused = bool(meta.get("paused", False))
    pause_reason = str(meta.get("pause_reason") or "").strip()
    push_cfg = config.get("push") if isinstance(config.get("push"), dict) else {}
    push_enabled = bool(push_cfg.get("enabled", True))

    if paused and not args.force:
        reason_suffix = f"（暂停原因：{pause_reason}）" if pause_reason else ""
        print(
            f"⏸️ 当前处于暂停发布状态{reason_suffix}，已跳过本次微信推送。"
            "如需临时强制推送，请添加 --force 参数。"
        )
        return 0

    if not push_enabled and not args.force:
        print(
            "⏸️ 检测到 data/config.json 中 push.enabled 为 false，已跳过本次微信推送。"
            "如需临时强制推送，请添加 --force 参数。"
        )
        return 0

    pushplus_token = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    pushplus_topic = os.environ.get("PUSHPLUS_TOPIC", "").strip()
    serverchan_sendkey = os.environ.get("SERVERCHAN_SENDKEY", "").strip()

    title = build_push_title(meta, config)
    wechat_message = resolve_wechat_message(meta, config)
    html_content = build_pushplus_html(meta, config, wechat_message)
    markdown_content = build_serverchan_markdown(meta, config, wechat_message)

    if args.dry_run:
        print_dry_run_preview(
            title=title,
            pushplus_token=pushplus_token,
            pushplus_topic=pushplus_topic,
            serverchan_sendkey=serverchan_sendkey,
            html_content=html_content,
            markdown_content=markdown_content,
            wechat_message=wechat_message,
        )
        return 0

    if not pushplus_token and not serverchan_sendkey:
        print("⚠️ 未检测到微信推送密钥（PUSHPLUS_TOKEN 或 SERVERCHAN_SENDKEY），本次已跳过微信提醒。")
        print("ℹ️ 静态网页部署不受影响。如需开启支委微信提醒，请按以下步骤配置 GitHub Secrets：")
        print("   1. 打开 GitHub 仓库 → Settings → Secrets and variables → Actions")
        print("   2. 点击 New repository secret，添加 PUSHPLUS_TOKEN（可选再添加 PUSHPLUS_TOPIC 用于支委群组一对多推送）")
        print("   3. 或添加 SERVERCHAN_SENDKEY（Server酱 Turbo 通道）")
        print("   4. 详细图文步骤见仓库根目录 README.md「保姆级上线指南」。")
        return 0

    print(f"📨 准备发送支委微信提醒：{title}")
    all_ok = True

    if pushplus_token:
        ok, msg = send_pushplus(
            token=pushplus_token,
            title=title,
            html_content=html_content,
            topic=pushplus_topic,
        )
        prefix = "✅" if ok else "❌"
        print(f"{prefix} {msg}")
        if not ok:
            all_ok = False

    if serverchan_sendkey:
        ok, msg = send_serverchan(
            sendkey=serverchan_sendkey,
            title=title,
            markdown_content=markdown_content,
        )
        prefix = "✅" if ok else "❌"
        print(f"{prefix} {msg}")
        if not ok:
            all_ok = False

    if all_ok:
        print("🎉 所有已配置的微信推送通道均发送成功！")
        return 0

    print("⚠️ 部分或全部微信推送通道发送失败，请检查 Secrets 是否填写正确或通道额度是否有效。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
