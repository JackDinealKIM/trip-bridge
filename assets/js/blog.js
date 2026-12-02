/* =============================================================================
   TRIP BRIDGE — blog.js
   블로그 아카이브 필터(지역·태그), 읽기 진행률, 제휴 링크 동기화
   필터는 정적 HTML을 숨기기만 한다. JS가 없으면 전체 글이 그대로 보인다.
   ========================================================================== */
(function () {
  'use strict';

  var D = window.TRIP || {};
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(sel));
  };

  /* --------------------------------------------------- affiliate link sync */
  /* data/guides.js 의 affiliates.url 을 단일 원본으로 쓴다. */
  if (D.affiliates) {
    $$('[data-aff]').forEach(function (el) {
      var key = el.getAttribute('data-aff');
      var aff = D.affiliates[key];
      if (aff && aff.url && el.getAttribute('href') !== aff.url) {
        el.setAttribute('href', aff.url);
      }
    });
  }

  /* ------------------------------------------------------ reading progress */
  var bar = $('.read-progress > span');
  var article = $('.post-article');
  if (bar && article) {
    var update = function () {
      var rect = article.getBoundingClientRect();
      var top = window.scrollY + rect.top;
      var total = article.offsetHeight - window.innerHeight * 0.6;
      var seen = window.scrollY - top + window.innerHeight * 0.3;
      var ratio = total > 0 ? seen / total : 0;
      bar.style.width = Math.max(0, Math.min(1, ratio)) * 100 + '%';
    };
    update();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
  }

  /* ------------------------------------------------------------ blog filter */
  var grid = $('[data-blog-grid]');
  if (!grid) return;

  var cards = $$('.post-card', grid);
  var tabs = $$('[data-cat]');
  var chips = $$('[data-tag]');
  var status = $('[data-blog-status]');
  var reset = $('[data-blog-reset]');
  var empty = $('[data-blog-empty]');
  var chipsBox = $('[data-blog-chips]');
  var chipsToggle = $('[data-chips-toggle]');
  var state = { cat: 'all', tag: null };

  function setChipsOpen(open) {
    if (!chipsBox || !chipsToggle) return;
    chipsBox.setAttribute('data-collapsed', open ? 'false' : 'true');
    chipsToggle.setAttribute('aria-expanded', String(open));
    var label = chipsToggle.querySelector('span');
    if (label) {
      label.textContent = open ? '태그 접기' : '태그 ' + chips.length + '개 모두 보기';
    }
  }

  if (chipsToggle) {
    chipsToggle.addEventListener('click', function () {
      setChipsOpen(chipsBox.getAttribute('data-collapsed') === 'true');
    });
  }

  function apply() {
    var shown = 0;
    cards.forEach(function (card) {
      var okCat = state.cat === 'all' || card.getAttribute('data-category') === state.cat;
      var tags = (card.getAttribute('data-tags') || '').split('|');
      var okTag = !state.tag || tags.indexOf(state.tag) > -1;
      var show = okCat && okTag;
      card.classList.toggle('is-hidden', !show);
      if (show) shown++;
    });

    tabs.forEach(function (t) {
      t.setAttribute('aria-selected', String(t.getAttribute('data-cat') === state.cat));
    });
    chips.forEach(function (c) {
      c.setAttribute('aria-pressed', String(c.getAttribute('data-tag') === state.tag));
    });

    if (status) {
      var label = '';
      if (state.cat !== 'all' && D.regions) {
        var region = D.regions.filter(function (r) { return r.id === state.cat; })[0];
        if (region) label += ' · ' + region.label;
      }
      if (state.tag) label += ' · #' + state.tag;
      status.innerHTML = '<span><strong>' + shown + '</strong>개의 글' + label + '</span>';
    }
    if (reset) reset.style.display = state.cat === 'all' && !state.tag ? 'none' : 'inline';
    if (empty) empty.classList.toggle('is-visible', shown === 0);
  }

  tabs.forEach(function (t) {
    t.addEventListener('click', function () {
      state.cat = t.getAttribute('data-cat');
      apply();
    });
  });
  chips.forEach(function (c) {
    c.addEventListener('click', function () {
      var tag = c.getAttribute('data-tag');
      state.tag = state.tag === tag ? null : tag;
      apply();
    });
  });
  if (reset) {
    reset.addEventListener('click', function () {
      state.cat = 'all';
      state.tag = null;
      apply();
    });
  }

  /* 딥링크: blog/#sea, blog/#나트랑 */
  var hash = decodeURIComponent((window.location.hash || '').replace('#', ''));
  if (hash) {
    if (tabs.some(function (t) { return t.getAttribute('data-cat') === hash; })) {
      state.cat = hash;
    } else if (chips.some(function (c) { return c.getAttribute('data-tag') === hash; })) {
      state.tag = hash;
      setChipsOpen(true);
    }
  }

  apply();
})();
