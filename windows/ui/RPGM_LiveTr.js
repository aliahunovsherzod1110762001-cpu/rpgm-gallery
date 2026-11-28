// ---- RPGM_LiveTr: live (MTool-style) translation. Appended after translate-core.js. ----
/*:
 * @plugindesc Живой перевод (Lo Pro RPGM Translator). Нужна открытая программа Lo Pro RPGM Translator.
 * @target MZ
 * @author Lo Pro RPGM Translator
 *
 * @param port
 * @param game
 * @param src
 */
(function () {
  'use strict';
  if (typeof Window_Message === 'undefined' || typeof TR === 'undefined') return;
  var P = {};
  try { P = PluginManager.parameters('RPGM_LiveTr') || {}; } catch (e) {}
  var URL = 'http://127.0.0.1:' + (P.port || '47613');
  var GAME = String(P.game || ''), SRC = String(P.src || 'ja');
  var OPT = { src: SRC, dialog: true, database: true, system: true };

  var cache = {}, inflight = {}, offline = false, fails = 0;

  function post(texts, cb) {
    try {
      var x = new XMLHttpRequest();
      x.open('POST', URL + '/tr');
      x.timeout = 25000;
      x.setRequestHeader('Content-Type', 'text/plain');
      x.onload = function () {
        var r = null;
        try { r = JSON.parse(x.responseText).results; } catch (e) {}
        cb(x.status === 200 ? r : null);
      };
      x.onerror = x.ontimeout = function () { cb(null); };
      x.send(JSON.stringify({ game: GAME, texts: texts }));
    } catch (e) { cb(null); }
  }

  /** Make sure keys are in the cache; cb() when done (or failed). */
  function need(keys, cb0) {
    var fired = false, cb = function () { if (!fired) { fired = true; cb0(); } };
    var miss = keys.filter(function (k) { return !(k in cache) && !inflight[k]; });
    var wait = keys.filter(function (k) { return !(k in cache); });
    if (!wait.length || offline) { cb(); return; }
    var done = function () { if (keys.every(function (k) { return k in cache; })) cb(); };
    miss.forEach(function (k) { inflight[k] = [done]; });
    keys.forEach(function (k) { if (inflight[k] && miss.indexOf(k) < 0) inflight[k].push(done); });
    if (!miss.length) return;
    post(miss, function (res) {
      if (!res) { fails++; if (fails >= 2) offline = true; }
      else fails = 0;
      miss.forEach(function (k, i) {
        cache[k] = res && typeof res[i] === 'string' ? res[i] : null;
        var cbs = inflight[k] || []; delete inflight[k];
        cbs.forEach(function (f) { f(); });
      });
    });
  }

  // ---------- one string (keeps codes): template first, pieces as a fallback ----------
  function keysFor(s) {
    if (typeof s !== 'string' || !s || !TR.hasSource(s, SRC)) return [];
    var tp = TR.template(s);
    if (!TR.hasSource(tp.core, SRC)) return [];
    var t = cache[tp.core];
    if (!tp.noTpl && (t === undefined || (typeof t === 'string' && TR.validTpl(t, tp.codes.length)))) return [tp.core];
    return [tp.core].concat(pieces(s));
  }
  function pieces(s) {
    return TR.split(s).filter(function (p) { return !p.code && TR.hasSource(p.s, SRC); }).map(function (p) { return p.s.trim(); });
  }
  function clean(t) { return String(t).replace(/\s*\n\s*/g, ' ').trim(); }
  function tr(s) {
    if (typeof s !== 'string' || !s || !TR.hasSource(s, SRC)) return s;
    var tp = TR.template(s), t = cache[tp.core];
    if (!tp.noTpl && typeof t === 'string' && t.trim() && TR.validTpl(t, tp.codes.length)) {
      return tp.pre + clean(t).replace(/\{(\d+)\}/g, function (_, i) { return tp.codes[+i]; }) + tp.suf;
    }
    return TR.split(s).map(function (p) {
      if (p.code || !TR.hasSource(p.s, SRC)) return p.s;
      var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(p.s), v = cache[m[2]];
      return typeof v === 'string' && v.trim() ? m[1] + clean(v) + m[3] : p.s;
    }).join('');
  }
  /** Keys for a string, including fallback pieces once the template answer is known to be bad. */
  function allKeys(list) {
    var out = [];
    list.forEach(function (s) { keysFor(s).forEach(function (k) { if (out.indexOf(k) < 0) out.push(k); }); });
    return out;
  }

  // ---------- messages ----------
  function joinLines(lines) {
    var cjk = lines.some(function (l) { return /[぀-ヿ㐀-鿿가-힯]/.test(l); });
    return lines.join(cjk ? '' : ' ');
  }
  function msgParts() {
    var m = $gameMessage, parts = [];
    if (m._texts && m._texts.length) parts.push(joinLines(m._texts));
    (m._choices || []).forEach(function (c) { parts.push(c); });
    if (m._speakerName) parts.push(m._speakerName);
    return parts;
  }

  var _clear = Game_Message.prototype.clear;
  Game_Message.prototype.clear = function () {
    _clear.apply(this, arguments);
    this._rtState = 0; this._rtSince = 0; this._rpgmOrigText = undefined;
  };

  /** 0 = not asked, 1 = waiting, 2 = ready (translated or given up). */
  function prepare() {
    var m = $gameMessage;
    if (m._rtState === 2) return true;
    if (offline) { m._rtState = 2; return true; }
    var keys = allKeys(msgParts());
    if (!keys.length || keys.every(function (k) { return k in cache; })) {
      // template answers may have revealed that pieces are needed
      var more = allKeys(msgParts()).filter(function (k) { return !(k in cache); });
      if (!more.length) { apply(); m._rtState = 2; return true; }
      keys = more;
    }
    if (m._rtState !== 1) { m._rtState = 1; m._rtSince = Date.now(); }
    if (Date.now() - m._rtSince > 9000) { m._rtState = 2; return true; } // never block the game for long
    need(keys, function () {});
    return false;
  }

  function apply() {
    var m = $gameMessage;
    if (m._texts && m._texts.length) {
      if (m._rpgmOrigText === undefined) m._rpgmOrigText = m._texts.join('\n');   // the voice-over files are named by the original text
      var joined = joinLines(m._texts), t = tr(joined);
      if (t !== joined) {
        if (/<WordWrap>/i.test(joined)) m._texts = [t];
        else m._texts = TR.wrap(t, m._faceName ? 44 : 54);
      }
    }
    if (m._choices && m._choices.length) m._choices = m._choices.map(tr);
    if (m._speakerName) m._speakerName = tr(m._speakerName);
  }

  // Hold the message loop (like loading a face image) until its translation is ready.
  // Returning false from canStart instead would make the engine show the choices first.
  var _updLoading = Window_Message.prototype.updateLoading;
  Window_Message.prototype.updateLoading = function () {
    if (_updLoading.apply(this, arguments)) return true;
    if (this._textState || !$gameMessage.hasText() || $gameMessage.scrollMode()) return false;
    try { return !prepare(); } catch (e) { $gameMessage._rtState = 2; return false; }
  };
  if (typeof Window_ScrollText !== 'undefined') {
    var _scrollStart = Window_ScrollText.prototype.startMessage;
    Window_ScrollText.prototype.startMessage = function () {
      try {
        var m = $gameMessage, joined = joinLines(m._texts || []);
        if (TR.hasSource(joined, SRC)) {
          var t = tr(joined);
          if (t !== joined) m._texts = TR.wrap(t, 60); else need(allKeys([joined]), function () {});
        }
      } catch (e) {}
      return _scrollStart.apply(this, arguments);
    };
  }

  // choices shown without a message (startInput) are handled here
  if (typeof Window_ChoiceList !== 'undefined') {
    var _choiceStart = Window_ChoiceList.prototype.start;
    Window_ChoiceList.prototype.start = function () {
      try {
        var m = $gameMessage;
        if (m._rtState !== 2 && m._choices && m._choices.length) {
          var ks = allKeys(m._choices);
          if (ks.every(function (k) { return k in cache; })) m._choices = m._choices.map(tr);
          else need(ks, function () {});
        }
      } catch (e) {}
      return _choiceStart.apply(this, arguments);
    };
  }

  // ---------- database & menus: translated in memory at start ----------
  var DB = { 'data/Actors.json': '$dataActors', 'data/Classes.json': '$dataClasses', 'data/Skills.json': '$dataSkills',
    'data/Items.json': '$dataItems', 'data/Weapons.json': '$dataWeapons', 'data/Armors.json': '$dataArmors',
    'data/Enemies.json': '$dataEnemies', 'data/States.json': '$dataStates', 'data/System.json': '$dataSystem' };
  var dbDone = false;
  function translateDatabase() {
    if (dbDone || offline) return; dbDone = true;
    var files = {};
    Object.keys(DB).forEach(function (p) { if (window[DB[p]]) files[p] = window[DB[p]]; });
    var segs = TR.collect(files, OPT).filter(function (k) { return !(k in cache); });
    var i = 0;
    (function next() {
      if (i >= segs.length) {
        var more = TR.need(files, OPT, cache).filter(function (k) { return !(k in cache); });
        if (more.length && !next.second) { next.second = true; segs = more; i = 0; return next(); }
        return patch(files);
      }
      var part = segs.slice(i, i + 40); i += 40;
      need(part, next);
    })();
  }
  function patch(files) {
    var mem = {};
    Object.keys(cache).forEach(function (k) { if (typeof cache[k] === 'string') mem[k] = cache[k]; });
    var out = TR.apply(files, OPT, mem).out;
    Object.keys(out).forEach(function (p) {
      var nd = JSON.parse(out[p]), cur = window[DB[p]];
      if (Array.isArray(cur)) nd.forEach(function (r, i) { if (r && cur[i]) Object.keys(r).forEach(function (k) { if (typeof r[k] === 'string') cur[i][k] = r[k]; }); });
      else if (cur) ['gameTitle', 'currencyUnit', 'elements', 'skillTypes', 'weaponTypes', 'armorTypes', 'equipTypes', 'terms'].forEach(function (k) { if (k in nd) cur[k] = nd[k]; });
    });
    try { if (SceneManager._scene && SceneManager._scene.refresh) SceneManager._scene.refresh(); } catch (e) {}
  }
  var _titleStart = Scene_Title.prototype.start;
  Scene_Title.prototype.start = function () { _titleStart.apply(this, arguments); try { translateDatabase(); } catch (e) {} };
  var _mapStart = Scene_Map.prototype.start;
  Scene_Map.prototype.start = function () {
    _mapStart.apply(this, arguments);
    try {
      translateDatabase();
      if ($dataMap && typeof $dataMap.displayName === 'string' && TR.hasSource($dataMap.displayName, SRC)) {
        need(allKeys([$dataMap.displayName]), function () { $dataMap.displayName = tr($dataMap.displayName); });
      }
    } catch (e) {}
  };
  window.RPGM_LiveTr = { cache: cache, isOffline: function () { return offline; } };
})();
