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
from collections import Counter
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

# GA4 측정 (2026-12-29): 표준 gtag.js 직접 연동. GTM(GTM-55DH96DP)은 이중 수집 방지를 위해 넣지 않는다.
# 모든 빌드 페이지 <head>에 head()가 이 스니펫을 한 번만 넣는다. 정적 페이지는 HTML에 직접 들어 있음.
GA4_ID = "G-7KCHBQRJ99"
GA4_TAG = (
    "<!-- Google tag (gtag.js) -->\n"
    f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA4_ID}"></script>\n'
    "<script>\n"
    "  window.dataLayer = window.dataLayer || [];\n"
    "  function gtag(){dataLayer.push(arguments);}\n"
    "  gtag('js', new Date());\n"
    f"  gtag('config', '{GA4_ID}');\n"
    "</script>"
)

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
      <a href="{base}index.html#travel-data"{nav_class('traveldata')}>여행 데이터</a>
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
    <a href="{base}camping/">여행 데이터 · 가족 캠핑장</a>
    <a href="{base}crowd-forecast/">여행 데이터 · 관광지 혼잡도 예측</a>
    <a href="{base}rest-areas/">여행 데이터 · 고속도로 휴게소</a>
    <a href="{base}airport-guide/">여행 데이터 · 공항 혼잡도·운항</a>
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
        <a href="{base}camping/">가족 캠핑장 가이드</a>
        <a href="{base}crowd-forecast/">관광지 혼잡도 예측</a>
        <a href="{base}rest-areas/">고속도로 휴게소</a>
        <a href="{base}airport-guide/">공항 혼잡도·운항</a>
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
{extra}
{GA4_TAG}
<script src="{base}assets/js/tb-analytics.js" defer></script>"""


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
# 여행 데이터 (공공데이터 스냅샷) — /camping/ · /crowd-forecast/ · /rest-areas/ · /airport-guide/
# --------------------------------------------------------------------------- #
TRAVEL_UPDATED = "2027-01-02"
TRAVEL_HOLIDAYS_URL = "https://quicktool.kr/local/holidays/"
TRAVEL_DIR = ROOT / "data" / "travel_live"
TRAVEL_PAGES = [
    ("camping", "camping/", "가족 캠핑장"),
    ("crowdforecast", "crowd-forecast/", "관광지 혼잡도 예측"),
    ("restareas", "rest-areas/", "고속도로 휴게소"),
    ("airportguide", "airport-guide/", "공항 혼잡도·운항"),
]
TRAVEL_OG = "assets/images/og-sea-flatlay.jpg"


def travel_load(name: str):
    path = TRAVEL_DIR / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def travel_stamp(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    except (TypeError, ValueError):
        return iso or ""


def travel_css(base: str) -> str:
    return f'<link rel="stylesheet" href="{base}assets/css/travel-data.css">'


def travel_subnav(base: str, active: str) -> str:
    links = []
    for key, slug, label in TRAVEL_PAGES:
        cur = ' aria-current="page"' if key == active else ""
        links.append(f'<a href="{base}{slug}"{cur}>{esc(label)}</a>')
    return f'<nav class="tv-subnav" aria-label="여행 데이터 메뉴">{"".join(links)}</nav>'


def _tv_side(base: str, active: str, note: str, recent_posts: str) -> str:
    other = "".join(
        f'<a href="{base}{slug}"><span>{esc(label)}</span><span class="dur">보기</span></a>'
        for key, slug, label in TRAVEL_PAGES if key != active
    )
    return f"""      <aside class="aside" aria-label="여행 데이터 관련 페이지">
        <div class="side-card">
          <p class="side-card__label">Travel Data</p>
          <div class="side-list">
            {other}
            <a href="{base}trip-check/"><span>출발 D-7 점검표</span><span class="dur">D-7</span></a>
            <a href="{base}destinations/"><span>목적지 허브</span><span class="dur">4권역</span></a>
            <a href="{TRAVEL_HOLIDAYS_URL}"><span>2027 황금연휴 달력</span><span class="dur">연휴</span></a>
          </div>
        </div>
        <div class="side-card">
          <p class="side-card__label">Note</p>
          <p>{note}</p>
        </div>
        <div class="side-card">
          <p class="side-card__label">Recent</p>
          <div class="side-list">{recent_posts}</div>
        </div>
      </aside>"""


def _tv_recent(posts: list[dict], base: str) -> str:
    return "".join(
        f'<a href="{base}{esc(p["url"])}"><span>{esc(p["title"])}</span>'
        f'<span class="dur">{esc(p["date_iso"][5:].replace("-", "."))}</span></a>'
        for p in posts[:5]
    )


def _tv_faq_html(items: list[tuple[str, str]]) -> str:
    return "".join(
        f'<details class="faq-item"><summary><span class="faq-q">Q</span>{esc(q)}</summary>'
        f'<div class="faq-a"><p>{esc(a)}</p></div></details>'
        for q, a in items
    )


def _tv_holiday_link(base: str) -> str:
    return (
        f'<div class="tv-notice">2027년 황금연휴·대체공휴일 날짜는 '
        f'<a class="tv-link" href="{TRAVEL_HOLIDAYS_URL}" target="_blank" rel="noopener noreferrer">2027 황금연휴 달력(퀵툴즈 로컬)</a>에서 한눈에 확인하고, '
        f'주말 일정은 위 데이터와 함께 짜 보세요.</div>'
    )


# --------------------------------------------------------------------------- #
# /camping/
# --------------------------------------------------------------------------- #
CAMP_FAC_CHIPS = ["화장실", "샤워실", "개수대", "전기", "온수", "물놀이장", "놀이터", "트램펄린", "운동시설", "장작판매", "무선인터넷", "마트·편의점", "반려동물"]
CAMP_TYPES = [("all", "전체 유형"), ("일반야영장", "일반야영장"), ("자동차야영장", "자동차야영장"), ("글램핑", "글램핑"), ("카라반", "카라반")]


def _camp_rows(data: dict) -> list[dict]:
    fields = data["fields"]
    return [dict(zip(fields, it)) for it in data["items"]]


def _camp_tokens(r: dict) -> list[str]:
    return [x.strip() for x in str(r.get("sbrs") or "").split(",") if x.strip()]


def _camp_fac_badges(r: dict) -> str:
    tokens = _camp_tokens(r)
    s = str(r.get("sbrs") or "")

    def has(t: str) -> bool:
        return t in tokens or t in s

    out: list[str] = []
    if r["toilet"] > 0 or has("화장실"):
        out.append("화장실" + (f' {r["toilet"]}' if r["toilet"] > 0 else ""))
    if r["swrm"] > 0 or has("샤워실"):
        out.append("샤워실" + (f' {r["swrm"]}' if r["swrm"] > 0 else ""))
    if r["wtrpl"] > 0 or has("개수대"):
        out.append("개수대" + (f' {r["wtrpl"]}' if r["wtrpl"] > 0 else ""))
    for t in ["전기", "온수", "무선인터넷", "물놀이장", "놀이터", "트램펄린", "운동시설", "장작판매", "마트.편의점"]:
        if has(t):
            out.append(t.replace(".", "·"))
    if r.get("brazier"):
        out.append("화로대 " + r["brazier"])
    if str(r.get("animal") or "").startswith("가능"):
        out.append("반려동물 " + r["animal"])
    if r.get("theme"):
        out.append(r["theme"])
    if r.get("glampInner"):
        out.append("글램핑 " + r["glampInner"])
    if r.get("caravInner"):
        out.append("카라반 " + r["caravInner"])
    return "".join(f'<span class="tv-fac tv-fac--on">{esc(t)}</span>' for t in out[:14])


def _camp_url(u: str) -> str:
    u = (u or "").strip()
    if u.lower().startswith("www."):
        return "https://" + u
    return u if u.lower().startswith(("http://", "https://")) else ""


def _camp_card_html(r: dict) -> str:
    types = "".join(
        f'<span class="tv-badge tv-badge--type">{esc(t)}</span>'
        for t in str(r.get("types") or "").split(",") if t
    )
    off = f'<span class="tv-badge tv-badge--off">{esc(r["status"])}</span>' if r.get("status") and r["status"] != "운영" else ""
    img = (
        f'<img class="tv-card__thumb" loading="lazy" src="{esc(r["img"])}" alt="{esc(r["name"])} 캠핑장 사진" width="96" height="72" onerror="this.style.display=\'none\'">'
        if str(r.get("img") or "").startswith("http") else ""
    )
    meta = []
    if r.get("sido") or r.get("sggu"):
        meta.append(f'<span>{esc(" ".join(x for x in [r["sido"], r["sggu"]] if x))}</span>')
    if r.get("addr"):
        meta.append(f'<span>{esc(r["addr"])}</span>')
    if r.get("tel"):
        meta.append(f'<span>☎ {esc(r["tel"])}</span>')
    if r.get("lct"):
        meta.append(f'<span>{esc(r["lct"])}</span>')
    actions = []
    home = _camp_url(r.get("homepage", ""))
    if home:
        actions.append(f'<a class="tv-link" href="{esc(home)}" target="_blank" rel="noopener noreferrer">홈페이지</a>')
    resve = _camp_url(r.get("resveUrl", ""))
    if resve:
        lbl = "예약" + (f' ({r["resveCl"]})' if r.get("resveCl") else "")
        actions.append(f'<a class="tv-link" href="{esc(resve)}" target="_blank" rel="noopener noreferrer">{esc(lbl)}</a>')
    actions.append(f'<button class="tv-btn" type="button" data-c-share="{esc(r["id"])}">공유</button>')
    return (
        '<li class="tv-card">'
        f'<div class="tv-card__head"><span class="tv-card__name">{esc(r["name"])}</span>{types}{off}</div>'
        f'<div class="tv-card__body">{img}<div class="tv-card__main">'
        f'<div class="tv-meta">{"".join(meta)}</div>'
        f'<div class="tv-facs">{_camp_fac_badges(r)}</div>'
        f'<div class="tv-actions">{"".join(actions)}</div>'
        '</div></div></li>'
    )


def camping_page(posts: list[dict]) -> str | None:
    data = travel_load("camping.json")
    if not data or not data.get("items"):
        return None
    rows = _camp_rows(data)
    total = len(rows)
    live = [r for r in rows if (r.get("status") or "") == "운영"]
    glamp = sum(1 for r in rows if "글램핑" in str(r.get("types") or ""))
    carav = sum(1 for r in rows if "카라반" in str(r.get("types") or ""))
    sido_counts = Counter(r["sido"] for r in rows)
    sidos = sorted(sido_counts)
    stamp = travel_stamp(data.get("fetched_at", ""))

    default_sorted = sorted(live, key=lambda r: (r["sido"] + r["sggu"], r["name"]))
    preview = default_sorted[:24]

    kids = [
        r for r in live
        if ("놀이터" in str(r.get("sbrs") or "") or "물놀이장" in str(r.get("sbrs") or ""))
        and (r["toilet"] > 0 or "화장실" in str(r.get("sbrs") or ""))
        and (r["swrm"] > 0 or "샤워실" in str(r.get("sbrs") or ""))
    ]
    kids.sort(key=lambda r: (
        -("물놀이장" in str(r.get("sbrs") or "")),
        -("트램펄린" in str(r.get("sbrs") or "")),
        -("놀이터" in str(r.get("sbrs") or "")),
        r["name"],
    ))
    kids = kids[:30]

    sido_opts = "".join(
        f'<option value="{esc(s)}">{esc(s)} ({sido_counts[s]:,})</option>' for s in sidos
    )
    type_chips = "".join(
        f'<button class="chip" type="button" data-c-type="{esc(v)}" aria-pressed="{"true" if v == "all" else "false"}">{esc(lbl)}</button>'
        for v, lbl in CAMP_TYPES
    )
    fac_chips = "".join(
        f'<button class="chip" type="button" data-c-fac="{esc(f)}" aria-pressed="false">{esc(f)}</button>'
        for f in CAMP_FAC_CHIPS
    )
    kids_rows = "".join(
        "<tr>"
        f'<td data-label="캠핑장"><b>{esc(r["name"])}</b></td>'
        f'<td data-label="지역">{esc(r["sido"])} {esc(r["sggu"])}</td>'
        f'<td data-label="유형">{esc(r["types"])}</td>'
        f'<td data-label="아이 편의">{esc(", ".join(t for t in ["물놀이장", "놀이터", "트램펄린", "운동시설"] if t in str(r.get("sbrs") or "")) or "화장실·샤워실")}</td>'
        f'<td data-label="문의">{esc(r["tel"] or "-")}</td>'
        "</tr>"
        for r in kids
    ) or '<tr><td colspan="5">조건에 맞는 캠핑장이 없습니다.</td></tr>'
    sido_rows = "".join(
        f'<tr><td data-label="시도"><b>{esc(s)}</b></td><td data-label="캠핑장" class="num">{sido_counts[s]:,}곳</td>'
        f'<td data-label="글램핑" class="num">{sum(1 for r in rows if r["sido"] == s and "글램핑" in str(r["types"])):,}곳</td>'
        f'<td data-label="카라반" class="num">{sum(1 for r in rows if r["sido"] == s and "카라반" in str(r["types"])):,}곳</td></tr>'
        for s in sorted(sidos, key=lambda x: -sido_counts[x])
    )
    base = "../"
    title = "전국 가족 캠핑장·글램핑 가이드 — 지역·편의시설 필터 | 트립브릿지"
    description = (
        f"한국관광공사 고캠핑 공공데이터 기준 전국 캠핑장 {total:,}곳을 지역·유형(일반·자동차·글램핑·카라반)·"
        "화장실·샤워실·개수대·물놀이장·놀이터 등 편의시설로 골라 보는 가족 캠핑장 가이드. 아이 동반 추천 목록과 1탭 공유."
    )
    canonical = url_abs("camping/")
    faq_items = [
        ("아이와 가기 좋은 캠핑장은 어떻게 고르나요?",
         "물놀이장·놀이터·트램펄린 같은 놀이 시설이 있고, 화장실·샤워실·개수대가 모두 있는 곳을 먼저 보세요. 위 '아이와 가기 좋은 캠핑장' 표와 편의시설 필터에서 화장실·샤워실·물놀이장을 함께 켜면 조건에 맞는 곳만 남습니다."),
        ("글램핑·카라반만 보고 싶어요.",
         "유형 칩에서 글램핑 또는 카라반을 누르면 해당 유형이 포함된 캠핑장만 표시됩니다. 지역을 함께 고르면 가까운 곳만 추립니다."),
        ("이 캠핑장 정보는 얼마나 자주 바뀌나요?",
         f"한국관광공사 고캠핑 정보 조회서비스(공공데이터포털 15101933)를 수집 시점({stamp}) 기준으로 정리한 스냅샷입니다. 요금·예약 가능 여부·운영 상태는 각 캠핑장 홈페이지나 예약처에서 최종 확인하세요."),
        ("운영하지 않는 캠핑장도 있나요?",
         f"전체 {total:,}곳 중 현재 휴장으로 표시된 곳은 기본 목록에서 빠지고, '운영 중만 보기' 칩을 끄면 함께 볼 수 있습니다."),
    ]
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs(TRAVEL_OG),
        og_type="website",
        keywords=["가족 캠핑장", "글램핑", "카라반", "캠핑장 추천", "고캠핑", "아이랑 캠핑"],
        jsonld_blocks=[
            organization_ld(),
            webpage_ld("camping/", title, description, date_modified=TRAVEL_UPDATED),
            breadcrumb_ld([("홈", ""), ("가족 캠핑장 가이드", "camping/")]),
            faq_ld(faq_items),
        ],
        extra=travel_css(base),
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="camping">
{header(base, 'traveldata')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}index.html#travel-data">여행 데이터</a><span class="sep">/</span>
      <span>가족 캠핑장</span>
    </nav>
    {travel_subnav(base, 'camping')}

    <header class="page-head">
      <div class="page-head__grid">
        <div>
          <p class="eyebrow">Travel Data · 고캠핑 공공데이터</p>
          <h1>전국 가족 캠핑장·<br>글램핑 가이드</h1>
          <p class="lede">한국관광공사 고캠핑 공공데이터로 전국 캠핑장 {total:,}곳을 지역·유형·편의시설로 골라 봅니다. 아이와 가기 좋은 곳은 물놀이장·놀이터·화장실·샤워실로 먼저 추렸습니다.</p>
          <nav class="day-nav" aria-label="섹션 바로가기">
            <a href="#camping-tool"><b>01</b> 캠핑장 찾기</a>
            <a href="#kids"><b>02</b> 아이와 가기 좋은 곳</a>
            <a href="#regions"><b>03</b> 지역별 현황</a>
            <a href="#faq"><b>04</b> 자주 묻는 질문</a>
          </nav>
        </div>
        <figure class="page-figure" style="margin:0">
          <img src="{base}assets/images/sea-flatlay.webp" alt="여행 준비물을 정리한 플랫레이" width="1536" height="1024" decoding="async" fetchpriority="high">
        </figure>
      </div>
    </header>

    <dl class="summary-strip">
      <div class="summary-cell"><dt>캠핑장</dt><dd>{total:,}곳 · 운영 중 {len(live):,}곳</dd></div>
      <div class="summary-cell"><dt>지역</dt><dd>전국 {len(sidos)}개 시도</dd></div>
      <div class="summary-cell"><dt>글램핑 · 카라반</dt><dd>{glamp:,}곳 · {carav:,}곳</dd></div>
      <div class="summary-cell"><dt>데이터 기준</dt><dd>{esc(stamp or TRAVEL_UPDATED)}</dd></div>
    </dl>

    <div class="with-aside">
      <article class="article">
        <section id="camping-tool" aria-labelledby="camp-tool-title">
          <h2 id="camp-tool-title">캠핑장 찾기 <span class="count">{total:,} PLACES</span></h2>
          <div class="tv-tool" data-camping data-src="{base}data/travel_live/camping.json">
            <div class="tv-bar">
              <div class="tv-row">
                <label class="tv-field">지역
                  <select data-c-sido aria-label="지역 선택"><option value="all">전국 ({total:,})</option>{sido_opts}</select>
                </label>
                <label class="tv-field">검색
                  <input type="search" data-c-q placeholder="캠핑장 이름·주소" autocomplete="off" aria-label="캠핑장 검색">
                </label>
                <button class="tv-btn" type="button" data-copy-url>현재 조건 링크 복사</button>
                <button class="reset-btn" type="button" data-c-reset hidden>조건 초기화</button>
              </div>
              <div class="tv-field">유형<div class="tv-chips" data-c-type-chips>{type_chips}</div></div>
              <div class="tv-field">편의시설 (여러 개 선택 가능)<div class="tv-chips" data-c-fac-chips>{fac_chips}
                <button class="chip" type="button" data-c-live aria-pressed="true">운영 중만 보기</button></div>
              </div>
            </div>
            <p class="tv-status" data-c-status aria-live="polite"><b>{len(live):,}곳</b> 캠핑장 · 전국 전체 (운영 중)</p>
            <ul class="tv-list" data-c-list>
              {''.join(_camp_card_html(r) for r in preview)}
            </ul>
            <div class="tv-more"><button class="tv-btn" type="button" data-c-more>더 보기</button></div>
            <div class="tv-empty" data-c-empty><strong>조건에 맞는 캠핑장이 없습니다</strong>지역이나 편의시설을 줄여 다시 찾아보세요.</div>
          </div>
          <p class="tv-note">캠핑장 이름·주소·시설은 한국관광공사 고캠핑 정보(공공데이터포털 15101933) 기준이며, 실제 운영·요금·예약은 각 캠핑장 공식 안내를 확인하세요. 카드의 '공유' 버튼으로 이름·주소·문의처를 바로 복사할 수 있습니다.</p>
          {_tv_holiday_link(base)}
        </section>

        <section id="kids" aria-labelledby="kids-title">
          <h2 id="kids-title">아이와 가기 좋은 캠핑장 <span class="count">TOP {len(kids)}</span></h2>
          <p>물놀이장이나 놀이터가 있고 화장실·샤워실이 모두 있는 운영 중 캠핑장을 놀이 시설 순으로 추렸습니다. 방문 전 전화로 시설 운영 여부를 한 번 더 확인하세요.</p>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">캠핑장</th><th scope="col">지역</th><th scope="col">유형</th><th scope="col">아이 편의</th><th scope="col">문의</th></tr></thead>
            <tbody>{kids_rows}</tbody>
          </table></div>
        </section>

        <section id="regions" aria-labelledby="regions-title">
          <h2 id="regions-title">지역별 캠핑장 현황 <span class="count">{len(sidos)} 시도</span></h2>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">시도</th><th scope="col">캠핑장</th><th scope="col">글램핑</th><th scope="col">카라반</th></tr></thead>
            <tbody>{sido_rows}</tbody>
          </table></div>
          <p class="tv-note">지역 선택 후 유형·편의시설을 함께 고르면 조건에 맞는 캠핑장만 남습니다.</p>
        </section>

        <section class="faq" id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
          {_tv_faq_html(faq_items)}
        </section>
      </article>

{_tv_side(base, 'camping', '캠핑장 시설·운영 상태는 수집 시점 스냅샷입니다. 예약·요금은 공식 안내를 확인하세요.', _tv_recent(posts, base))}
    </div>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}assets/js/travel-data.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# /crowd-forecast/
# --------------------------------------------------------------------------- #
def _crowd_grade(v: float) -> str:
    return "low" if v <= 30 else ("mid" if v <= 70 else "high")


def _crowd_grade_ko(g: str) -> str:
    return {"low": "여유", "mid": "보통", "high": "혼잡"}[g]


def _crowd_wd(ymd: str) -> str:
    try:
        return ["월", "화", "수", "목", "금", "토", "일"][datetime.strptime(ymd, "%Y%m%d").weekday()]
    except ValueError:
        return ""


def _crowd_ymd(ymd: str) -> str:
    return f"{ymd[0:4]}.{ymd[4:6]}.{ymd[6:8]}" if len(ymd) == 8 else ymd


def _crowd_rate_val(rates: list, i: int):
    if i < 0 or i >= len(rates):
        return None
    v = rates[i]
    return None if v in ("", None) else int(v)


def _crowd_card_html(it: dict, dates: list[str], di: int, best_i: int | None, best_v) -> str:
    cur = _crowd_rate_val(it["rates"], di)
    badge = ""
    if cur is not None:
        g = _crowd_grade(cur)
        badge = f'<span class="tv-badge tv-badge--{g}">{esc(dates[di][4:6])}.{esc(dates[di][6:8])} {cur} · {_crowd_grade_ko(g)}</span>'
    best_html = ""
    if best_i is not None:
        best_html = f'<span>30일 중 가장 한산: <b>{esc(_crowd_ymd(dates[best_i]))} ({_crowd_wd(dates[best_i])})</b> 집중률 {best_v}</span>'
    strip = []
    for k in range(di, min(di + 7, len(dates))):
        v = _crowd_rate_val(it["rates"], k)
        if v is None:
            continue
        cls = f'tv-rate tv-rate--{_crowd_grade(v)}' + (' tv-rate--best' if best_i == k else '')
        strip.append(f'<div class="{cls}"><span>{esc(dates[k][4:6])}.{esc(dates[k][6:8])} {_crowd_wd(dates[k])}</span><b>{v}</b></div>')
    return (
        '<li class="tv-card">'
        f'<div class="tv-card__head"><span class="tv-card__name">{esc(it["name"])}</span>{badge}</div>'
        f'<div class="tv-meta"><span>{esc(" ".join(x for x in [it["sido"], it["sggu"]] if x))}</span>{best_html}</div>'
        + (f'<div class="tv-rates" aria-label="선택일부터 7일 예측">{"".join(strip)}</div>' if strip else '')
        + '</li>'
    )


def crowd_forecast_page(posts: list[dict]) -> str | None:
    data = travel_load("crowd_forecast.json")
    if not data or not data.get("items"):
        return None
    dates: list[str] = data["dates"]
    rows = []
    for name, sido, sggu, rate_str in data["items"]:
        rates = [int(x) if x != "" else None for x in str(rate_str).split(",")]
        vals = [v for v in rates if v is not None]
        if not vals:
            continue
        rows.append({
            "name": name, "sido": sido, "sggu": sggu, "rates": rates,
            "avg": sum(vals) / len(vals), "peak": max(vals),
        })
    total = len(rows)
    stamp = travel_stamp(data.get("fetched_at", ""))
    today = datetime.now(KST).date()
    today_ymd = today.strftime("%Y%m%d")
    today_i = next((i for i, d in enumerate(dates) if d >= today_ymd), len(dates) - 1)
    sat_i = next((i for i, d in enumerate(dates) if d >= today_ymd and _crowd_wd(d) == "토"), None)
    sun_i = (sat_i + 1) if sat_i is not None and sat_i + 1 < len(dates) and _crowd_wd(dates[sat_i + 1]) == "일" else None
    weekend_label = (
        f"{_crowd_ymd(dates[sat_i])[5:]}({_crowd_wd(dates[sat_i])})~{_crowd_ymd(dates[sun_i])[5:]}({_crowd_wd(dates[sun_i])})"
        if sat_i is not None and sun_i is not None else ""
    )

    def weekend_avg(r):
        if sat_i is None or sun_i is None:
            return None
        a, b = _crowd_rate_val(r["rates"], sat_i), _crowd_rate_val(r["rates"], sun_i)
        if a is None or b is None:
            return None
        return (a + b) / 2

    # 1) 이번 주말 덜 붐비는 관광지 30선
    weekend_rows = []
    if sat_i is not None and sun_i is not None:
        cand = [(weekend_avg(r), r) for r in rows]
        cand = [(w, r) for w, r in cand if w is not None]
        cand.sort(key=lambda x: (x[0], x[1]["name"]))
        weekend_rows = cand[:30]

    # 2) 가장 붐비는 관광지의 30일 중 가장 한산한 날
    def best_day(r):
        bi, bv = None, None
        for i, v in enumerate(r["rates"]):
            if v is None:
                continue
            if bv is None or v < bv:
                bi, bv = i, v
        return bi, bv

    peak_sorted = sorted(rows, key=lambda r: (-r["peak"], -r["avg"], r["name"]))[:15]

    # 3) 시도 요약
    sido_stats: dict[str, dict] = {}
    for r in rows:
        s = sido_stats.setdefault(r["sido"], {"n": 0, "sum": 0.0, "wk": 0.0, "wkn": 0})
        s["n"] += 1
        s["sum"] += r["avg"]
        w = weekend_avg(r)
        if w is not None:
            s["wk"] += w
            s["wkn"] += 1

    sido_opts = "".join(
        f'<option value="{esc(s)}">{esc(s)} ({sido_stats[s]["n"]:,})</option>'
        for s in sorted(sido_stats, key=lambda x: -sido_stats[x]["n"])
    )
    date_opts = "".join(
        f'<option value="{d}"{" selected" if i == today_i else ""}>{_crowd_ymd(d)} ({_crowd_wd(d)})</option>'
        for i, d in enumerate(dates)
    )

    default_sorted = sorted(rows, key=lambda r: ((_crowd_rate_val(r["rates"], today_i) if _crowd_rate_val(r["rates"], today_i) is not None else 999), r["name"]))
    preview_items = default_sorted[:30]
    preview_html = []
    for it in preview_items:
        bi, bv = best_day(it)
        preview_html.append(_crowd_card_html(it, dates, today_i, bi, bv))

    weekend_html = "".join(
        "<tr>"
        f'<td data-label="관광지"><b>{esc(r["name"])}</b></td>'
        f'<td data-label="지역">{esc(" ".join(x for x in [r["sido"], r["sggu"]] if x))}</td>'
        f'<td data-label="토" class="num">{_crowd_rate_val(r["rates"], sat_i) if sat_i is not None else "-"}</td>'
        f'<td data-label="일" class="num">{_crowd_rate_val(r["rates"], sun_i) if sun_i is not None else "-"}</td>'
        f'<td data-label="주말 평균" class="num"><b>{w:.0f}</b></td>'
        f'<td data-label="등급"><span class="tv-badge tv-badge--{_crowd_grade(w)}">{_crowd_grade_ko(_crowd_grade(w))}</span></td>'
        "</tr>"
        for w, r in weekend_rows
    ) or '<tr><td colspan="6">이번 주말 예측 구간이 데이터에 없습니다.</td></tr>'

    peak_html = "".join(
        "<tr>"
        f'<td data-label="관광지"><b>{esc(r["name"])}</b></td>'
        f'<td data-label="지역">{esc(" ".join(x for x in [r["sido"], r["sggu"]] if x))}</td>'
        f'<td data-label="30일 최고" class="num">{r["peak"]}</td>'
        f'<td data-label="가장 한산한 날">{esc(_crowd_ymd(dates[best_day(r)[0]]))} ({_crowd_wd(dates[best_day(r)[0]])}) · 집중률 {best_day(r)[1]}</td>'
        "</tr>"
        for r in peak_sorted
    )

    sido_rows_parts = []
    for s, st in sorted(sido_stats.items(), key=lambda kv: -kv[1]["n"]):
        wk = f'{(st["wk"] / st["wkn"]):.1f}' if st["wkn"] else "-"
        sido_rows_parts.append(
            "<tr>"
            f'<td data-label="시도"><b>{esc(s)}</b></td>'
            f'<td data-label="관광지" class="num">{st["n"]:,}곳</td>'
            f'<td data-label="30일 평균" class="num">{st["sum"] / st["n"]:.1f}</td>'
            f'<td data-label="이번 주말 평균" class="num">{wk}</td>'
            "</tr>"
        )
    sido_rows = "".join(sido_rows_parts)

    base = "../"
    title = "향후 30일 관광지 혼잡도 예측 — 덜 붐비는 날 찾기 | 트립브릿지"
    description = (
        f"한국관광공사 관광지 집중률 예측 데이터로 전국 관광지 {total:,}곳의 향후 {len(dates)}일 혼잡도(0~100)를 날짜·지역·등급으로 확인. "
        "이번 주말 덜 붐비는 관광지와 관광지별 가장 한산한 날을 바로 찾아보세요."
    )
    canonical = url_abs("crowd-forecast/")
    faq_items = [
        ("집중률(혼잡도) 숫자는 무슨 뜻인가요?",
         "한국관광공사가 KT 이동통신 데이터를 바탕으로 관광지별 방문 집중 정도를 0~100으로 예측한 값입니다. 0에 가까울수록 한산하고 70을 넘으면 혼잡한 편입니다. 이 페이지는 30 이하를 '여유', 31~70을 '보통', 71 이상을 '혼잡'으로 나눠 보여 줍니다."),
        ("어떤 날짜까지 예측을 볼 수 있나요?",
         f"{_crowd_ymd(dates[0])}부터 {_crowd_ymd(dates[-1])}까지 {len(dates)}일치가 들어 있습니다. 날짜를 바꾸면 그날 기준으로 관광지가 다시 정렬됩니다."),
        ("이번 주말에 덜 붐비는 곳은 어디인가요?",
         f"시간대별로는 다르므로 표에 있는 이번 주말 {weekend_label} 평균 집중률이 낮은 곳부터 30곳을 추렸습니다. 날짜·지역 필터에서 주말 날짜를 고르고 '여유' 등급만 켜도 같은 목록을 볼 수 있습니다."),
        ("예측이 실제와 다를 수 있나요?",
         "휴일·날씨·행사에 따라 실제 혼잡도는 달라질 수 있습니다. 방문 전 관광지 공식 안내에서 운영 시간과 예약 여부를 확인하세요."),
    ]
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs(TRAVEL_OG),
        og_type="website",
        keywords=["관광지 혼잡도", "관광지 집중률", "덜 붐비는 관광지", "주말 관광지", "혼잡도 예측"],
        jsonld_blocks=[
            organization_ld(),
            webpage_ld("crowd-forecast/", title, description, date_modified=TRAVEL_UPDATED),
            breadcrumb_ld([("홈", ""), ("관광지 혼잡도 예측", "crowd-forecast/")]),
            faq_ld(faq_items),
        ],
        extra=travel_css(base),
    )
    grade_chips = (
        '<button class="chip" type="button" data-w-grade="all" aria-pressed="true">전체 등급</button>'
        '<button class="chip" type="button" data-w-grade="low" aria-pressed="false">여유 (30 이하)</button>'
        '<button class="chip" type="button" data-w-grade="mid" aria-pressed="false">보통 (31~70)</button>'
        '<button class="chip" type="button" data-w-grade="high" aria-pressed="false">혼잡 (71+)</button>'
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="crowdforecast">
{header(base, 'traveldata')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}index.html#travel-data">여행 데이터</a><span class="sep">/</span>
      <span>관광지 혼잡도 예측</span>
    </nav>
    {travel_subnav(base, 'crowdforecast')}

    <header class="page-head">
      <div class="page-head__grid">
        <div>
          <p class="eyebrow">Travel Data · 관광지 집중률 예측</p>
          <h1>향후 {len(dates)}일 관광지 혼잡도,<br>덜 붐비는 날 찾기</h1>
          <p class="lede">한국관광공사 관광지 집중률 예측 정보로 전국 관광지 {total:,}곳의 향후 {len(dates)}일 혼잡도를 봅니다. 날짜를 고르면 그날 덜 붐비는 곳부터, 지역·등급 필터로 원하는 곳만 추려 볼 수 있습니다.</p>
          <nav class="day-nav" aria-label="섹션 바로가기">
            <a href="#crowd-tool"><b>01</b> 혼잡도 찾기</a>
            <a href="#weekend"><b>02</b> 이번 주말 한산한 곳</a>
            <a href="#peak"><b>03</b> 붐비는 곳의 한산한 날</a>
            <a href="#regions"><b>04</b> 지역별 요약</a>
            <a href="#faq"><b>05</b> FAQ</a>
          </nav>
        </div>
        <figure class="page-figure" style="margin:0">
          <img src="{base}assets/images/sea-flatlay.webp" alt="여행 준비물을 정리한 플랫레이" width="1536" height="1024" decoding="async" fetchpriority="high">
        </figure>
      </div>
    </header>

    <dl class="summary-strip">
      <div class="summary-cell"><dt>관광지</dt><dd>{total:,}곳</dd></div>
      <div class="summary-cell"><dt>예측 기간</dt><dd>{esc(_crowd_ymd(dates[0]))} ~ {esc(_crowd_ymd(dates[-1]))} ({len(dates)}일)</dd></div>
      <div class="summary-cell"><dt>이번 주말</dt><dd>{esc(weekend_label or "-")}</dd></div>
      <div class="summary-cell"><dt>데이터 기준</dt><dd>{esc(stamp or TRAVEL_UPDATED)}</dd></div>
    </dl>

    <div class="with-aside">
      <article class="article">
        <section id="crowd-tool" aria-labelledby="crowd-tool-title">
          <h2 id="crowd-tool-title">관광지 혼잡도 찾기 <span class="count">{total:,} SPOTS · {len(dates)} DAYS</span></h2>
          <div class="tv-tool" data-crowd data-src="{base}data/travel_live/crowd_forecast.json">
            <div class="tv-bar">
              <div class="tv-row">
                <label class="tv-field">날짜
                  <select data-w-date data-default-index="{today_i}" aria-label="날짜 선택">{date_opts}</select>
                </label>
                <label class="tv-field">지역
                  <select data-w-sido aria-label="지역 선택"><option value="all">전국 ({total:,})</option>{sido_opts}</select>
                </label>
                <label class="tv-field">검색
                  <input type="search" data-w-q placeholder="관광지 이름·지역" autocomplete="off" aria-label="관광지 검색">
                </label>
                <button class="reset-btn" type="button" data-w-reset hidden>조건 초기화</button>
              </div>
              <div class="tv-field">혼잡도 등급<div class="tv-chips">{grade_chips}</div></div>
            </div>
            <p class="tv-legend"><span><i class="tv-dot tv-dot--low"></i>여유 30 이하</span><span><i class="tv-dot tv-dot--mid"></i>보통 31~70</span><span><i class="tv-dot tv-dot--high"></i>혼잡 71 이상</span><span>카드의 숫자는 선택한 날의 집중률(0~100)입니다.</span></p>
            <p class="tv-status" data-w-status aria-live="polite"><b>{total:,}곳</b> · {esc(_crowd_ymd(dates[today_i]))} ({_crowd_wd(dates[today_i])}) 기준 · 전체 등급</p>
            <ul class="tv-list" data-w-list>
              {''.join(preview_html)}
            </ul>
            <div class="tv-more"><button class="tv-btn" type="button" data-w-more>더 보기</button></div>
            <div class="tv-empty" data-w-empty><strong>조건에 맞는 관광지가 없습니다</strong>날짜나 등급을 바꿔 다시 찾아보세요.</div>
          </div>
          <p class="tv-note">집중률은 한국관광공사 '관광지 집중률 방문자 추이 예측 정보'(공공데이터포털 15128555)의 예측값이며, 실제 혼잡도와 다를 수 있습니다. 전남광주통합특별시 지역은 이 API에 예측 데이터가 제공되지 않아 목록에 없습니다.</p>
          {_tv_holiday_link(base)}
        </section>

        <section id="weekend" aria-labelledby="weekend-title">
          <h2 id="weekend-title">이번 주말 {esc(weekend_label)} 덜 붐비는 관광지 <span class="count">TOP 30</span></h2>
          <p>이번 주말 토·일 평균 집중률이 낮은 관광지 30곳입니다. 아이와 함께라도 줄이 짧은 시간대에 여유롭게 둘러보기 좋습니다.</p>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">관광지</th><th scope="col">지역</th><th scope="col">토</th><th scope="col">일</th><th scope="col">주말 평균</th><th scope="col">등급</th></tr></thead>
            <tbody>{weekend_html}</tbody>
          </table></div>
        </section>

        <section id="peak" aria-labelledby="peak-title">
          <h2 id="peak-title">가장 붐비는 관광지, 언제 가면 한산할까 <span class="count">TOP 15</span></h2>
          <p>30일 중 집중률이 가장 높게 예측된 인기 관광지 15곳과, 그 기간에 가장 한산한 날을 함께 정리했습니다.</p>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">관광지</th><th scope="col">지역</th><th scope="col">30일 최고</th><th scope="col">가장 한산한 날</th></tr></thead>
            <tbody>{peak_html}</tbody>
          </table></div>
        </section>

        <section id="regions" aria-labelledby="regions-title">
          <h2 id="regions-title">시도별 혼잡도 요약 <span class="count">{len(sido_stats)} 시도</span></h2>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">시도</th><th scope="col">관광지</th><th scope="col">30일 평균 집중률</th><th scope="col">이번 주말 평균</th></tr></thead>
            <tbody>{sido_rows}</tbody>
          </table></div>
        </section>

        <section class="faq" id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
          {_tv_faq_html(faq_items)}
        </section>
      </article>

{_tv_side(base, 'crowdforecast', '혼잡도는 예측값이며 실제와 다를 수 있습니다. 방문 전 공식 안내를 확인하세요.', _tv_recent(posts, base))}
    </div>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}assets/js/travel-data.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# /rest-areas/
# --------------------------------------------------------------------------- #
REST_FAC_CHIPS = [
    ("gas", "주유소"), ("lpg", "LPG"), ("ev", "전기차 충전"), ("nursing", "수유실"),
    ("pharmacy", "약국"), ("repair", "경정비"), ("shelter", "쉼터"), ("bus", "버스환승"),
]


def _rest_badges(r: dict) -> str:
    out = []
    for key, label in REST_FAC_CHIPS:
        if r.get(key) == "Y":
            out.append(f'<span class="tv-fac tv-fac--on">{esc(label)}</span>')
    if r.get("store") == "Y":
        out.append('<span class="tv-fac">매점</span>')
    if r.get("food") == "Y":
        out.append('<span class="tv-fac">음식점</span>')
    return "".join(out)


def rest_areas_page(posts: list[dict]) -> str | None:
    data = travel_load("rest_areas.json")
    if not data or not data.get("items"):
        return None
    items = data["items"]
    total = len(items)
    basis = data.get("basisDate") or TRAVEL_UPDATED
    routes = Counter(r["routeName"] for r in items)
    dirs = Counter(r["dir"] or "미표기" for r in items)
    kinds = Counter(r["kind"] for r in items)
    route_opts = "".join(
        f'<option value="{esc(name)}">{esc(name)} ({n})</option>'
        for name, n in sorted(routes.items(), key=lambda kv: (-kv[1], kv[0]))
    )
    dir_opts = "".join(
        f'<option value="{esc(d)}">{esc(d)} ({dirs[d]})</option>'
        for d in ["상행", "하행", "양방향", "미표기"] if dirs.get(d)
    )
    kind_opts = "".join(
        f'<option value="{esc(k)}">{esc(k)} ({kinds[k]})</option>'
        for k in ["일반휴게소", "화물차휴게소", "간이휴게소"] if kinds.get(k)
    )
    fac_chips = "".join(
        f'<button class="chip" type="button" data-r-fac="{key}" aria-pressed="false">{esc(label)}</button>'
        for key, label in REST_FAC_CHIPS
    )
    rows_html = []
    for r in items:
        fac = ",".join(k for k, _ in REST_FAC_CHIPS if r.get(k) == "Y")
        q = " ".join(x for x in [r["name"], r["routeName"], r["routeNo"], r["kind"], r["dir"], r.get("tel", "")] if x).lower()
        hours = "24시간" if (r.get("openFrom") == "00:00" and r.get("openTo") == "23:59") else f'{r.get("openFrom") or "-"}~{r.get("openTo") or "-"}'
        tel = r.get("tel") or ""
        tel_html = f'<a class="tv-link" href="tel:{esc(tel.replace("-", ""))}">{esc(tel)}</a>' if tel else "-"
        rows_html.append(
            f'<tr data-r data-route="{esc(r["routeName"])}" data-dir="{esc(r["dir"] or "미표기")}" data-kind="{esc(r["kind"])}" '
            f'data-fac="{esc(fac)}" data-q="{esc(q)}">'
            f'<td data-label="휴게소"><b>{esc(r["name"])}</b></td>'
            f'<td data-label="노선">{esc(r["routeName"])} <span class="tv-note">({esc(r["routeNo"])})</span></td>'
            f'<td data-label="방향">{esc(r["dir"] or "미표기")}</td>'
            f'<td data-label="종류">{esc(r["kind"])}</td>'
            f'<td data-label="주차" class="num">{esc(r["parking"] or "-")}면</td>'
            f'<td data-label="편의시설"><div class="tv-facs">{_rest_badges(r)}</div></td>'
            f'<td data-label="운영시간">{esc(hours)}</td>'
            f'<td data-label="문의">{tel_html}</td>'
            "</tr>"
        )
    base = "../"
    title = "고속도로 휴게소 노선별 가이드 — 편의시설·방향 필터 | 트립브릿지"
    description = (
        f"한국도로공사 공개 데이터 기준 전국 고속도로 휴게소 {total}곳을 노선·방향·종류와 주유소·LPG·전기차 충전·수유실·약국·경정비 같은 "
        "편의시설로 골라 보는 자차 가족여행용 휴게소 가이드."
    )
    canonical = url_abs("rest-areas/")
    faq_items = [
        ("휴게소는 몇 곳이나 되나요?",
         f"이 페이지에는 전국 고속도로 휴게소 {total}곳이 들어 있습니다. 일반휴게소 {kinds.get('일반휴게소', 0)}곳, 화물차휴게소 {kinds.get('화물차휴게소', 0)}곳, 간이휴게소 {kinds.get('간이휴게소', 0)}곳입니다."),
        ("수유실·약국이 있는 휴게소만 보려면?",
         "편의시설 칩에서 수유실·약국·LPG 등 원하는 시설을 누르면 해당 시설이 있는 휴게소만 남습니다. 노선과 방향을 함께 고르면 이번 이동 경로에서 들를 곳을 바로 찾을 수 있습니다."),
        ("정보가 실제 운영과 다른데요?",
         f"한국도로공사 휴게소정보(공공데이터포털 파일데이터 15025446) 기준 {basis} 현황입니다. 공사·개편으로 운영이 바뀔 수 있으니 출발 전에 한국도로공사 휴게소 안내에서 한 번 더 확인하세요."),
    ]
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs(TRAVEL_OG),
        og_type="website",
        keywords=["고속도로 휴게소", "휴게소 편의시설", "수유실", "자차 여행", "고속도로 노선", "장거리 운전"],
        jsonld_blocks=[
            organization_ld(),
            webpage_ld("rest-areas/", title, description, date_modified=TRAVEL_UPDATED),
            breadcrumb_ld([("홈", ""), ("고속도로 휴게소 가이드", "rest-areas/")]),
            faq_ld(faq_items),
        ],
        extra=travel_css(base),
    )
    top_routes = "".join(
        f'<tr><td data-label="노선"><b>{esc(name)}</b></td><td data-label="휴게소" class="num">{n}곳</td></tr>'
        for name, n in sorted(routes.items(), key=lambda kv: -kv[1])[:10]
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="restareas">
{header(base, 'traveldata')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}index.html#travel-data">여행 데이터</a><span class="sep">/</span>
      <span>고속도로 휴게소</span>
    </nav>
    {travel_subnav(base, 'restareas')}

    <header class="page-head">
      <div class="page-head__grid">
        <div>
          <p class="eyebrow">Travel Data · 한국도로공사 휴게소정보</p>
          <h1>고속도로 휴게소,<br>노선·방향별로 한눈에</h1>
          <p class="lede">자차 가족여행에서 들를 고속도로 휴게소 {total}곳을 노선·방향·종류와 주유소·LPG·전기차 충전·수유실·약국·경정비 유무로 골라 봅니다. 카페나 놀이터 대신, 아이와 부모님 동반 운전에 필요한 것부터 확인하세요.</p>
          <nav class="day-nav" aria-label="섹션 바로가기">
            <a href="#rest-tool"><b>01</b> 휴게소 찾기</a>
            <a href="#routes"><b>02</b> 노선별 휴게소 수</a>
            <a href="#faq"><b>03</b> 자주 묻는 질문</a>
          </nav>
        </div>
        <figure class="page-figure" style="margin:0">
          <img src="{base}assets/images/sea-flatlay.webp" alt="여행 준비물을 정리한 플랫레이" width="1536" height="1024" decoding="async" fetchpriority="high">
        </figure>
      </div>
    </header>

    <dl class="summary-strip">
      <div class="summary-cell"><dt>휴게소</dt><dd>{total}곳 · {len(routes)}개 노선</dd></div>
      <div class="summary-cell"><dt>종류</dt><dd>일반 {kinds.get('일반휴게소', 0)} · 화물차 {kinds.get('화물차휴게소', 0)} · 간이 {kinds.get('간이휴게소', 0)}</dd></div>
      <div class="summary-cell"><dt>수유실 · 전기차</dt><dd>{sum(1 for r in items if r.get('nursing') == 'Y')}곳 · {sum(1 for r in items if r.get('ev') == 'Y')}곳</dd></div>
      <div class="summary-cell"><dt>데이터 기준</dt><dd>{esc(basis)}</dd></div>
    </dl>

    <div class="with-aside">
      <article class="article">
        <section id="rest-tool" aria-labelledby="rest-tool-title">
          <h2 id="rest-tool-title">휴게소 찾기 <span class="count">{total} PLACES</span></h2>
          <div class="tv-tool" data-rest>
            <div class="tv-bar">
              <div class="tv-row">
                <label class="tv-field">노선
                  <select data-r-route aria-label="노선 선택"><option value="all">전체 노선 ({total})</option>{route_opts}</select>
                </label>
                <label class="tv-field">방향
                  <select data-r-dir aria-label="방향 선택"><option value="all">전체 방향</option>{dir_opts}</select>
                </label>
                <label class="tv-field">종류
                  <select data-r-kind aria-label="휴게소 종류"><option value="all">전체 종류</option>{kind_opts}</select>
                </label>
                <label class="tv-field">검색
                  <input type="search" data-r-q placeholder="휴게소 이름·노선" autocomplete="off" aria-label="휴게소 검색">
                </label>
                <button class="reset-btn" type="button" data-r-reset hidden>조건 초기화</button>
              </div>
              <div class="tv-field">편의시설 (여러 개 선택 가능)<div class="tv-chips">{fac_chips}</div></div>
            </div>
            <p class="tv-status" data-r-status aria-live="polite"><b>{total}곳</b> 휴게소</p>
            <div class="tv-table-wrap"><table class="tv-table">
              <thead><tr><th scope="col">휴게소</th><th scope="col">노선</th><th scope="col">방향</th><th scope="col">종류</th><th scope="col">주차</th><th scope="col">편의시설</th><th scope="col">운영시간</th><th scope="col">문의</th></tr></thead>
              <tbody data-r-body>
                {''.join(rows_html)}
              </tbody>
            </table></div>
            <div class="tv-empty" data-r-empty><strong>조건에 맞는 휴게소가 없습니다</strong>노선이나 편의시설 조건을 줄여 다시 찾아보세요.</div>
          </div>
          <p class="tv-note">출처: 한국도로공사 휴게소정보(공공데이터포털 파일데이터 15025446, 기준일 {esc(basis)}). 상행·하행·양방향은 각 휴게소가 위치한 도로의 진행 방향 기준입니다. 운영 시간과 시설은 변경될 수 있습니다.</p>
          {_tv_holiday_link(base)}
        </section>

        <section id="routes" aria-labelledby="routes-title">
          <h2 id="routes-title">노선별 휴게소 수 <span class="count">TOP 10</span></h2>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">노선</th><th scope="col">휴게소</th></tr></thead>
            <tbody>{top_routes}</tbody>
          </table></div>
        </section>

        <section class="faq" id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
          {_tv_faq_html(faq_items)}
        </section>
      </article>

{_tv_side(base, 'restareas', '휴게소 정보는 기준일 스냅샷입니다. 공사·개편으로 달라질 수 있습니다.', _tv_recent(posts, base))}
    </div>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}assets/js/travel-data.js" defer></script>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# /airport-guide/
# --------------------------------------------------------------------------- #
AIRPORT_NAMES = {"GMP": "김포", "CJU": "제주", "PUS": "김해", "TAE": "대구", "CJJ": "청주"}
AIRPORT_LEVEL = {0: ("—", ""), 1: ("원활", "low"), 2: ("보통", "mid"), 3: ("혼잡", "high"), 4: ("매우 혼잡", "high")}


def _airport_level_cell(v) -> str:
    try:
        lv = int(float(v))
    except (TypeError, ValueError):
        lv = 0
    label, _ = AIRPORT_LEVEL.get(lv, ("—", ""))
    if lv <= 0:
        return '<span class="tv-badge">정보 없음</span>'
    gauge = "".join(f'<span class="g{i}"></span>' if i <= min(lv, 4) else "<span></span>" for i in range(1, 5))
    cls = AIRPORT_LEVEL.get(lv, ("", ""))[1]
    return f'<span class="tv-gauge" aria-hidden="true">{gauge}</span> <span class="tv-badge tv-badge--{cls}">{lv} · {esc(label)}</span>'


def _icn_gate_label(gate: str, terminal: str) -> str:
    m = re.match(r"DG(\d+)_([A-Z])", gate or "")
    if not m:
        return gate or "-"
    num, letter = m.group(1), m.group(2)
    zone = {"E": "동편", "W": "서편", "A": "A구역", "B": "B구역", "C": "C구역", "D": "D구역"}.get(letter, letter)
    return f"제{num}출국장 {zone}"


def _icn_time(t: str) -> str:
    t = str(t or "")
    if len(t) >= 12:
        return f"{t[8:10]}:{t[10:12]}:{t[12:14]}" if len(t) >= 14 else f"{t[8:10]}:{t[10:12]}"
    return t or "-"


def airport_guide_page(posts: list[dict]) -> str | None:
    data = travel_load("airports.json")
    if not data:
        return None
    stamp = travel_stamp(data.get("fetched_at", ""))
    kac_raw = {}
    for row in data.get("kacCongestion", []):
        code = row.get("code", "")
        if code and code not in kac_raw:
            kac_raw[code] = row
    order = ["GMP", "CJU", "PUS", "TAE", "CJJ"]
    kac_codes = [c for c in order if c in kac_raw] + [c for c in kac_raw if c not in order]
    kac_rows = "".join(
        "<tr>"
        f'<td data-label="공항"><b>{esc(AIRPORT_NAMES.get(c, c))}</b> <span class="tv-note">{esc(c)}</span></td>'
        f'<td data-label="기준시각" class="num">{esc(kac_raw[c].get("time") or "-")}</td>'
        f'<td data-label="1구간">{_airport_level_cell(kac_raw[c].get("a"))}</td>'
        f'<td data-label="2구간">{_airport_level_cell(kac_raw[c].get("b"))}</td>'
        f'<td data-label="3구간">{_airport_level_cell(kac_raw[c].get("c"))}</td>'
        f'<td data-label="전체">{_airport_level_cell(kac_raw[c].get("all"))}</td>'
        "</tr>"
        for c in kac_codes
    ) or '<tr><td colspan="6">공항 혼잡도 데이터가 없습니다.</td></tr>'

    def icn_rows(rows: list[dict]) -> str:
        out = []
        for g in sorted(rows, key=lambda x: (x.get("gate", ""))):
            wt = g.get("waitTime") or "-"
            wl = g.get("waitLength") or "-"
            out.append(
                "<tr>"
                f'<td data-label="출국장"><b>{esc(_icn_gate_label(g.get("gate", ""), g.get("terminal", "")))}</b> <span class="tv-note">{esc(g.get("gate", ""))}</span></td>'
                f'<td data-label="예상 대기" class="num"><b>{esc(wt)}</b>분</td>'
                f'<td data-label="대기 인원" class="num">{esc(wl)}명</td>'
                f'<td data-label="수집 시각" class="num">{esc(_icn_time(g.get("occurtime", "")))}</td>'
                f'<td data-label="운영 시간">{esc(g.get("operatingTime") or "-")}</td>'
                "</tr>"
            )
        return "".join(out) or '<tr><td colspan="5">출국장 혼잡도 데이터가 없습니다.</td></tr>'

    t1_rows = icn_rows(data.get("icnT1", []))
    t2_rows = icn_rows(data.get("icnT2", []))
    fl = data.get("flights", {})
    airports_fl = fl.get("airports", {})
    fl_date = fl.get("date", "")
    total_fl = sum(v.get("total", 0) for v in airports_fl.values())
    total_delayed = sum(v.get("delayedCount", 0) for v in airports_fl.values())
    total_cancelled = sum(v.get("cancelledCount", 0) for v in airports_fl.values())
    kpi_cards = "".join(
        f'<div class="tv-kpi"><dt>{esc(AIRPORT_NAMES.get(code, code))}공항 ({esc(code)})</dt>'
        f'<dd>{v.get("total", 0)}편 <small>지연 {v.get("delayedCount", 0)} · 결항 {v.get("cancelledCount", 0)}</small></dd></div>'
        for code, v in airports_fl.items()
    ) or '<div class="tv-kpi"><dt>운항 정보</dt><dd>데이터 없음</dd></div>'
    fl_rows = []
    for code, v in airports_fl.items():
        for kind, key in (("결항", "cancelled"), ("지연", "delayed")):
            for f in v.get(key, [])[:12]:
                sched = str(f.get("sched") or "")
                est = str(f.get("est") or "")
                s_txt = f"{sched[8:10]}:{sched[10:12]}" if len(sched) >= 12 else (sched or "-")
                e_txt = f"{est[8:10]}:{est[10:12]}" if len(est) >= 12 else (est or "-")
                cls = "high" if kind == "결항" else "mid"
                fl_rows.append(
                    "<tr>"
                    f'<td data-label="공항">{esc(AIRPORT_NAMES.get(code, code))}</td>'
                    f'<td data-label="편명"><b>{esc(f.get("flightid", ""))}</b></td>'
                    f'<td data-label="항공사">{esc(f.get("airline", ""))}</td>'
                    f'<td data-label="구간">{esc(f.get("dep", ""))} → {esc(f.get("arr", ""))}</td>'
                    f'<td data-label="예정" class="num">{esc(s_txt)}</td>'
                    f'<td data-label="변경" class="num">{esc(e_txt)}</td>'
                    f'<td data-label="상태"><span class="tv-badge tv-badge--{cls}">{esc(f.get("rmk", kind))}</span></td>'
                    "</tr>"
                )
    fl_rows_html = "".join(fl_rows) or '<tr><td colspan="7">지연·결항으로 표시된 항공편이 없습니다.</td></tr>'
    fl_badge = ""
    if not airports_fl:
        fl_badge = ""
    base = "../"
    title = "공항 혼잡도·항공기 운항 확인 허브 (스냅샷) | 트립브릿지"
    description = (
        "김포·김해·제주·대구·청주 공항 혼잡도와 인천공항 T1·T2 출국장 대기 상황, 국내선 지연·결항 현황을 "
        "공공데이터 스냅샷으로 정리하고 공식 실시간 확인 링크를 함께 안내합니다."
    )
    canonical = url_abs("airport-guide/")
    faq_items = [
        ("이 페이지는 실시간인가요?",
         f"아니요. {stamp}에 수집한 스냅샷입니다. 출국장 혼잡도는 1분 단위로 바뀌므로 출발 직전에는 인천국제공항·한국공항공사 공식 누리집에서 실시간 정보를 확인하세요."),
        ("공항 혼잡도 숫자는 무슨 뜻인가요?",
         "한국공항공사가 제공하는 국내선 5개 공항(김포·김해·제주·대구·청주)의 3구간 소요 시간 단계입니다. 1구간은 체크인→신분확인, 2구간은 신분확인→보안검색, 3구간은 보안검색→탑승이며, 1 원활 · 2 보통 · 3 혼잡 · 4 매우 혼잡으로 표시합니다."),
        ("인천공항 출국장 대기 인원은 어떻게 보나요?",
         "제1여객터미널(T1)은 제1~6출국장의 동·서편, 제2여객터미널(T2)은 A~D구역별 예상 대기 시간과 대기 인원을 보여 줍니다. 수집 시각이 표시되어 있으니 실제와 다를 수 있습니다."),
        ("지연·결항 정보는 어느 공항 기준인가요?",
         "한국공항공사 실시간 항공기 운항정보(공공데이터포털 15158625)의 출발편 기준으로 김포·제주·김해·대구·청주 공항의 당일 지연·결항(사전결항 포함) 항공편을 정리했습니다. 국제선은 각 공항·항공사 공식 안내를 확인하세요."),
    ]
    page_head = head(
        base=base,
        title=title,
        description=description,
        canonical=canonical,
        og_image=url_abs(TRAVEL_OG),
        og_type="website",
        keywords=["공항 혼잡도", "인천공항 출국장", "출국장 대기시간", "항공기 지연", "결항", "김포공항 혼잡도"],
        jsonld_blocks=[
            organization_ld(),
            webpage_ld("airport-guide/", title, description, date_modified=TRAVEL_UPDATED),
            breadcrumb_ld([("홈", ""), ("공항 혼잡도·운항", "airport-guide/")]),
            faq_ld(faq_items),
        ],
        extra=travel_css(base),
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
{page_head}
</head>
<body data-page="airportguide">
{header(base, 'traveldata')}

<main id="main">
  <div class="container">
    <nav class="crumbs" aria-label="현재 위치">
      <a href="{base}index.html">TripBridge</a><span class="sep">/</span>
      <a href="{base}index.html#travel-data">여행 데이터</a><span class="sep">/</span>
      <span>공항 혼잡도·운항</span>
    </nav>
    {travel_subnav(base, 'airportguide')}

    <header class="page-head">
      <div class="page-head__grid">
        <div>
          <p class="eyebrow">Travel Data · 공항 혼잡도·항공기 운항</p>
          <h1>공항 혼잡도·출국장 대기,<br>출발 전 한 번에 확인</h1>
          <p class="lede">김포·김해·제주·대구·청주 공항의 국내선 혼잡도, 인천공항 T1·T2 출국장 대기 상황, 국내선 지연·결항 현황을 공공데이터 스냅샷으로 정리했습니다. 실시간이 아니므로 출발 직전에는 공식 사이트에서 확인하세요.</p>
          <nav class="day-nav" aria-label="섹션 바로가기">
            <a href="#kac"><b>01</b> 국내선 공항 혼잡도</a>
            <a href="#icn"><b>02</b> 인천공항 출국장</a>
            <a href="#flights"><b>03</b> 지연·결항 현황</a>
            <a href="#official"><b>04</b> 공식 실시간 링크</a>
            <a href="#faq"><b>05</b> FAQ</a>
          </nav>
        </div>
        <figure class="page-figure" style="margin:0">
          <img src="{base}assets/images/sea-flatlay.webp" alt="여행 준비물을 정리한 플랫레이" width="1536" height="1024" decoding="async" fetchpriority="high">
        </figure>
      </div>
    </header>

    <dl class="summary-strip">
      <div class="summary-cell"><dt>스냅샷 시각</dt><dd>{esc(stamp or TRAVEL_UPDATED)}</dd></div>
      <div class="summary-cell"><dt>국내선 공항</dt><dd>{len(kac_codes)}곳 · 3구간 단계</dd></div>
      <div class="summary-cell"><dt>인천 출국장</dt><dd>T1 {len(data.get('icnT1', []))} · T2 {len(data.get('icnT2', []))}개 출국장</dd></div>
      <div class="summary-cell"><dt>당일 출발편</dt><dd>{total_fl}편 · 지연 {total_delayed} · 결항 {total_cancelled}</dd></div>
    </dl>

    <div class="tv-notice"><b>스냅샷 안내</b> — 이 페이지는 {esc(stamp or TRAVEL_UPDATED)}에 공공데이터포털 오픈 API에서 수집한 결과를 정적으로 정리한 것입니다. 실시간 정보가 아니므로, 출발 직전에는 <a class="tv-link" href="https://www.airport.kr/" target="_blank" rel="noopener noreferrer">인천국제공항</a> · <a class="tv-link" href="https://www.airport.co.kr/" target="_blank" rel="noopener noreferrer">한국공항공사</a> 공식 누리집에서 확인하세요.</div>

    <div class="with-aside">
      <article class="article">
        <section id="kac" aria-labelledby="kac-title">
          <h2 id="kac-title">국내선 공항 혼잡도 <span class="count">{len(kac_codes)} AIRPORTS</span></h2>
          <p>1구간 체크인→신분확인, 2구간 신분확인→보안검색, 3구간 보안검색→탑승 순서입니다. 단계가 높을수록 시간이 더 걸립니다.</p>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">공항</th><th scope="col">기준시각</th><th scope="col">1구간</th><th scope="col">2구간</th><th scope="col">3구간</th><th scope="col">전체</th></tr></thead>
            <tbody>{kac_rows}</tbody>
          </table></div>
          <p class="tv-note">출처: 한국공항공사 공항 혼잡도 정보(공공데이터포털 15159598). 데이터는 수집 시각 기준 스냅샷입니다.</p>
        </section>

        <section id="icn" aria-labelledby="icn-title">
          <h2 id="icn-title">인천공항 출국장 대기 상황 <span class="count">T1 · T2</span></h2>
          <h3>제1여객터미널 (T1)</h3>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">출국장</th><th scope="col">예상 대기</th><th scope="col">대기 인원</th><th scope="col">수집 시각</th><th scope="col">운영 시간</th></tr></thead>
            <tbody>{t1_rows}</tbody>
          </table></div>
          <h3>제2여객터미널 (T2)</h3>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">출국장</th><th scope="col">예상 대기</th><th scope="col">대기 인원</th><th scope="col">수집 시각</th><th scope="col">운영 시간</th></tr></thead>
            <tbody>{t2_rows}</tbody>
          </table></div>
          <p class="tv-note">출처: 인천국제공항공사 출국장 혼잡도 조회 T1(15148225)·T2(15161098). 1분 단위로 갱신되는 데이터라 이 표는 수집 시각의 값입니다.</p>
        </section>

        <section id="flights" aria-labelledby="flights-title">
          <h2 id="flights-title">당일 국내선 출발편 지연·결항 <span class="count">{total_fl} FLIGHTS</span></h2>
          <div class="tv-kpis">{kpi_cards}</div>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">공항</th><th scope="col">편명</th><th scope="col">항공사</th><th scope="col">구간</th><th scope="col">예정</th><th scope="col">변경</th><th scope="col">상태</th></tr></thead>
            <tbody>{fl_rows_html}</tbody>
          </table></div>
          <p class="tv-note">출처: 한국공항공사 실시간 항공기 운항정보 조회(공공데이터포털 15158625) · 조회일 {esc(fl_date)} · 공항별 최대 12건씩 표시합니다. '사전결항'은 미리 결항이 안내된 편입니다.</p>
        </section>

        <section id="official" aria-labelledby="official-title">
          <h2 id="official-title">공식 실시간 확인 링크</h2>
          <div class="tv-table-wrap"><table class="tv-table">
            <thead><tr><th scope="col">기관</th><th scope="col">무엇을 확인하나</th><th scope="col">링크</th></tr></thead>
            <tbody>
              <tr><td data-label="기관"><b>인천국제공항</b></td><td data-label="무엇을">실시간 출국장 혼잡도·운항 정보</td><td data-label="링크"><a class="tv-link" href="https://www.airport.kr/" target="_blank" rel="noopener noreferrer">www.airport.kr</a></td></tr>
              <tr><td data-label="기관"><b>한국공항공사</b></td><td data-label="무엇을">김포·김해·제주·대구·청주 등 14개 공항 실시간 운항·혼잡 정보</td><td data-label="링크"><a class="tv-link" href="https://www.airport.co.kr/" target="_blank" rel="noopener noreferrer">www.airport.co.kr</a></td></tr>
              <tr><td data-label="기관"><b>기상청 날씨누리</b></td><td data-label="무엇을">출발지·도착지 기상 특보(결항·지연 원인 확인)</td><td data-label="링크"><a class="tv-link" href="https://www.weather.go.kr/" target="_blank" rel="noopener noreferrer">www.weather.go.kr</a></td></tr>
            </tbody>
          </table></div>
          {_tv_holiday_link(base)}
        </section>

        <section class="faq" id="faq" aria-labelledby="faq-title">
          <h2 id="faq-title">자주 묻는 질문 <span class="count">FAQ</span></h2>
          {_tv_faq_html(faq_items)}
        </section>
      </article>

{_tv_side(base, 'airportguide', '이 페이지는 수집 시점 스냅샷입니다. 출발 직전에는 공식 사이트에서 실시간 정보를 확인하세요.', _tv_recent(posts, base))}
    </div>
  </div>
</main>

{footer(base)}
<div data-live class="sr-only" role="status" aria-live="polite"></div>
<script src="{base}assets/js/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# index.html injection
# --------------------------------------------------------------------------- #

def travel_index_section() -> str:
    """홈(#travel-data) — 여행 데이터 허브 카드. 스냅샷이 있는 페이지만 노출한다."""
    camp = travel_load("camping.json") or {}
    crowd = travel_load("crowd_forecast.json") or {}
    rest = travel_load("rest_areas.json") or {}
    air = travel_load("airports.json") or {}
    cards = []
    if camp.get("items"):
        cards.append(("camping/", "캠핑장", f"전국 캠핑장 {len(camp['items']):,}곳", "지역·유형·편의시설 필터"))
    if crowd.get("items"):
        cards.append(("crowd-forecast/", "혼잡도 예측", f"관광지 {len(crowd['items']):,}곳 · {len(crowd.get('dates', []))}일", "덜 붐비는 날 찾기"))
    if rest.get("items"):
        cards.append(("rest-areas/", "휴게소", f"휴게소 {len(rest['items'])}곳", "노선·방향·편의시설"))
    if air:
        cards.append(("airport-guide/", "공항 안내", "국내선 5개 공항 · 인천 T1·T2", "혼잡도·지연·결항 스냅샷"))
    if not cards:
        return "<!-- TRAVEL:AUTO:START (build.py가 생성합니다. 직접 수정하지 마세요) -->\n  <!-- TRAVEL:AUTO:END -->"
    card_html = "".join(
        f'<a class="cross-card" href="{href}"><span class="cross-card__k">{esc(k)}</span>'
        f'<strong>{esc(t)}</strong><em>{esc(d)}</em></a>'
        for href, k, t, d in cards
    )
    return (
        "<!-- TRAVEL:AUTO:START (build.py가 생성합니다. 직접 수정하지 마세요) -->\n"
        '  <section class="section section--line" id="travel-data">\n'
        '    <div class="container">\n'
        '      <div class="section-head">\n'
        '        <div class="section-head__left">\n'
        '          <p class="kicker"><span class="n">01</span> Travel Data</p>\n'
        '          <h2 class="h2">공공데이터로 챙기는 여행 데이터</h2>\n'
        '        </div>\n'
        '        <p class="note">한국관광공사·한국공항공사·한국도로공사 공공데이터를 하루 한 번 모아 정리한 스냅샷입니다. 캠핑장·관광지 혼잡도·휴게소·공항 정보를 한곳에서 확인하세요.</p>\n'
        '      </div>\n'
        f'      <div class="cross-grid">{card_html}</div>\n'
        '      <p class="note" style="margin-top:14px">2027년 황금연휴·대체공휴일 날짜는 '
        f'<a class="arrow-link" href="{TRAVEL_HOLIDAYS_URL}" target="_blank" rel="noopener noreferrer">2027 황금연휴 달력 <span class="a">→</span></a>'
        '에서 확인할 수 있습니다.</p>\n'
        '    </div>\n'
        '  </section>\n'
        "  <!-- TRAVEL:AUTO:END -->"
    )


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
    tpattern = re.compile(r"<!-- TRAVEL:AUTO:START.*?<!-- TRAVEL:AUTO:END -->", re.S)
    if tpattern.search(src):
        src = tpattern.sub(lambda _: travel_index_section(), src)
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
    for slug in ["camping/", "crowd-forecast/", "rest-areas/", "airport-guide/"]:
        if (ROOT / slug / "index.html").exists():
            entries.append((slug, TRAVEL_UPDATED, "weekly", "0.8"))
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
        f"- [가족 캠핑장 가이드]({SITE['url']}/camping/): 한국관광공사 고캠핑 공공데이터 기반 전국 캠핑장·글램핑 — 지역·유형·편의시설 필터",
        f"- [관광지 혼잡도 예측]({SITE['url']}/crowd-forecast/): 한국관광공사 관광지 집중률 예측으로 향후 30일 덜 붐비는 관광지·날짜 찾기",
        f"- [고속도로 휴게소 가이드]({SITE['url']}/rest-areas/): 한국도로공사 휴게소정보 — 노선·방향·주유소·LPG·전기차·수유실·약국 필터",
        f"- [공항 혼잡도·운항]({SITE['url']}/airport-guide/): 김포·김해·제주·대구·청주 공항 혼잡도, 인천공항 T1·T2 출국장 대기, 국내선 지연·결항 스냅샷(실시간 아님)",
        f"- [2027 황금연휴 달력]({TRAVEL_HOLIDAYS_URL}): 2027년 공휴일·대체공휴일 (퀵툴즈 로컬)",
        f"- [블로그 아카이브]({SITE['url']}/blog/): 지역·태그별 글 목록",
        f"- [트립브릿지 소개]({SITE['url']}/about.html): 무엇을, 어떻게 쓰는지와 4인 가족 비용 산정 기준",
        f"- [문의·정보 제보]({SITE['url']}/contact.html): {CONTACT_EMAIL}",
        f"- [개인정보 처리방침]({SITE['url']}/privacy.html): 쿠키·분석 도구(GA4)·저장 정책, 외부 링크 안내",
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
        f"- [개인정보 처리방침]({SITE['url']}/privacy.html): Google Analytics 4 방문 통계, 쿠키 거부 방법, 브라우저 저장(localStorage) 안내",
        f"- [목적지 허브]({SITE['url']}/destinations/): 국내·일본·동남아·기타 해외 4개 권역과 도시 클러스터 ({len(clusters)}개)",
        f"- [국내 허브]({SITE['url']}/destinations/domestic/) · [일본 허브]({SITE['url']}/destinations/japan/) · [동남아 허브]({SITE['url']}/destinations/sea/) · [중화권·기타 허브]({SITE['url']}/destinations/other/)",
        f"- [출발 D-7 점검표]({SITE['url']}/trip-check/): 무료취소 마감, 입국신고, 휴관일, 환율 점검 체크리스트",
        f"- [가족 캠핑장 가이드]({SITE['url']}/camping/): 한국관광공사 고캠핑 공공데이터 기반 전국 캠핑장·글램핑 — 지역·유형·편의시설 필터",
        f"- [관광지 혼잡도 예측]({SITE['url']}/crowd-forecast/): 향후 30일 관광지 집중률(0~100) 예측, 이번 주말 한산한 관광지, 가장 한산한 날",
        f"- [고속도로 휴게소 가이드]({SITE['url']}/rest-areas/): 한국도로공사 휴게소정보 — 노선·방향·편의시설 필터",
        f"- [공항 혼잡도·운항]({SITE['url']}/airport-guide/): 국내선 공항 혼잡도, 인천공항 T1·T2 출국장 대기, 국내선 지연·결항 스냅샷(실시간 아님)",
        f"- [2027 황금연휴 달력]({TRAVEL_HOLIDAYS_URL}): 2027년 공휴일·대체공휴일 (퀵툴즈 로컬)",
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
    # 여행 데이터 허브 (공공데이터 스냅샷이 있는 페이지만 빌드)
    travel_builders = [
        ("camping", camping_page),
        ("crowd-forecast", crowd_forecast_page),
        ("rest-areas", rest_areas_page),
        ("airport-guide", airport_guide_page),
    ]
    built_travel = []
    for slug, fn in travel_builders:
        page_html = fn(posts)
        if page_html is None:
            continue
        (ROOT / slug).mkdir(exist_ok=True)
        (ROOT / slug / "index.html").write_text(page_html, encoding="utf-8")
        built_travel.append(slug + "/")
    inject_index(posts, clusters)
    (ROOT / "sitemap.xml").write_text(sitemap(posts), encoding="utf-8")
    (ROOT / "rss.xml").write_text(rss(posts), encoding="utf-8")
    (ROOT / "llms.txt").write_text(llms_txt(posts), encoding="utf-8")
    (ROOT / "llms-full.txt").write_text(llms_full_txt(posts, clusters), encoding="utf-8")

    print(f"built {len(posts)} posts")
    print(f"  destinations/ ({len(clusters)} clusters) · destinations/{{domestic,japan,sea,other}}/ · trip-check/ · travel data: {', '.join(built_travel) or 'none'}")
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
