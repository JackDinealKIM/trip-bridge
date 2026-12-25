# TripBridge (트립브릿지)

국내·동남아·해외 여행 코스, 4인 가족 예상 비용표, 준비물 체크리스트를 한곳에 모은 여행 준비 허브입니다.

- 라이브: https://tripbridge.kr/
- 블로그: https://tripbridge.kr/blog/
- 호스팅: GitHub Pages (main 브랜치 `/`) · 유지비 0원
- 빌드: `python3 build.py` (Python 3 + PyYAML). Node.js는 쓰지 않습니다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `index.html` | 메인 브릿지 — 히어로, 지역·테마 필터, 가이드 카드, 최신 블로그, FAQ |
| `danang-3n4d.html` | [동남아] 다낭 3박 4일 4인 가족·부모님 동반 코스 |
| `family-60th-budget.html` | [가족·환갑] 다낭 vs 나트랑 vs 후쿠오카 4인 비용 비교 |
| `sea-checklist-codes.html` | [준비물] 동남아·해외여행 전날 준비물 체크리스트 27개 (localStorage 저장) |
| `jeju-family-2n3d.html` | [국내] 아이랑·부모님 동반 제주 2박 3일 & 예산표 |
| `about.html` | 트립브릿지 소개 — 4인 가족 비용 산정 기준·편집 원칙 (정적 HTML) |
| `contact.html` | 문의·정보 제보 — 이메일 `longsnake.kr@gmail.com` (정적 HTML) |
| `privacy.html` | 개인정보 처리방침 — 쿠키·저장 정책, 외부 링크 (정적 HTML) |
| `content/posts/*.md` | 블로그 글 원본 (YAML frontmatter + Markdown) |
| `posts/*.html` | 빌드 결과 — 글 페이지 (상단 5단계 퍼널·목적지 크럼 포함, 직접 수정 금지) |
| `blog/index.html` | 빌드 결과 — 블로그 아카이브 (직접 수정 금지) |
| `destinations/index.html` | 빌드 결과 — 목적지 허브 (4개 권역 + 도시 클러스터 + 예산별 빠른 진입 + 교차 탐색) |
| `destinations/{domestic,japan,sea,other}/index.html` | 빌드 결과 — 권역 허브 4개 (도시 클러스터 + 전체 코스) |
| `trip-check/index.html` | 빌드 결과 — 출발 D-7·취소·입국 점검 체크리스트 (권역 필터·D-day·localStorage) |
| `camping/index.html` | 빌드 결과 — 전국 가족 캠핑장·글램핑 가이드 (고캠핑 15101933 · 지역·유형·편의시설 필터·공유) |
| `crowd-forecast/index.html` | 빌드 결과 — 향후 30일 관광지 혼잡도 예측 (관광지 집중률 15128555 · 등급 필터·덜 붐비는 날) |
| `rest-areas/index.html` | 빌드 결과 — 고속도로 휴게소 노선별 가이드 (휴게소정보 파일데이터 15025446 · 노선·방향·편의시설 필터) |
| `airport-guide/index.html` | 빌드 결과 — 공항 혼잡도·운항 확인 허브 (KAC 15159598 · 인천 T1/T2 15148225·15161098 · 운항 15158625 스냅샷) |
| `data/travel_live/*.json` | 여행 데이터 스냅샷 (`scripts/fetch_travel_data.py`가 생성 · 인증키는 `DATA_GO_KR_API_KEY` 환경변수로만 읽음) |
| `scripts/fetch_travel_data.py` | 공공데이터포털 오픈 API 수집 스크립트 (일 1회 수동/예약 실행) |
| `assets/css/travel-data.css` · `assets/js/travel-data.js` | 여행 데이터 허브 전용 스타일·필터 스크립트 |
| `sitemap.xml` · `rss.xml` · `llms.txt` · `llms-full.txt` | 빌드 결과 — 검색·AI 인덱스 (직접 수정 금지) |
| `build.py` | 정적 사이트 생성기 |
| `data/guides.js` | 메인 코스 카드·지역/테마 필터·준비물 체크리스트 데이터 |
| `data/partners.json` | 수익화 대기 스키마 (`enabled: false`이면 아무것도 렌더링하지 않음) |
| `assets/css/blog.css` | 글·아카이브 전용 스타일 (style.css 위에 얹음) |
| `assets/js/blog.js` | 아카이브 필터, 읽기 진행률 |

## 새 글 쓰기

1. `content/posts/`에 `YYYY-MM-DD-슬러그.md` 파일을 만듭니다.
2. frontmatter를 채웁니다.

```yaml
---
title: "글 제목"
seo_title: "검색결과 제목 — 60자 이내(선택, 없으면 title에서 자동 축약)"
description: "검색 결과·OG에 쓰이는 1~2문장 (80~150자)"
meta_description: "검색결과 설명 — 155자 이내(선택, 없으면 description을 자동 축약)"
date: 2026-11-28
updated: 2026-11-28          # 선택
category: 동남아             # 국내 | 동남아 | 해외
tags: [나트랑, 3박4일]
budget_summary: "4인 약 368만원"
reading_time: 8
image: assets/images/nhatrang.webp
image_alt: "이미지 설명"
og_image: assets/images/og-nhatrang.jpg   # 선택
keywords: [나트랑 3박4일, 나트랑 경비]
summary_points:              # AEO 3줄 요약 (첫 화면 요약 박스 + 구조화 데이터)
  - "핵심 1"
  - "핵심 2"
  - "핵심 3"
faq:                         # FAQPage 구조화 데이터
  - q: "질문"
    a: "답변"
meta:                        # 선택 — 상단 요약 스트립
  duration: "3박 4일"
  people: "4인 (부모님 2 + 성인 2)"
  difficulty: "낮음 · 차량 위주"
---
```

3. 본문은 Markdown으로 씁니다. 아래 문법을 지원합니다.

- `##` `###` 제목, 문단, **굵게**, *기울임*, `코드`, `[링크](경로)`, `![이미지](경로)`, 목록, 표, 인용
- `:::day` — 시간대별 일정 블록 (`Day 01 | 제목 | 부제` 다음 줄부터 `09:00 | 일정 | 메모`)
- `:::tip` — 확인 박스

4. `python3 build.py`를 실행하면 글 페이지·아카이브·메인 최신 글·사이트맵·RSS·llms.txt가 한 번에 갱신됩니다.

## 운영 방법 (데이터만 고치면 됩니다)

### 1. 새 코스(상세 가이드) 추가

1. `data/guides.js`의 `guides` 배열에 항목 추가 (id, url, regions, themes, title, desc, image, cost …)
2. 같은 `url` 이름으로 상세 HTML 파일 추가 (`danang-3n4d.html`을 복사해 내용만 교체하면 가장 빠릅니다)
3. `build.py`의 `GUIDE_INDEX`에 같은 항목을 추가 (관련 글·llms.txt·사이트맵에 사용)
4. `python3 build.py` — 사이트맵에 자동 반영됩니다.

메인 카드·지역/테마 필터·관련 가이드는 데이터에서 자동으로 반영됩니다.

### 2. 준비물 체크리스트

`data/guides.js`의 `checklist` 배열(5개 분류 27개 항목)을 고치면 `sea-checklist-codes.html`에 반영됩니다. 체크 상태는 브라우저 `localStorage`(`tripbridge.checklist.v1`)에 저장됩니다.

### 3. 메인 최신 글 섹션 · 교차 탐색

`index.html`의 `<!-- BLOG:AUTO:START -->` … `<!-- BLOG:AUTO:END -->`(최신 글 2편)와 `<!-- XFIND:AUTO:START -->` … `<!-- XFIND:AUTO:END -->`(교차 탐색 필터, 전체 글) 사이는 빌드가 덮어씁니다. 마커 바깥은 직접 수정해도 됩니다.

### 4. 목적지 허브 · 클러스터 · 출발점검 (IA)

- 권역은 `build.py`의 `post_region()`(국내 / 일본 / 동남아 / 기타 해외), 도시 클러스터는 `CITY_CLUSTERS`(태그 정확 매칭, 2편 이상만 노출)로 자동 생성됩니다. 새 글의 `category`·`tags`·`budget_summary`만 정확히 넣으면 `/destinations/`와 권역 허브, 클러스터, 교차 필터, `llms-full.txt`까지 자동 반영됩니다.
- 모든 글 상단의 5단계 퍼널(`목적지·권역 → #itinerary → #budget → 준비물 27개 → /trip-check/`)은 `funnel_nav()`가 생성합니다. `#itinerary`·`#budget` 앵커는 본문 h2 제목에서 자동으로 찾아 붙입니다.
- 교차 필터 체크박스는 태그(`부모님동반`·`아이동반`/`아이중심`)와 `budget_summary`의 만원 숫자로 동작합니다.
- `/trip-check/` 항목은 `build.py`의 `TRIP_CHECK_GROUPS`에서 고칩니다. 체크는 localStorage(`tripbridge.tripcheck.v1`)에 저장됩니다.
- 수익화를 켤 때만 `data/partners.json`의 `enabled`를 `true`로 바꾸고 각 `partners[].url`·`enabled`를 채웁니다. 꺼져 있으면 파트너 영역은 렌더링되지 않습니다.

## 이미지

`assets/images/`의 webp 파일을 사용합니다. 외부 핫링크는 사용하지 않습니다.

- `danang-beach` — 메인 히어로
- `golden-bridge` — 다낭 상세
- `nhatrang` — 비용 비교 · 나트랑 글
- `sea-flatlay` — 준비물
- `jeju-coast` — 제주
- `fukuoka-onsen` — 후쿠오카 온천 글
- `og-*.jpg` — SNS 공유용 1200×630

새 이미지를 넣을 때는 `-card.webp`(800×500)와 OG용 jpg(1200×630)를 함께 만들어 주세요.

## 로컬 확인

```bash
python3 build.py
python3 -m http.server 8000
# http://localhost:8000
```

## 배포

```bash
python3 build.py
git add -A
git commit -m "content: 나트랑·후쿠오카 글 추가, 블로그 빌드 도입"
git push origin main
```

GitHub Pages가 main 브랜치를 자동 반영합니다(1~2분 소요).
배포 후 `/`, `/blog/`, 새 글 URL, `/about.html`, `/contact.html`, `/privacy.html`, `/sitemap.xml`, `/rss.xml`, `/llms.txt`, `/llms-full.txt`가 200인지 확인하세요.

## IndexNow (새 글 색인 알림)

- 키 파일: `5d91b4580418c877fd427a3beff5afb1.txt` (32자리 16진수, 내용은 키 문자열만). 루트에서 지우거나 이름을 바꾸지 않습니다.
- 새 글 발행 후 `https://api.indexnow.org/IndexNow`에 JSON POST:

```json
{
  "host": "tripbridge.kr",
  "key": "5d91b4580418c877fd427a3beff5afb1",
  "keyLocation": "https://tripbridge.kr/5d91b4580418c877fd427a3beff5afb1.txt",
  "urlList": ["https://tripbridge.kr/posts/<slug>.html"]
}
```

- 응답 코드 200(접수) 또는 202(검증 대기)이면 정상입니다.

## 내부 링크 (목적지 허브 · 권역 · 도시 클러스터)

- 글 경로: 크럼·`BreadcrumbList`·퍼널 1단계가 `홈 → /destinations/ → /destinations/{권역}/ → 글`로 이어집니다.
- 도시 클러스터: `CITY_CLUSTERS`에 정의한 태그가 같은 글 2편 이상을 묶어 권역 허브와 글 사이드바에 노출합니다.
- 글 하단 "이 글과 함께 보면 좋은 글"은 4권역 안에서 4편을 자동으로 고릅니다.
- 해외 글은 frontmatter `region: 일본`(선택) 또는 태그·슬러그의 일본 지명으로 일본/기타 해외를 나눕니다.

## SEO / AEO / GEO

- 글마다 `BlogPosting` + `BreadcrumbList` + `FAQPage` JSON-LD, canonical, OG/Twitter 카드
- 3줄 요약(AEO) 박스, 목차, 표, FAQ 접기
- 메인·상세 가이드 4종에도 고유 title/description, canonical, OG, JSON-LD(WebSite·TravelGuide·Article·FAQPage)
- 검색결과 `<title>`은 60자, meta description은 155자 안쪽으로 유지합니다(`seo_title`/`meta_description` 우선, 없으면 빌드가 경계에서 축약·경고).
- `sitemap.xml`, `rss.xml`, `llms.txt`(AI 검색엔진용 구조화 인덱스), `llms-full.txt`(80편 핵심 요약 전문) 자동 생성
- 모든 글·허브에 같은 `Organization` 엔티티(`@id: https://tripbridge.kr/#organization` · `logo` · `email` · `sameAs`: quicktool.kr, local.quicktool.kr, rss.xml)를 넣고, `BlogPosting`에는 `dateModified`·`speakable`을 둡니다.
- 신뢰 페이지 3종(`about.html`·`contact.html`·`privacy.html`)은 푸터와 사이트맵에 연결합니다.
- `robots.txt`는 전체 허용 + 사이트맵 주소 (`https://tripbridge.kr/sitemap.xml`)
- 도메인: `https://tripbridge.kr/` (CNAME), 모든 canonical·OG·JSON-LD·피드 URL이 같은 도메인 기준

## 표기 원칙

- 사이트 브랜드: `TripBridge (트립브릿지)`
- 개인 이름·전화번호·주소는 표기하지 않습니다. 연락은 브랜드 메일 `longsnake.kr@gmail.com`과 `contact.html`만 씁니다.
- 비용은 2026년 11월 기준 4인 예상치이며, 변동 가능성을 각 페이지에 명시합니다.
- 현재 수수료가 붙는 링크·추천 코드는 넣지 않습니다. 수익화는 추후 별도로 검토합니다.
