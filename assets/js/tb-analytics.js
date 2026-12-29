/* =============================================================================
   TripBridge — tb-analytics.js
   GA4(G-7KCHBQRJ99) 맞춤 이벤트 모듈 · 외부 의존성 0 · 개인정보 수집 0

   이벤트
     nav_click         상단·하단 내비게이션, 카테고리 탭, 허브 이동 링크 (label, target_path)
     toc_click         글 본문 목차 링크 (section_id, page_path)
     post_card_click   홈·목록·관련 글·퍼널 카드 (target_path, section)
     outbound_click    외부 링크 (host, link_text, is_partner)
     checklist_toggle  준비물·출발점검 체크/해제 (action, item_count)
     share_copy        공유·링크 복사 버튼 (method, page_path)
     scroll_depth      50%·90% 도달 시 1회씩 (percent, page_path)

   광고 차단기 등으로 gtag가 없어도 에러 없이 조용히 넘어간다.
   ========================================================================== */
(function () {
  'use strict';

  var PARTNER_HOSTS = ['agoda.com', 'agoda.kr', 'klook.com', 'trip.com', 'booking.com'];
  var firedDepth = { 50: false, 90: false };

  function send(name, params) {
    try {
      if (typeof window.gtag === 'function') {
        window.gtag('event', name, params || {});
      }
    } catch (e) {}
  }

  function pagePath() {
    try { return window.location.pathname || '/'; } catch (e) { return '/'; }
  }

  function clean(text, max) {
    return String(text == null ? '' : text).replace(/\s+/g, ' ').trim().slice(0, max || 80);
  }

  function toUrl(href) {
    try { return new URL(href, window.location.href); } catch (e) { return null; }
  }

  function isInternalHost(host) {
    host = String(host || '').toLowerCase();
    var here = String(window.location.hostname || '').toLowerCase();
    return host === here || host === 'tripbridge.kr' || host === 'www.tripbridge.kr' ||
      host === 'localhost' || host === '127.0.0.1';
  }

  function isPartnerLink(a, host) {
    try {
      if (a.hasAttribute('data-partner')) return true;
      var rel = (a.getAttribute('rel') || '').toLowerCase();
      if (rel.indexOf('sponsored') > -1) return true;
      if (a.closest && a.closest('.partner-links')) return true;
    } catch (e) {}
    host = String(host || '').toLowerCase();
    for (var i = 0; i < PARTNER_HOSTS.length; i++) {
      var d = PARTNER_HOSTS[i];
      if (host === d || host.slice(-(d.length + 1)) === '.' + d) return true;
    }
    return false;
  }

  function targetPath(url) {
    if (!url) return pagePath();
    return (url.pathname || '/') + (url.hash || '');
  }

  function cardSection(el) {
    var map = [
      ['[data-guide-grid]', 'home_guides'],
      ['[data-blog-grid]', 'blog_list'],
      ['section#blog', 'home_blog'],
      ['.funnel', 'funnel'],
      ['.related', 'related'],
      ['.xfind', 'cross_find'],
      ['.cluster-card', 'cluster'],
      ['.side-card', 'sidebar'],
      ['.dest-region', 'region_card'],
      ['.budget-card', 'budget_card'],
      ['.cross-grid', 'cross_card'],
      ['.guide-mini', 'guide_mini'],
      ['.post-grid', 'post_grid']
    ];
    for (var i = 0; i < map.length; i++) {
      try { if (el.closest(map[i][0])) return map[i][1]; } catch (e) {}
    }
    try {
      var sec = el.closest('section[id]');
      if (sec && sec.id) return sec.id;
    } catch (e) {}
    return 'page';
  }

  var CARD_SEL = '.post-card, .related-card, .card, .guide-mini, .funnel, .cluster-card, .xrow, .side-card, .dest-region, .budget-card, .cross-card';
  var NAV_SEL = '.site-header a[href], .footer-nav a[href], .tv-subnav a[href], .region-switch a[href], .day-nav a[href]';
  var TAB_SEL = '[data-region-tab], [data-cat], [data-x-region], [data-tc-region]';

  /* ------------------------------------------------------------------ click */
  document.addEventListener('click', function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;

    /* 1) 공유·링크 복사 버튼 */
    var shareBtn = t.closest('[data-copy-url], [data-c-share], [data-share-copy], [data-copy-link]');
    if (shareBtn) {
      var method = 'share';
      if (shareBtn.hasAttribute('data-copy-url')) method = 'copy_url';
      else if (shareBtn.hasAttribute('data-copy-link') || shareBtn.hasAttribute('data-share-copy')) method = 'copy_link';
      send('share_copy', { method: method, page_path: pagePath() });
      return;
    }

    /* 2) 글 본문 목차 */
    var tocA = t.closest('nav.toc a[href^="#"]');
    if (tocA) {
      var sid = (tocA.getAttribute('href') || '').replace(/^#/, '');
      if (sid) send('toc_click', { section_id: sid, page_path: pagePath() });
      return;
    }

    /* 3) 내비게이션 링크·카테고리 탭 */
    var navA = t.closest(NAV_SEL);
    if (navA) {
      var nurl = toUrl(navA.getAttribute('href') || '');
      if (nurl && /^https?:$/.test(nurl.protocol)) {
        send('nav_click', { label: clean(navA.textContent, 80), target_path: targetPath(nurl) });
        return;
      }
    }
    var tab = t.closest(TAB_SEL);
    if (tab) {
      send('nav_click', { label: clean(tab.textContent, 80), target_path: pagePath() });
      return;
    }

    /* 4) 외부 링크 */
    var a = t.closest('a[href]');
    if (!a) return;
    var url = toUrl(a.getAttribute('href') || '');
    if (!url) return;
    if (/^https?:$/.test(url.protocol) && !isInternalHost(url.hostname)) {
      send('outbound_click', {
        host: url.hostname,
        link_text: clean(a.textContent, 100),
        is_partner: isPartnerLink(a, url.hostname)
      });
      return;
    }

    /* 5) 홈·목록·관련 글·퍼널 카드 */
    var card = a.closest(CARD_SEL);
    if (card) {
      send('post_card_click', { target_path: targetPath(url), section: cardSection(a) });
    }
  });

  /* -------------------------------------------------------------- checklist */
  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (!t || !t.matches || !t.matches('input[type="checkbox"][data-check]')) return;
    var scope = null;
    try { scope = t.closest('[data-checklist]'); } catch (e) {}
    var boxes = (scope || document).querySelectorAll('input[type="checkbox"][data-check]');
    var count = 0;
    for (var i = 0; i < boxes.length; i++) {
      if (boxes[i].checked) count += 1;
    }
    send('checklist_toggle', {
      action: t.checked ? 'check' : 'uncheck',
      item_count: count
    });
  });

  /* ------------------------------------------------------------ scroll depth */
  function scrollDepth() {
    try {
      var doc = document.documentElement;
      var max = doc.scrollHeight - window.innerHeight;
      if (max < 240) return;
      var y = window.pageYOffset || doc.scrollTop || 0;
      var ratio = y / max;
      if (!firedDepth[50] && ratio >= 0.5) {
        firedDepth[50] = true;
        send('scroll_depth', { percent: 50, page_path: pagePath() });
      }
      if (!firedDepth[90] && ratio >= 0.9) {
        firedDepth[90] = true;
        send('scroll_depth', { percent: 90, page_path: pagePath() });
      }
    } catch (e) {}
  }

  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    var raf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 100); };
    raf(function () { ticking = false; scrollDepth(); });
  }

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });
  window.addEventListener('load', scrollDepth);
  if (document.readyState === 'complete') scrollDepth();
  else setTimeout(scrollDepth, 60);
})();
