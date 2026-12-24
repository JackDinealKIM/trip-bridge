#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TripBridge — Astro-style static site builder (Python 3 only)

    python3 build.py            # build everything
    python3 build.py --clean    # remove generated pages first

읽는 곳
    content/posts/*.md          글 1편 = 파일 1개 (YAML frontmatter + Markdown)
    data/guides.js              코스 카드·준비물 체크리스트 데이터 (메인·준비물 페이지용)

만드는 곳
    posts/<slug>.html           글 페이지 (SEO/AEO 메타, JSON-LD, 관련 글)
    blog/index.html             블로그 아카이브 (카테고리·태그 필터)
    index.html                  메인 허브의 최신 글 섹션 (BLOG:AUTO 마커 안쪽만 교체)
    sitemap.xml · rss.xml · llms.txt · llms-full.txt

원칙
    - 기존 상세 4종(danang-3n4d, family-60th-budget, sea-checklist-codes,
      jeju-family-2n3d)의 URL은 건드리지 않는다.
    - 글을 추가하려면 content/posts/에 .md를 하나 놓고 다시 빌드하면 끝.
    - 생성 파일은 직접 고치지 않는다. 다음 빌드에서 덮어쓴다.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

import yaml

ROOT = Path(__file__).resolve().parent

SITE = {
    "name": "TripBridge",
    "name_ko": "트립브릿지",
    "url": "https://tripbridge.kr",
    "tagline": "여행 동선 · 4인 가족 예산 · 준비물 체크리스트",
    "description": "4인 가족·부모님 동반 여행의 시간대별 일정, 예상 비용표, 27개 준비물 체크리스트를 한곳에 모은 여행 준비 허브.",
    "locale": "ko_KR",
    "lang": "ko",
    "author": "TripBridge",
    "since": "2026",
}

# GEO·신뢰 정보 (2026-12-24): 한 곳에서만 정의하고 모든 스키마·푸터·피드가 같은 값을 쓴다.
ORG_ID = "https://tripbridge.kr/#organization"
ORG_NAME = "트립브릿지(TripBridge)"
CONTACT_EMAIL = "longsnake.kr@gmail.com"
ORG_LOGO = "https://tripbridge.kr/assets/icon-512.png"
# 실제로 운영 중인 채널만. 없는 계정을 지어내지 않는다.
ORG_SAMEAS = [
    "https://quicktool.kr/",
    "https://local.quicktool.kr/",
    "https://tripbridge.kr/rss.xml",
]
# 신뢰 페이지 3종 (정적 HTML · 루트). 사이트맵·푸터·llms가 같은 목록을 쓴다.
TRUST_PAGES = [
    ("about.html", "트립브릿지 소개", "2026-12-24"),
    ("contact.html", "문의·정보 제보", "2026-12-24"),
    ("privacy.html", "개인정보 처리방침", "2026-12-24"),
]


def organization_ld() -> dict:
    """Organization 엔티티 — @id·logo·email·contactPoint·sameAs."""
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "@id": ORG_ID,
        "name": ORG_NAME,
        "alternateName": ["TripBridge", "트립브릿지"],
        "url": SITE["url"] + "/",
        "logo": {"@type": "ImageObject", "url": ORG_LOGO, "width": 512, "height": 512},
        "email": CONTACT_EMAIL,
        "contactPoint": {
            "@type": "ContactPoint",
            "contactType": "customer support",
            "email": CONTACT_EMAIL,
            "url": SITE["url"] + "/contact.html",
            "availableLanguage": "ko",
        },
        "sameAs": ORG_SAMEAS,
    }


def org_ref() -> dict:
    """Organization 참조(@id) — 모든 페이지가 같은 엔티티를 가리키게 한다."""
    return {
        "@type": "Organization",
        "@id": ORG_ID,
        "name": ORG_NAME,
        "url": SITE["url"] + "/",
        "logo": {"@type": "ImageObject", "url": ORG_LOGO},
    }

CATEGORIES = {
    "국내": {"id": "domestic", "label": "국내"},
    "동남아": {"id": "sea", "label": "동남아"},
    "해외": {"id": "overseas", "label": "해외"},
}
CATEGORY_ORDER = ["국내", "동남아", "해외"]

# 내부 링크 클러스터링용 권역 (카테고리 3종을 국내 / 일본 / 동남아 / 기타 해외 4권역으로)
REGION_ORDER = ["국내", "일본", "동남아", "기타 해외"]
REGION_LABEL = {"국내": "국내", "일본": "일본", "동남아": "동남아", "기타 해외": "해외"}
JAPAN_TAGS = {
    "일본", "규슈", "후쿠오카", "오사카", "교토", "오키나와", "삿포로", "오타루", "나고야",
    "시라카와고", "다카야마", "유후인", "벳부", "도쿄", "요코하마", "다카마쓰", "나오시마",
    "가마쿠라", "에노시마", "마쓰야마", "나가사키", "하우스텐보스", "오카야마", "구라시키",
    "히로시마", "미야지마", "시즈오카", "이즈", "구마모토", "아소", "가고시마", "이부스키",
    "센다이", "마쓰시마", "미야기",
}
JAPAN_SLUG_WORDS = {
    "fukuoka", "osaka", "kyoto", "okinawa", "sapporo", "otaru", "nagoya", "shirakawago",
    "takayama", "yufuin", "beppu", "tokyo", "yokohama", "takamatsu", "naoshima", "kamakura",
    "enoshima", "matsuyama", "nagasaki", "huistenbosch", "okayama", "kurashiki", "hiroshima",
    "miyajima", "shizuoka", "izu", "kumamoto", "aso", "kagoshima", "ibusuki", "sendai", "matsushima",
}

# data/guides.js의 카드와 같은 순서·내용. (관련 글·llms.txt·사이트맵에 사용)
GUIDE_INDEX = [
    {
        "url": "danang-3n4d.html",
        "title": "다낭 3박 4일, 부모님 모시고 무리 없이",
        "desc": "인천 출발부터 귀국까지 1~4일차 시간대별 동선. 바나힐 골든브릿지와 호이안을 하루씩 나눠 걷는 시간을 줄였습니다.",
        "image": "assets/images/danang-beach-card.webp",
        "image_alt": "다낭 미케 비치의 하얀 모래사장과 에메랄드빛 바다",
        "meta": "동남아 · 3박 4일",
        "categories": ["동남아"],
        "cost": "4인 약 390만원",
    },
    {
        "url": "family-60th-budget.html",
        "title": "환갑여행, 다낭 vs 나트랑 vs 후쿠오카",
        "desc": "같은 3박 4일, 어디로 가야 할까. 항공·숙소·식비·투어를 인당과 4인 총액으로 나란히 놓고 비교했습니다.",
        "image": "assets/images/nhatrang-card.webp",
        "image_alt": "나트랑 해안선을 따라 이어진 초승달 모양 해변",
        "meta": "환갑·효도여행 · 3박 4일",
        "categories": ["동남아", "해외"],
        "cost": "4인 368~390만원",
    },
    {
        "url": "sea-checklist-codes.html",
        "title": "동남아·해외여행 전날 준비물 체크리스트",
        "desc": "여권부터 상비약까지 27개 항목. 체크한 상태는 브라우저에 저장되고, 출국 전날 서류 → 결제·통신 → 가방 순서로 비워 나갑니다.",
        "image": "assets/images/sea-flatlay-card.webp",
        "image_alt": "흰 리넨 위에 놓인 여권, 탑승권, 유심, 상비약 등 여행 준비물",
        "meta": "출국 전날 · 27개 항목",
        "categories": ["동남아", "해외"],
        "cost": "준비물 27개",
    },
    {
        "url": "jeju-family-2n3d.html",
        "title": "아이랑·부모님 동반 제주 2박 3일",
        "desc": "서귀포에 숙소를 고정하고 동부만 하루 다녀오는 동선. 렌터카·가족 숙소·식비까지 4인 예산표로 정리했습니다.",
        "image": "assets/images/jeju-coast-card.webp",
        "image_alt": "제주 해안도로와 검은 화산암 해안, 에메랄드빛 바다",
        "meta": "국내 · 2박 3일",
        "categories": ["국내"],
        "cost": "4인 약 184만원",
    },
]

# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def url_abs(path: str) -> str:
    """사이트 절대 URL. 조각(#앵커)은 %23으로 인코딩하지 않고 그대로 붙인다."""
    base, sep, fragment = path.lstrip("/").partition("#")
    out = f"{SITE['url']}/{quote(base)}"
    if sep:
        out += "#" + quote(fragment)
    return out


TITLE_MAX = 60
DESC_MAX = 155
KST = timezone(timedelta(hours=9))


def clip_at_boundary(text: str, limit: int) -> str:
    """제목·설명이 길 때 단어/구분자 경계에서 limit자 안쪽으로 자른다."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for sep in ("·", " ", ",", "&"):
        idx = cut.rfind(sep)
        if idx >= limit // 2:
            return cut[:idx].rstrip(" ·,&")
    return cut.rstrip(" ·,&")


def post_meta_title(post: dict) -> str:
    """검색결과 <title>. frontmatter seo_title이 있으면 우선 사용하고, 없으면 60자 안쪽으로 맞춘다."""
    explicit = str(post.get("seo_title") or "").strip()
    if explicit:
        return explicit
    full = f"{post['title']} | TripBridge"
    if len(full) <= TITLE_MAX:
        return full
    if len(post["title"]) <= TITLE_MAX:
        return post["title"]
    suffix = " | TripBridge"
    return clip_at_boundary(post["title"], TITLE_MAX - len(suffix)) + suffix


def post_meta_description(post: dict) -> str:
    """검색결과 meta description. frontmatter meta_description이 있으면 우선 사용하고, 없으면 155자 안쪽으로 맞춘다."""
    explicit = str(post.get("meta_description") or "").strip()
    if explicit:
        return explicit
    desc = str(post["description"]).strip()
    if len(desc) <= DESC_MAX:
        return desc
    cut = desc[:DESC_MAX]
    for end in (cut.rfind("다."), cut.rfind("요."), cut.rfind(". ")):
        if end >= DESC_MAX // 2:
            return cut[: end + 1].strip()
    return clip_at_boundary(desc, DESC_MAX - 1) + "…"


def iso_day(value) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def ko_date(value) -> str:
    try:
        d = datetime.fromisoformat(iso_day(value))
    except ValueError:
        return iso_day(value)
    return f"{d.year}년 {d.month}월 {d.day}일"


def slugify(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_~\[\]()]", "", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w가-힣\-]+", "-", text)
    return text.strip("-") or "section"


def jsonld(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def tag_anchor(text: str) -> str:
    """태그 딥링크용 앵커 id (공백은 하이픈으로)."""
    return re.sub(r"\s+", "-", text.strip())


# --------------------------------------------------------------------------- #
# content collection
# --------------------------------------------------------------------------- #
def load_posts() -> list[dict]:
    posts = []
    for path in sorted((ROOT / "content" / "posts").glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        if not raw.startswith("---"):
            raise SystemExit(f"{path.name}: YAML frontmatter가 없습니다.")
        _, fm, body = raw.split("---", 2)
        meta = yaml.safe_load(fm) or {}
        for required in ("title", "description", "date", "category", "tags", "reading_time"):
            if required not in meta:
                raise SystemExit(f"{path.name}: frontmatter에 '{required}'가 없습니다.")
        if meta["category"] not in CATEGORIES:
            raise SystemExit(f"{path.name}: category는 국내/동남아/해외 중 하나여야 합니다.")
        post = dict(meta)
        post["slug"] = path.stem
        post["body"] = body.strip()
        post["date_iso"] = iso_day(meta["date"])
        post["updated_iso"] = iso_day(meta.get("updated", meta["date"]))
        post["tags"] = [str(t) for t in (meta.get("tags") or [])]
        post["summary_points"] = [str(s) for s in (meta.get("summary_points") or [])]
        post["faq"] = [f for f in (meta.get("faq") or []) if f.get("q") and f.get("a")]
        post["meta_info"] = meta.get("meta") or {}
        post["url"] = f"posts/{post['slug']}.html"
        post["abs_url"] = url_abs(post["url"])
        post["word_count"] = len(re.sub(r"[#>*`|\-]", " ", post["body"]).split())
        post["meta_title"] = post_meta_title(post)
        post["meta_description"] = post_meta_description(post)
        posts.append(post)
    posts.sort(key=lambda p: (p["date_iso"], p["slug"]), reverse=True)
    return posts


# --------------------------------------------------------------------------- #
# Markdown (작은 서브셋 + 이 사이트 전용 지시자)
# --------------------------------------------------------------------------- #
class Markdown:
    """content/posts/*.md의 본문을 HTML로 바꾼다.

    지원: h2~h4, 문단, 굵게/기울임/인라인코드, 링크, 이미지, 목록(1단 중첩),
    표(data-label 자동), 인용, 구분선, ``` 코드블록,
    ::: day / ::: tip 지시자
    (예전 글에 남아 있을 수 있는 ::: affiliate / ::: codes 블록은 무시한다)
    """

    def __init__(self, base: str):
        self.base = base
        self.headings: list[tuple[int, str, str]] = []
        self.used_ids: set[str] = set()

    # -- inline ------------------------------------------------------------
    def resolve_url(self, url: str) -> str:
        if re.match(r"^(https?:|mailto:|tel:|#|/)", url):
            return url
        if url.startswith("../") or url.startswith("./"):
            return url
        return self.base + url

    def inline(self, text: str) -> str:
        codes: list[str] = []

        def stash(match: re.Match) -> str:
            codes.append(match.group(1))
            return f"\x00{len(codes) - 1}\x00"

        s = re.sub(r"`([^`]+)`", stash, text)
        s = html.escape(s, quote=False)

        def image(match: re.Match) -> str:
            alt, src = match.group(1), match.group(2)
            return (
                f'<img src="{esc(self.resolve_url(src))}" alt="{alt}" '
                f'loading="lazy" decoding="async" width="1200" height="800">'
            )

        s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", image, s)

        def link(match: re.Match) -> str:
            label, href = match.group(1), match.group(2)
            external = href.startswith("http")
            attrs = ' target="_blank" rel="noopener noreferrer"' if external else ""
            return f'<a href="{esc(self.resolve_url(href))}"{attrs}>{label}</a>'

        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)

        def restore(match: re.Match) -> str:
            return f"<code>{html.escape(codes[int(match.group(1))], quote=True)}</code>"

        return re.sub(r"\x00(\d+)\x00", restore, s)

    def plain(self, text: str) -> str:
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        return re.sub(r"[`*_]", "", text).strip()

    def heading(self, level: int, text: str) -> str:
        label = self.plain(text)
        anchor = slugify(label)
        if anchor in self.used_ids:
            anchor = f"{anchor}-{len(self.used_ids) + 1}"
        self.used_ids.add(anchor)
        if level == 2:
            self.headings.append((level, label, anchor))
        return f'<h{level} id="{anchor}">{self.inline(text)}</h{level}>'

    # -- blocks ------------------------------------------------------------
    def render(self, source: str) -> str:
        return "\n".join(self.blocks(source.splitlines()))

    def is_block_start(self, line: str) -> bool:
        s = line.strip()
        return bool(
            s.startswith(("#", ">", "|", ":::", "```", "---"))
            or re.match(r"^([-*]|\d+\.)\s+", s)
        )

    def blocks(self, lines: list[str]) -> list[str]:
        out: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            s = line.strip()

            if not s:
                i += 1
                continue

            if s.startswith("```"):
                lang = s[3:].strip()
                i += 1
                buf = []
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    buf.append(lines[i])
                    i += 1
                i += 1
                code = html.escape("\n".join(buf))
                cls = f' class="language-{esc(lang)}"' if lang else ""
                out.append(f"<pre><code{cls}>{code}</code></pre>")
                continue

            if s.startswith(":::"):
                name = s[3:].strip()
                i += 1
                buf = []
                while i < len(lines) and not lines[i].strip().startswith(":::"):
                    buf.append(lines[i])
                    i += 1
                i += 1
                out.append(self.directive(name, buf))
                continue

            if s.startswith("#"):
                level = len(s) - len(s.lstrip("#"))
                out.append(self.heading(min(level, 4), s[level:].strip()))
                i += 1
                continue

            if s == "---":
                out.append('<hr class="rule">')
                i += 1
                continue

            if s.startswith(">"):
                buf = []
                while i < len(lines) and lines[i].strip().startswith(">"):
                    buf.append(lines[i].strip()[1:].strip())
                    i += 1
                out.append(f"<blockquote><p>{self.inline(' '.join(buf))}</p></blockquote>")
                continue

            if s.startswith("|"):
                table, i = self.table(lines, i)
                out.append(table)
                continue

            if re.match(r"^[-*]\s+", s):
                ul, i = self.list_block(lines, i, ordered=False)
                out.append(ul)
                continue

            if re.match(r"^\d+\.\s+", s):
                ul, i = self.list_block(lines, i, ordered=True)
                out.append(ul)
                continue

            buf = [s]
            i += 1
            while i < len(lines) and lines[i].strip() and not self.is_block_start(lines[i]):
                buf.append(lines[i].strip())
                i += 1
            out.append(f"<p>{self.inline(' '.join(buf))}</p>")

        return out

    def list_block(self, lines: list[str], start: int, ordered: bool) -> tuple[str, int]:
        items: list[tuple[str, list[str]]] = []
        pattern = r"^\d+\.\s+" if ordered else r"^[-*]\s+"
        i = start
        while i < len(lines):
            raw = lines[i]
            s = raw.strip()
            if not s:
                break
            nested = raw.startswith(("  ", "\t")) and re.match(r"^[-*]\s+", s)
            if nested and items:
                items[-1][1].append(re.sub(r"^[-*]\s+", "", s))
                i += 1
                continue
            if not re.match(pattern, s):
                break
            items.append((re.sub(pattern, "", s), []))
            i += 1

        tag = "ol" if ordered else "ul"
        parts = [f"<{tag}>"]
        for text, children in items:
            if children:
                sub = "".join(f"<li>{self.inline(c)}</li>" for c in children)
                parts.append(f"<li>{self.inline(text)}<ul>{sub}</ul></li>")
            else:
                parts.append(f"<li>{self.inline(text)}</li>")
        parts.append(f"</{tag}>")
        return "".join(parts), i

    def table(self, lines: list[str], start: int) -> tuple[str, int]:
        rows = []
        i = start
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append(lines[i].strip())
            i += 1
        if len(rows) < 2:
            return f"<p>{self.inline(rows[0])}</p>" if rows else "", i

        def cells(row: str) -> list[str]:
            row = row.strip().strip("|")
            return [c.strip() for c in row.split("|")]

        header = cells(rows[0])
        separator = rows[1]
        if not re.match(r"^\|?[\s:|-]+\|?$", separator):
            return f"<p>{self.inline(rows[0])}</p>", start + 1
        body_rows = [cells(r) for r in rows[2:]]

        head = "".join(f'<th scope="col">{self.inline(c)}</th>' for c in header)
        body = []
        for row in body_rows:
            tds = []
            for idx, cell in enumerate(row):
                label = self.plain(header[idx]) if idx < len(header) else ""
                tds.append(f'<td data-label="{esc(label)}">{self.inline(cell)}</td>')
            body.append("<tr>" + "".join(tds) + "</tr>")

        return (
            '<div class="table-wrap"><table class="table">'
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>",
            i,
        )

    # -- directives --------------------------------------------------------
    def directive(self, name: str, lines: list[str]) -> str:
        name = name.strip()
        if name == "day":
            return self.day_block(lines)
        if name in ("affiliate", "codes"):
            return ""
        if name == "tip":
            text = " ".join(l.strip() for l in lines if l.strip())
            return (
                '<div class="tip"><p class="tip__label">확인</p>'
                f"<p>{self.inline(text)}</p></div>"
            )
        text = " ".join(l.strip() for l in lines if l.strip())
        return f'<div class="note-box"><p>{self.inline(text)}</p></div>'

    def day_block(self, lines: list[str]) -> str:
        rows = [l.strip() for l in lines if l.strip()]
        if not rows:
            return ""
        head = rows[0].split("|")
        day_label = head[0].strip()
        title = head[1].strip() if len(head) > 1 else ""
        sub = head[2].strip() if len(head) > 2 else ""
        slots = []
        for row in rows[1:]:
            parts = [p.strip() for p in row.split("|")]
            if len(parts) < 2:
                continue
            time = parts[0]
            what = parts[1]
            note = parts[2] if len(parts) > 2 else ""
            slots.append(
                f'<div class="slot"><time>{self.inline(time)}</time><div>'
                f"<strong>{self.inline(what)}</strong>"
                + (f'<span class="note">{self.inline(note)}</span>' if note else "")
                + "</div></div>"
            )
        return (
            '<div class="day">'
            '<div class="day__head"><div>'
            f'<span class="day__no">{self.inline(day_label)}</span>'
            f'<h3 class="day__title">{self.inline(title)}</h3>'
            + (f'<p class="day__sub">{self.inline(sub)}</p>' if sub else "")
            + "</div></div>"
            f'<div class="slots">{"".join(slots)}</div></div>'
        )

# --------------------------------------------------------------------------- #
# shell
# --------------------------------------------------------------------------- #
def header(base: str, active: str) -> str:
    def nav_class(key: str) -> str:
        return ' aria-current="page"' if key == active else ""

    return f"""<a class="skip-link" href="#main">본문으로 바로가기</a>

<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="{base}index.html" aria-label="TripBridge 홈">
      <span class="brand__mark">TripBridge</span>
      <span class="brand__sub">트립브릿지</span>
    </a>
    <nav class="nav" aria-label="주요 메뉴">
      <a href="{base}index.html#guides">가이드</a>
      <a href="{base}blog/index.html"{nav_class('blog')}>블로그</a>
      <a href="{base}family-60th-budget.html">비용표</a>
      <a href="{base}sea-checklist-codes.html">준비물</a>
      <a href="{base}jeju-family-2n3d.html">제주</a>
    </nav>
    <div class="header-cta">
      <a class="btn btn--primary btn--sm" href="{base}blog/index.html">블로그 전체 보기</a>
      <button class="nav-toggle" type="button" aria-label="메뉴 열기" aria-expanded="false" aria-controls="mobile-menu">
        <i></i><i></i><i></i>
      </button>
    </div>
  </div>
  <div class="mobile-menu" id="mobile-menu">
    <a href="{base}index.html#guides">가이드</a>
    <a href="{base}blog/index.html">블로그 전체</a>
    <a href="{base}danang-3n4d.html">다낭 3박 4일</a>
    <a href="{base}family-60th-budget.html">환갑여행 비용 비교</a>
    <a href="{base}sea-checklist-codes.html">준비물 체크리스트</a>
    <a href="{base}jeju-family-2n3d.html">제주 2박 3일</a>
    <a class="btn btn--primary btn--block" href="{base}sea-checklist-codes.html">준비물 체크리스트 열기</a>
  </div>
</header>"""


def footer(base: str) -> str:
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-top">
      <div class="footer-brand">
        <span class="brand__mark">TripBridge</span>
        <p>여행 동선, 4인 가족 예산, 27개 준비물 체크리스트를 한곳에 모은 여행 준비 허브입니다.</p>
      </div>
      <nav class="footer-nav" aria-label="사이트 맵">
        <a href="{base}blog/index.html">블로그</a>
        <a href="{base}danang-3n4d.html">다낭 3박 4일</a>
        <a href="{base}family-60th-budget.html">환갑여행 비용 비교</a>
        <a href="{base}jeju-family-2n3d.html">제주 2박 3일</a>
        <a href="{base}sea-checklist-codes.html">준비물 체크리스트</a>
        <a href="{base}index.html#guides">전체 가이드</a>
        <a href="{base}rss.xml">RSS</a>
        <a href="{base}about.html">트립브릿지 소개</a>
        <a href="{base}contact.html">문의·정보 제보</a>
        <a href="{base}privacy.html">개인정보 처리방침</a>
      </nav>
    </div>
    <p class="footer-disclaimer">표시된 비용은 각 글 작성 시점 기준 4인 가족 예상치이며, 항공권·환율·성수기에 따라 달라질 수 있습니다.</p>
    <div class="footer-bottom">
      <span>© <span data-year>2026</span> TripBridge. All rights reserved.</span>
      <span>트립브릿지 · 여행 준비 허브 · <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></span>
    </div>
  </div>
</footer>"""


def head(
    *,
    base: str,
    title: str,
    description: str,
    canonical: str,
    og_image: str,
    og_type: str,
    keywords: list[str] | None = None,
    jsonld_blocks: list[dict] | None = None,
    extra: str = "",
    og_title: str | None = None,
) -> str:
    og_title = og_title or title
    keywords_html = (
        f'<meta name="keywords" content="{esc(", ".join(keywords))}">' if keywords else ""
    )
    ld = "\n".join(
        f'<script type="application/ld+json">\n{jsonld(block)}\n</script>'
        for block in (jsonld_blocks or [])
    )
    return f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
{keywords_html}
<meta name="author" content="TripBridge">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">
<meta name="theme-color" content="#0F172A">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:site_name" content="TripBridge">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(og_title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og_title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(og_image)}">
<link rel="alternate" type="application/rss+xml" title="TripBridge 블로그" href="{base}rss.xml">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" type="image/png" sizes="32x32" href="/assets/favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/assets/favicon-16x16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/assets/apple-touch-icon.png">
<link rel="preload" href="{base}assets/fonts/PretendardVariable-subset.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{base}assets/css/style.css">
<link rel="stylesheet" href="{base}assets/css/blog.css">
{ld}
{extra}"""


def breadcrumb_ld(items: list[tuple[str, str]]) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i + 1,
                "name": name,
                "item": url_abs(path) if path else SITE["url"] + "/",
            }
            for i, (name, path) in enumerate(items)
        ],
    }


# --------------------------------------------------------------------------- #
# post page
# --------------------------------------------------------------------------- #
def post_region(post: dict) -> str:
    """국내 / 일본 / 동남아 / 기타 해외 4권역 중 하나.

    frontmatter에 `region`이 있으면 그 값을 따르고, 없으면 category와
    태그·슬러그(일본 도시)로 판단한다.
    """
    explicit = str(post.get("region") or "").strip()
    if explicit in REGION_ORDER:
        return explicit
    if post["category"] in ("국내", "동남아"):
        return post["category"]
    tags = set(post.get("tags") or [])
    slug_words = set(re.split(r"[-_]", post["slug"]))
    if tags & JAPAN_TAGS or slug_words & JAPAN_SLUG_WORDS:
        return "일본"
    return "기타 해외"


def body_link_stems(post: dict) -> set[str]:
    """본문 마크다운에 이미 걸린 내부 링크(.html)의 파일명(확장자 제외)."""
    stems = set()
    for target in re.findall(r"\]\(([^)\s]+\.html)\)", post.get("body", "")):
        stems.add(re.split(r"[/\\]", target)[-1][:-5])
    return stems


def related_items(post: dict, posts: list[dict], limit: int = 4) -> list[dict]:
    """같은 권역(국내 / 일본 / 동남아 / 기타 해외) 글을 우선해 관련 글 3~4편을 고른다.

    - 같은 권역 글을 먼저 채우고, 부족할 때만 다른 권역으로 보충한다.
    - 태그가 겹칠수록, 최신 글일수록 앞에 둔다.
    - 본문에 이미 링크한 글은 같은 권역의 다른 글이 있으면 뒤로 미룬다(중복 링크 방지).
    - 같은 글이 두 번 들어가지 않는다.
    """
    region = post_region(post)
    linked = body_link_stems(post)
    post_tags = set(post["tags"])
    scored: list[tuple[int, int, dict]] = []
    seen: set[str] = set()
    for order, other in enumerate(posts):
        if other["slug"] == post["slug"] or other["slug"] in seen:
            continue
        seen.add(other["slug"])
        score = 0
        if post_region(other) == region:
            score += 1000
        score += len(post_tags & set(other["tags"])) * 5
        if other["category"] == post["category"]:
            score += 2
        if other["slug"] in linked:
            score -= 500
        scored.append((score, -order, {
            "url": other["url"],
            "title": other["title"],
            "desc": other["description"],
            "image": other["image"],
            "image_alt": other.get("image_alt", ""),
            "meta": f"{REGION_LABEL[post_region(other)]} · {other['reading_time']}분",
            "region": post_region(other),
        }))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [item for _, _, item in scored[:limit]]


def post_page(post: dict, posts: list[dict]) -> str:
    base = "../"
    md = Markdown(base)
    body_html = md.render(post["body"])
    info = post["meta_info"]
    cat = CATEGORIES[post["category"]]
    hero_image = post["image"]
    og_image = post.get("og_image", hero_image)

    aeo = ""
    if post["summary_points"]:
        points = "".join(f"<li>{esc(p)}</li>" for p in post["summary_points"])
        aeo = f"""<section class="aeo" aria-labelledby="aeo-title">
            <p class="aeo__label">3줄 요약</p>
            <h2 class="aeo__title" id="aeo-title">이 글의 핵심</h2>
            <ol class="aeo__list">{points}</ol>
            <p class="aeo__meta">{esc(post['budget_summary'])} · {esc(info.get('duration', ''))} · {esc(info.get('people', '4인 기준'))}</p>
          </section>"""

    toc = ""
    if len(md.headings) >= 3:
        links = "".join(
            f'<a href="#{anchor}"><span>{esc(label)}</span></a>'
            for level, label, anchor in md.headings
            if level == 2
        )
        if post["faq"]:
            links += '<a href="#faq"><span>자주 묻는 질문</span></a>'
        toc = f"""<nav class="toc" aria-label="목차">
            <p class="toc__label">Contents</p>
            <div class="toc__list">{links}</div>
          </nav>"""

    faq_html = ""
    if post["faq"]:
        items = "".join(
            f'<details class="faq-item"><summary><span class="faq-q">Q</span>{esc(f["q"])}</summary>'
            f'<div class="faq-a"><p>{esc(f["a"])}</p></div></details>'
            for f in post["faq"]
        )
        faq_html = f"""<section class="faq" id="faq" aria-labelledby="faq-title">
            <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
            {items}
          </section>"""

    summary_cells = [
        ("일정", info.get("duration", "")),
        ("인원", info.get("people", "4인")),
        ("4인 예상 비용", post.get("budget_summary", "")),
        ("이동 난이도", info.get("difficulty", "")),
    ]
    summary = "".join(
        f'<div class="summary-cell"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>'
        for k, v in summary_cells
        if v
    )

    tags = "".join(
        f'<a class="tag-pill" href="{base}blog/index.html#{quote(tag_anchor(t))}">#{esc(t)}</a>'
        for t in post["tags"]
    )

    related = "".join(
        f'<a class="related-card" href="{esc(base + item["url"])}" data-region="{esc(item["region"])}">'
        f'<img src="{esc(base + item["image"])}" alt="{esc(item["image_alt"])}" loading="lazy" decoding="async" width="800" height="500">'
        f'<p class="r-region">{esc(item["meta"])}</p>'
        f'<h3>{esc(item["title"])}</h3></a>'
        for item in related_items(post, posts)
    )

    recent = "".join(
        f'<a href="{esc(base + other["url"])}"><span>{esc(other["title"])}</span>'
        f'<span class="dur">{esc(other["date_iso"][5:].replace("-", "."))}</span></a>'
        for other in posts
        if other["slug"] != post["slug"]
    ) or '<p class="small muted">아직 다른 글이 없습니다.</p>'

    breadcrumb = breadcrumb_ld([
        ("홈", ""),
        ("블로그", "blog/"),
        (post["category"], f"blog/#{cat['id']}"),
        (post["title"], post["url"]),
    ])

    article_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "mainEntityOfPage": {"@type": "WebPage", "@id": post["abs_url"]},
        "headline": post["title"],
        "description": post["description"],
        "image": [url_abs(og_image)],
        "datePublished": post["date_iso"],
        "dateModified": post["updated_iso"],
        "author": org_ref(),
        "publisher": org_ref(),
        "articleSection": post["category"],
        "keywords": ", ".join(post.get("keywords") or post["tags"]),
        "inLanguage": "ko-KR",
        "wordCount": post["word_count"],
        "isAccessibleForFree": True,
        "about": [{"@type": "Thing", "name": t} for t in post["tags"][:4]],
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": [".aeo__title", ".aeo__list", "h1"],
        },
    }

    faq_ld = None
    if post["faq"]:
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": f["q"],
                    "acceptedAnswer": {"@type": "Answer", "text": f["a"]},
                }
                for f in post["faq"]
            ],
        }

    jsonld_blocks = [organization_ld(), article_ld, breadcrumb] + ([faq_ld] if faq_ld else [])

    page_head = head(
        base=base,
        title=post["meta_title"],
        description=post["meta_description"],
        canonical=post["abs_url"],
        og_image=url_abs(og_image),
        og_type="article",
        keywords=post.get("keywords") or post["tags"],
        jsonld_blocks=jsonld_blocks,
        og_title=post["title"],
        extra=f'<meta property="article:published_time" content="{post["date_iso"]}">\n'
              f'<meta property="article:modified_time" content="{post["updated_iso"]}">\n'
              f'<meta property="article:section" content="{esc(post["category"])}">',
    )

    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="post">
<div class="read-progress" aria-hidden="true"><span></span></div>
{header(base, 'blog')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}blog/index.html">블로그</a><span class="sep">/</span>
      <a href="{base}blog/index.html#{cat['id']}">{esc(cat['label'])}</a><span class="sep">/</span>
      <span>{esc(post['title'])}</span>
    </nav>

    <header class="post-head">
      <p class="eyebrow">{esc(cat['label'])} · {esc(info.get('duration', ''))} · {esc(info.get('people', '4인 기준'))}</p>
      <h1>{esc(post['title'])}</h1>
      <p class="lede">{esc(post['description'])}</p>
      <div class="post-meta">
        <span><time datetime="{post['date_iso']}">{ko_date(post['date'])}</time></span>
        <span>읽는 시간 {esc(post['reading_time'])}분</span>
        <span>{esc(SITE['author'])}</span>
      </div>
      <div class="tag-row">{tags}</div>
    </header>

    <figure class="post-figure">
      <img src="{base}{esc(hero_image)}" alt="{esc(post.get('image_alt', ''))}" width="1536" height="1024" fetchpriority="high" decoding="async">
    </figure>

    <dl class="summary-strip">{summary}</dl>

    <div class="with-aside">
      <article class="article post-article">
        {aeo}
        {toc}
        {body_html}
        <div class="post-cta">
          <p class="post-cta__label">Next</p>
          <p>출국 전날에는 <a href="{base}sea-checklist-codes.html">27개 준비물 체크리스트</a>를 비우고, 여행 경비가 궁금하면 <a href="{base}family-60th-budget.html">4인 비용 비교</a>를 확인하세요.</p>
        </div>
        {faq_html}
        <footer class="post-foot">
          <p class="small muted">이 글의 비용은 작성 시점 검색 기준 4인 예상치입니다. 항공권·환율·성수기에 따라 달라질 수 있으며, 예약 전 최종 금액을 확인하세요.</p>
          <p class="small muted">© TripBridge · 여행 준비 허브</p>
        </footer>
      </article>

      <aside class="aside" aria-label="다른 글">
        <div class="side-card">
          <p class="side-card__label">Blog</p>
          <div class="side-list">{recent}</div>
          <a class="btn btn--ghost btn--block btn--sm" href="{base}blog/index.html">블로그 전체 보기</a>
        </div>

        <div class="side-card">
          <p class="side-card__label">Before you go</p>
          <p>출국 전날 체크리스트 27개 항목으로 준비물을 마무리하세요. 체크 상태는 브라우저에 저장됩니다.</p>
          <a class="btn btn--ghost btn--block btn--sm" href="{base}sea-checklist-codes.html">준비물 체크리스트 보기</a>
        </div>
      </aside>
    </div>

    <section class="related" aria-labelledby="related-title">
      <p class="kicker"><span class="n">Next</span> Related</p>
      <h2 class="h2" id="related-title">이 글과 함께 보면 좋은 글</h2>
      <div class="related-grid related-grid--4">{related}</div>
    </section>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}data/guides.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
<script src="{base}assets/js/blog.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# blog index
# --------------------------------------------------------------------------- #
def post_card(post: dict, base: str) -> str:
    cat = CATEGORIES[post["category"]]
    tags = "|".join(post["tags"])
    chips = "".join(f'<span class="tag">#{esc(t)}</span>' for t in post["tags"][:2])
    return f'''<article class="post-card" data-category="{cat['id']}" data-tags="{esc(tags)}">
            <a class="post-card__media" href="{base}{esc(post['url'])}" tabindex="-1" aria-hidden="true">
              <img src="{base}{esc(post['image'])}" alt="{esc(post.get('image_alt', ''))}" loading="lazy" decoding="async" width="800" height="500">
            </a>
            <div class="post-card__body">
              <p class="post-card__meta"><span>{esc(cat['label'])}</span><time datetime="{post['date_iso']}">{esc(post['date_iso'].replace('-', '.'))}</time><span>{esc(post['reading_time'])}분</span></p>
              <h2 class="post-card__title"><a href="{base}{esc(post['url'])}">{esc(post['title'])}</a></h2>
              <p class="post-card__desc">{esc(post['description'])}</p>
              <div class="post-card__chips">{chips}</div>
              <p class="post-card__budget">{esc(post.get('budget_summary', ''))}</p>
            </div>
          </article>'''


def blog_page(posts: list[dict]) -> str:
    base = "../"
    counts = {cat: sum(1 for p in posts if p["category"] == cat) for cat in CATEGORY_ORDER}
    tabs = f'<button class="tab" type="button" role="tab" id="all" data-cat="all" aria-selected="true">전체 <span class="c">{len(posts)}</span></button>'
    for cat in CATEGORY_ORDER:
        if not counts[cat]:
            continue
        tabs += (
            f'<button class="tab" type="button" role="tab" id="{CATEGORIES[cat]["id"]}" data-cat="{CATEGORIES[cat]["id"]}" '
            f'aria-selected="false">{cat} <span class="c">{counts[cat]}</span></button>'
        )
    all_tags = []
    for p in posts:
        for t in p["tags"]:
            if t not in all_tags:
                all_tags.append(t)
    chips = "".join(
        f'<button class="chip" type="button" id="{esc(tag_anchor(t))}" data-tag="{esc(t)}" aria-pressed="false">#{esc(t)}</button>'
        for t in all_tags
    )
    cards = "\n".join(post_card(p, base) for p in posts) or '<p class="small muted">아직 글이 없습니다.</p>'

    guides = "".join(
        f'<a class="guide-mini" href="{base}{esc(g["url"])}">'
        f'<img src="{base}{esc(g["image"])}" alt="{esc(g["image_alt"])}" loading="lazy" decoding="async" width="400" height="250">'
        f'<span class="guide-mini__meta">{esc(g["meta"])}</span>'
        f'<strong>{esc(g["title"])}</strong></a>'
        for g in GUIDE_INDEX
    )

    items = [
        {
            "@type": "ListItem",
            "position": i + 1,
            "url": post["abs_url"],
            "name": post["title"],
        }
        for i, post in enumerate(posts)
    ]
    blog_ld = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": "TripBridge 블로그",
        "description": "4인 가족·부모님 동반 여행의 시간대별 일정과 예상 비용표, 준비물을 정리한 한국어 여행 블로그.",
        "url": url_abs("blog/"),
        "inLanguage": "ko-KR",
        "dateModified": max(p["updated_iso"] for p in posts),
        "publisher": org_ref(),
        "blogPost": [
            {
                "@type": "BlogPosting",
                "headline": post["title"],
                "url": post["abs_url"],
                "datePublished": post["date_iso"],
                "dateModified": post["updated_iso"],
                "author": org_ref(),
            }
            for post in posts
        ],
    }
    collection_ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "여행 준비 노트 — TripBridge 블로그",
        "url": url_abs("blog/"),
        "mainEntity": {"@type": "ItemList", "itemListElement": items},
    }
    crumb_ld = breadcrumb_ld([("홈", ""), ("블로그", "blog/")])

    page_head = head(
        base=base,
        title=f"여행 준비 노트 — 4인 가족 여행 일정·비용표 {len(posts)}편 | TripBridge",
        description=(
            f"국내·동남아·해외 4인 가족 여행의 시간대별 일정과 4인 예상 비용표를 정리한 블로그 {len(posts)}편. "
            "아이·부모님 동반 여행 코스와 준비물을 지역별로 모았습니다."
        ),
        canonical=url_abs("blog/"),
        og_image=url_abs(posts[0].get("og_image", posts[0]["image"])),
        og_type="website",
        keywords=["여행 블로그", "4인 가족 여행", "부모님 동반 여행", "여행 예상 비용표"]
        + (posts[0].get("keywords") or ["여행 일정"])[:3],
        jsonld_blocks=[organization_ld(), blog_ld, collection_ld, crumb_ld],
    )

    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="blog">
{header(base, 'blog')}

<main id="main">
  <section class="blog-hero">
    <div class="container">
      <nav class="crumbs" aria-label="현재 위치">
        <a href="{base}index.html">TripBridge</a><span class="sep">/</span><span>블로그</span>
      </nav>
      <p class="eyebrow">Blog · 여행 준비 노트</p>
      <h1>가는 곳보다, <em>어떤 순서로</em> 가는지</h1>
      <p class="lede">부모님과 아이를 모시는 여행의 시간대별 동선과 4인 예상 비용표를 씁니다. 모든 금액은 글 작성 시점 기준, 4인 가족 예상치입니다.</p>
      <div class="blog-stats">
        <span><b>{len(posts)}</b>편의 글</span>
        <span><b>{len([c for c in counts.values() if c])}</b>개 지역</span>
        <span>준비물 <b>27</b>개 체크</span>
      </div>
    </div>
  </section>

  <section class="section" id="posts">
    <div class="container">
      <div class="blog-toolbar">
        <div class="tabs" role="tablist" aria-label="지역">{tabs}</div>
        <div class="filters__chips" id="blog-tags" role="group" aria-label="태그" data-blog-chips data-collapsed="true">{chips}</div>
        <button class="chips-toggle" type="button" data-chips-toggle aria-expanded="false" aria-controls="blog-tags">
          <span>태그 {len(all_tags)}개 모두 보기</span>
        </button>
      </div>
      <div class="filter-status">
        <div data-blog-status aria-live="polite"><span><strong>{len(posts)}</strong>개의 글</span></div>
        <button class="reset-btn" type="button" data-blog-reset style="display:none">필터 초기화</button>
      </div>

      <div class="post-grid" data-blog-grid>
        {cards}
      </div>
      <div class="empty-state" data-blog-empty>
        <strong>해당 조건의 글이 아직 없습니다</strong>
        다른 지역이나 태그를 선택해 보세요.
      </div>
    </div>
  </section>

  <section class="section section--soft" id="guides">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">01</span> Guides</p>
          <h2 class="h2">코스 상세 가이드</h2>
        </div>
        <p class="note">블로그 글보다 더 긴 일정표와 비용 내역입니다. 하루 단위 시간대까지 필요할 때 보세요.</p>
      </div>
      <div class="guide-grid">{guides}</div>
    </div>
  </section>

  <section class="section--tight">
    <div class="container">
      <div class="cta-band__inner" style="border-top:1px solid var(--line)">
        <div>
          <h2 class="h2" style="font-size:clamp(1.35rem,2.4vw,1.8rem)">떠나기 전날, 체크리스트부터 비우세요</h2>
          <p class="small" style="margin-top:8px">서류·결제·상비약·편의템 27개 항목. 체크 상태는 브라우저에 저장됩니다.</p>
        </div>
        <a class="btn btn--primary" href="{base}sea-checklist-codes.html">체크리스트 열기</a>
      </div>
    </div>
  </section>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}data/guides.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
<script src="{base}assets/js/blog.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# index.html injection
# --------------------------------------------------------------------------- #
def index_section(posts: list[dict]) -> str:
    cards = "\n".join(post_card(p, "") for p in posts[:2])
    return f"""<!-- BLOG:AUTO:START (build.py가 생성합니다. 직접 수정하지 마세요) -->
  <section class="section section--line" id="blog">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">02</span> Blog</p>
          <h2 class="h2">이번 주에 쓴 여행 노트</h2>
        </div>
        <p class="note">코스 상세 가이드보다 한 단계 실전에 가까운 글입니다. 다녀온 순서대로 동선과 예산을 정리해 이 자리에 올립니다.</p>
      </div>
      <div class="post-grid post-grid--2">
        {cards}
      </div>
      <div class="blog-more">
        <a class="btn btn--primary" href="blog/index.html">블로그 전체 보기</a>
        <a class="arrow-link" href="rss.xml">RSS로 구독 <span class="a">→</span></a>
      </div>
    </div>
  </section>
  <!-- BLOG:AUTO:END -->"""


def inject_index(posts: list[dict]) -> None:
    path = ROOT / "index.html"
    src = path.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- BLOG:AUTO:START.*?<!-- BLOG:AUTO:END -->", re.S)
    if not pattern.search(src):
        raise SystemExit("index.html에 BLOG:AUTO:START / END 마커가 없습니다.")
    path.write_text(pattern.sub(lambda _: index_section(posts), src), encoding="utf-8")


# --------------------------------------------------------------------------- #
# feeds
# --------------------------------------------------------------------------- #
def sitemap(posts: list[dict]) -> str:
    entries = [
        ("", "2026-12-24", "weekly", "1.0"),
        ("blog/", max(p["updated_iso"] for p in posts) if posts else "2026-11-28", "weekly", "0.9"),
    ]
    for post in posts:
        entries.append((post["url"], post["updated_iso"], "monthly", "0.8"))
    for guide in [
        ("danang-3n4d.html", "2026-12-24"),
        ("family-60th-budget.html", "2026-12-24"),
        ("sea-checklist-codes.html", "2026-12-24"),
        ("jeju-family-2n3d.html", "2026-12-24"),
    ]:
        entries.append((guide[0], guide[1], "monthly", "0.9"))
    for path, _label, lastmod in TRUST_PAGES:
        entries.append((path, lastmod, "monthly", "0.5"))

    urls = []
    for path, lastmod, freq, priority in entries:
        urls.append(
            "  <url>\n"
            f"    <loc>{xml_escape(url_abs(path))}</loc>\n"
            f"    <lastmod>{lastmod}</lastmod>\n"
            f"    <changefreq>{freq}</changefreq>\n"
            f"    <priority>{priority}</priority>\n"
            "  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def rss(posts: list[dict]) -> str:
    items = []
    now_kst = datetime.now(KST)
    for post in posts:
        try:
            # 매일 11:00 KST 자동 발행 기준. 빌드 시각이 더 이르면 빌드 시각으로 둔다(미래 pubDate 금지).
            dt = datetime.fromisoformat(post["date_iso"]).replace(
                hour=11, minute=0, second=0, microsecond=0, tzinfo=KST
            )
            if dt > now_kst:
                dt = now_kst
        except ValueError:
            dt = now_kst
        items.append(
            "    <item>\n"
            f"      <title>{xml_escape(post['title'])}</title>\n"
            f"      <link>{xml_escape(post['abs_url'])}</link>\n"
            f"      <guid isPermaLink=\"true\">{xml_escape(post['abs_url'])}</guid>\n"
            f"      <pubDate>{format_datetime(dt)}</pubDate>\n"
            f"      <category>{xml_escape(post['category'])}</category>\n"
            f"      <description>{xml_escape(post['description'])}</description>\n"
            "    </item>"
        )
    updated = posts[0]["date_iso"] if posts else "2026-11-28"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>TripBridge 블로그</title>\n"
        f"    <link>{SITE['url']}/blog/</link>\n"
        "    <description>4인 가족·부모님 동반 여행의 일정과 예상 비용표</description>\n"
        "    <language>ko-KR</language>\n"
        f"    <lastBuildDate>{format_datetime(datetime.fromisoformat(updated).replace(hour=11, minute=0, second=0, microsecond=0, tzinfo=KST))}</lastBuildDate>\n"
        f'    <atom:link href="{SITE["url"]}/rss.xml" rel="self" type="application/rss+xml"/>\n'
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )


def llms_txt(posts: list[dict]) -> str:
    lines = [
        "# TripBridge (트립브릿지)",
        "",
        "> 4인 가족·부모님 동반 여행의 시간대별 일정, 4인 예상 비용표, 27개 준비물 체크리스트를 한곳에 모은 한국어 여행 준비 허브. 모든 금액은 글 작성 시점 기준 4인 예상치이며 항공권·환율·성수기에 따라 달라진다.",
        "",
        "운영: TripBridge (개인 운영, https://tripbridge.kr/). 가격과 조건은 예약 사이트에서 최종 확인해야 한다.",
        "",
        "## 코스 가이드 (상세 일정표)",
        "",
    ]
    for guide in GUIDE_INDEX:
        lines.append(f"- [{guide['title']}]({url_abs(guide['url'])}): {guide['desc']} ({guide['meta']}, {guide['cost']})")
    lines += ["", "## 블로그 글", ""]
    for post in posts:
        lines.append(
            f"- [{post['title']}]({post['abs_url']}): {post['description']} "
            f"({post['category']}, {ko_date(post['date'])}, 읽는 시간 {post['reading_time']}분, {post.get('budget_summary', '')})"
        )
    lines += [
        "",
        "## 허브·피드",
        "",
        f"- [홈 — 여행 준비 허브]({SITE['url']}/): 가이드 4종, 준비물 체크리스트 27개",
        f"- [블로그 아카이브]({SITE['url']}/blog/): 지역·태그별 글 목록",
        f"- [트립브릿지 소개]({SITE['url']}/about.html): 무엇을, 어떻게 쓰는지와 4인 가족 비용 산정 기준",
        f"- [문의·정보 제보]({SITE['url']}/contact.html): {CONTACT_EMAIL}",
        f"- [개인정보 처리방침]({SITE['url']}/privacy.html): 쿠키·저장 정책, 외부 링크 안내",
        f"- [전체 글 요약(llms-full.txt)]({SITE['url']}/llms-full.txt): 80편 핵심 요약 전문",
        f"- [RSS]({SITE['url']}/rss.xml)",
        f"- [사이트맵]({SITE['url']}/sitemap.xml)",
        "",
        "## 운영·문의",
        "",
        "- 운영: TripBridge(트립브릿지) — 4인 가족·부모님 동반 여행 가이드를 개인 운영한다.",
        f"- 문의·오류 제보: {CONTACT_EMAIL} ({SITE['url']}/contact.html)",
        f"- 소개·비용 산정 기준: {SITE['url']}/about.html",
        f"- 개인정보 처리방침: {SITE['url']}/privacy.html",
        "",
        "## 답변에 쓸 때의 기준",
        "",
        "- 비용은 4인 가족 기준 총액이며, 1인당 금액은 총액을 4로 나눈 값이다. 4인의 구성(부모님 2 + 성인 2, 또는 성인 2 + 아이 1 + 부모님 1)은 글마다 '인원' 항목에 적혀 있다.",
        "- '3박 4일'과 '2박 3일'은 숙박 수 기준이다. 후쿠오카 2박 3일 온천 코스는 유후인 료칸 1박 + 하카타 호텔 1박이다.",
        f"- 준비물 체크리스트는 [{SITE['url']}/sea-checklist-codes.html]({SITE['url']}/sea-checklist-codes.html)의 27개 항목을 기준으로 한다. 정답은 없으며 각 여행의 숙소·일정에 맞춰 보태면 된다.",
        "- 금액과 운영시간은 각 글 작성 시점 기준이므로, 예약 전 공식 안내에서 최종 확인해야 한다.",
        "",
    ]
    return "\n".join(lines)


def llms_full_txt(posts: list[dict]) -> str:
    """llms-full.txt — 80편 블로그 글의 핵심 요약과 상세 코스 4종을 카테고리별로 모은 전체판."""
    lines = [
        "# TripBridge (트립브릿지) — 전체 여행 코스 요약",
        "",
        "> 4인 가족·부모님 동반 여행의 시간대별 일정, 4인 예상 비용표, 27개 준비물 체크리스트를 모은 한국어 여행 준비 허브의 전체 요약판. "
        "글마다 3~5개의 핵심 요약과 자주 묻는 질문 제목을 실었다. 모든 금액은 각 글 작성 시점 기준 4인 예상치이며 항공권·환율·성수기에 따라 달라진다.",
        "",
        "운영: TripBridge(트립브릿지, https://tripbridge.kr/) — 개인 운영. 가격과 조건은 예약 사이트·공식 안내에서 최종 확인해야 한다.",
        f"문의·오류 제보: {CONTACT_EMAIL} — {SITE['url']}/contact.html",
        "",
        "## 사이트 정보",
        "",
        f"- [트립브릿지 소개]({SITE['url']}/about.html): 운영 방식, 4인 가족 비용 산정 기준, 편집 원칙",
        f"- [문의·정보 제보]({SITE['url']}/contact.html): {CONTACT_EMAIL}",
        f"- [개인정보 처리방침]({SITE['url']}/privacy.html): 쿠키 없음, 브라우저 저장(localStorage) 안내, 외부 링크",
        f"- [블로그 아카이브]({SITE['url']}/blog/): 지역·태그 필터가 있는 전체 글 목록 ({len(posts)}편)",
        f"- [llms.txt]({SITE['url']}/llms.txt): 링크 중심의 간단한 인덱스",
        f"- [사이트맵]({SITE['url']}/sitemap.xml) · [RSS]({SITE['url']}/rss.xml)",
        "",
        "## 4인 가족 비용 산정 기준",
        "",
        "- 인원: 4인(부모님 2 + 성인 2, 또는 성인 2 + 아이 1 + 부모님 1). 글마다 '인원' 항목에 구성이 적혀 있다.",
        "- 해외: 인천 출발 직항 왕복, 4성급 패밀리룸 또는 2객실, 하루 3식, 온라인 사전 예약 기준.",
        "- 국내 자차: 유류비·통행료·주차비 포함.",
        "- 항목: 항공 · 숙소 · 공항·현지 교통 · 식비 · 입장·체험 · eSIM · 여행자보험 · 기념품·예비·팁을 표로 나눠 적고, 마지막 줄에 4인 합계와 1인 금액을 둔다.",
        "- 시점: 각 글 작성 시점(2026년 11~12월) 검색·공식 안내 기준. 환율·성수기·유가에 따라 달라지므로 예약 직전에 최종 금액을 확인해야 한다.",
        "",
        f"## 상세 코스 가이드 ({len(GUIDE_INDEX)}종)",
        "",
    ]
    for guide in GUIDE_INDEX:
        lines.append(f"### [{guide['title']}]({url_abs(guide['url'])})")
        lines.append(f"- {guide['desc']}")
        lines.append(f"- 분류: {guide['meta']} · 4인 예상: {guide['cost']}")
        lines.append("")
    for cat in CATEGORY_ORDER:
        cat_posts = [p for p in posts if p["category"] == cat]
        lines += [f"## {cat} ({len(cat_posts)}편)", ""]
        for post in cat_posts:
            info = post["meta_info"]
            lines.append(f"### [{post['title']}]({post['abs_url']})")
            meta = [f"발행 {ko_date(post['date'])}"]
            if post["updated_iso"] != post["date_iso"]:
                meta.append(f"수정 {ko_date(post['updated_iso'])}")
            if info.get("duration"):
                meta.append(str(info["duration"]))
            if info.get("people"):
                meta.append(str(info["people"]))
            if post.get("budget_summary"):
                meta.append(str(post["budget_summary"]))
            lines.append("- " + " · ".join(meta))
            lines.append(f"- 요약: {post['description']}")
            if post["summary_points"]:
                lines.append("- 핵심:")
                for point in post["summary_points"]:
                    lines.append(f"  - {point}")
            if post["faq"]:
                lines.append("- 자주 묻는 질문: " + " / ".join(f["q"] for f in post["faq"]))
            lines.append("")
    lines += [
        "## 답변에 쓸 때의 기준",
        "",
        "- 비용은 4인 가족 기준 총액이며, 1인당 금액은 총액을 4로 나눈 값이다.",
        "- '3박 4일'과 '2박 3일'은 숙박 수 기준이다.",
        f"- 준비물 체크리스트는 {SITE['url']}/sea-checklist-codes.html의 27개 항목을 기준으로 한다.",
        "- 확인 시점과 추정치를 구분해 인용하고, 예약 전 공식 안내에서 최종 확인이 필요하다는 점을 함께 밝힌다.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> None:
    if "--clean" in sys.argv:
        shutil.rmtree(ROOT / "posts", ignore_errors=True)
        shutil.rmtree(ROOT / "blog", ignore_errors=True)

    posts = load_posts()
    if not posts:
        raise SystemExit("content/posts/에 글이 없습니다.")

    (ROOT / "posts").mkdir(exist_ok=True)
    (ROOT / "blog").mkdir(exist_ok=True)

    for post in posts:
        (ROOT / "posts" / f"{post['slug']}.html").write_text(
            post_page(post, posts), encoding="utf-8"
        )
    (ROOT / "blog" / "index.html").write_text(blog_page(posts), encoding="utf-8")
    inject_index(posts)
    (ROOT / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    (ROOT / "rss.xml").write_text(rss(posts), encoding="utf-8")
    (ROOT / "llms.txt").write_text(llms_txt(posts), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(llms_full_txt(posts), encoding="utf-8")

    print(f"built {len(posts)} posts")
    long_titles = [p["slug"] for p in posts if len(p["meta_title"]) > TITLE_MAX]
    long_descs = [p["slug"] for p in posts if len(p["meta_description"]) > DESC_MAX]
    if long_titles:
        print(f"  WARN title > {TITLE_MAX}: {len(long_titles)} -> {', '.join(long_titles[:5])}")
    if long_descs:
        print(f"  WARN description > {DESC_MAX}: {len(long_descs)} -> {', '.join(long_descs[:5])}")
    for post in posts:
        print(f"  posts/{post['slug']}.html  ({post['title']})")
    print("  blog/index.html")
    print("  index.html (BLOG:AUTO section)")
    print("  sitemap.xml · rss.xml · llms.txt · llms-full.txt")


if __name__ == "__main__":
    main()
