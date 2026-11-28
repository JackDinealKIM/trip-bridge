/* =============================================================================
   TRIP BRIDGE — app.js
   메인 카드/필터, 추천코드 복사, 준비물 체크리스트(localStorage), 공통 UI
   ========================================================================== */
(function () {
  'use strict';

  var D = window.TRIP || {};
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  /* ---------------------------------------------------------------- header */
  var header = $('.site-header');
  if (header) {
    var setHeader = function () { header.classList.toggle('is-scrolled', window.scrollY > 6); };
    setHeader();
    window.addEventListener('scroll', setHeader, { passive: true });
  }

  var navToggle = $('.nav-toggle');
  var mobileMenu = $('.mobile-menu');
  if (navToggle && mobileMenu) {
    navToggle.addEventListener('click', function () {
      var open = navToggle.getAttribute('aria-expanded') === 'true';
      navToggle.setAttribute('aria-expanded', String(!open));
      mobileMenu.classList.toggle('is-open', !open);
    });
    $$('a', mobileMenu).forEach(function (a) {
      a.addEventListener('click', function () {
        navToggle.setAttribute('aria-expanded', 'false');
        mobileMenu.classList.remove('is-open');
      });
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && mobileMenu.classList.contains('is-open')) {
        navToggle.setAttribute('aria-expanded', 'false');
        mobileMenu.classList.remove('is-open');
        navToggle.focus();
      }
    });
  }

  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('a[href^="#"]') : null;
    if (!t) return;
    var id = t.getAttribute('href');
    if (!id || id === '#' || id.length < 2) return;
    var el = document.getElementById(id.slice(1));
    if (!el) return;
    e.preventDefault();
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (history.replaceState) history.replaceState(null, '', id);
  });

  /* ------------------------------------------------------------------ copy */
  var live = $('[data-live]');
  function announce(msg) { if (live) live.textContent = msg; }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-1000px';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy') ? resolve() : reject(new Error('execCommand failed')); }
      catch (err) { reject(err); }
      finally { document.body.removeChild(ta); }
    });
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-copy]') : null;
    if (!btn) return;
    var value = btn.getAttribute('data-copy');
    copyText(value).then(function () {
      var original = btn.getAttribute('data-label') || btn.textContent.trim();
      btn.setAttribute('data-label', original);
      btn.classList.add('is-copied');
      btn.textContent = '복사 완료';
      announce('추천코드 ' + value + ' 를 복사했습니다.');
      clearTimeout(btn._t);
      btn._t = setTimeout(function () {
        btn.classList.remove('is-copied');
        btn.textContent = original;
      }, 1800);
    }).catch(function () {
      announce('복사에 실패했습니다. 코드를 길게 눌러 직접 복사해 주세요.');
      btn.textContent = '직접 복사';
    });
  });

  /* ------------------------------------------------------------ guide grid */
  var grid = $('[data-guide-grid]');

  function cardHTML(g) {
    var tags = (g.tags || []).map(function (t) { return '<span class="tag">' + t + '</span>'; }).join('');
    var regions = (g.regions || []).join(' ');
    var themes = (g.themes || []).join(' ');
    return '' +
      '<article class="card" data-region="' + regions + '" data-theme="' + themes + '">' +
        '<a class="card__media" href="' + g.url + '" tabindex="-1" aria-hidden="true">' +
          '<img src="' + g.image + '" alt="' + (g.imageAlt || '') + '" loading="lazy" width="800" height="500">' +
        '</a>' +
        '<div class="card__badge"><i></i>' + g.regionLabel + '</div>' +
        '<div class="card__body">' +
          '<p class="card__meta">' + g.meta + '</p>' +
          '<h3 class="card__title"><a href="' + g.url + '">' + g.title + '</a></h3>' +
          '<p class="card__desc">' + g.desc + '</p>' +
          '<div class="card__chips">' + tags + '<span class="tag tag--cost">' + g.cost + '</span></div>' +
          '<div class="card__foot">' +
            '<span class="dur">' + g.duration + '</span>' +
            '<a class="arrow-link" href="' + g.url + '">일정표 보기 <span class="a">→</span></a>' +
          '</div>' +
        '</div>' +
      '</article>';
  }

  if (grid && D.guides && D.guides.length) {
    grid.innerHTML = D.guides.map(cardHTML).join('');

    var tabs = $$('[data-region-tab]');
    var chips = $$('[data-theme-chip]');
    var status = $('[data-filter-status]');
    var empty = $('[data-empty]');
    var state = { region: 'all', theme: null };

    function counts() {
      var map = {};
      D.regions.forEach(function (r) {
        map[r.id] = r.id === 'all' ? D.guides.length : D.guides.filter(function (g) {
          return (g.regions || []).indexOf(r.id) > -1;
        }).length;
      });
      return map;
    }

    (function paintCounts() {
      var c = counts();
      tabs.forEach(function (t) {
        var n = $('.c', t);
        if (n) n.textContent = c[t.getAttribute('data-region-tab')] || 0;
      });
    })();

    function apply() {
      var shown = 0;
      $$('.card', grid).forEach(function (card, i) {
        var g = D.guides[i];
        var okRegion = state.region === 'all' || (g.regions || []).indexOf(state.region) > -1;
        var okTheme = !state.theme || (g.themes || []).indexOf(state.theme) > -1;
        var show = okRegion && okTheme;
        card.classList.toggle('is-hidden', !show);
        if (show) shown++;
      });
      tabs.forEach(function (t) {
        t.setAttribute('aria-selected', String(t.getAttribute('data-region-tab') === state.region));
      });
      chips.forEach(function (c) {
        c.setAttribute('aria-pressed', String(c.getAttribute('data-theme-chip') === state.theme));
      });
      if (empty) empty.classList.toggle('is-visible', shown === 0);
      if (status) {
        var label = '';
        var r = D.regions.filter(function (x) { return x.id === state.region; })[0];
        var th = D.themes.filter(function (x) { return x.id === state.theme; })[0];
        if (state.region !== 'all' && r) label += ' · ' + r.label;
        if (th) label += ' · ' + th.label;
        status.innerHTML = '<span><strong>' + shown + '</strong>개의 가이드' + label + '</span>';
        var reset = $('.reset-btn', status.parentNode);
        if (reset) reset.style.display = (state.region === 'all' && !state.theme) ? 'none' : 'inline';
      }
    }

    tabs.forEach(function (t) {
      t.addEventListener('click', function () {
        state.region = t.getAttribute('data-region-tab');
        apply();
      });
    });
    chips.forEach(function (c) {
      c.addEventListener('click', function () {
        var v = c.getAttribute('data-theme-chip');
        state.theme = state.theme === v ? null : v;
        apply();
      });
    });
    var resetBtn = $('[data-filter-reset]');
    if (resetBtn) {
      resetBtn.addEventListener('click', function () {
        state.region = 'all'; state.theme = null; apply();
      });
    }
    apply();
  }

  /* ----------------------------------------------------------------- codes */
  var codeList = $('[data-code-list]');
  if (codeList && D.codes) {
    codeList.innerHTML = D.codes.map(function (c) {
      var aff = (D.affiliates && D.affiliates[c.affiliate]) || { name: c.brand, url: '#' };
      return '' +
        '<div class="code-row">' +
          '<div class="code-brand"><strong>' + c.brand + '</strong><span>' + c.category + '</span></div>' +
          '<p class="code-benefit">' + c.benefit + '</p>' +
          '<div class="code-value"><code>' + c.code + '</code>' +
            '<button class="btn btn--ghost btn--sm copy-btn" type="button" data-copy="' + c.code + '" aria-label="' + c.brand + ' 추천코드 복사">복사</button>' +
          '</div>' +
          '<div class="code-actions">' +
            '<a class="btn btn--primary btn--sm" href="' + aff.url + '" target="_blank" rel="noopener noreferrer sponsored">' + aff.name + ' 이동</a>' +
          '</div>' +
        '</div>';
    }).join('');
  }

  /* ------------------------------------------------------------- checklist */
  var checkRoot = $('[data-checklist]');
  if (checkRoot && D.checklist) {
    var KEY = 'tripbridge.checklist.v1';
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { saved = {}; }

    var total = 0;
    D.checklist.forEach(function (g) { total += g.items.length; });

    checkRoot.innerHTML = D.checklist.map(function (g) {
      var items = g.items.map(function (it) {
        var buy = it.buy
          ? '<a class="buy" href="' + ((D.affiliates && D.affiliates.coupang) ? D.affiliates.coupang.url : 'https://www.coupang.com/') + 'np/search?q=' + encodeURIComponent(it.buy) + '" target="_blank" rel="noopener noreferrer sponsored">쿠팡에서 보기</a>'
          : '';
        return '' +
          '<div class="check-item" data-item="' + g.id + '.' + it.id + '">' +
            '<input type="checkbox" id="ck-' + g.id + '-' + it.id + '" data-check="' + g.id + '.' + it.id + '"' + (saved[g.id + '.' + it.id] ? ' checked' : '') + '>' +
            '<label for="ck-' + g.id + '-' + it.id + '"><span>' + it.label + '</span>' +
              (it.hint ? '<span class="hint">' + it.hint + '</span>' : '') +
            '</label>' +
            buy +
          '</div>';
      }).join('');
      return '' +
        '<section class="check-group" id="check-' + g.id + '">' +
          '<div class="check-group__head"><h3>' + g.title + '</h3><span class="gcount" data-group-count="' + g.id + '">0 / ' + g.items.length + '</span></div>' +
          items +
        '</section>';
    }).join('');

    var countEl = $('[data-check-count]');
    var barEl = $('[data-check-bar]');
    var statusEl = $('[data-check-status]');

    function refresh() {
      var done = 0;
      $$('[data-check]', checkRoot).forEach(function (input) {
        var on = input.checked;
        var row = input.closest('.check-item');
        if (row) row.classList.toggle('is-done', on);
        if (on) done++;
      });
      D.checklist.forEach(function (g) {
        var gc = 0;
        g.items.forEach(function (it) { if (saved[g.id + '.' + it.id]) gc++; });
        var el = $('[data-group-count="' + g.id + '"]');
        if (el) el.textContent = gc + ' / ' + g.items.length;
      });
      if (countEl) countEl.textContent = done;
      if (barEl) {
        barEl.style.width = (total ? Math.round((done / total) * 100) : 0) + '%';
        var pb = barEl.closest('.progress');
        if (pb) pb.setAttribute('aria-valuenow', String(done));
      }
      if (statusEl) {
        if (done === 0) statusEl.textContent = '아직 아무것도 체크하지 않았습니다. 출국 전날부터 하나씩 지워 보세요.';
        else if (done === total) statusEl.textContent = total + '개 항목을 모두 확인했습니다. 이제 출국만 남았습니다.';
        else statusEl.textContent = '체크 상태는 이 브라우저에 자동 저장됩니다. 남은 항목 ' + (total - done) + '개.';
      }
    }

    checkRoot.addEventListener('change', function (e) {
      var input = e.target.closest ? e.target.closest('[data-check]') : null;
      if (!input) return;
      var key = input.getAttribute('data-check');
      if (input.checked) saved[key] = true; else delete saved[key];
      try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (err) {}
      refresh();
    });

    var resetCheck = $('[data-check-reset]');
    if (resetCheck) {
      resetCheck.addEventListener('click', function () {
        saved = {};
        try { localStorage.removeItem(KEY); } catch (err) {}
        $$('[data-check]', checkRoot).forEach(function (i) { i.checked = false; });
        refresh();
        announce('체크리스트를 초기화했습니다.');
      });
    }
    refresh();
  }

  /* ---------------------------------------------------------------- reveal */
  var reveals = $$('[data-reveal]');
  if (reveals.length && 'IntersectionObserver' in window) {
    reveals.forEach(function (el) { el.classList.add('reveal'); });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) {
          en.target.classList.add('is-in');
          io.unobserve(en.target);
        }
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    reveals.forEach(function (el) { io.observe(el); });
  }

  /* ------------------------------------------------------------------ year */
  $$('[data-year]').forEach(function (el) { el.textContent = new Date().getFullYear(); });
})();
