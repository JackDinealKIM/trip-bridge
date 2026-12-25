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

# 방문 목적지 허브 (2026-12-25 IA 개편): 4개 권역 허브의 URL·문구·OG 이미지.
SITE_UPDATED = "2026-12-25"
REGION_SLUG = {"국내": "domestic", "일본": "japan", "동남아": "sea", "기타 해외": "other"}
REGION_HUB_LABEL = {"국내": "국내", "일본": "일본", "동남아": "동남아", "기타 해외": "중화권·기타 해외"}
REGION_PAGES = {
    "국내": {
        "eyebrow": "Destination · 국내",
        "h1": "국내 가족여행, 도시별 주말 1박 2일부터 제주까지",
        "lede": "수도권에서 차로 다녀오는 1박 2일 주말 코스부터 제주·부산 2박 3일까지. 자차 기준 4인 57~192만 원, 도시별로 묶어 보았습니다.",
        "title": "국내 가족여행 코스 {n}편 — 도시별 일정·4인 비용 | TripBridge",
        "desc": "수도권에서 차로 다녀오는 1박 2일 주말 코스부터 제주·부산 2박 3일까지 국내 가족여행 {n}편을 도시별로 모았습니다. 4인 예상 비용과 일차별 동선을 함께 봅니다.",
        "og": "assets/images/og-jeju-coast.jpg",
        "keywords": ["국내 가족여행", "국내 1박 2일", "주말 가족여행", "4인 국내여행 비용"],
    },
    "일본": {
        "eyebrow": "Destination · 일본",
        "h1": "일본 가족여행, 규슈·간사이·간토·홋카이도·호쿠리쿠",
        "lede": "후쿠오카·규슈 온천, 오사카·교토, 도쿄·가마쿠라, 삿포로, 호쿠리쿠까지. 2박 3일과 3박 4일 코스로, 직항 위주로 짜서 이동일에 하루를 쓰지 않습니다.",
        "title": "일본 가족여행 코스 {n}편 — 규슈·오사카·도쿄 일정 | TripBridge",
        "desc": "후쿠오카·규슈 온천, 오사카·교토, 도쿄·가마쿠라, 삿포로·홋카이도, 호쿠리쿠까지 일본 가족여행 {n}편. 2박 3일·3박 4일 일정과 4인 예상 비용을 도시별로 모았습니다.",
        "og": "assets/images/og-fukuoka-onsen.jpg",
        "keywords": ["일본 가족여행", "일본 2박 3일", "규슈 여행", "오사카 가족여행"],
    },
    "동남아": {
        "eyebrow": "Destination · 동남아",
        "h1": "동남아 가족여행, 도시 한 곳에 머무는 3박 4일",
        "lede": "다낭·나트랑·세부·방콕·발리·싱가포르까지. 리조트 한 곳을 고정하고 하루에 한두 곳만 다니는 3박 4일·4박 5일 코스와 입국 신고를 함께 모았습니다.",
        "title": "동남아 가족여행 코스 {n}편 — 도시별 일정·4인 비용 | TripBridge",
        "desc": "다낭·나트랑·세부·방콕·발리·싱가포르까지 동남아 가족여행 {n}편을 도시별로 모았습니다. 리조트 고정형 3박 4일 일정과 4인 예상 비용, 입국 신고를 함께 봅니다.",
        "og": "assets/images/og-nhatrang.jpg",
        "keywords": ["동남아 가족여행", "동남아 3박 4일", "다낭 여행", "세부 여행"],
    },
    "기타 해외": {
        "eyebrow": "Destination · 중화권·기타 해외",
        "h1": "중화권·기타 해외, 대만·홍콩·마카오·괌",
        "lede": "타이베이·타이중·타이난·화롄 대만 4편과 홍콩·마카오, 괌. 2~4시간 비행으로 갈 수 있는 중화권·미국령 휴양지 코스를 모았습니다.",
        "title": "중화권·기타 해외 가족여행 {n}편 — 대만·괌 일정 | TripBridge",
        "desc": "타이베이·타이중·타이난·화롄 대만 4편과 홍콩·마카오, 괌까지 중화권·기타 해외 가족여행 {n}편. 3박 4일 일정과 4인 예상 비용을 도시별로 모았습니다.",
        "og": "assets/images/og-taipei.jpg",
        "keywords": ["대만 가족여행", "타이베이 여행", "괌 가족여행", "홍콩 마카오 여행"],
    },
}

# 예산별 빠른 진입 (4인 총액 기준, budget_summary의 만원 숫자를 파싱).
BUDGET_BANDS = [
    ("100", "100만 원 이하", "1박 2일 국내 주말 코스"),
    ("200", "200만 원 이하", "국내 2박 3일·제주 포함"),
    ("300", "300만 원 이하", "일본·대만 2박 3일"),
    ("400", "400만 원 이하", "동남아 3박 4일 대부분"),
    ("400plus", "400만 원 이상", "장거리·4박 5일·싱가포르"),
]

# 도시·지역 클러스터: 글의 태그(정확히 같은 태그)와 슬러그로 자동 연결한다.
# 2편 이상이 모인 클러스터만 허브에 노출된다 (build_clusters).
CITY_CLUSTERS = [
    # 동남아
    {"key": "vietnam", "name": "베트남", "region": "동남아", "lead": "나트랑·다낭·호이안·하노이·달랏·푸꾸옥", "tags": ["베트남", "나트랑", "다낭", "호이안", "하노이", "하롱베이", "달랏", "무이네", "후에", "푸꾸옥"]},
    {"key": "danang", "name": "다낭·호이안", "region": "동남아", "lead": "바나힐·호이안 올드타운·미케비치", "tags": ["다낭", "호이안"]},
    {"key": "nhatrang", "name": "나트랑", "region": "동남아", "lead": "빈원더스·머드스파·리조트 고정형", "tags": ["나트랑"]},
    {"key": "thailand", "name": "태국", "region": "동남아", "lead": "방콕·파타야·치앙마이·푸켓·끄라비·후아힌", "tags": ["태국", "방콕", "파타야", "치앙마이", "푸켓", "끄라비", "후아힌"]},
    {"key": "philippines", "name": "필리핀", "region": "동남아", "lead": "세부·보라카이·보홀·시아르가오·팔라완", "tags": ["필리핀", "세부", "막탄", "보라카이", "보홀", "시아르가오", "팔라완", "엘니도"]},
    {"key": "cebu", "name": "세부·막탄", "region": "동남아", "lead": "리조트 고정형 3박 4일·4박 5일", "tags": ["세부", "막탄"]},
    {"key": "malaysia", "name": "말레이시아", "region": "동남아", "lead": "쿠알라룸푸르·코타키나발루·페낭·랑카위", "tags": ["말레이시아", "쿠알라룸푸르", "코타키나발루", "페낭", "랑카위"]},
    {"key": "kualalumpur", "name": "쿠알라룸푸르", "region": "동남아", "lead": "KLCC·바투 동굴·선웨이 라군", "tags": ["쿠알라룸푸르"]},
    {"key": "indonesia", "name": "인도네시아", "region": "동남아", "lead": "발리 누사두아·족자카르타 보로부두르", "tags": ["인도네시아", "발리", "족자카르타", "욕야카르타"]},
    # 일본
    {"key": "kyushu", "name": "규슈", "region": "일본", "lead": "후쿠오카·유후인·벳부·구마모토·가고시마·나가사키", "tags": ["후쿠오카", "유후인", "벳부", "구마모토", "아소", "가고시마", "이부스키", "나가사키", "하우스텐보스"]},
    {"key": "fukuoka", "name": "후쿠오카·유후인", "region": "일본", "lead": "온천 1박 + 하카타 1박, 2박 3일", "tags": ["후쿠오카", "유후인", "벳부"]},
    {"key": "osaka", "name": "오사카", "region": "일본", "lead": "유니버설 스튜디오·도톤보리·난바", "tags": ["오사카"]},
    {"key": "kyoto", "name": "교토", "region": "일본", "lead": "기요미즈데라·아라시야마·사가노 토롯코", "tags": ["교토"]},
    {"key": "kanto", "name": "도쿄·가마쿠라", "region": "일본", "lead": "도쿄·요코하마·가마쿠라·에노시마", "tags": ["도쿄", "요코하마", "가마쿠라", "에노시마"]},
    {"key": "hokuriku", "name": "호쿠리쿠·주부", "region": "일본", "lead": "나고야·시라카와고·가나자와·도야마", "tags": ["나고야", "시라카와고", "다카야마", "가나자와", "도야마"]},
    {"key": "shikoku", "name": "시코쿠", "region": "일본", "lead": "다카마쓰·나오시마·마쓰야마", "tags": ["다카마쓰", "나오시마", "마쓰야마"]},
    {"key": "sanyo", "name": "산요·산인", "region": "일본", "lead": "히로시마·미야지마·돗토리·마쓰에", "tags": ["히로시마", "미야지마", "돗토리", "마쓰에"]},
    # 국내
    {"key": "gangwon", "name": "강원", "region": "국내", "lead": "강릉·속초·평창·춘천·동해·태백·인제", "tags": ["강릉", "속초", "평창", "정선", "춘천", "화천", "동해", "삼척", "태백", "영월", "인제", "양양"]},
    {"key": "jeolla", "name": "전라", "region": "국내", "lead": "전주·여수·순천·목포·담양·고창·부안", "tags": ["전주", "군산", "여수", "순천", "목포", "완도", "담양", "광주", "고창", "부안"]},
    {"key": "yeongnam", "name": "영남", "region": "국내", "lead": "부산·경주·거제·통영·안동·울산·하동", "tags": ["부산", "경주", "포항", "거제", "통영", "남해", "사천", "진주", "울산", "안동", "영주", "울진", "영덕", "문경", "예천", "하동"]},
    {"key": "gyeongju", "name": "경주·포항", "region": "국내", "lead": "불국사·동궁과 월지·스페이스워크·호미곶", "tags": ["경주", "포항"]},
    {"key": "jeju", "name": "제주", "region": "국내", "lead": "서귀포 고정형 2박 3일·3박 4일", "tags": ["제주"]},
    # 기타 해외
    {"key": "taiwan", "name": "대만", "region": "기타 해외", "lead": "타이베이·타이중·가오슝·타이난·화롄", "tags": ["대만"]},
    {"key": "gaoxiong", "name": "가오슝·타이난", "region": "기타 해외", "lead": "가오슝·타이난 3박 4일", "tags": ["가오슝"]},
]
# 상세 가이드(정적 HTML 4종) 중 클러스터에 묶을 페이지
CLUSTER_GUIDES = {"danang-3n4d.html": ["vietnam", "danang"], "jeju-family-2n3d.html": ["jeju"]}
# 클러스터 멤버로 넣을 상세 가이드 정보
GUIDE_CLUSTER_META = {
    "danang-3n4d.html": {"title": "다낭 3박 4일, 부모님 모시고 무리 없이", "meta": "동남아 · 3박 4일", "budget": "4인 약 390만원", "date": "2026-12-24"},
    "jeju-family-2n3d.html": {"title": "아이랑·부모님 동반 제주 2박 3일", "meta": "국내 · 2박 3일", "budget": "4인 약 184만원", "date": "2026-12-24"},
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
        "region": "동남아",
        "clusters": ["vietnam", "danang"],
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
        "region": "동남아",
        "clusters": [],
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
        "region": "동남아",
        "clusters": [],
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
        "region": "국내",
        "clusters": ["jeju"],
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
      <a href="{base}destinations/"{nav_class('destinations')}>목적지</a>
      <a href="{base}blog/index.html"{nav_class('blog')}>블로그</a>
      <a href="{base}family-60th-budget.html"{nav_class('budget')}>비용표</a>
      <a href="{base}sea-checklist-codes.html"{nav_class('checklist')}>준비물</a>
      <a href="{base}trip-check/"{nav_class('tripcheck')}>출발점검</a>
    </nav>
    <div class="header-cta">
      <a class="btn btn--primary btn--sm" href="{base}destinations/">목적지 찾기</a>
      <button class="nav-toggle" type="button" aria-label="메뉴 열기" aria-expanded="false" aria-controls="mobile-menu">
        <i></i><i></i><i></i>
      </button>
    </div>
  </div>
  <div class="mobile-menu" id="mobile-menu">
    <a href="{base}destinations/">목적지 허브</a>
    <a href="{base}destinations/domestic/">국내 코스</a>
    <a href="{base}destinations/japan/">일본 코스</a>
    <a href="{base}destinations/sea/">동남아 코스</a>
    <a href="{base}destinations/other/">중화권·기타 해외</a>
    <a href="{base}blog/index.html">블로그 전체</a>
    <a href="{base}family-60th-budget.html">환갑여행 비용 비교</a>
    <a href="{base}sea-checklist-codes.html">준비물 체크리스트</a>
    <a href="{base}trip-check/">출발 D-7 점검</a>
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
        <a href="{base}destinations/">목적지 허브</a>
        <a href="{base}blog/index.html">블로그</a>
        <a href="{base}family-60th-budget.html">환갑여행 비용 비교</a>
        <a href="{base}sea-checklist-codes.html">준비물 체크리스트</a>
        <a href="{base}trip-check/">출발 D-7 점검</a>
        <a href="{base}danang-3n4d.html">다낭 3박 4일</a>
        <a href="{base}jeju-family-2n3d.html">제주 2박 3일</a>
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


# --------------------------------------------------------------------------- #
# IA helpers (2026-12-25): 목적지 허브 · 도시 클러스터 · 5단계 퍼널 · 교차 탐색
# --------------------------------------------------------------------------- #
def budget_man(post: dict) -> int | None:
    """budget_summary('자차 4인 약 69만원')에서 4인 총액(만원)을 파싱한다."""
    m = re.search(r"([\d,]+)\s*만원", str(post.get("budget_summary") or ""))
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None


def enrich_posts(posts: list[dict]) -> None:
    for post in posts:
        post["region_name"] = post_region(post)
        post["region_slug"] = REGION_SLUG[post["region_name"]]
        post["budget_man"] = budget_man(post)


def build_clusters(posts: list[dict]) -> list[dict]:
    """글의 태그(정확 매칭)로 도시·지역 클러스터를 만든다. 2편 이상 모인 것만 노출."""
    clusters = []
    for spec in CITY_CLUSTERS:
        wanted = set(spec["tags"])
        members = []
        for post in posts:
            if wanted & set(post["tags"]):
                duration = post["meta_info"].get("duration", "")
                members.append({
                    "kind": "post",
                    "url": post["url"],
                    "title": post["title"],
                    "meta": f"{REGION_LABEL[post['region_name']]} · {duration}".strip(" ·"),
                    "budget": post.get("budget_summary", ""),
                    "date": post["date_iso"],
                })
        for url, keys in CLUSTER_GUIDES.items():
            if spec["key"] in keys and url in GUIDE_CLUSTER_META:
                g = GUIDE_CLUSTER_META[url]
                members.append({
                    "kind": "guide",
                    "url": url,
                    "title": g["title"],
                    "meta": g["meta"],
                    "budget": g["budget"],
                    "date": g["date"],
                })
        members.sort(key=lambda m: m["date"], reverse=True)
        if len(members) >= 2:
            clusters.append({**spec, "members": members, "count": len(members)})
    clusters.sort(key=lambda c: (-c["count"], REGION_ORDER.index(c["region"]), c["name"]))
    return clusters


def clusters_for_post(post: dict, clusters: list[dict]) -> list[dict]:
    """이 글이 속한 클러스터(가장 좁은 것부터)."""
    hits = [c for c in clusters if any(m["url"] == post["url"] for m in c["members"])]
    hits.sort(key=lambda c: c["count"])
    return hits


def pick_section_anchor(headings: list[tuple[int, str, str]], primary: str, fallback: str) -> str:
    for _, label, anchor in headings:
        if re.search(primary, label):
            return anchor
    for _, label, anchor in headings:
        if re.search(fallback, label):
            return anchor
    return ""


def funnel_nav(base: str, region_name: str, region_count: int) -> str:
    """모든 코스 글 상단의 일직선 탐색→준비 퍼널 (D-30 → D-7 → D-0)."""
    slug = REGION_SLUG[region_name]
    hub_label = REGION_HUB_LABEL[region_name]
    return f"""<nav class="funnel" aria-label="여행 준비 5단계">
      <p class="funnel__label">여행 준비 5단계 <span>탐색 D-30 → 준비 D-7 → 출발 D-0</span></p>
      <ol class="funnel__list">
        <li class="funnel__item">
          <a class="funnel__link" href="{base}destinations/{slug}/">
            <span class="funnel__meta"><b>01</b><em>D-30</em></span>
            <strong class="funnel__title">목적지·권역 보기</strong>
            <span class="funnel__sub">{esc(hub_label)} 허브 {region_count}편</span>
          </a>
        </li>
        <li class="funnel__item">
          <a class="funnel__link" href="#itinerary">
            <span class="funnel__meta"><b>02</b><em>D-30</em></span>
            <strong class="funnel__title">일차별 코스·동선</strong>
            <span class="funnel__sub">1일차부터 시간대별</span>
          </a>
        </li>
        <li class="funnel__item funnel__item--split">
          <a class="funnel__link" href="#budget">
            <span class="funnel__meta"><b>03</b><em>D-30</em></span>
            <strong class="funnel__title">4인 가족 비용표</strong>
            <span class="funnel__sub">이 글의 4인 예상 내역</span>
          </a>
          <a class="funnel__more" href="{base}family-60th-budget.html">3곳 비용 비교 →</a>
        </li>
        <li class="funnel__item">
          <a class="funnel__link" href="{base}sea-checklist-codes.html">
            <span class="funnel__meta"><b>04</b><em>D-7</em></span>
            <strong class="funnel__title">입국·준비물 체크</strong>
            <span class="funnel__sub">준비물 27개 체크리스트</span>
          </a>
        </li>
        <li class="funnel__item">
          <a class="funnel__link" href="{base}trip-check/?region={slug}">
            <span class="funnel__meta"><b>05</b><em>D-7~D-0</em></span>
            <strong class="funnel__title">출발·취소 점검</strong>
            <span class="funnel__sub">무료취소 마감·입국신고·휴관일</span>
          </a>
        </li>
      </ol>
    </nav>"""


def post_cluster_card(post: dict, posts: list[dict], clusters: list[dict]) -> str:
    """글 사이드바: 같은 도시·지역 클러스터의 다른 글 (없으면 권역 허브 링크)."""
    base = "../"
    hits = clusters_for_post(post, clusters)
    if not hits:
        slug = post["region_slug"]
        label = REGION_HUB_LABEL[post["region_name"]]
        return (
            '<div class="side-card side-card--cluster">'
            f'<p class="side-card__label">같은 권역 · {esc(label)}</p>'
            '<p>이 글과 같은 권역의 다른 코스는 목적지 허브에서 모아 볼 수 있습니다.</p>'
            f'<a class="btn btn--ghost btn--block btn--sm" href="{base}destinations/{slug}/">{esc(label)} 허브 보기</a>'
            '</div>'
        )
    cluster = hits[0]
    slug = REGION_SLUG[cluster["region"]]
    siblings = [m for m in cluster["members"] if m["url"] != post["url"]][:4]
    links = "".join(
        f'<a href="{base}{esc(m["url"])}"><span>{esc(m["title"])}</span>'
        f'<span class="dur">{esc(m["budget"] or m["meta"])}</span></a>'
        for m in siblings
    )
    return (
        '<div class="side-card side-card--cluster">'
        f'<p class="side-card__label">같은 도시 · {esc(cluster["name"])}</p>'
        f'<div class="side-list">{links}</div>'
        f'<a class="btn btn--ghost btn--block btn--sm" href="{base}destinations/{slug}/#cluster-{esc(cluster["key"])}">{esc(cluster["name"])} 클러스터 보기</a>'
        '</div>'
    )


PARTNERS_FILE = ROOT / "data" / "partners.json"


def load_partners() -> dict:
    try:
        return json.loads(PARTNERS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"enabled": False, "partners": []}


def partner_links_html(base: str) -> str:
    """수익화 대기 스키마. data/partners.json의 enabled가 false(기본)면 빈 문자열 — 아무것도 노출하지 않는다."""
    cfg = load_partners()
    if not cfg.get("enabled"):
        return ""
    items = [p for p in cfg.get("partners", []) if p.get("enabled") and p.get("url")]
    if not items:
        return ""
    links = "".join(
        f'<a class="partner-link" href="{esc(p["url"])}" target="_blank" rel="noopener noreferrer">{esc(p["name"])} <span>{esc(p.get("kind", ""))}</span></a>'
        for p in items
    )
    return (
        '<aside class="partner-links" aria-label="예약 파트너">'
        f'<p class="partner-links__label">예약 파트너</p>{links}</aside>'
    )


def webpage_ld(path: str, name: str, description: str, date_modified: str = SITE_UPDATED) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "@id": url_abs(path) + "#webpage",
        "url": url_abs(path),
        "name": name,
        "description": description,
        "inLanguage": "ko-KR",
        "datePublished": date_modified,
        "dateModified": date_modified,
        "isPartOf": {"@id": SITE["url"] + "/#website"},
        "about": {"@id": ORG_ID},
        "publisher": org_ref(),
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": [".lede", "h1"],
        },
    }


def faq_ld(items: list[tuple[str, str]]) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in items
        ],
    }


def post_page(post: dict, posts: list[dict], clusters: list[dict] | None = None) -> str:
    base = "../"
    md = Markdown(base)
    body_html = md.render(post["body"])
    info = post["meta_info"]
    cat = CATEGORIES[post["category"]]
    hero_image = post["image"]
    og_image = post.get("og_image", hero_image)
    region_name = post.get("region_name") or post_region(post)
    region_slug = REGION_SLUG[region_name]
    region_count = sum(1 for p in posts if (p.get("region_name") or post_region(p)) == region_name)
    clusters = clusters or []

    # 일차별 코스·비용표 앵커: 글의 h2 제목에서 찾아 고정 id(#itinerary, #budget)를 붙인다
    itinerary_anchor = pick_section_anchor(md.headings, r"일차", r"일정|코스|동선|타임라인")
    budget_anchor = pick_section_anchor(
        md.headings,
        r"예상\s*비용|예상\s*경비|4인\s*(?:예상\s*)?(?:비용|예산|경비)|예산\s*\d|이동과\s*비용|핵심\s*비용|그리고\s*비용",
        r"비용|예산|경비",
    )
    if itinerary_anchor:
        body_html = body_html.replace(
            f'<h2 id="{itinerary_anchor}">',
            f'<span id="itinerary" class="anchor-target" aria-hidden="true"></span>\n<h2 id="{itinerary_anchor}">',
            1,
        )
    if budget_anchor:
        body_html = body_html.replace(
            f'<h2 id="{budget_anchor}">',
            f'<span id="budget" class="anchor-target" aria-hidden="true"></span>\n<h2 id="{budget_anchor}">',
            1,
        )

    funnel = funnel_nav(base, region_name, region_count)
    cluster_card = post_cluster_card(post, posts, clusters)
    partner_html = partner_links_html(base)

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
        ("목적지", "destinations/"),
        (REGION_HUB_LABEL[region_name], f"destinations/{region_slug}/"),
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
      <a href="{base}destinations/">목적지</a><span class="sep">/</span>
      <a href="{base}destinations/{region_slug}/">{esc(REGION_HUB_LABEL[region_name])}</a><span class="sep">/</span>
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

    {funnel}

    <div class="with-aside">
      <article class="article post-article">
        {aeo}
        {toc}
        {body_html}
        <div class="post-cta">
          <p class="post-cta__label">Next</p>
          <p>출발 7일 전에는 <a href="{base}trip-check/?region={region_slug}">출발 D-7 점검표</a>로 무료취소 마감·입국신고·휴관일을 확인하고, 전날에는 <a href="{base}sea-checklist-codes.html">27개 준비물 체크리스트</a>를 비우세요. 경비 비교는 <a href="{base}family-60th-budget.html">4인 비용 비교</a>에 있습니다.</p>
        </div>
        {partner_html}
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
          <p>출발 7일 전에는 무료취소 마감·입국신고·휴관일을, 전날에는 준비물 27개를 점검하세요. 체크 상태는 브라우저에 저장됩니다.</p>
          <a class="btn btn--ghost btn--block btn--sm" href="{base}trip-check/?region={region_slug}">출발 D-7 점검표 보기</a>
          <a class="btn btn--ghost btn--block btn--sm" href="{base}sea-checklist-codes.html">준비물 체크리스트 27개</a>
        </div>
        {cluster_card}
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
        "inLanguage": "ko-KR",
        "dateModified": max(p["updated_iso"] for p in posts),
        "isPartOf": {"@id": SITE["url"] + "/#website"},
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": [".blog-hero .lede", "h1"],
        },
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
# 목적지 허브 · 교차 탐색 · 출발점검 (2026-12-25 IA 개편)
# --------------------------------------------------------------------------- #
REGION_BADGE = {"국내": "국내", "일본": "일본", "동남아": "동남아", "기타 해외": "기타 해외"}


def region_counts(posts: list[dict]) -> dict[str, int]:
    return {r: sum(1 for p in posts if p.get("region_name") == r) for r in REGION_ORDER}


def cluster_card_html(cluster: dict, base: str, with_id: bool = True) -> str:
    cid = f' id="cluster-{esc(cluster["key"])}"' if with_id else ""
    links = "".join(
        f'<a href="{base}{esc(m["url"])}"><span>{esc(m["title"])}</span>'
        f'<span class="b">{esc(m["budget"])}</span></a>'
        for m in cluster["members"]
    )
    return f"""<article class="cluster-card"{cid}>
  <div class="cluster-card__head">
    <h3>{esc(cluster['name'])}</h3>
    <span class="cluster-card__count">{cluster['count']}편</span>
  </div>
  <p class="cluster-card__lead">{esc(cluster['lead'])}</p>
  <div class="cluster-card__list">{links}</div>
</article>"""


def region_switch_html(base: str, current: str, counts: dict[str, int]) -> str:
    links = [f'<a href="{base}destinations/"><b>ALL</b> 전체 목적지</a>']
    for r in REGION_ORDER:
        cur = ' aria-current="page"' if r == current else ""
        links.append(
            f'<a href="{base}destinations/{REGION_SLUG[r]}/"{cur}><b>{esc(REGION_LABEL[r])}</b> {esc(REGION_HUB_LABEL[r])} {counts[r]}</a>'
        )
    return "".join(links)


def region_page(region: str, posts: list[dict], clusters: list[dict], counts: dict[str, int]) -> str:
    base = "../../"
    slug = REGION_SLUG[region]
    meta = REGION_PAGES[region]
    region_posts = [p for p in posts if p.get("region_name") == region]
    region_clusters = [c for c in clusters if c["region"] == region]
    n = len(region_posts)
    budgets = [p["budget_man"] for p in region_posts if p.get("budget_man")]
    lo, hi = (min(budgets), max(budgets)) if budgets else (0, 0)
    title = meta["title"].format(n=n)
    description = meta["desc"].format(n=n)
    canonical = url_abs(f"destinations/{slug}/")
    h1 = meta["h1"]

    collection = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": canonical + "#collection",
        "url": canonical,
        "name": title,
        "description": description,
        "inLanguage": "ko-KR",
        "dateModified": SITE_UPDATED,
        "isPartOf": {"@id": SITE["url"] + "/#website"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": n,
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "url": p["abs_url"], "name": p["title"]}
                for i, p in enumerate(region_posts)
            ],
        },
    }
    crumb = breadcrumb_ld([
        ("홈", ""),
        ("목적지", "destinations/"),
        (REGION_HUB_LABEL[region], f"destinations/{slug}/"),
    ])
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs(meta["og"]),
        og_type="website",
        keywords=meta["keywords"],
        jsonld_blocks=[organization_ld(), collection, webpage_ld(f"destinations/{slug}/", title, description), crumb],
    )
    cluster_cards = "".join(cluster_card_html(c, base) for c in region_clusters) or '<p class="small muted">아직 묶인 클러스터가 없습니다.</p>'
    post_cards = "\n".join(post_card(p, base) for p in region_posts)
    switch = region_switch_html(base, region, counts)
    hub_label = REGION_HUB_LABEL[region]

    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="destinations">
{header(base, 'destinations')}

<main id="main">
  <section class="hub-hero">
    <div class="container">
      <nav class="crumbs" aria-label="현재 위치">
        <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
        <a href="{base}destinations/">목적지</a><span class="sep">/</span>
        <span>{esc(hub_label)}</span>
      </nav>
      <p class="eyebrow">{esc(meta['eyebrow'])}</p>
      <h1>{esc(h1)}</h1>
      <p class="lede">{esc(meta['lede'])}</p>
      <nav class="day-nav region-switch" aria-label="권역 바로가기">{switch}</nav>
      <div class="hub-stats">
        <span><b>{n}</b>편 코스</span>
        <span><b>{len(region_clusters)}</b>개 도시 클러스터</span>
        <span>4인 <b>{lo}~{hi}만</b> 원</span>
        <span>준비물 <b>27</b>개 · 출발 D-7 점검</span>
      </div>
    </div>
  </section>

  <section class="section" id="clusters">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">01</span> Clusters</p>
          <h2 class="h2">도시·지역 클러스터</h2>
        </div>
        <p class="note">같은 도시·지역을 다룬 글을 묶었습니다. 클러스터마다 일정 길이와 예산이 다른 코스를 나란히 비교해 보세요.</p>
      </div>
      <div class="cluster-grid">{cluster_cards}</div>
    </div>
  </section>

  <section class="section section--soft" id="courses">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">02</span> All courses</p>
          <h2 class="h2">{esc(hub_label)} 코스 전체 {n}편</h2>
        </div>
        <p class="note">최신 글부터 정렬했습니다. 카드의 4인 예상 비용은 각 글 작성 시점 기준입니다.</p>
      </div>
      <div class="post-grid">
        {post_cards}
      </div>
    </div>
  </section>

  <section class="section--tight">
    <div class="container">
      <div class="cta-band__inner" style="border-top:1px solid var(--line)">
        <div>
          <h2 class="h2" style="font-size:clamp(1.35rem,2.4vw,1.8rem)">이 권역으로 정했으면, 출발 준비까지 이어서</h2>
          <p class="small" style="margin-top:8px">무료취소 마감·입국신고·휴관일은 출발 D-7 점검표에서, 준비물은 27개 체크리스트에서 한 번에 확인하세요.</p>
        </div>
        <div class="hero__actions" style="margin-top:0">
          <a class="btn btn--primary" href="{base}trip-check/?region={slug}">출발 D-7 점검표</a>
          <a class="btn btn--ghost" href="{base}sea-checklist-codes.html">준비물 체크리스트</a>
        </div>
      </div>
    </div>
  </section>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}data/guides.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


def destinations_page(posts: list[dict], clusters: list[dict], counts: dict[str, int]) -> str:
    base = "../"
    total = len(posts)
    title = f"목적지 허브 — 국내·일본·동남아·해외 가족여행 {total}편 | TripBridge"
    description = (
        f"국내·일본·동남아·기타 해외 4개 권역, {len(clusters)}개 도시 클러스터로 {total}편의 4인 가족 여행 코스를 모았습니다. "
        "예산별 빠른 진입과 조건별 교차 탐색까지 한 화면에."
    )
    h1 = "어디로 갈지, 권역과 도시로 먼저 고르세요"

    def band_count(key: str) -> int:
        vals = [p["budget_man"] for p in posts if p.get("budget_man")]
        if key == "400plus":
            return sum(1 for v in vals if v >= 400)
        return sum(1 for v in vals if v <= int(key))

    region_cards = []
    for r in REGION_ORDER:
        slug = REGION_SLUG[r]
        meta = REGION_PAGES[r]
        cl_names = " · ".join(c["name"] for c in clusters if c["region"] == r)
        region_cards.append(
            f'<a class="dest-region" href="{base}destinations/{slug}/">'
            f'<div class="dest-region__top"><h3 class="dest-region__name">{esc(REGION_HUB_LABEL[r])}</h3>'
            f'<span class="dest-region__count">{counts[r]}편 →</span></div>'
            f'<p>{esc(meta["lede"])}</p>'
            f'<p class="dest-region__cities">{esc(cl_names)}</p>'
            f'</a>'
        )

    top_clusters = clusters[:12]
    cluster_cards = "".join(cluster_card_html(c, base, with_id=False) for c in top_clusters)

    budget_cards = []
    for key, label, note in BUDGET_BANDS:
        budget_cards.append(
            f'<a class="budget-card" href="{base}destinations/?budget={key}#cross">'
            f'<strong>{esc(label)}</strong><b>{band_count(key)}</b><span>편 · {esc(note)}</span></a>'
        )

    faq_items = [
        ("트립브릿지에는 여행 코스가 몇 편 있나요?",
         f"국내·일본·동남아·기타 해외 4개 권역에 {total}편이 있습니다. 글마다 1일차부터 시간대별 일정, 4인 가족 예상 비용표, 자주 묻는 질문을 담았습니다."),
        ("권역과 도시별로 코스를 찾으려면 어떻게 하나요?",
         "위쪽 조건 검색에서 권역·검색어·체크박스(부모님 동반, 아이 동반, 200만 원 이하)를 고르면 맞는 코스만 추립니다. 권역 카드로 들어가면 도시 클러스터별로 모아 볼 수 있습니다."),
        ("4인 예상 비용은 어떤 기준인가요?",
         "인천 출발 항공, 4성급 패밀리룸(또는 2객실), 하루 3식, 온라인 사전 예약 기준의 4인 총액입니다. 국내는 자차 유류비·통행료·주차비를 포함합니다. 환율과 성수기에 따라 달라지므로 예약 전 최종 금액을 확인하세요."),
        ("출발 전에 무엇부터 점검해야 하나요?",
         "출발 7일 전에는 항공·숙소 무료취소 마감일, e-VOA·TDAC·비짓재팬웹 같은 입국 신고, 박물관·케이블카 휴관일을 출발 D-7 점검표에서 확인하세요. 전날에는 준비물 27개 체크리스트를 비우면 됩니다."),
    ]
    faq_html = "".join(
        f'<details class="faq-item"><summary><span class="faq-q">Q</span>{esc(q)}</summary>'
        f'<div class="faq-a"><p>{esc(a)}</p></div></details>'
        for q, a in faq_items
    )
    collection = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": url_abs("destinations/") + "#collection",
        "url": url_abs("destinations/"),
        "name": title,
        "description": description,
        "inLanguage": "ko-KR",
        "dateModified": SITE_UPDATED,
        "isPartOf": {"@id": SITE["url"] + "/#website"},
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": total,
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "url": p["abs_url"], "name": p["title"]}
                for i, p in enumerate(posts)
            ],
        },
    }
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=url_abs("destinations/"),
        og_image=url_abs("assets/images/og-danang-beach.jpg"),
        og_type="website",
        keywords=["여행 목적지", "가족여행 코스", "국내 여행", "일본 여행", "동남아 여행", "도시별 여행 일정"],
        jsonld_blocks=[
            organization_ld(),
            collection,
            webpage_ld("destinations/", title, description),
            breadcrumb_ld([("홈", ""), ("목적지", "destinations/")]),
            faq_ld(faq_items),
        ],
    )
    cross = cross_section(base, posts, counts, kicker_n="01", section_id="cross")

    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="destinations">
{header(base, 'destinations')}

<main id="main">
  <section class="hub-hero">
    <div class="container">
      <nav class="crumbs" aria-label="현재 위치">
        <a href="{base}index.html">TripBridge</a><span class="sep">/</span><span>목적지</span>
      </nav>
      <p class="eyebrow">Destinations · 목적지 허브</p>
      <h1>{esc(h1)}</h1>
      <p class="lede">국내·일본·동남아·기타 해외 {len(REGION_ORDER)}개 권역을 {len(clusters)}개 도시·지역 클러스터로 묶어 {total}편의 4인 가족 여행 코스를 모았습니다. 권역 카드로 들어가거나, 아래 조건 검색으로 바로 추려 보세요.</p>
      <div class="hub-stats">
        <span><b>{total}</b>편 코스</span>
        <span><b>{len(REGION_ORDER)}</b>개 권역 허브</span>
        <span><b>{len(clusters)}</b>개 도시 클러스터</span>
        <span>준비물 <b>27</b>개 · 출발 D-7 점검</span>
      </div>
    </div>
  </section>

  {cross}

  <section class="section" id="regions">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">02</span> Regions</p>
          <h2 class="h2">4개 권역 허브</h2>
        </div>
        <p class="note">권역을 고르면 도시 클러스터와 전체 코스 목록을 한 페이지에서 볼 수 있습니다.</p>
      </div>
      <div class="dest-regions">{''.join(region_cards)}</div>
    </div>
  </section>

  <section class="section section--soft" id="clusters">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">03</span> Clusters</p>
          <h2 class="h2">인기 도시·지역 클러스터</h2>
        </div>
        <p class="note">2편 이상 다룬 도시·지역을 묶은 것입니다. 권역 허브에서 클러스터 전체를 볼 수 있습니다.</p>
      </div>
      <div class="cluster-grid">{cluster_cards}</div>
      <div class="blog-more">
        <a class="arrow-link" href="{base}destinations/domestic/">국내 클러스터 <span class="a">→</span></a>
        <a class="arrow-link" href="{base}destinations/japan/">일본 클러스터 <span class="a">→</span></a>
        <a class="arrow-link" href="{base}destinations/sea/">동남아 클러스터 <span class="a">→</span></a>
        <a class="arrow-link" href="{base}destinations/other/">중화권·기타 클러스터 <span class="a">→</span></a>
      </div>
    </div>
  </section>

  <section class="section" id="budget-bands">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">04</span> Budget</p>
          <h2 class="h2">예산별 빠른 진입</h2>
        </div>
        <p class="note">4인 가족 총액 기준입니다. 고르면 아래 조건 검색에 예산이 적용된 목록으로 이동합니다.</p>
      </div>
      <div class="budget-grid">{''.join(budget_cards)}</div>
    </div>
  </section>

  <section class="section section--tight section--soft" id="prep">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">05</span> Prepare</p>
          <h2 class="h2">목적지 다음은 준비 순서</h2>
        </div>
      </div>
      <div class="cross-grid">
        <a class="cross-card" href="{base}sea-checklist-codes.html">
          <span class="cross-card__k">준비물</span>
          <strong>출국 전날 체크리스트 27개</strong>
          <em>서류·결제·상비약·편의템 5개 분류</em>
        </a>
        <a class="cross-card" href="{base}family-60th-budget.html">
          <span class="cross-card__k">비용 비교</span>
          <strong>다낭 vs 나트랑 vs 후쿠오카 4인 비용</strong>
          <em>같은 3박 4일 총액 비교</em>
        </a>
        <a class="cross-card" href="{base}trip-check/">
          <span class="cross-card__k">출발 점검</span>
          <strong>출발 D-7 · 취소·환불 점검</strong>
          <em>무료취소 마감·입국신고·휴관일·환율</em>
        </a>
        <a class="cross-card" href="{base}blog/index.html">
          <span class="cross-card__k">블로그</span>
          <strong>최신 여행 노트 {total}편</strong>
          <em>날짜별 새 글과 태그 필터</em>
        </a>
      </div>
    </div>
  </section>

  <section class="section" id="faq" aria-labelledby="faq-title">
    <div class="container">
      <div class="section-head">
        <div class="section-head__left">
          <p class="kicker"><span class="n">06</span> FAQ</p>
          <h2 class="h2" id="faq-title">자주 묻는 질문</h2>
        </div>
      </div>
      <div class="faq-list">{faq_html}</div>
    </div>
  </section>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}data/guides.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# 교차 전환 필터 (홈 · /destinations/)
# --------------------------------------------------------------------------- #
def cross_section(base: str, posts: list[dict], counts: dict[str, int], kicker_n: str = "02",
                  heading: str = "조건 두어 개로, 코스와 준비물을 한 번에", section_id: str = "cross") -> str:
    total = len(posts)
    rows = []
    for p in posts:
        tags = p["tags"]
        parents = "1" if "부모님동반" in tags else "0"
        kids = "1" if ("아이동반" in tags or "아이중심" in tags) else "0"
        budget = p.get("budget_man") or 0
        qtext = " ".join([REGION_HUB_LABEL[p["region_name"]], p["region_name"]] + tags)
        duration = p["meta_info"].get("duration", "")
        rows.append(
            f'<li class="xrow" data-region="{p["region_slug"]}" data-budget="{budget}" data-parents="{parents}" data-kids="{kids}" data-q="{esc(qtext)}">'
            f'<a href="{base}{esc(p["url"])}">'
            f'<span class="xrow__badge">{esc(REGION_BADGE[p["region_name"]])}</span>'
            f'<span class="xrow__body"><strong class="xrow__title">{esc(p["title"])}</strong>'
            f'<span class="xrow__meta">{esc(duration)} · {esc(p.get("budget_summary", ""))}</span></span>'
            f'</a></li>'
        )
    tabs = [
        f'<button class="tab" type="button" role="tab" data-x-region="all" data-label="전체" data-hub="destinations/" aria-selected="true">전체 <span class="c">{total}</span></button>'
    ]
    for r in REGION_ORDER:
        tabs.append(
            f'<button class="tab" type="button" role="tab" data-x-region="{REGION_SLUG[r]}" data-label="{esc(REGION_HUB_LABEL[r])}" data-hub="destinations/{REGION_SLUG[r]}/" aria-selected="false">{esc(REGION_HUB_LABEL[r])} <span class="c">{counts[r]}</span></button>'
        )
    return f"""<!-- XFIND:AUTO:START (build.py가 생성합니다. 직접 수정하지 마세요) -->
<section class="section section--soft" id="{section_id}">
  <div class="container">
    <div class="section-head">
      <div class="section-head__left">
        <p class="kicker"><span class="n">{kicker_n}</span> Cross Find</p>
        <h2 class="h2">{esc(heading)}</h2>
      </div>
      <p class="note">권역·검색어와 체크박스로 {total}편 중 맞는 코스만 추리고, 같은 조건의 준비물 체크·비용 비교·출발 점검까지 나란히 보여줍니다.</p>
    </div>
    <div class="xfind" data-xfind data-x-base="{base}">
      <div class="xfind__bar">
        <label class="xfind__search" for="x-q-{section_id}">
          <span>지역·도시·명소 검색</span>
          <input id="x-q-{section_id}" type="search" data-x-q placeholder="예: 후쿠오카, 온천, 케이블카, 하동" autocomplete="off">
        </label>
        <div class="tabs xfind__tabs" role="tablist" aria-label="권역">{''.join(tabs)}</div>
        <div class="xfind__checks" role="group" aria-label="조건 필터">
          <label class="xcheck"><input type="checkbox" data-x-parents><span>부모님 동반</span></label>
          <label class="xcheck"><input type="checkbox" data-x-kids><span>아이 동반</span></label>
          <label class="xcheck"><input type="checkbox" data-x-budget><span>200만 원 이하</span></label>
          <button class="reset-btn" type="button" data-x-reset hidden>조건 초기화</button>
        </div>
      </div>
      <p class="xfind__status" data-x-status aria-live="polite"><span><strong>{total}</strong>편 코스 · 조건 없음</span></p>
      <ul class="xfind__list" data-x-list>
        {''.join(rows)}
      </ul>
      <div class="empty-state" data-x-empty>
        <strong>조건에 맞는 코스가 없습니다</strong>
        검색어를 줄이거나 체크를 하나 풀어 보세요.
      </div>
      <div class="xfind__more"><button class="btn btn--ghost btn--sm" type="button" data-x-more>{total}편 모두 보기</button></div>
      <div class="xfind__cross">
        <p class="xfind__cross-label">이 조건에서 함께 보기</p>
        <div class="cross-grid">
          <a class="cross-card" href="{base}sea-checklist-codes.html" data-x-cross="prep">
            <span class="cross-card__k">준비물</span>
            <strong>출국 전날 체크리스트 27개</strong>
            <em data-x-cross-prep-label>출국 전날 체크 27개</em>
          </a>
          <a class="cross-card" href="{base}family-60th-budget.html" data-x-cross="budget">
            <span class="cross-card__k">비용 비교</span>
            <strong>다낭 vs 나트랑 vs 후쿠오카 4인 비용</strong>
            <em>3박 4일 총액 비교</em>
          </a>
          <a class="cross-card" href="{base}trip-check/" data-x-cross="check">
            <span class="cross-card__k">출발 점검</span>
            <strong>출발 D-7 · 취소·환불 점검</strong>
            <em data-x-cross-check-label>전체 권역 체크리스트</em>
          </a>
          <a class="cross-card" href="{base}destinations/" data-x-cross="hub">
            <span class="cross-card__k">목적지 허브</span>
            <strong data-x-cross-hub-title>4개 권역 · 도시 클러스터</strong>
            <em>권역·도시별로 모아 보기</em>
          </a>
        </div>
      </div>
    </div>
  </div>
</section>
<!-- XFIND:AUTO:END -->"""


# --------------------------------------------------------------------------- #
# 출발 D-7 점검표 (/trip-check/)
# --------------------------------------------------------------------------- #
TRIP_CHECK_GROUPS = [
    {
        "id": "cancel",
        "title": "항공 · 숙소 무료취소 마감",
        "items": [
            {"id": "flight-deadline", "label": "항공권 무료취소·변경 마감일 캘린더에 등록", "hint": "요금제마다 다릅니다. 보통 출발 7일 전~24시간 전이므로 예약처 마이페이지에서 정확한 날짜와 시각을 확인하세요.", "regions": "all"},
            {"id": "hotel-deadline", "label": "숙소 무료취소 기한 확인 (보통 체크인 3~7일 전)", "hint": "무료취소 마감이 지나면 1박 요금이 청구됩니다. 결제 전 취소 규정을 캡처해 두세요.", "regions": "all"},
            {"id": "activity-deadline", "label": "투어·입장권·렌터카 무료취소 기한 확인", "hint": "이용일 하루 전까지 무료 취소가 많은 편입니다. 날짜 변경 가능 여부도 함께 봅니다.", "regions": "all"},
            {"id": "voucher", "label": "항공·숙소·투어 바우처 휴대폰에 오프라인 저장", "hint": "현지 네트워크가 없어도 열리도록 캡처해 둡니다.", "regions": "all"},
            {"id": "checkin", "label": "출국 24시간 전 온라인 체크인·좌석 지정", "hint": "아이·부모님 좌석을 붙여 두면 편합니다.", "regions": "all"},
            {"id": "rebook", "label": "요금 인하 시 취소 후 재예약 비용 비교", "hint": "무료취소 기한 전이라면 현재 요금과 새 예약 차액을 계산해 보세요.", "regions": "all"},
            {"id": "deposit", "label": "숙소 보증금·현지 결제 통화와 카드 한도 확인", "regions": "all"},
        ],
    },
    {
        "id": "entry",
        "title": "입국 신고 · 서류",
        "items": [
            {"id": "passport", "label": "여권 유효기간 6개월 이상 확인", "hint": "귀국일 기준으로 남아 있어야 합니다.", "regions": "japan sea other"},
            {"id": "passport-copy", "label": "여권 사본·사진 1장 휴대폰에 저장", "regions": "japan sea other"},
            {"id": "vietnam", "label": "베트남: e-VOA 사전 신청(또는 45일 무비자) 확인", "hint": "e-VOA는 공식 포털에서 신청하고 승인서를 출력·캡처합니다. 45일 무비자는 여권 유효기간를 확인하세요.", "regions": "sea"},
            {"id": "thailand", "label": "태국: TDAC 입국신고 무료 작성(도착 3일 전부터)", "hint": "공식 사이트에서 무료로 작성합니다. 비용을 받는 사칭 사이트에 주의하세요.", "regions": "sea"},
            {"id": "philippines", "label": "필리핀: eTravel 입국신고 무료 작성", "regions": "sea"},
            {"id": "malaysia", "label": "말레이시아: MDAC 입국신고(도착 3일 전부터)", "regions": "sea"},
            {"id": "indonesia", "label": "인도네시아: e-VOA·All Indonesia 입국신고·발리 관광세", "regions": "sea"},
            {"id": "cambodia-laos", "label": "캄보디아 e-Arrival · 라오스 입국서류 확인", "regions": "sea"},
            {"id": "japan-vjw", "label": "일본: 비짓재팬웹(VJW) 등록·QR 캡처", "hint": "입국심사·세관 QR을 미리 만들고 오프라인에서도 열리게 캡처합니다.", "regions": "japan"},
            {"id": "taiwan", "label": "대만: TWAC 입국신고(무료) · 홍콩·마카오 체류 기간 확인", "regions": "other"},
            {"id": "guam", "label": "괌: G-CNMI ETA(또는 ESTA)·Guam EDF 제출", "regions": "other"},
            {"id": "domestic-id", "label": "국내: 신분증·운전면허증(렌터카는 실물 면허)", "regions": "domestic"},
        ],
    },
    {
        "id": "move",
        "title": "교통 · 환불 규정",
        "items": [
            {"id": "car-check", "label": "자가용 정비·유류비·통행료·주차 예약 확인", "regions": "domestic"},
            {"id": "rental", "label": "렌터카 예약·운전면허·보험(자차 포함 여부) 확인", "regions": "domestic japan other"},
            {"id": "rail-pass", "label": "철도 패스·교통권 교환·환불 조건 확인", "hint": "JR 패스·간사이 패스 등은 사용 개시 전 교환·환불 규정이 다릅니다.", "regions": "japan"},
            {"id": "airport-transfer", "label": "공항→숙소 이동 수단과 막차 시간 확인", "regions": "japan sea other"},
            {"id": "transit-card", "label": "현지 교통카드·택시 호출 앱 설치", "regions": "japan sea other"},
        ],
    },
    {
        "id": "local",
        "title": "현지 준비 · 안전",
        "items": [
            {"id": "weather-alt", "label": "우천·한파 대체 실내 일정 1개 정해 두기", "regions": "all"},
            {"id": "closed-days", "label": "일정표 속 박물관·미술관·케이블카 휴관일·점검일 재확인", "hint": "현지 공휴일·월요일 휴관·정기 점검일을 공식 안내에서 다시 확인합니다.", "regions": "all"},
            {"id": "sunset", "label": "일몰 시각과 막차·마감 시간 확인", "regions": "all"},
            {"id": "insurance", "label": "여행자보험 가입 증서 저장", "regions": "japan sea other"},
            {"id": "exchange", "label": "환율 확인·트래블카드 충전·현금 20~30만 원", "regions": "japan sea other"},
            {"id": "esim", "label": "eSIM·유심 개통 예약, 로밍 자동 차단 확인", "regions": "japan sea other"},
            {"id": "adapter", "label": "멀티 어댑터·보조배터리 기내 반입 준비", "regions": "japan sea other"},
            {"id": "meds", "label": "상비약·정기 복용약 여유분(2일치)", "regions": "all"},
            {"id": "rain-gear", "label": "우산·방수 파우치·여분 양말", "regions": "japan sea other"},
        ],
    },
]

TRIP_CHECK_REGIONS = [("all", "전체"), ("domestic", "국내"), ("japan", "일본"), ("sea", "동남아"), ("other", "중화권·기타")]


def trip_check_tool_html() -> tuple[int, str]:
    total = 0
    groups_html = []
    region_hits = {key: 0 for key, _ in TRIP_CHECK_REGIONS}
    for g in TRIP_CHECK_GROUPS:
        items = []
        for it in g["items"]:
            total += 1
            regions = it.get("regions", "all")
            for key, _ in TRIP_CHECK_REGIONS:
                if key == "all" or regions == "all" or key in regions.split():
                    region_hits[key] += 1
            key = f'{g["id"]}.{it["id"]}'
            hint = f'<span class="hint">{esc(it["hint"])}</span>' if it.get("hint") else ""
            items.append(
                f'<div class="check-item" data-item="{esc(key)}" data-regions="{esc(regions)}">'
                f'<input type="checkbox" id="tc-{esc(g["id"])}-{esc(it["id"])}" data-check="{esc(key)}">'
                f'<label for="tc-{esc(g["id"])}-{esc(it["id"])}"><span>{esc(it["label"])}</span>{hint}</label>'
                '</div>'
            )
        groups_html.append(
            f'<section class="check-group" id="tc-{esc(g["id"])}" data-group="{esc(g["id"])}">'
            f'<div class="check-group__head"><h3>{esc(g["title"])}</h3>'
            f'<span class="gcount" data-group-count="{esc(g["id"])}">0 / {len(g["items"])}</span></div>'
            + "".join(items)
            + '</section>'
        )
    chips = "".join(
        f'<button class="chip" type="button" data-tc-region="{key}" aria-pressed="{"true" if key == "all" else "false"}">{esc(label)} <span class="{key}">{region_hits[key]}</span></button>'
        for key, label in TRIP_CHECK_REGIONS
    )
    tool = f"""<div class="tc-tool" data-tripcheck>
      <div class="tc-bar">
        <div class="tc-filter" role="group" aria-label="권역 필터">{chips}</div>
        <label class="tc-date">출발일 (선택)
          <input type="date" data-tc-date aria-label="출발일">
        </label>
        <p class="tc-dday" data-tc-dday>출발일을 넣으면 D-day를 계산해 드립니다.</p>
      </div>
      <div class="check-top">
        <p class="check-top__count"><b data-check-count>0</b>/ {total} 완료</p>
        <div class="progress" role="progressbar" aria-label="출발 점검 진행률" aria-valuemin="0" aria-valuemax="{total}" aria-valuenow="0"><span data-check-bar></span></div>
        <button class="reset-btn" type="button" data-check-reset>전체 초기화</button>
      </div>
      <p class="small muted" data-check-status style="margin:-14px 0 22px">아직 아무것도 체크하지 않았습니다. 출발 전에 하나씩 지워 보세요.</p>
      <div data-checklist>
        {''.join(groups_html)}
      </div>
      <div class="empty-state" data-tc-empty>
        <strong>이 권역에 해당하는 항목이 없습니다</strong>
        다른 권역을 선택해 보세요.
      </div>
    </div>"""
    return total, tool


def trip_check_page(posts: list[dict]) -> str:
    base = "../"
    total, tool = trip_check_tool_html()
    title = "출발 D-7 취소·환불·입국 점검 체크리스트 | TripBridge"
    description = (
        "출발 7일 전부터 확인할 항공·숙소 무료취소 마감, e-VOA·TDAC·비짓재팬웹 입국신고, "
        "휴관일·우천 대체 일정·환율을 권역별로 골라 체크하는 점검표. 체크 상태는 브라우저에 저장됩니다."
    )
    canonical = url_abs("trip-check/")
    faq_items = [
        ("무료취소 마감은 언제까지인가요?",
         "항공은 요금제마다 달라 보통 출발 7일 전~24시간 전, 숙소는 보통 체크인 3~7일 전입니다. 마이페이지와 확약서에 적힌 정확한 날짜·시각이 기준이니 출발 7일 전에 캘린더에 미리 등록해 두세요."),
        ("입국 신고는 미리 해야 하나요?",
         "태국 TDAC·필리핀 eTravel·말레이시아 MDAC는 도착 3일 전부터, 일본 비짓재팬웹은 출국 전에 QR을 만들어 두면 공항에서 줄을 덜 섭니다. 베트남 e-VOA는 승인까지 며칠 걸릴 수 있어 출발 1~2주 전에 신청하세요."),
        ("체크한 내용은 저장되나요?",
         "이 브라우저(localStorage)에 자동 저장되어 다음에 열어도 그대로 남습니다. 다른 기기나 시크릿 창에서는 새로 시작됩니다."),
    ]
    faq_html = "".join(
        f'<details class="faq-item"><summary><span class="faq-q">Q</span>{esc(q)}</summary>'
        f'<div class="faq-a"><p>{esc(a)}</p></div></details>'
        for q, a in faq_items
    )
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs("assets/images/og-sea-flatlay.jpg"),
        og_type="website",
        keywords=["출발 전 체크리스트", "무료취소 마감", "e-VOA", "TDAC", "비짓재팬웹", "여행 준비"],
        jsonld_blocks=[
            organization_ld(),
            webpage_ld("trip-check/", title, description),
            breadcrumb_ld([("홈", ""), ("출발 점검", "trip-check/")]),
            faq_ld(faq_items),
        ],
    )
    recent_posts = "".join(
        f'<a href="{base}{esc(p["url"])}"><span>{esc(p["title"])}</span>'
        f'<span class="dur">{esc(p["date_iso"][5:].replace("-", "."))}</span></a>'
        for p in posts[:6]
    )
    partner_html = partner_links_html(base)

    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="tripcheck">
{header(base, 'tripcheck')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}destinations/">목적지</a><span class="sep">/</span>
      <span>출발 점검</span>
    </nav>

    <header class="page-head">
      <div class="page-head__grid">
        <div>
          <p class="eyebrow">Trip Check · D-7 → D-0</p>
          <h1>출발 D-7,<br>취소·환불·입국 한 번에 점검</h1>
          <p class="lede">항공·숙소 무료취소 마감부터 e-VOA·TDAC·비짓재팬웹 입국신고, 휴관일·우천 대체 일정·환율까지. 권역을 고르면 그 일정에 맞는 항목만 남습니다. 체크 상태는 이 브라우저에 저장됩니다.</p>
          <nav class="day-nav" aria-label="섹션 바로가기">
            <a href="#tripcheck-tool"><b>01</b> 출발 점검표</a>
            <a href="#deadlines"><b>02</b> 무료취소 기준</a>
            <a href="#faq"><b>03</b> 자주 묻는 질문</a>
          </nav>
        </div>
        <figure class="page-figure" style="margin:0">
          <img src="{base}assets/images/sea-flatlay.webp" alt="흰 리넨 위에 정리한 여권, 탑승권, 유심, 상비약 등 여행 준비물" width="1536" height="1024" decoding="async" fetchpriority="high">
        </figure>
      </div>
    </header>

    <dl class="summary-strip">
      <div class="summary-cell"><dt>항목</dt><dd>{total}개 · 4분류</dd></div>
      <div class="summary-cell"><dt>권역 필터</dt><dd>국내 · 일본 · 동남아 · 중화권·기타</dd></div>
      <div class="summary-cell"><dt>체크 저장</dt><dd>이 브라우저에 자동 저장</dd></div>
      <div class="summary-cell"><dt>D-day</dt><dd>출발일 입력으로 자동 계산</dd></div>
    </dl>

    <div class="with-aside">
      <article class="article">
        <section id="tripcheck-tool" aria-labelledby="tc-title">
          <h2 id="tc-title">출발 D-7 점검 체크리스트 <span class="count">{total} ITEMS</span></h2>
          {tool}
        </section>

        <section id="deadlines" aria-labelledby="deadlines-title">
          <h2 id="deadlines-title">무료취소 마감, 이렇게 확인하세요</h2>
          <p>무료취소 기한은 상품 종류와 요금제마다 다릅니다. 결제 전 확약서에 적힌 날짜·시각이 기준이며, 아래는 일반적인 기준입니다. 정확한 값은 예약처 마이페이지에서 확인하세요.</p>
          <div class="table-wrap"><table class="table">
            <thead><tr><th scope="col">항목</th><th scope="col">보통 무료취소 마감</th><th scope="col">확인할 것</th></tr></thead>
            <tbody>
              <tr><td data-label="항목">항공권</td><td data-label="보통 무료취소 마감">출발 7일 전~24시간 전</td><td data-label="확인할 것">요금제별 환불 수수료, 날짜 변경 가능 여부</td></tr>
              <tr><td data-label="항목">숙소</td><td data-label="보통 무료취소 마감">체크인 3~7일 전</td><td data-label="확인할 것">마감 후 1박·전액 부과 여부, 현지 시간 기준</td></tr>
              <tr><td data-label="항목">투어·입장권</td><td data-label="보통 무료취소 마감">이용일 전날까지</td><td data-label="확인할 것">날짜 변경 가능 여부, 기상 악화 시 환불</td></tr>
              <tr><td data-label="항목">렌터카·픽업</td><td data-label="보통 무료취소 마감">픽업 48시간 전</td><td data-label="확인할 것">노쇼 수수료, 운전면허·보험 조건</td></tr>
              <tr><td data-label="항목">철도 패스·교통권</td><td data-label="보통 무료취소 마감">사용 개시 전</td><td data-label="확인할 것">교환 전후 환불 규정, 수령 방식</td></tr>
            </tbody>
          </table></div>
          <div class="tip">
            <p class="tip__label">마감이 지났다면</p>
            <p>먼저 예약처에 날짜 변경을 문의하고, 변경이 안 되면 취소 후 재예약 비용과 비교해 보세요. 일정이 바뀔 가능성이 있다면 무료취소 기한이 넉넉한 요금제를 처음부터 고르는 편이 안전합니다.</p>
          </div>
        </section>

        <section class="faq" id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
          {faq_html}
        </section>
        {partner_html}
      </article>

      <aside class="aside" aria-label="출발 준비와 관련된 페이지">
        <div class="side-card">
          <p class="side-card__label">Read next</p>
          <div class="side-list">
            <a href="{base}sea-checklist-codes.html"><span>준비물 체크리스트 27개</span><span class="dur">전날</span></a>
            <a href="{base}family-60th-budget.html"><span>4인 비용 비교</span><span class="dur">3곳</span></a>
            <a href="{base}destinations/"><span>목적지 허브</span><span class="dur">4권역</span></a>
            <a href="{base}blog/index.html"><span>블로그 전체</span><span class="dur">{len(posts)}편</span></a>
          </div>
        </div>
        <div class="side-card">
          <p class="side-card__label">Note</p>
          <p>체크 상태와 출발일은 이 브라우저(localStorage)에만 저장됩니다. 다른 기기나 시크릿 창에서는 새로 시작됩니다.</p>
        </div>
        <div class="side-card">
          <p class="side-card__label">Recent</p>
          <div class="side-list">{recent_posts}</div>
        </div>
      </aside>
    </div>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}data/guides.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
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


def inject_index(posts: list[dict], clusters: list[dict] | None = None) -> None:
    path = ROOT / "index.html"
    src = path.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- BLOG:AUTO:START.*?<!-- BLOG:AUTO:END -->", re.S)
    if not pattern.search(src):
        raise SystemExit("index.html에 BLOG:AUTO:START / END 마커가 없습니다.")
    src = pattern.sub(lambda _: index_section(posts), src)
    xpattern = re.compile(r"<!-- XFIND:AUTO:START.*?<!-- XFIND:AUTO:END -->", re.S)
    if xpattern.search(src):
        counts = region_counts(posts)
        src = xpattern.sub(lambda _: cross_section("", posts, counts, kicker_n="03"), src)
    path.write_text(src, encoding="utf-8")


# --------------------------------------------------------------------------- #
# feeds
# --------------------------------------------------------------------------- #
def sitemap(posts: list[dict]) -> str:
    entries = [
        ("", SITE_UPDATED, "weekly", "1.0"),
        ("blog/", max(p["updated_iso"] for p in posts) if posts else "2026-11-28", "weekly", "0.9"),
        ("destinations/", SITE_UPDATED, "weekly", "0.9"),
    ]
    for region in REGION_ORDER:
        entries.append((f"destinations/{REGION_SLUG[region]}/", SITE_UPDATED, "weekly", "0.8"))
    entries.append(("trip-check/", SITE_UPDATED, "monthly", "0.8"))
    for post in posts:
        entries.append((post["url"], post["updated_iso"], "monthly", "0.8"))
    for guide in [
        ("danang-3n4d.html", SITE_UPDATED),
        ("family-60th-budget.html", SITE_UPDATED),
        ("sea-checklist-codes.html", SITE_UPDATED),
        ("jeju-family-2n3d.html", SITE_UPDATED),
    ]:
        entries.append((guide[0], guide[1], "monthly", "0.9"))
    for path, _label, lastmod in TRUST_PAGES:
        entries.append((path, SITE_UPDATED, "monthly", "0.5"))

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
        f"- [홈 — 여행 준비 허브]({SITE['url']}/): 가이드 4종, 준비물 체크리스트 27개, 조건별 교차 검색",
        f"- [목적지 허브]({SITE['url']}/destinations/): 국내·일본·동남아·기타 해외 4개 권역과 도시별 클러스터로 {len(posts)}편 코스 정리",
        f"- [국내 목적지 허브]({SITE['url']}/destinations/domestic/): 주말 1박 2일·제주·부산 코스",
        f"- [일본 목적지 허브]({SITE['url']}/destinations/japan/): 규슈·오사카·교토·도쿄·삿포로·호쿠리쿠 코스",
        f"- [동남아 목적지 허브]({SITE['url']}/destinations/sea/): 베트남·태국·필리핀·말레이시아·인도네시아 코스",
        f"- [중화권·기타 해외 허브]({SITE['url']}/destinations/other/): 대만·홍콩·마카오·괌 코스",
        f"- [출발 D-7 점검표]({SITE['url']}/trip-check/): 항공·숙소 무료취소 마감, 입국신고(e-VOA·TDAC·VJW), 휴관일·환율 점검 (브라우저 저장)",
        f"- [블로그 아카이브]({SITE['url']}/blog/): 지역·태그별 글 목록",
        f"- [트립브릿지 소개]({SITE['url']}/about.html): 무엇을, 어떻게 쓰는지와 4인 가족 비용 산정 기준",
        f"- [문의·정보 제보]({SITE['url']}/contact.html): {CONTACT_EMAIL}",
        f"- [개인정보 처리방침]({SITE['url']}/privacy.html): 쿠키·저장 정책, 외부 링크 안내",
        f"- [전체 글 요약(llms-full.txt)]({SITE['url']}/llms-full.txt): {len(posts)}편 핵심 요약 전문",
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


def llms_full_txt(posts: list[dict], clusters: list[dict] | None = None) -> str:
    """llms-full.txt — 전체 블로그 글의 핵심 요약과 상세 코스 4종, 목적지 클러스터를 모은 전체판."""
    clusters = clusters or []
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
        f"- [목적지 허브]({SITE['url']}/destinations/): 국내·일본·동남아·기타 해외 4개 권역과 도시 클러스터 ({len(clusters)}개)",
        f"- [국내 허브]({SITE['url']}/destinations/domestic/) · [일본 허브]({SITE['url']}/destinations/japan/) · [동남아 허브]({SITE['url']}/destinations/sea/) · [중화권·기타 허브]({SITE['url']}/destinations/other/)",
        f"- [출발 D-7 점검표]({SITE['url']}/trip-check/): 무료취소 마감, 입국신고, 휴관일, 환율 점검 체크리스트",
        f"- [블로그 아카이브]({SITE['url']}/blog/): 지역·태그 필터가 있는 전체 글 목록 ({len(posts)}편)",
        f"- [llms.txt]({SITE['url']}/llms.txt): 링크 중심의 간단한 인덱스",
        f"- [사이트맵]({SITE['url']}/sitemap.xml) · [RSS]({SITE['url']}/rss.xml)",
        "",
        "## 4인 가족 비용 산정 기준",
        "",
        "- 인원: 4인(부모님 2 + 성인 2, 또는 성인 2 + 아이 1 + 부모님 1). 글마다 '인원' 항목에 구성이 적혀 있다.",
        "- 해외: 인천 출발 직항 왕복, 4성급 패밀리룸 또는 2객실, 하루 3식, 온라인 사전 예약 기준.",
        "- 국내 자차: 유류비·통행료·주차비 포함.",
        "- 항목: 항공 · 숙소 · 공항·현지 교통 · 식비 · 입장·체험 · eSIM · 여행자보험 · 기념물·예비·팁을 표로 나눠 적고, 마지막 줄에 4인 합계와 1인 금액을 둔다.",
        "- 시점: 각 글 작성 시점(2026년 11~12월) 검색·공식 안내 기준. 환율·성수기·유가에 따라 달라지므로 예약 직전에 최종 금액을 확인해야 한다.",
        "",
    ]
    if clusters:
        lines += ["## 목적지 클러스터 (도시·지역별)", ""]
        for c in clusters:
            slug = REGION_SLUG[c["region"]]
            titles = ", ".join(m["title"] for m in c["members"][:4])
            more = f" 외 {c['count'] - 4}편" if c["count"] > 4 else ""
            lines.append(
                f"- [{c['region']} · {c['name']}]({SITE['url']}/destinations/{slug}/#cluster-{c['key']}): {c['lead']} ({c['count']}편) — {titles}{more}"
            )
        lines.append("")
    lines += [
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
        shutil.rmtree(ROOT / "destinations", ignore_errors=True)
        shutil.rmtree(ROOT / "trip-check", ignore_errors=True)

    posts = load_posts()
    if not posts:
        raise SystemExit("content/posts/에 글이 없습니다.")
    enrich_posts(posts)
    clusters = build_clusters(posts)
    counts = region_counts(posts)

    (ROOT / "posts").mkdir(exist_ok=True)
    (ROOT / "blog").mkdir(exist_ok=True)
    (ROOT / "destinations").mkdir(exist_ok=True)
    (ROOT / "trip-check").mkdir(exist_ok=True)

    for post in posts:
        (ROOT / "posts" / f"{post['slug']}.html").write_text(
            post_page(post, posts, clusters), encoding="utf-8"
        )
    (ROOT / "blog" / "index.html").write_text(blog_page(posts), encoding="utf-8")
    (ROOT / "destinations" / "index.html").write_text(
        destinations_page(posts, clusters, counts), encoding="utf-8"
    )
    for region in REGION_ORDER:
        slug = REGION_SLUG[region]
        (ROOT / "destinations" / slug).mkdir(exist_ok=True)
        (ROOT / "destinations" / slug / "index.html").write_text(
            region_page(region, posts, clusters, counts), encoding="utf-8"
        )
    (ROOT / "trip-check" / "index.html").write_text(trip_check_page(posts), encoding="utf-8")
    inject_index(posts, clusters)
    (ROOT / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    (ROOT / "rss.xml").write_text(rss(posts), encoding="utf-8")
    (ROOT / "llms.txt").write_text(llms_txt(posts), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(llms_full_txt(posts, clusters), encoding="utf-8")

    print(f"built {len(posts)} posts")
    print(f"  destinations/ ({len(clusters)} clusters) · destinations/{{domestic,japan,sea,other}}/ · trip-check/")
    for region in REGION_ORDER:
        print(f"    {REGION_HUB_LABEL[region]}: {counts[region]}편")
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
