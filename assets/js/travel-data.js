/* TripBridge — 여행 데이터 도구 (캠핑장 필터 · 관광지 혼잡도 예측 · 휴게소 필터)
   데이터 스냅샷: ../data/travel_live/*.json (scripts/fetch_travel_data.py가 생성) */
(function () {
  'use strict';

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  var toastTimer = null;
  function toast(msg) {
    var el = $('.tv-toast');
    if (!el) {
      el = document.createElement('div');
      el.className = 'tv-toast';
      el.setAttribute('role', 'status');
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('is-on'); }, 2200);
  }

  function copyText(text, okMsg) {
    function done() { toast(okMsg || '복사했습니다'); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallback(); });
    } else { fallback(); }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); done(); } catch (e) { toast('복사가 막혀 있습니다'); }
      document.body.removeChild(ta);
    }
  }

  function shareText(text) {
    if (navigator.share) {
      navigator.share({ title: '트립브릿지', text: text, url: 'https://tripbridge.kr/camping/' }).catch(function () {});
    } else {
      copyText(text, '공유 문구를 복사했습니다');
    }
  }

  function safeUrl(u) {
    return /^https?:\/\//i.test(u || '') ? u : '';
  }

  function ymdLabel(ymd) {
    if (!ymd || ymd.length !== 8) return ymd || '';
    return ymd.slice(4, 6) + '.' + ymd.slice(6, 8);
  }
  function ymdFull(ymd) {
    if (!ymd || ymd.length !== 8) return ymd || '';
    return ymd.slice(0, 4) + '.' + ymd.slice(4, 6) + '.' + ymd.slice(6, 8);
  }
  function lod(ymd) {
    if (!ymd || ymd.length !== 8) return null;
    var y = +ymd.slice(0, 4), m = +ymd.slice(4, 6), d = +ymd.slice(6, 8);
    return new Date(Date.UTC(y, m - 1, d));
  }
  function dow(ymd) {
    var w = ['일', '월', '화', '수', '목', '금', '토'];
    var dt = lod(ymd);
    return dt ? w[dt.getUTCDay()] : '';
  }

  // ---------------------------------------------------------------- camping
  function initCamping() {
    var root = $('[data-camping]');
    if (!root) return;
    var src = root.getAttribute('data-src');
    var listEl = $('[data-c-list]', root);
    var statusEl = $('[data-c-status]', root);
    var moreBtn = $('[data-c-more]', root);
    var emptyEl = $('[data-c-empty]', root);
    var sidoSel = $('[data-c-sido]', root);
    var qInput = $('[data-c-q]', root);
    var resetBtn = $('[data-c-reset]', root);
    var copyBtn = $('[data-copy-url]');
    var typeChips = $$('[data-c-type]', root);
    var facChips = $$('[data-c-fac]', root);
    var liveChip = $('[data-c-live]', root);
    var PAGE = 24;
    var data = null, idx = null, rows = [], page = 1, shown = [];

    var FAC = {
      '화장실': function (r, h) { return r.toilet > 0 || h('화장실'); },
      '샤워실': function (r, h) { return r.swrm > 0 || h('샤워실'); },
      '개수대': function (r, h) { return r.wtrpl > 0 || h('개수대'); },
      '전기': function (r, h) { return h('전기'); },
      '온수': function (r, h) { return h('온수'); },
      '물놀이장': function (r, h) { return h('물놀이장'); },
      '놀이터': function (r, h) { return h('놀이터'); },
      '트램펄린': function (r, h) { return h('트램펄린'); },
      '운동시설': function (r, h) { return h('운동시설'); },
      '장작판매': function (r, h) { return h('장작'); },
      '무선인터넷': function (r, h) { return h('무선인터넷'); },
      '마트·편의점': function (r, h) { return h('마트') || h('편의점'); },
      '반려동물': function (r) { return String(r.animal || '').indexOf('가능') === 0; }
    };

    function typeOf(sel) { return sel || 'all'; }
    function state() {
      var tc = typeChips.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; })[0];
      return {
        sido: sidoSel.value, q: (qInput.value || '').trim().toLowerCase(),
        type: tc ? tc.getAttribute('data-c-type') : 'all',
        facs: facChips.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; }).map(function (b) { return b.getAttribute('data-c-fac'); }),
        live: liveChip ? liveChip.getAttribute('aria-pressed') === 'true' : true
      };
    }
    function isDefault(st) {
      return st.sido === 'all' && !st.q && st.type === 'all' && !st.facs.length && st.live;
    }
    function apply() {
      var st = state();
      var matched = rows.filter(function (r) {
        if (st.sido !== 'all' && r.sido !== st.sido) return false;
        if (st.live && r.status && r.status !== '운영') return false;
        if (st.type !== 'all' && String(r.types).indexOf(st.type) === -1) return false;
        if (st.q) {
          var hay = (r.name + ' ' + r.addr + ' ' + r.sido + ' ' + r.sggu).toLowerCase();
          if (hay.indexOf(st.q) === -1) return false;
        }
        if (st.facs.length) {
          var has = function (t) { return String(r.sbrs || '').indexOf(t) !== -1; };
          for (var i = 0; i < st.facs.length; i++) {
            var fn = FAC[st.facs[i]];
            if (fn && !fn(r, has)) return false;
          }
        }
        return true;
      });
      matched.sort(function (a, b) {
        return (a.sido + a.sggu).localeCompare(b.sido + b.sggu, 'ko') || a.name.localeCompare(b.name, 'ko');
      });
      shown = matched; page = 1;
      listEl.innerHTML = '';
      renderStatus(matched.length, st);
      renderMore(true);
      if (resetBtn) resetBtn.hidden = isDefault(st);
    }
    function renderStatus(n, st) {
      var parts = [];
      if (st.sido !== 'all') parts.push(st.sido);
      if (st.type !== 'all') parts.push(st.type);
      if (st.facs.length) parts.push(st.facs.join('·'));
      if (st.q) parts.push('"' + st.q + '"');
      statusEl.innerHTML = '<b>' + n.toLocaleString() + '곳</b> 캠핑장 · ' + (parts.length ? esc(parts.join(' / ')) : '전국 전체 (운영 중)');
      emptyEl.classList.toggle('is-visible', n === 0);
    }
    function facBadges(r) {
      var out = [];
      var tokens = String(r.sbrs || '').split(',').map(function (s) { return s.trim(); }).filter(Boolean);
      var has = function (t) { return tokens.indexOf(t) !== -1 || String(r.sbrs).indexOf(t) !== -1; };
      if (r.toilet > 0 || has('화장실')) out.push('화장실' + (r.toilet > 0 ? ' ' + r.toilet : ''));
      if (r.swrm > 0 || has('샤워실')) out.push('샤워실' + (r.swrm > 0 ? ' ' + r.swrm : ''));
      if (r.wtrpl > 0 || has('개수대')) out.push('개수대' + (r.wtrpl > 0 ? ' ' + r.wtrpl : ''));
      ['전기', '온수', '무선인터넷', '물놀이장', '놀이터', '트램펄린', '운동시설', '장작판매', '마트.편의점'].forEach(function (t) {
        if (has(t)) out.push(t.replace('.', '·'));
      });
      if (r.brazier) out.push('화로대 ' + r.brazier);
      if (String(r.animal || '').indexOf('가능') === 0) out.push('반려동물 ' + r.animal);
      if (r.theme) out.push(r.theme);
      if (r.glampInner) out.push('글램핑 ' + r.glampInner);
      if (r.caravInner) out.push('카라반 ' + r.caravInner);
      return out.slice(0, 14).map(function (t) { return '<span class="tv-fac tv-fac--on">' + esc(t) + '</span>'; }).join('');
    }
    function cardHtml(r) {
      var types = String(r.types || '').split(',').filter(Boolean).map(function (t) { return '<span class="tv-badge tv-badge--type">' + esc(t) + '</span>'; }).join('');
      var off = r.status && r.status !== '운영' ? '<span class="tv-badge tv-badge--off">' + esc(r.status) + '</span>' : '';
      var img = safeUrl(r.img) ? '<img class="tv-card__thumb" loading="lazy" src="' + esc(r.img) + '" alt="' + esc(r.name) + ' 캠핑장 사진" width="96" height="72" onerror="this.style.display=\'none\'">' : '';
      var meta = [];
      if (r.sido || r.sggu) meta.push('<span>' + esc([r.sido, r.sggu].filter(Boolean).join(' ')) + '</span>');
      if (r.addr) meta.push('<span>' + esc(r.addr) + '</span>');
      if (r.tel) meta.push('<span>☎ ' + esc(r.tel) + '</span>');
      if (r.lct) meta.push('<span>' + esc(r.lct) + '</span>');
      var actions = [];
      var home = safeUrl(r.homepage);
      if (home) actions.push('<a class="tv-link" href="' + esc(home) + '" target="_blank" rel="noopener noreferrer">홈페이지</a>');
      var resve = safeUrl(r.resveUrl);
      if (resve) actions.push('<a class="tv-link" href="' + esc(resve) + '" target="_blank" rel="noopener noreferrer">예약' + (r.resveCl ? ' (' + esc(r.resveCl) + ')' : '') + '</a>');
      actions.push('<button class="tv-btn" type="button" data-c-share="' + esc(r._i) + '">공유</button>');
      return '<li class="tv-card">' +
        '<div class="tv-card__head"><span class="tv-card__name">' + esc(r.name) + '</span>' + types + off + '</div>' +
        '<div class="tv-card__body">' + img + '<div class="tv-card__main">' +
        '<div class="tv-meta">' + meta.join('') + '</div>' +
        '<div class="tv-facs">' + facBadges(r) + '</div>' +
        '<div class="tv-actions">' + actions.join('') + '</div>' +
        '</div></div></li>';
    }
    function renderMore(first) {
      if (first) listEl.innerHTML = '';
      var slice = shown.slice((page - 1) * PAGE, page * PAGE);
      var html = slice.map(cardHtml).join('');
      listEl.insertAdjacentHTML('beforeend', html);
      moreBtn.hidden = shown.length <= page * PAGE;
      moreBtn.textContent = '더 보기 (' + shown.length.toLocaleString() + '곳 중 ' + Math.min(page * PAGE, shown.length).toLocaleString() + '곳)';
    }
    function rowFromItem(arr) {
      var o = { _i: arr[idx.id] };
      Object.keys(idx).forEach(function (k) { o[k] = arr[idx[k]]; });
      return o;
    }

    var loadPromise = null;
    function load() {
      if (!loadPromise) {
        statusEl.textContent = '캠핑장 데이터를 불러오는 중…';
        loadPromise = fetch(src).then(function (r) { return r.json(); }).then(function (json) {
          data = json;
          idx = {};
          json.fields.forEach(function (f, i) { idx[f] = i; });
          rows = json.items.map(rowFromItem);
          var sidos = {};
          rows.forEach(function (r) { sidos[r.sido] = (sidos[r.sido] || 0) + 1; });
          Object.keys(sidos).sort().forEach(function (s) {
            var opt = document.createElement('option');
            opt.value = s; opt.textContent = s + ' (' + sidos[s].toLocaleString() + ')';
            sidoSel.appendChild(opt);
          });
          apply();
        }).catch(function () {
          statusEl.textContent = '데이터를 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.';
        });
      }
      return loadPromise;
    }

    sidoSel.addEventListener('change', function () { load().then(apply); });
    qInput.addEventListener('input', function () {
      clearTimeout(qInput._t);
      qInput._t = setTimeout(function () { load().then(apply); }, 200);
    });
    function toggleChipGroup(list) {
      list.forEach(function (b) {
        b.addEventListener('click', function () {
          if (b.getAttribute('data-c-type') !== undefined) {
            typeChips.forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
          } else if (b === liveChip) {
            b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') === 'true' ? 'false' : 'true');
          } else {
            b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') === 'true' ? 'false' : 'true');
          }
          load().then(apply);
        });
      });
    }
    toggleChipGroup(typeChips); toggleChipGroup(facChips);
    if (liveChip) toggleChipGroup([liveChip]);
    moreBtn.addEventListener('click', function () { page += 1; renderMore(false); });
    if (resetBtn) resetBtn.addEventListener('click', function () {
      sidoSel.value = 'all'; qInput.value = '';
      typeChips.forEach(function (x) { x.setAttribute('aria-pressed', x.getAttribute('data-c-type') === 'all' ? 'true' : 'false'); });
      facChips.forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
      if (liveChip) liveChip.setAttribute('aria-pressed', 'true');
      load().then(apply);
    });
    listEl.addEventListener('click', function (ev) {
      var b = ev.target.closest ? ev.target.closest('[data-c-share]') : null;
      if (!b) return;
      var r = rows.filter(function (x) { return String(x._i) === b.getAttribute('data-c-share'); })[0];
      if (!r) return;
      var text = r.name + ' (' + [r.sido, r.sggu].filter(Boolean).join(' ') + ') · ' + (r.types || '캠핑장') + (r.tel ? ' · ' + r.tel : '') + ' — 트립브릿지 캠핑장 가이드 https://tripbridge.kr/camping/';
      shareText(text);
    });
    if (copyBtn) copyBtn.addEventListener('click', function () {
      copyText(location.href, '현재 조건 링크를 복사했습니다');
    });

    // Initial render is already server-side (first 24). Load JSON right away for interaction.
    if ('requestIdleCallback' in window) requestIdleCallback(load); else setTimeout(load, 300);
  }

  // ------------------------------------------------------------ crowd
  function initCrowd() {
    var root = $('[data-crowd]');
    if (!root) return;
    var src = root.getAttribute('data-src');
    var listEl = $('[data-w-list]', root);
    var statusEl = $('[data-w-status]', root);
    var moreBtn = $('[data-w-more]', root);
    var emptyEl = $('[data-w-empty]', root);
    var dateSel = $('[data-w-date]', root);
    var sidoSel = $('[data-w-sido]', root);
    var qInput = $('[data-w-q]', root);
    var resetBtn = $('[data-w-reset]', root);
    var gradeChips = $$('[data-w-grade]', root);
    var PAGE = 30;
    var dates = [], rows = [], shown = [], page = 1, loaded = false;

    function grade(rate) { return rate <= 30 ? 'low' : (rate <= 70 ? 'mid' : 'high'); }
    function gradeLabel(g) { return g === 'low' ? '여유' : (g === 'mid' ? '보통' : '혼잡'); }
    function state() {
      var gc = gradeChips.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; })[0];
      return { date: dateSel.value, sido: sidoSel.value, q: (qInput.value || '').trim().toLowerCase(), grade: gc ? gc.getAttribute('data-w-grade') : 'all' };
    }
    function rateAt(r, di) { var v = r.rates[di]; return v === '' || v == null ? null : +v; }
    function apply() {
      var st = state();
      var di = Math.max(0, dates.indexOf(st.date));
      var matched = rows.filter(function (r) {
        if (st.sido !== 'all' && r.sido !== st.sido) return false;
        if (st.q && (r.name + ' ' + r.sido + ' ' + r.sggu).toLowerCase().indexOf(st.q) === -1) return false;
        var v = rateAt(r, di);
        if (st.grade !== 'all') {
          if (v == null) return false;
          if (grade(v) !== st.grade) return false;
        }
        return true;
      });
      matched.sort(function (a, b) {
        var av = rateAt(a, di), bv = rateAt(b, di);
        if (av == null) av = 999; if (bv == null) bv = 999;
        return av - bv || a.name.localeCompare(b.name, 'ko');
      });
      shown = matched; page = 1;
      var gname = { all: '전체 등급', low: '여유(30 이하)', mid: '보통(31~70)', high: '혼잡(71+)' }[st.grade];
      statusEl.innerHTML = '<b>' + matched.length.toLocaleString() + '곳</b> · ' + esc(ymdFull(st.date)) + ' (' + dow(st.date) + ') 기준 · ' + esc(gname) + (st.sido !== 'all' ? ' · ' + esc(st.sido) : '');
      emptyEl.classList.toggle('is-visible', matched.length === 0);
      root._di = di;
      render(true);
      if (resetBtn) resetBtn.hidden = (st.sido === 'all' && !st.q && st.grade === 'all');
    }
    function cardHtml(r) {
      var di = root._di;
      var cur = rateAt(r, di);
      var badge = cur == null ? '' : '<span class="tv-badge tv-badge--' + grade(cur) + '">' + esc(ymdLabel(rates0(r, di))) + ' ' + cur + ' · ' + gradeLabel(grade(cur)) + '</span>';
      var best = null;
      r.rates.forEach(function (v, i) { if (v === '' || v == null) return; var n = +v; if (!best || n < best.v) best = { i: i, v: n }; });
      var bestHtml = best ? '<span>30일 중 가장 한산: <b>' + esc(ymdFull(dates[best.i])) + ' (' + dow(dates[best.i]) + ')</b> 집중률 ' + best.v + '</span>' : '';
      var strip = '';
      for (var k = di; k < Math.min(di + 7, dates.length); k++) {
        var v = rateAt(r, k);
        if (v == null) continue;
        var cls = 'tv-rate tv-rate--' + grade(v) + (best && best.i === k ? ' tv-rate--best' : '');
        strip += '<div class="' + cls + '"><span>' + esc(ymdLabel(dates[k])) + ' ' + dow(dates[k]) + '</span><b>' + v + '</b></div>';
      }
      return '<li class="tv-card">' +
        '<div class="tv-card__head"><span class="tv-card__name">' + esc(r.name) + '</span>' + badge + '</div>' +
        '<div class="tv-meta"><span>' + esc([r.sido, r.sggu].filter(Boolean).join(' ')) + '</span>' + bestHtml + '</div>' +
        (strip ? '<div class="tv-rates" aria-label="선택일부터 7일 예측">' + strip + '</div>' : '') +
        '</li>';
    }
    function rates0(r, di) { return dates[di]; }
    function render(first) {
      if (first) listEl.innerHTML = '';
      var slice = shown.slice((page - 1) * PAGE, page * PAGE);
      listEl.insertAdjacentHTML('beforeend', slice.map(cardHtml).join(''));
      moreBtn.hidden = shown.length <= page * PAGE;
      moreBtn.textContent = '더 보기 (' + shown.length.toLocaleString() + '곳 중 ' + Math.min(page * PAGE, shown.length).toLocaleString() + '곳)';
    }
    function load() {
      if (loaded) return Promise.resolve();
      statusEl.textContent = '혼잡도 예측 데이터를 불러오는 중…';
      return fetch(src).then(function (r) { return r.json(); }).then(function (json) {
        dates = json.dates; loaded = true;
        rows = json.items.map(function (a, i) {
          return { _i: i, name: a[0], sido: a[1], sggu: a[2], rates: String(a[3]).split(',') };
        });
        var sidos = {};
        rows.forEach(function (r) { sidos[r.sido] = (sidos[r.sido] || 0) + 1; });
        Object.keys(sidos).sort().forEach(function (s) {
          var opt = document.createElement('option');
          opt.value = s; opt.textContent = s + ' (' + sidos[s].toLocaleString() + ')';
          sidoSel.appendChild(opt);
        });
        // date option labels
        Array.prototype.forEach.call(dateSel.options, function (o) {
          o.textContent = ymdFull(o.value) + ' (' + dow(o.value) + ')';
        });
        apply();
      }).catch(function () { statusEl.textContent = '데이터를 불러오지 못했습니다. 잠시 뒤 새로고침해 주세요.'; });
    }
    dateSel.addEventListener('change', function () { load().then(apply); });
    sidoSel.addEventListener('change', function () { load().then(apply); });
    qInput.addEventListener('input', function () { clearTimeout(qInput._t); qInput._t = setTimeout(function () { load().then(apply); }, 200); });
    gradeChips.forEach(function (b) {
      b.addEventListener('click', function () {
        gradeChips.forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        load().then(apply);
      });
    });
    moreBtn.addEventListener('click', function () { page += 1; render(false); });
    if (resetBtn) resetBtn.addEventListener('click', function () {
      sidoSel.value = 'all'; qInput.value = '';
      gradeChips.forEach(function (x) { x.setAttribute('aria-pressed', x.getAttribute('data-w-grade') === 'all' ? 'true' : 'false'); });
      dateSel.selectedIndex = +(dateSel.getAttribute('data-default-index') || 0);
      load().then(apply);
    });
    if ('requestIdleCallback' in window) requestIdleCallback(load); else setTimeout(load, 300);
  }

  // ------------------------------------------------------------ rest areas
  function initRest() {
    var root = $('[data-rest]');
    if (!root) return;
    var rows = $$('[data-r]', root);
    var routeSel = $('[data-r-route]', root);
    var dirSel = $('[data-r-dir]', root);
    var kindSel = $('[data-r-kind]', root);
    var qInput = $('[data-r-q]', root);
    var statusEl = $('[data-r-status]', root);
    var emptyEl = $('[data-r-empty]', root);
    var facChips = $$('[data-r-fac]', root);
    var resetBtn = $('[data-r-reset]', root);

    function apply() {
      var route = routeSel.value, dir = dirSel.value, kind = kindSel.value;
      var q = (qInput.value || '').trim().toLowerCase();
      var facs = facChips.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; }).map(function (b) { return b.getAttribute('data-r-fac'); });
      var n = 0;
      rows.forEach(function (tr) {
        var ok = true;
        if (route !== 'all' && tr.getAttribute('data-route') !== route) ok = false;
        if (ok && dir !== 'all' && tr.getAttribute('data-dir') !== dir) ok = false;
        if (ok && kind !== 'all' && tr.getAttribute('data-kind') !== kind) ok = false;
        if (ok && q && tr.getAttribute('data-q').indexOf(q) === -1) ok = false;
        if (ok && facs.length) {
          var f = tr.getAttribute('data-fac');
          for (var i = 0; i < facs.length; i++) { if (f.indexOf(facs[i]) === -1) { ok = false; break; } }
        }
        tr.hidden = !ok;
        if (ok) n++;
      });
      statusEl.innerHTML = '<b>' + n.toLocaleString() + '곳</b> 휴게소' + (route !== 'all' ? ' · ' + esc(route) : '') + (dir !== 'all' ? ' · ' + esc(dir) + '방향' : '') + (facs.length ? ' · ' + esc(facs.join('·')) : '');
      emptyEl.classList.toggle('is-visible', n === 0);
      resetBtn.hidden = (route === 'all' && dir === 'all' && kind === 'all' && !q && !facs.length);
    }
    routeSel.addEventListener('change', apply);
    dirSel.addEventListener('change', apply);
    kindSel.addEventListener('change', apply);
    qInput.addEventListener('input', apply);
    facChips.forEach(function (b) {
      b.addEventListener('click', function () {
        b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') === 'true' ? 'false' : 'true');
        apply();
      });
    });
    resetBtn.addEventListener('click', function () {
      routeSel.value = 'all'; dirSel.value = 'all'; kindSel.value = 'all'; qInput.value = '';
      facChips.forEach(function (b) { b.setAttribute('aria-pressed', 'false'); });
      apply();
    });
    apply();
  }

  document.addEventListener('DOMContentLoaded', function () {
    var page = document.body.getAttribute('data-page');
    if (page === 'camping') initCamping();
    else if (page === 'crowdforecast') initCrowd();
    else if (page === 'restareas') initRest();
  });
})();
