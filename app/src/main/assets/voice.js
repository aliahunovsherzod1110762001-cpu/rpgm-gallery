/* RPGM Player — reading dialogues aloud with the phone's voices (Google and others).
 * 🔊 button (top right): tap — on/off, hold — settings (voice, speed, tone, pauses, «Произношение»). */
(function () {
  'use strict';
  if (window.__rpgmVoice || !window.RpgmTts) return;
  window.__rpgmVoice = true;

  var cfg = { on: false, voice: '', rate: 1, pitch: 1, names: true, choices: false, stop: true, perChar: false,
              delay: 0, linePause: 0, sentPause: 0, pron: '' };
  try { var saved = JSON.parse(RpgmTts.load() || '{}'); for (var k in saved) cfg[k] = saved[k]; } catch (e) {}
  function save() { try { RpgmTts.save(JSON.stringify(cfg)); } catch (e) {} }

  /* ---------- «Произношение»: "слово = замена" and "/шаблон/флаги = замена" ($1 …) ---------- */
  var rules = [];
  function parseRules(src) {
    var out = [], errors = [], L = 'A-Za-zÀ-ɏЀ-ӿ0-9_';
    String(src || '').split(/\r?\n/).forEach(function (line, n) {
      var s = line.trim(), m;
      if (!s || s.charAt(0) === '#') return;
      try {
        if ((m = /^\/(.+)\/([a-z]*)\s*=\s?(.*)$/.exec(s))) {
          out.push({ rx: new RegExp(m[1], m[2].replace(/[^imsu]/g, '') + 'g'), to: m[3] });
        } else if (s.indexOf('=') > 0) {
          var left = s.slice(0, s.indexOf('=')).trim(), to = s.slice(s.indexOf('=') + 1).trim();
          var esc = left.replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&');
          var a = /[A-Za-z0-9À-ӿ]/.test(left.charAt(0)), b = /[A-Za-z0-9À-ӿ]/.test(left.charAt(left.length - 1));
          out.push({ rx: new RegExp((a ? '(^|[^' + L + '])' : '()') + esc + (b ? '(?=[^' + L + ']|$)' : ''), 'gi'), to: to, word: true });
        } else errors.push('строка ' + (n + 1) + ': нет знака «=»');
      } catch (e) { errors.push('строка ' + (n + 1) + ': ошибка в шаблоне — ' + e.message); }
    });
    return { rules: out, errors: errors };
  }
  function pron(text) {
    for (var i = 0; i < rules.length; i++) {
      var r = rules[i];
      try { text = r.word ? text.replace(r.rx, function (m0, pre) { return pre + r.to; }) : text.replace(r.rx, r.to); } catch (e) {}
    }
    return text;
  }
  rules = parseRules(cfg.pron).rules;

  /* ---------- speaking ---------- */
  var timer = 0, token = 0;
  function stopAll() { token++; clearTimeout(timer); try { RpgmTts.stop(); } catch (e) {} }

  function clean(win, text) {
    text = String(text || '');
    try { text = win.convertEscapeCharacters(text); } catch (e) {}
    return text
      .replace(/\x1b[A-Za-z]+\[[^\]]*\]/g, '').replace(/\x1b[A-Za-z]+<[^>]*>/g, '')
      .replace(/\x1b[A-Za-z]+/g, '').replace(/\x1b./g, '')
      .replace(/\\[A-Za-z]+\[[^\]]*\]/g, '').replace(/\\./g, '')
      .replace(/<[^<>]{1,40}>/g, '').replace(/[「」『』【】]/g, ' ')
      .replace(/[ \t　]+/g, ' ').replace(/ *\n */g, '\n').replace(/\n+/g, '\n').trim();
  }
  function pieces(text) {
    var lines = text.split('\n').filter(Boolean), out = [];
    if (!+cfg.linePause) lines = [lines.join(' ')];
    lines.forEach(function (ln, li) {
      var parts = +cfg.sentPause ? ln.replace(/([.!?…。！？])\s+/g, '$1\u0001').split('\u0001').filter(function (p) { return p.trim(); }) : [ln];
      parts.forEach(function (p, pi) {
        var last = pi === parts.length - 1;
        out.push({ t: p, gap: last ? (li < lines.length - 1 ? +cfg.linePause : 0) : +cfg.sentPause });
      });
    });
    return out;
  }
  var voiceList = null;
  function voices() { if (!voiceList) { try { voiceList = JSON.parse(RpgmTts.voices() || '[]'); } catch (e) { voiceList = []; } } return voiceList; }
  function hash(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return Math.abs(h); }
  function castFor(who) {
    if (!cfg.perChar || !who) return { voice: cfg.voice, pitch: +cfg.pitch };
    var cur = voices().filter(function (v) { return v.name === cfg.voice; })[0], lang = cur ? cur.lang.slice(0, 2) : '';
    var pool = voices().filter(function (v) { return !v.net && (!lang || v.lang.slice(0, 2) === lang); });
    var h = hash(who), pitches = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 0.85];
    return { voice: pool.length ? pool[h % pool.length].name : cfg.voice, pitch: Math.max(0.3, Math.min(2.5, cfg.pitch * pitches[(h >> 3) % pitches.length])) };
  }
  function say(text, queue, who) {
    if (!cfg.on || !text) return;
    text = pron(text);
    if (!queue) stopAll();
    var c = castFor(who), list = pieces(text);
    list.forEach(function (p, i) {
      RpgmTts.speak(p.t, !queue && i === 0, c.voice || '', +cfg.rate, c.pitch);
      if (p.gap) RpgmTts.silence(p.gap);
    });
  }
  function speakMessage(self, raw) {
    if (!cfg.on) return;
    var s = clean(self, raw);
    var name = $gameMessage.speakerName ? clean(self, $gameMessage.speakerName()) : '';
    var face = $gameMessage.faceName ? $gameMessage.faceName() + '#' + $gameMessage.faceIndex() : '';
    var who = name || face;
    if (!name && s) { var m = /^([^:：「」。、.!?\n]{1,24})[:：]\s*/.exec(s); if (m) who = m[1]; }
    if (cfg.names && name && s) s = name + '. ' + s;
    say(s, false, who);
  }

  function hook() {
    if (typeof Window_Message === 'undefined' || Window_Message.prototype.__rpgmVoice) return !!(window.Window_Message && Window_Message.prototype.__rpgmVoice);
    Window_Message.prototype.__rpgmVoice = true;
    var _start = Window_Message.prototype.startMessage;
    Window_Message.prototype.startMessage = function () {
      _start.apply(this, arguments);
      try {
        var raw = $gameMessage.allText(), win = this, t;
        stopAll(); t = token;
        if (+cfg.delay > 0) timer = setTimeout(function () { if (t === token) speakMessage(win, raw); }, +cfg.delay);
        else speakMessage(win, raw);
      } catch (e) {}
    };
    var _term = Window_Message.prototype.terminateMessage;
    Window_Message.prototype.terminateMessage = function () {
      if (cfg.stop) stopAll();
      return _term.apply(this, arguments);
    };
    if (typeof Window_ChoiceList !== 'undefined') {
      var _choice = Window_ChoiceList.prototype.start;
      Window_ChoiceList.prototype.start = function () {
        _choice.apply(this, arguments);
        if (!cfg.choices) return;
        try { var self = this; say($gameMessage.choices().map(function (c) { return clean(self, c); }).filter(Boolean).join('. '), true); } catch (e) {}
      };
    }
    return true;
  }
  // MZ loads its scripts later than this file: wait for the message window to exist
  var tries = 0, iv = setInterval(function () { if (hook() || ++tries > 600) clearInterval(iv); }, 200);

  /* ---------- 🔊 button and settings ---------- */
  function el(tag, css, html) { var e = document.createElement(tag); if (css) e.style.cssText = css; if (html != null) e.innerHTML = html; return e; }
  function block(e) { ['touchstart', 'touchmove', 'touchend', 'mousedown', 'mouseup', 'mousemove', 'pointerdown', 'pointerup', 'wheel', 'click', 'keydown'].forEach(function (t) { e.addEventListener(t, function (ev) { ev.stopPropagation(); }, false); }); }
  var btn, panel;
  function paintBtn() { if (btn) { btn.textContent = cfg.on ? '🔊' : '🔇'; btn.style.opacity = cfg.on ? '1' : '.6'; } }
  function toast(t) {
    var d = el('div', 'position:fixed;left:50%;top:14px;transform:translateX(-50%);z-index:2147483601;padding:8px 14px;border-radius:10px;background:rgba(0,0,0,.8);color:#fff;font:600 15px sans-serif;pointer-events:none', t);
    document.body.appendChild(d); setTimeout(function () { d.remove(); }, 1600);
  }
  function makeBtn() {
    // sits in the gamepad's top bar (next to its buttons); a separate corner button if there is no bar
    var bar = document.querySelector('#rp .bar');
    if (!bar && makeBtn.wait++ < 25) { setTimeout(makeBtn, 200); return; }
    if (bar) { btn = el('button', 'font-size:20px'); btn.className = 'tb'; btn.title = 'Озвучка: нажать — вкл/выкл, удерживать — настройки'; }
    else btn = el('div', 'position:fixed;right:10px;top:10px;z-index:100000;width:40px;height:40px;border-radius:50%;background:rgba(0,0,0,.55);color:#fff;font:20px sans-serif;display:flex;align-items:center;justify-content:center;user-select:none;-webkit-user-select:none');
    block(btn);
    var holdT = 0, held = false;
    btn.addEventListener('touchstart', function (e) { e.preventDefault(); held = false; holdT = setTimeout(function () { held = true; openPanel(); }, 550); });
    btn.addEventListener('touchend', function (e) {
      e.preventDefault(); clearTimeout(holdT); if (held) return;
      cfg.on = !cfg.on; save(); paintBtn(); if (!cfg.on) stopAll();
      toast(cfg.on ? 'Озвучка включена · удерживайте 🔊 — настройки' : 'Озвучка выключена');
    });
    btn.addEventListener('contextmenu', function (e) { e.preventDefault(); openPanel(); });
    paintBtn();
    if (bar) bar.insertBefore(btn, bar.lastElementChild); else document.body.appendChild(btn);
  }
  makeBtn.wait = 0;
  function openPanel() {
    if (panel) return;
    var vs = voices();
    var langs = {}; vs.forEach(function (v) { langs[v.lang] = 1; });
    var opts = vs.map(function (v) { return '<option value="' + v.name.replace(/"/g, '&quot;') + '"' + (v.name === cfg.voice ? ' selected' : '') + '>' + v.lang + ' · ' + v.name + (v.net ? ' (интернет)' : '') + '</option>'; }).join('');
    var css = 'input,select,textarea,button{font:15px sans-serif}select,textarea,input[type=number]{width:100%;box-sizing:border-box;background:#1d2130;color:#fff;border:1px solid #3a4058;border-radius:8px;padding:8px}'
      + 'label{display:block;margin:10px 0 4px;color:#cfd3e0}button{background:#2b3147;color:#fff;border:0;border-radius:8px;padding:10px 14px;margin:4px 4px 0 0}button.y{background:#ffd54a;color:#111;font-weight:700}'
      + '.row{display:flex;gap:10px}.row>div{flex:1}.chk{display:flex;align-items:center;gap:8px;margin:8px 0}.chk input{width:20px;height:20px}';
    panel = el('div', 'position:fixed;inset:0;z-index:2147483600;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center');
    var box = el('div', 'width:min(560px,94vw);max-height:92vh;overflow:auto;background:#141826;color:#fff;border-radius:14px;padding:16px;font:15px sans-serif;-webkit-overflow-scrolling:touch');
    box.innerHTML = '<style>' + css + '</style><div style="display:flex;justify-content:space-between;align-items:center"><b style="font-size:18px">🔊 Озвучка реплик</b><button id="vx">✕</button></div>'
      + '<label class="chk"><input type="checkbox" id="von"' + (cfg.on ? ' checked' : '') + '> Читать реплики вслух</label>'
      + '<label>Голос телефона</label><select id="vvo"><option value="">— голос по умолчанию —</option>' + opts + '</select>'
      + (vs.length ? '' : '<div style="color:#ffb74a;margin-top:6px">Голоса не найдены. Установите «Синтезатор речи Google» из Play Маркета и скачайте русский голос в настройках Android → Синтез речи.</div>')
      + '<div class="row"><div><label>Скорость: <span id="vrt">' + (+cfg.rate).toFixed(2) + '</span></label><input type="range" id="vra" min="0.5" max="2" step="0.05" value="' + cfg.rate + '" style="width:100%"></div>'
      + '<div><label>Тон голоса: <span id="vpt">' + (+cfg.pitch).toFixed(2) + '</span></label><input type="range" id="vpi" min="0.5" max="2" step="0.05" value="' + cfg.pitch + '" style="width:100%"></div></div>'
      + '<div class="row"><div><label>Пауза перед, мс</label><input type="number" id="vde" min="0" max="5000" step="100" value="' + cfg.delay + '"></div>'
      + '<div><label>Между строками</label><input type="number" id="vlp" min="0" max="5000" step="100" value="' + cfg.linePause + '"></div>'
      + '<div><label>Между предлож.</label><input type="number" id="vsp" min="0" max="5000" step="100" value="' + cfg.sentPause + '"></div></div>'
      + '<label class="chk"><input type="checkbox" id="vna"' + (cfg.names ? ' checked' : '') + '> Читать имя говорящего</label>'
      + '<label class="chk"><input type="checkbox" id="vch"' + (cfg.choices ? ' checked' : '') + '> Читать варианты выбора</label>'
      + '<label class="chk"><input type="checkbox" id="vst"' + (cfg.stop ? ' checked' : '') + '> Останавливать при пролистывании</label>'
      + '<label class="chk"><input type="checkbox" id="vpc"' + (cfg.perChar ? ' checked' : '') + '> Разные голоса персонажам</label>'
      + '<label>🗣 Произношение <span id="vpi2" style="color:#8a90a6;font-size:13px"></span></label>'
      + '<div style="color:#8a90a6;font-size:13px">По одному правилу в строке. <b>слово = замена</b> — целое слово. <b>/шаблон/ = замена</b> — регулярное выражение, <b>$1</b> — найденная часть. <b>#</b> — комментарий.</div>'
      + '<textarea id="vpr" rows="4" spellcheck="false" style="font:13px monospace;margin-top:6px" placeholder="HP = здоровье&#10;/([а-яА-ЯёЁa-zA-Z]{2,})\\./ = $1 ."></textarea>'
      + '<div id="vpe" style="color:#ff7a7a;font-size:13px;white-space:pre-wrap"></div>'
      + '<button id="vdot">+ Правило для «слово.»</button>'
      + '<input id="vtry" placeholder="Он упал на пол. 25 HP" style="width:100%;box-sizing:border-box;margin-top:8px;background:#1d2130;color:#fff;border:1px solid #3a4058;border-radius:8px;padding:8px">'
      + '<div id="vout" style="color:#cfd3e0;font-size:13px;margin-top:4px"></div>'
      + '<div style="margin-top:10px"><button id="vte">▶ Проверить голос</button><button class="y" id="vok">Сохранить</button></div>';
    panel.appendChild(box); block(panel); document.body.appendChild(panel);
    var $ = function (id) { return box.querySelector('#' + id); };
    $('vpr').value = cfg.pron || '';
    function check() {
      var r = parseRules($('vpr').value);
      $('vpi2').textContent = r.rules.length ? '— правил: ' + r.rules.length : '';
      $('vpe').textContent = r.errors.length ? '✕ ' + r.errors.join('\n✕ ') : '';
      return r;
    }
    check();
    $('vpr').addEventListener('input', check);
    $('vra').oninput = function () { $('vrt').textContent = (+this.value).toFixed(2); };
    $('vpi').oninput = function () { $('vpt').textContent = (+this.value).toFixed(2); };
    function read() {
      cfg.on = $('von').checked; cfg.voice = $('vvo').value; cfg.rate = +$('vra').value; cfg.pitch = +$('vpi').value;
      cfg.delay = +$('vde').value || 0; cfg.linePause = +$('vlp').value || 0; cfg.sentPause = +$('vsp').value || 0;
      cfg.names = $('vna').checked; cfg.choices = $('vch').checked; cfg.stop = $('vst').checked; cfg.perChar = $('vpc').checked;
      cfg.pron = $('vpr').value; rules = check().rules;
    }
    $('vdot').onclick = function () {
      var rule = '/([а-яА-ЯёЁa-zA-Z]{2,})\\./ = $1 .';
      if ($('vpr').value.indexOf(rule) < 0) $('vpr').value = ($('vpr').value.trim() ? $('vpr').value.replace(/\s+$/, '') + '\n' : '') + rule;
      check();
    };
    $('vtry').oninput = function () { read(); $('vout').textContent = this.value ? 'Голос прочитает: ' + pron(this.value) : ''; };
    $('vte').onclick = function () {
      read(); var was = cfg.on; cfg.on = true;
      say($('vtry').value || 'Привет! Так будут звучать реплики. Он упал на пол.', false, '');
      cfg.on = was;
    };
    function close() { panel.remove(); panel = null; }
    $('vok').onclick = function () { read(); save(); paintBtn(); toast('Настройки озвучки сохранены'); close(); };
    $('vx').onclick = close;
  }
  if (document.body) makeBtn(); else document.addEventListener('DOMContentLoaded', makeBtn);
})();
