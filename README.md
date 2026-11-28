# TRIP BRIDGE (트립브릿지)

국내·동남아·해외 여행 코스, 4인 가족 예상 비용표, 준비물 체크리스트, 추천코드를 한곳에 모은 여행 준비 허브입니다.

- 라이브: https://jackdinealkim.github.io/trip-bridge/
- 호스팅: GitHub Pages (main 브랜치 `/`) · 유지비 0원
- 정적 사이트: 빌드 단계 없음. HTML/CSS/JS를 그대로 올리면 됩니다.

## 페이지

| 파일 | 내용 |
| --- | --- |
| `index.html` | 메인 브릿지 — 히어로, 지역·테마 필터, 가이드 카드, 추천코드, 광고 슬롯 |
| `danang-3n4d.html` | [동남아] 다낭 3박 4일 4인 가족·부모님 동반 코스 |
| `family-60th-budget.html` | [가족·환갑] 다낭 vs 나트랑 vs 후쿠오카 4인 비용 비교 |
| `sea-checklist-codes.html` | [준비물·코드] 동남아·해외여행 전날 체크리스트 & 추천코드 |
| `jeju-family-2n3d.html` | [국내] 아이랑·부모님 동반 제주 2박 3일 & 예산표 |

## 운영 방법 (데이터만 고치면 됩니다)

### 1. 제휴 링크 교체 — `data/guides.js`의 `affiliates`

```js
affiliates: {
  klook: { name: '클룩', url: 'https://www.klook.com/ko/' },  // ← 실제 제휴 링크로 교체
  ...
}
```

이 URL 하나를 바꾸면 메인·상세 페이지의 모든 '이동' 버튼이 함께 바뀝니다.

### 2. 추천코드 — `data/guides.js`의 `codes`

`code` 값을 발급받은 실제 코드로 바꾸고, 필요하면 `benefit` 문구도 수정하세요.
현재 값은 동작 확인용 임시 코드이며 `temp: true`로 표시되어 있습니다.

### 3. 새 코스 추가

1. `data/guides.js`의 `guides` 배열에 항목 추가 (id, url, regions, themes, title, desc, image, cost …)
2. 같은 `url` 이름으로 상세 HTML 파일 추가 (`danang-3n4d.html`을 복사해 내용만 교체하면 가장 빠릅니다)
3. `sitemap.xml`에 주소 한 줄 추가

메인 카드·지역/테마 필터·관련 가이드는 데이터에서 자동으로 반영됩니다.

### 4. 광고 슬롯

`index.html`의 `<aside class="ad-slot">` 두 곳(목록 하단·추천코드 하단)에 애드센스 코드나 제휴 배너를 넣으면 됩니다. 슬롯을 지우지 않고 내부만 교체하세요.

## 이미지

`assets/images/`의 webp 파일을 사용합니다. 외부 핫링크는 사용하지 않습니다.

- `danang-beach` — 메인 히어로
- `golden-bridge` — 다낭 상세
- `nhatrang` — 비용 비교
- `sea-flatlay` — 준비물
- `jeju-coast` — 제주
- `og-*.jpg` — SNS 공유용 1200×630

새 이미지를 넣을 때는 `-card.webp`(800px)와 OG용 jpg를 함께 만들어 주세요.

## 로컬 확인

```bash
python3 -m http.server 8000
# http://localhost:8000
```

## 배포

```bash
git add .
git commit -m "update"
git push origin main
```

GitHub Pages가 main 브랜치를 자동 반영합니다(1~2분 소요).

## 표기 원칙

- 사이트 브랜드: `TRIP BRIDGE (트립브릿지)`
- 개인 이름·연락처·주소·개인 메일은 사이트에 표기하지 않습니다.
- 비용은 2026년 11월 기준 4인 예상치이며, 변동 가능성을 각 페이지에 명시합니다.
- 푸터 제휴 고지: "일부 링크는 제휴(어필리에이트) 활동의 일환으로 수수료를 제공받을 수 있습니다."
