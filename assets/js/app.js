/* =============================================================================
   TripBridge — app.js
   메인 카드/필터, 준비물·출발점검 체크리스트(localStorage), 교차 탐색 필터, 공통 UI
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

  /* ------------------------------------------------------------------ live */
  var live = $('[data-live]');
  function announce(msg) { if (live) live.textContent = msg; }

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

  /* ------------------------------------------------------------- checklist */
  /* 준비물 페이지(data-checklist)와 출발 D-7 점검 페이지(data-tripcheck) 공용.
     서버가 렌더링한 체크박스를 그대로 쓰므로 JS가 없어도 항목은 보인다. */
  var checkRoot = $('[data-checklist]');
  if (checkRoot) {
    var tripWrap = checkRoot.closest ? checkRoot.closest('[data-tripcheck]') : null;
    var KEY = tripWrap ? 'tripbridge.tripcheck.v1' : 'tripbridge.checklist.v1';
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { saved = {}; }

    if (!tripWrap && D.checklist) {
      checkRoot.innerHTML = D.checklist.map(function (g) {
        var items = g.items.map(function (it) {
          return '' +
            '<div class="check-item" data-item="' + g.id + '.' + it.id + '">' +
              '<input type="checkbox" id="ck-' + g.id + '-' + it.id + '" data-check="' + g.id + '.' + it.id + '">' +
              '<label for="ck-' + g.id + '-' + it.id + '"><span>' + it.label + '</span>' +
                (it.hint ? '<span class="hint">' + it.hint + '</span>' : '') +
              '</label>' +
            '</div>';
        }).join('');
        return '' +
          '<section class="check-group" id="check-' + g.id + '">' +
            '<div class="check-group__head"><h3>' + g.title + '</h3><span class="gcount" data-group-count="' + g.id + '">0 / ' + g.items.length + '</span></div>' +
            items +
          '</section>';
      }).join('');
    }

    var inputs = $$('[data-check]', checkRoot);
    inputs.forEach(function (input) {
      input.checked = !!saved[input.getAttribute('data-check')];
    });

    var countEl = $('[data-check-count]');
    var barEl = $('[data-check-bar]');
    var statusEl = $('[data-check-status]');

    function visibleInputs() {
      return inputs.filter(function (input) {
        var row = input.closest('.check-item');
        var grp = input.closest('.check-group');
        return !(row && row.classList.contains('is-hidden')) && !(grp && grp.classList.contains('is-hidden'));
      });
    }

    function refresh() {
      var vis = visibleInputs();
      var done = 0;
      vis.forEach(function (input) {
        var row = input.closest('.check-item');
        if (row) row.classList.toggle('is-done', input.checked);
        if (input.checked) done++;
      });
      $$('.check-group', checkRoot).forEach(function (grp) {
        if (grp.classList.contains('is-hidden')) return;
        var gi = $$('[data-check]', grp).filter(function (i) {
          var row = i.closest('.check-item');
          return !(row && row.classList.contains('is-hidden'));
        });
        var gc = 0;
        gi.forEach(function (i) { if (i.checked) gc++; });
        var el = $('[data-group-count]', grp);
        if (el) el.textContent = gc + ' / ' + gi.length;
      });
      if (countEl) countEl.textContent = done;
      if (barEl) {
        barEl.style.width = (vis.length ? Math.round((done / vis.length) * 100) : 0) + '%';
        var pb = barEl.closest('.progress');
        if (pb) pb.setAttribute('aria-valuenow', String(done));
      }
      if (statusEl) {
        if (vis.length === 0) statusEl.textContent = '이 권역에 해당하는 항목이 없습니다. 다른 권역을 골라 보세요.';
        else if (done === 0) statusEl.textContent = '아직 아무것도 체크하지 않았습니다. 출발 전에 하나씩 지워 보세요.';
        else if (done === vis.length) statusEl.textContent = vis.length + '개 항목을 모두 확인했습니다. 이제 출발만 남았습니다.';
        else statusEl.textContent = '체크 상태는 이 브라우저에 자동 저장됩니다. 남은 항목 ' + (vis.length - done) + '개.';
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
        inputs.forEach(function (i) { i.checked = false; });
        refresh();
        announce('체크리스트를 초기화했습니다.');
      });
    }

    if (tripWrap) {
      /* 권역 필터 */
      var tcChips = $$('[data-tc-region]', tripWrap);
      var tcEmpty = $('[data-tc-empty]', tripWrap);

      function applyRegion(region) {
        tcChips.forEach(function (c) {
          c.setAttribute('aria-pressed', String(c.getAttribute('data-tc-region') === region));
        });
        $$('.check-item', checkRoot).forEach(function (item) {
          var regions = (item.getAttribute('data-regions') || 'all').split(/\s+/);
          var show = region === 'all' || regions.indexOf(region) > -1 || regions.indexOf('all') > -1;
          item.classList.toggle('is-hidden', !show);
        });
        $$('.check-group', checkRoot).forEach(function (grp) {
          var any = $$('.check-item', grp).some(function (i) { return !i.classList.contains('is-hidden'); });
          grp.classList.toggle('is-hidden', !any);
        });
        if (tcEmpty) tcEmpty.classList.toggle('is-visible', visibleInputs().length === 0);
        refresh();
      }

      tcChips.forEach(function (c) {
        c.addEventListener('click', function () { applyRegion(c.getAttribute('data-tc-region')); });
      });

      var initial = 'all';
      try { initial = new URLSearchParams(window.location.search).get('region') || 'all'; } catch (e) {}
      if (!tcChips.some(function (c) { return c.getAttribute('data-tc-region') === initial; })) initial = 'all';
      applyRegion(initial);

      /* 출발일 D-day 계산 */
      var dateInput = $('[data-tc-date]', tripWrap);
      var ddayEl = $('[data-tc-dday]', tripWrap);
      var DKEY = 'tripbridge.tripcheck.date.v1';

      function paintDday(val) {
        if (!ddayEl) return;
        if (!val) { ddayEl.textContent = '출발일을 넣으면 D-day를 계산해 드립니다.'; return; }
        var parts = val.split('-');
        if (parts.length !== 3) { ddayEl.textContent = '날짜를 다시 확인해 주세요.'; return; }
        var target = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
        var now = new Date();
        var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        var diff = Math.round((target - today) / 86400000);
        if (diff > 0) {
          ddayEl.textContent = '출발까지 D-' + diff + ' · ' + (diff <= 7
            ? '지금이 무료취소 마감·입국신고를 확인할 때입니다.'
            : 'D-7이 되면 이 점검표를 다시 열어 보세요.');
        } else if (diff === 0) {
          ddayEl.textContent = '오늘 출발(D-0)입니다. 여권·탑승권·바우처 오프라인 저장을 확인하세요.';
        } else {
          ddayEl.textContent = '출발일로부터 D+' + Math.abs(diff) + ' · 여행 중이 아니라면 날짜를 다시 넣어 보세요.';
        }
      }

      if (dateInput) {
        var savedDate = '';
        try { savedDate = localStorage.getItem(DKEY) || ''; } catch (e) {}
        if (savedDate) dateInput.value = savedDate;
        paintDday(dateInput.value);
        dateInput.addEventListener('change', function () {
          try {
            if (dateInput.value) localStorage.setItem(DKEY, dateInput.value);
            else localStorage.removeItem(DKEY);
          } catch (e) {}
          paintDday(dateInput.value);
        });
      }
    } else {
      refresh();
    }
  }

  /* ------------------------------------------------------------- cross find */
  var xf = $('[data-xfind]');
  if (xf) {
    var xBase = xf.getAttribute('data-x-base') || '';
    var xQ = $('[data-x-q]', xf);
    var xTabs = $$('[data-x-region]', xf);
    var xParents = $('[data-x-parents]', xf);
    var xKids = $('[data-x-kids]', xf);
    var xBudget = $('[data-x-budget]', xf);
    var xRows = $$('.xrow', xf);
    var xMore = $('[data-x-more]', xf);
    var xEmpty = $('[data-x-empty]', xf);
    var xStatus = $('[data-x-status]', xf);
    var xReset = $('[data-x-reset]', xf);
    var xCrossCheck = $('[data-x-cross="check"]', xf);
    var xCrossHub = $('[data-x-cross="hub"]', xf);
    var xCrossPrep = $('[data-x-cross="prep"]', xf);
    var xCrossCheckLabel = $('[data-x-cross-check-label]', xf);
    var xCrossHubTitle = $('[data-x-cross-hub-title]', xf);
    var xCrossPrepLabel = $('[data-x-cross-prep-label]', xf);

    var xState = {
      q: '', region: 'all', parents: false, kids: false,
      maxBudget: null, minBudget: null, expanded: false
    };

    try {
      var params = new URLSearchParams(window.location.search);
      if (params.get('q')) { xState.q = params.get('q'); if (xQ) xQ.value = xState.q; }
      if (params.get('region')) xState.region = params.get('region');
      if (params.get('parents') === '1' && xParents) xParents.checked = true;
      if (params.get('kids') === '1' && xKids) xKids.checked = true;
      var b = params.get('budget');
      if (b === '400plus') xState.minBudget = 400;
      else if (b && /^\d+$/.test(b)) {
        xState.maxBudget = Number(b);
        if (b === '200' && xBudget) xBudget.checked = true;
      }
    } catch (e) {}

    function xTabFor(region) {
      return xTabs.filter(function (t) { return t.getAttribute('data-x-region') === region; })[0];
    }

    function xApply() {
      var q = (xState.q || '').trim().toLowerCase();
      var active = !!(q || xState.region !== 'all' || xState.parents || xState.kids ||
        xState.maxBudget !== null || xState.minBudget !== null);
      var matched = 0;

      xRows.forEach(function (row) {
        var ok = true;
        if (xState.region !== 'all' && row.getAttribute('data-region') !== xState.region) ok = false;
        if (ok && xState.parents && row.getAttribute('data-parents') !== '1') ok = false;
        if (ok && xState.kids && row.getAttribute('data-kids') !== '1') ok = false;
        var budget = Number(row.getAttribute('data-budget') || 0);
        if (ok && xState.maxBudget !== null && budget > xState.maxBudget) ok = false;
        if (ok && xState.minBudget !== null && budget < xState.minBudget) ok = false;
        if (ok && q) {
          var titleEl = row.querySelector('.xrow__title');
          var hay = ((titleEl && titleEl.textContent) || '') + ' ' + (row.getAttribute('data-q') || '');
          if (hay.toLowerCase().indexOf(q) === -1) ok = false;
        }
        if (ok) {
          matched++;
          var hide = !active && !xState.expanded && matched > 6;
          row.classList.toggle('is-hidden', hide);
        } else {
          row.classList.add('is-hidden');
        }
      });

      xTabs.forEach(function (t) {
        t.setAttribute('aria-selected', String(t.getAttribute('data-x-region') === xState.region));
      });

      if (xEmpty) xEmpty.classList.toggle('is-visible', matched === 0);

      var tab = xTabFor(xState.region) || xTabs[0];
      var label = tab ? tab.getAttribute('data-label') : '전체';
      var hub = tab ? tab.getAttribute('data-hub') : 'destinations/';
      var bits = [];
      if (xState.region !== 'all') bits.push(label);
      if (xState.parents) bits.push('부모님 동반');
      if (xState.kids) bits.push('아이 동반');
      if (xState.maxBudget !== null) bits.push(xState.maxBudget + '만 원 이하');
      if (xState.minBudget !== null) bits.push(xState.minBudget + '만 원 이상');
      if (q) bits.push('"' + xState.q.trim() + '"');
      if (xStatus) {
        xStatus.innerHTML = '<span><strong>' + matched + '</strong>편 코스' +
          (bits.length ? ' · ' + bits.join(' · ') : ' · 조건 없음' + (xState.expanded ? '' : ' · 최신 6편')) + '</span>';
      }
      if (xReset) xReset.hidden = !active;
      if (xMore) {
        xMore.hidden = active;
        xMore.textContent = xState.expanded ? '접어 두기' : (xRows.length + '편 모두 보기');
      }
      if (xCrossCheck) {
        xCrossCheck.setAttribute('href', xBase + 'trip-check/' + (xState.region === 'all' ? '' : '?region=' + xState.region));
      }
      if (xCrossCheckLabel) {
        xCrossCheckLabel.textContent = xState.region === 'all' ? '전체 권역 체크리스트' : label + ' 일정에 맞춘 점검 항목';
      }
      if (xCrossHub) xCrossHub.setAttribute('href', xBase + hub);
      if (xCrossHubTitle) {
        xCrossHubTitle.textContent = xState.region === 'all' ? '4개 권역 · 도시 클러스터' : label + ' 허브로 보기';
      }
      if (xCrossPrepLabel) {
        xCrossPrepLabel.textContent = xState.region === 'domestic' ? '국내 포함 공통 체크 27개' : '출국 전날 체크 27개';
      }
    }

    if (xQ) {
      xQ.addEventListener('input', function () { xState.q = xQ.value; xApply(); });
    }
    xTabs.forEach(function (t) {
      t.addEventListener('click', function () {
        xState.region = t.getAttribute('data-x-region');
        xApply();
      });
    });
    if (xParents) {
      xParents.addEventListener('change', function () { xState.parents = xParents.checked; xApply(); });
    }
    if (xKids) {
      xKids.addEventListener('change', function () { xState.kids = xKids.checked; xApply(); });
    }
    if (xBudget) {
      xBudget.addEventListener('change', function () {
        if (xBudget.checked) {
          xState.maxBudget = 200;
          xState.minBudget = null;
        } else if (xState.maxBudget === 200) {
          xState.maxBudget = null;
        }
        xApply();
      });
    }
    if (xMore) {
      xMore.addEventListener('click', function () { xState.expanded = !xState.expanded; xApply(); });
    }
    if (xReset) {
      xReset.addEventListener('click', function () {
        xState.q = ''; xState.region = 'all'; xState.parents = false; xState.kids = false;
        xState.maxBudget = null; xState.minBudget = null; xState.expanded = false;
        if (xQ) xQ.value = '';
        if (xParents) xParents.checked = false;
        if (xKids) xKids.checked = false;
        if (xBudget) xBudget.checked = false;
        xApply();
        try {
          if (window.location.search) history.replaceState(null, '', window.location.pathname + window.location.hash);
        } catch (e) {}
        announce('교차 탐색 조건을 초기화했습니다.');
      });
    }
    xApply();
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
