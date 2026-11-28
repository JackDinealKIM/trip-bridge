/* =============================================================================
   TRIP BRIDGE — 데이터 파일
   -----------------------------------------------------------------------------
   이 파일 하나만 고치면 사이트의 코스 카드·추천코드·준비물·제휴 링크가 바뀝니다.
   (HTML을 건드릴 필요 없이 운영할 수 있게 만든 구조입니다.)

   1) 새 코스 추가
      - AFFILIATES / GUIDES 아래 GUIDES 배열에 항목을 하나 추가하면
        메인 페이지 카드 그리드·지역/테마 필터·관련 가이드에 자동 반영됩니다.
      - 상세 페이지 HTML 파일을 같은 이름(url)으로 만들어 저장하면 끝.

   2) 제휴(어필리에이트) 링크 교체  ← #affiliate-edit
      - AFFILIATES 의 url 값만 실제 제휴 링크로 바꾸면, 사이트 전체의
        '예약·구매' 버튼이 한 번에 교체됩니다.
      - 지금 값은 제휴 가입 전 임시로 공식 홈페이지를 연결해 둔 상태입니다.
        (깨진 링크가 생기지 않도록 실제 접속되는 주소만 넣었습니다.)

   3) 추천코드
      - CODES 배열의 code 값을 발급받은 실제 코드로 바꾸세요.
      - 지금 코드는 화면 동작 확인용 임시 코드입니다(temp: true).
============================================================================= */

window.TRIP = {
  site: {
    name: 'TRIP BRIDGE',
    nameKo: '트립브릿지',
    tagline: '3분 만에 보는 여행 동선 · 4인 가족 예산 · 추천코드',
    updated: '2026-11-28',
    disclaimer:
      '일부 링크는 제휴(어필리에이트) 활동의 일환으로 수수료를 제공받을 수 있습니다. ' +
      '표시된 비용은 2026년 11월 기준 4인 가족 예상치이며, 항공권·환율·성수기에 따라 달라질 수 있습니다.'
  },

  /* ── 제휴 링크 (#affiliate-edit) ───────────────────────────────────────── */
  affiliates: {
    klook:      { name: '클룩',         url: 'https://www.klook.com/ko/' },
    myrealtrip: { name: '마이리얼트립', url: 'https://www.myrealtrip.com/' },
    agoda:      { name: '아고다',       url: 'https://www.agoda.com/ko-kr/' },
    tripcom:    { name: '트립닷컴',     url: 'https://kr.trip.com/' },
    coupang:    { name: '쿠팡',         url: 'https://www.coupang.com/' },
    usimsa:     { name: '유심사',       url: 'https://www.usimsa.com/' },
    trablewallet: { name: '트래블월렛', url: 'https://www.travel-wallet.com/' },
    trablelog:  { name: '트래블로그',   url: 'https://www.hanacard.co.kr/' }
  },

  /* ── 지역·테마 필터 ───────────────────────────────────────────────────── */
  regions: [
    { id: 'all',      label: '전체' },
    { id: 'domestic', label: '국내' },
    { id: 'sea',      label: '동남아' },
    { id: 'overseas', label: '해외' }
  ],

  themes: [
    { id: 'family', label: '#가족·환갑여행' },
    { id: 'course', label: '#3박4일코스' },
    { id: 'budget', label: '#예상비용표' },
    { id: 'check',  label: '#준비물체크' },
    { id: 'codes',  label: '#추천코드·할인' }
  ],

  /* ── 코스 ─────────────────────────────────────────────────────────────── */
  guides: [
    {
      id: 'danang-3n4d',
      url: 'danang-3n4d.html',
      regions: ['sea'],
      regionLabel: '동남아',
      themes: ['family', 'course', 'budget', 'codes'],
      meta: '동남아 · 3박 4일',
      title: '다낭 3박 4일, 부모님 모시고 무리 없이',
      desc: '인천 출발부터 귀국까지 1~4일차 시간대별 동선. 바나힐 골든브릿지와 호이안을 하루씩 나눠 걷는 시간을 줄였습니다.',
      image: 'assets/images/danang-beach-card.webp',
      imageAlt: '다낭 미케 비치의 하얀 모래사장과 에메랄드빛 바다',
      duration: '3박 4일',
      cost: '4인 약 390만원',
      tags: ['부모님 동반', '직항 4시간 40분', '리조트 1곳 고정']
    },
    {
      id: 'family-60th-budget',
      url: 'family-60th-budget.html',
      regions: ['sea', 'overseas'],
      regionLabel: '동남아 · 일본',
      themes: ['family', 'budget', 'codes'],
      meta: '환갑·효도여행 · 3박 4일',
      title: '환갑여행, 다낭 vs 나트랑 vs 후쿠오카',
      desc: '같은 3박 4일, 어디로 가야 할까. 항공·숙소·식비·투어를 인당과 4인 총액으로 나란히 놓고 비교했습니다.',
      image: 'assets/images/nhatrang-card.webp',
      imageAlt: '나트랑 해안선을 따라 이어진 초승달 모양 해변',
      duration: '3박 4일 비교',
      cost: '4인 368~390만원',
      tags: ['4인 총액 비교', '체력별 추천', '최저가 확인']
    },
    {
      id: 'sea-checklist-codes',
      url: 'sea-checklist-codes.html',
      regions: ['sea', 'overseas'],
      regionLabel: '동남아 · 해외',
      themes: ['check', 'codes', 'family'],
      meta: '출국 전날 · 27개 항목',
      title: '동남아·해외여행 전날 체크리스트 & 추천코드',
      desc: '여권부터 상비약까지 27개 항목. 체크 상태가 저장되고, 품목마다 구매 링크와 추천코드가 붙어 있습니다.',
      image: 'assets/images/sea-flatlay-card.webp',
      imageAlt: '흰 리넨 위에 놓인 여권, 탑승권, 유심, 상비약, 카메라 등 여행 준비물',
      duration: '출국 D-1',
      cost: '준비물 27개',
      tags: ['체크 상태 저장', '품목별 구매 링크', '원클릭 코드 복사']
    },
    {
      id: 'jeju-family-2n3d',
      url: 'jeju-family-2n3d.html',
      regions: ['domestic'],
      regionLabel: '국내',
      themes: ['family', 'course', 'budget'],
      meta: '국내 · 2박 3일',
      title: '아이랑·부모님 동반 제주 2박 3일',
      desc: '서귀포에 숙소를 고정하고 동부만 하루 다녀오는 동선. 렌터카·가족 숙소·식비까지 4인 예산표로 정리했습니다.',
      image: 'assets/images/jeju-coast-card.webp',
      imageAlt: '제주 해안도로와 검은 화산암 해안, 에메랄드빛 바다',
      duration: '2박 3일',
      cost: '4인 약 184만원',
      tags: ['숙소 1곳 고정', '렌터카 포함', '아이·부모님 동반']
    }
  ],

  /* ── 추천코드 ─────────────────────────────────────────────────────────── */
  codes: [
    { brand: '클룩 Klook', category: '투어 · 입장권', benefit: '투어·입장권 5% 할인 (최대 3만원)', code: 'TRIPBRIDGE5', affiliate: 'klook', temp: true },
    { brand: '마이리얼트립', category: '국내·해외 투어', benefit: '첫 예약 1만원 할인', code: 'BRIDGE10000', affiliate: 'myrealtrip', temp: true },
    { brand: '아고다 Agoda', category: '호텔 · 리조트', benefit: '호텔 7% 할인 (제휴 전용)', code: 'AGODA7', affiliate: 'agoda', temp: true },
    { brand: '트립닷컴', category: '항공 + 호텔', benefit: '항공+호텔 동시 예약 5% 할인', code: 'TRIP5', affiliate: 'tripcom', temp: true },
    { brand: '유심사 USIMSA', category: 'eSIM · 유심', benefit: '동남아 eSIM 10% 할인', code: 'ESIM10', affiliate: 'usimsa', temp: true },
    { brand: '트래블월렛', category: '환전 · 해외결제', benefit: '친구 초대 코드 입력 시 캐시백', code: 'WALLET2026', affiliate: 'trablewallet', temp: true },
    { brand: '트래블로그', category: '환전 · 해외결제', benefit: '초대 코드로 환전 수수료 혜택', code: 'TRAVELOG', affiliate: 'trablelog', temp: true }
  ],

  /* ── 준비물 체크리스트 ────────────────────────────────────────────────── */
  checklist: [
    {
      id: 'docs',
      title: '서류 · 출입국',
      items: [
        { id: 'passport', label: '여권 유효기간 6개월 이상 확인', hint: '베트남은 45일 무비자. 귀국일 기준 6개월 이상 남아야 합니다.' },
        { id: 'ticket', label: '전자항공권·탑승권을 휴대폰에 저장', hint: '오프라인에서도 열리도록 캡처해 두세요.' },
        { id: 'voucher', label: '숙소 바우처·예약 확인서 저장', hint: '체크인 시 예약자 이름과 여권 이름이 같아야 합니다.' },
        { id: 'insurance', label: '여행자보험 가입 증서', hint: '4인 가족 기준 3박 4일 약 3~5만원.' },
        { id: 'copy', label: '여권 사본·사진 1장', hint: '분실 대비. 휴대폰 사진으로도 충분합니다.' }
      ]
    },
    {
      id: 'money',
      title: '결제 · 통신',
      items: [
        { id: 'card', label: '해외결제 카드 2장 (트래블카드 포함)', hint: '한 장이 막혀도 결제할 수 있게 나눠 챙기세요.' },
        { id: 'cash', label: '현금 20~30만원 상당 (달러·동)', hint: '시장·노점·팁은 현금이 편합니다.' },
        { id: 'esim', label: 'eSIM 또는 유심 개통', hint: '출국 전 설치 후 현지 도착 시 활성화하면 바로 씁니다.', buy: '동남아 eSIM' },
        { id: 'roaming', label: '로밍 자동 차단 확인', hint: '설정에서 데이터 로밍이 꺼져 있는지 확인하세요.' },
        { id: 'battery', label: '보조배터리 (기내 반입)', hint: '100Wh 이하, 단자 절연 테이프 부착.', buy: '보조배터리 10000mAh' },
        { id: 'adapter', label: '220V 멀티 어댑터', hint: '베트남·태국은 220V지만 콘센트 모양이 다릅니다.', buy: '해외 멀티 어댑터' }
      ]
    },
    {
      id: 'medicine',
      title: '상비약',
      items: [
        { id: 'diarrhea', label: '지사제', hint: '현지 음식에 적응하지 못할 때 1순위.', buy: '지사제 상비약' },
        { id: 'digest', label: '소화제', hint: '기름진 음식·새벽 야시장 대비.' },
        { id: 'painkiller', label: '해열진통제', hint: '아이용 시럽 따로 챙기세요.' },
        { id: 'band', label: '밴드·소독 연고', hint: '모래사장·수영장에서 생기는 상처용.' },
        { id: 'mosquito', label: '모기 기피제', hint: '호이안 저녁·리조트 정원에서 필요합니다.', buy: '모기 기피제' },
        { id: 'motion', label: '멀미약', hint: '바나힐 케이블카·섬 투어 대비.' }
      ]
    },
    {
      id: 'gear',
      title: '편의 · 의류',
      items: [
        { id: 'sunscreen', label: '선크림 SPF50+', hint: '현지 구매도 가능하지만 첫날용은 챙기세요.', buy: '선크림 SPF50' },
        { id: 'hat', label: '모자 · 선글라스', hint: '정오 자외선이 강합니다.' },
        { id: 'swim', label: '수영복 · 래시가드', hint: '리조트 수영장은 대부분 래시가드를 허용합니다.' },
        { id: 'slipper', label: '슬리퍼 · 샌들', hint: '호이안 돌바닥·해변용.' },
        { id: 'jacket', label: '얇은 겉옷', hint: '케이블카·공항·버스 냉방이 강합니다.' },
        { id: 'pouch', label: '방수 파우치', hint: '보트·수영장에서 휴대폰 보호.' },
        { id: 'umbrella', label: '접이식 우산', hint: '11~12월은 우기 끝물, 소나기가 짧게 옵니다.' }
      ]
    },
    {
      id: 'family',
      title: '부모님 · 아이',
      items: [
        { id: 'meds', label: '부모님 정기 복용약 (여유분 2일치)', hint: '처방전 사본을 함께 두면 현지 약국에서 도움이 됩니다.' },
        { id: 'stroller', label: '유모차 또는 아기띠', hint: '바나힐은 계단이 많아 아기띠가 편합니다.' },
        { id: 'snack', label: '아이 간식 · 물병', hint: '이동 시간이 길어질 때 대비.' }
      ]
    }
  ]
};
