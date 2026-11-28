# TRIP BRIDGE (트립브릿지)

국내·동남아·해외 여행 코스, 4인 가족 예상 비용표, 준비물 체크리스트, 추천코드를 한곳에 모은 여행 준비 허브입니다.

- 라이브: https://jackdinealkim.github.io/trip-bridge/
- 블로그: https://jackdinealkim.github.io/trip-bridge/blog/
- 호스팅: GitHub Pages (main 브랜치 `/`) · 유지비 0원
- 빌드: `python3 build.py` (Python 3 + PyYAML). Node.js는 쓰지 않습니다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `index.html` | 메인 브릿지 — 히어로, 지역·테마 필터, 가이드 카드, 최신 블로그, 추천코드, 광고 슬롯 |
| `danang-3n4d.html` | [동남아] 다낭 3박 4일 4인 가족·부모님 동반 코스 |
| `family-60th-budget.html` | [가족·환갑] 다낭 vs 나트랑 vs 후쿠오카 4인 비용 비교 |
| `sea-checklist-codes.html` | [준비물·코드] 동남아·해외여행 전날 체크리스트 & 추천코드 |
| `jeju-family-2n3d.html` | [국내] 아이랑·부모님 동반 제주 2박 3일 & 예산표 |
| `content/posts/*.md` | 블로그 글 원본 (YAML frontmatter + Markdown) |
| `posts/*.html` | 빌드 결과 — 글 페이지 (직접 수정 금지) |
| `blog/index.html` | 빌드 결과 — 블로그 아카이브 (직접 수정 금지) |
| `sitemap.xml` · `rss.xml` · `llms.txt` | 빌드 결과 — 검색·AI 인덱스 (직접 수정 금지) |
| `build.py` | 정적 사이트 생성기 |
| `assets/css/blog.css` | 글·아카이브 전용 스타일 (style.css 위에 얹음) |
| `assets/js/blog.js` | 아카이브 필터, 읽기 진행률, 제휴 링크 동기화 |

## 새 글 쓰기

1. `content/posts/`에 `YYYY-MM-DD-슬러그.md` 파일을 만듭니다.
2. frontmatter를 채웁니다.

```yaml
---
title: "글 제목"
description: "검색 결과·OG에 쓰이는 1~2문장 (80~150자)"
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
- `:::affiliate` — 제휴 예약 박스 (`klook: 설명`처럼 `data/guides.js`의 키 사용)
- `:::codes` — 추천코드 박스 (`klook`, `agoda`, `usimsa` …)
- `:::tip` — 확인 박스

4. `python3 build.py`를 실행하면 글 페이지·아카이브·메인 최신 글·사이트맵·RSS·llms.txt가 한 번에 갱신됩니다.

## 운영 방법 (데이터만 고치면 됩니다)

### 1. 제휴 링크 교체 — `data/guides.js`의 `affiliates`

```js
affiliates: {
  klook: { name: '클룩', url: 'https://www.klook.com/ko/' },  // ← 실제 제휴 링크로 교체
  ...
}
```

이 URL 하나를 바꾸면 메인·상세·블로그 글의 모든 예약 버튼이 함께 바뀝니다.
블로그 글의 제휴 박스는 빌드 시 값을 읽고, `blog.js`가 실행 중에도 `data-aff` 링크를 다시 맞춥니다.

### 2. 추천코드 — `data/guides.js`의 `codes`

`code` 값을 발급받은 실제 코드로 바꾸고, 필요하면 `benefit` 문구도 수정하세요.
현재 값은 동작 확인용 임시 코드이며 `temp: true`로 표시되어 있습니다.
글 본문의 `:::codes` 박스도 같은 값을 읽어서 만듭니다.

### 3. 새 코스(상세 가이드) 추가

1. `data/guides.js`의 `guides` 배열에 항목 추가 (id, url, regions, themes, title, desc, image, cost …)
2. 같은 `url` 이름으로 상세 HTML 파일 추가 (`danang-3n4d.html`을 복사해 내용만 교체하면 가장 빠릅니다)
3. `build.py`의 `GUIDE_INDEX`에 같은 항목을 추가 (관련 글·llms.txt·사이트맵에 사용)
4. `python3 build.py` — 사이트맵에 자동 반영됩니다.

메인 카드·지역/테마 필터·관련 가이드는 데이터에서 자동으로 반영됩니다.

### 4. 광고 슬롯

`index.html`의 `<aside class="ad-slot">` 두 곳(목록 하단·추천코드 하단)에 애드센스 코드나 제휴 배너를 넣으면 됩니다. 글 페이지·아카이브의 슬롯은 `build.py`의 `AD_SLOT` 상수에서 한 번만 고치면 전체에 반영됩니다.

### 5. 메인 최신 글 섹션

`index.html`의 `<!-- BLOG:AUTO:START -->` … `<!-- BLOG:AUTO:END -->` 사이는 빌드가 덮어씁니다. 마커 바깥은 직접 수정해도 됩니다.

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
배포 후 `/`, `/blog/`, 새 글 URL, `/sitemap.xml`, `/rss.xml`, `/llms.txt`가 200인지 확인하세요.

## SEO / AEO

- 글마다 `BlogPosting` + `BreadcrumbList` + `FAQPage` JSON-LD, canonical, OG/Twitter 카드
- 3줄 요약(AEO) 박스, 목차, 표, FAQ 접기
- `sitemap.xml`, `rss.xml`, `llms.txt`(AI 검색엔진용 구조화 인덱스) 자동 생성
- `robots.txt`는 전체 허용 + 사이트맵 주소

## 표기 원칙

- 사이트 브랜드: `TRIP BRIDGE (트립브릿지)`
- 개인 이름·연락처·주소·개인 메일은 사이트에 표기하지 않습니다.
- 비용은 2026년 11월 기준 4인 예상치이며, 변동 가능성을 각 페이지에 명시합니다.
- 푸터 제휴 고지: "일부 링크는 제휴(어필리에이트) 활동의 일환으로 수수료를 제공받을 수 있습니다."
