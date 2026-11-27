/* RPGM Player — virtual gamepad overlay (JoiPlay-style), injected into the game page */
(function () {
  if (window.__rpgmPad) return; window.__rpgmPad = 1;

  var KEYS = { 'Enter': 13, 'Escape': 27, 'Z': 90, 'X': 88, 'C': 67, 'V': 86, 'A': 65, 'S': 83, 'D': 68, 'Q': 81, 'W': 87,
    'Shift': 16, 'Space': 32, 'Ctrl': 17, 'Alt': 18, 'Tab': 9, 'PageUp': 33, 'PageDown': 34, 'F5': 116, 'F9': 120,
    'Up': 38, 'Down': 40, 'Left': 37, 'Right': 39, '1': 49, '2': 50, '3': 51, '4': 52, '5': 53 };
  var NAMES = Object.keys(KEYS);
  var DEF = { visible: true, opacity: 0.55, eight: false, items: [
    { id: 'dpad', type: 'dpad', x: 12, y: 74, s: 160 },
    { id: 'b1', type: 'btn', shape: 'rect', key: 'Enter', x: 11, y: 33, s: 56 },
    { id: 'b2', type: 'btn', shape: 'rect', key: 'Escape', x: 88, y: 33, s: 56 },
    { id: 'b3', type: 'btn', shape: 'round', key: 'Z', x: 81, y: 66, s: 66 },
    { id: 'b4', type: 'btn', shape: 'round', key: 'X', x: 92, y: 66, s: 66 },
    { id: 'b5', type: 'btn', shape: 'round', key: 'Shift', x: 81, y: 86, s: 66 },
    { id: 'b6', type: 'btn', shape: 'round', key: 'Space', x: 92, y: 86, s: 66 }] };

  function loadCfg() {
    try { var s = window.PadStore ? PadStore.load() : localStorage.getItem('rpgmPad'); if (s) { var c = JSON.parse(s); if (c && c.items) return c; } } catch (e) {}
    return JSON.parse(JSON.stringify(DEF));
  }
  function saveCfg() {
    var s = JSON.stringify(cfg);
    try { if (window.PadStore) PadStore.save(s); else localStorage.setItem('rpgmPad', s); } catch (e) {}
  }
  var cfg = loadCfg(), edit = false, sel = null, down = {};

  function key(type, code) {
    if (type === 'keydown') { if (down[code]) return; down[code] = 1; } else { if (!down[code]) return; delete down[code]; }
    var e = new KeyboardEvent(type, { bubbles: true, cancelable: true });
    Object.defineProperty(e, 'keyCode', { get: function () { return code; } });
    Object.defineProperty(e, 'which', { get: function () { return code; } });
    document.dispatchEvent(e);
  }
  function releaseAll() { for (var c in down) key('keyup', +c); }

  var css = document.createElement('style');
  css.textContent =
    '#rp,#rp *{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}' +
    '#rp{position:fixed;inset:0;z-index:2147483000;pointer-events:none;font:600 14px system-ui,Roboto,sans-serif;color:#fff}' +
    '#rp .c{position:absolute;pointer-events:auto;touch-action:none;transform:translate(-50%,-50%);display:flex;align-items:center;justify-content:center;text-align:center;line-height:1.1}' +
    '#rp .btn{background:rgba(70,74,80,.85);border:2px solid rgba(0,0,0,.35);box-shadow:inset 0 0 0 1px rgba(255,255,255,.12);border-radius:50%}' +
    '#rp .btn.rect{border-radius:8px}' +
    '#rp .btn.on,#rp .dpad i.on{background:rgba(255,210,90,.9);color:#1a1300}' +
    '#rp .dpad i{position:absolute;width:33%;height:36%;background:rgba(70,74,80,.85);border:2px solid rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;font-style:normal;font-size:22px}' +
    '#rp .dpad .u{left:33.5%;top:0;border-radius:6px 6px 0 0;clip-path:polygon(0 18%,50% 0,100% 18%,100% 100%,0 100%)}' +
    '#rp .dpad .d{left:33.5%;bottom:0;border-radius:0 0 6px 6px;clip-path:polygon(0 0,100% 0,100% 82%,50% 100%,0 82%)}' +
    '#rp .dpad .l{left:0;top:33%;width:36%;height:33%;clip-path:polygon(18% 0,100% 0,100% 100%,18% 100%,0 50%)}' +
    '#rp .dpad .r{right:0;top:33%;width:36%;height:33%;clip-path:polygon(0 0,82% 0,100% 50%,82% 100%,0 100%)}' +
    '#rp .bar{position:absolute;top:10px;right:10px;display:flex;gap:8px;pointer-events:auto;flex-wrap:wrap;justify-content:flex-end;max-width:60vw}' +
    '#rp .tb{width:46px;height:46px;border-radius:50%;background:rgba(40,44,52,.8);border:0;color:#fff;display:flex;align-items:center;justify-content:center;font:700 14px system-ui,sans-serif;touch-action:none}' +
    '#rp .tb.act{background:#ffd25a;color:#1a1300}' +
    '#rp .tb svg{width:26px;height:26px}' +
    '#rp.hide .c,#rp.hide .tb.x{display:none}' +
    '#rp.edit .c{outline:2px dashed rgba(255,210,90,.8);outline-offset:3px}' +
    '#rp.edit .c.sel{outline:3px solid #ffd25a}' +
    '#rp .pan{position:absolute;left:50%;top:10px;transform:translateX(-50%);pointer-events:auto;background:rgba(24,26,32,.95);border-radius:14px;padding:10px;display:none;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;max-width:min(560px,70vw)}' +
    '#rp.edit .pan{display:flex}' +
    '#rp .pan button,#rp .pan select{min-height:40px;min-width:40px;border-radius:10px;border:1px solid #444a58;background:#2c303a;color:#fff;font:600 14px system-ui,sans-serif;padding:0 10px}' +
    '#rp .pan .ok{background:#ffd25a;color:#1a1300;border-color:#ffd25a}' +
    '#rp .pan .del{background:#a33;border-color:#a33}' +
    '#rp .pan label{font-size:13px;display:flex;align-items:center;gap:6px}' +
    '#rp .pan input[type=range]{width:110px}' +
    '#rp .log{position:absolute;left:8px;right:8px;bottom:8px;max-height:45vh;overflow:auto;pointer-events:auto;background:rgba(0,0,0,.88);color:#ffb3b3;font:12px/1.4 monospace;padding:8px 10px;border-radius:8px;white-space:pre-wrap;display:none}' +
    '#rp .log.show{display:block}';
  (document.head || document.documentElement).appendChild(css);

  var ICON = {
    pad: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 7h10a5 5 0 0 1 4.9 6l-.9 4.2a2.5 2.5 0 0 1-4.3 1.1L14.5 16h-5l-2.2 2.3A2.5 2.5 0 0 1 3 17.2L2.1 13A5 5 0 0 1 7 7zm0 3v1.5H5.5v1.5H7v1.5h1.5V13H10v-1.5H8.5V10zm9 .5a1 1 0 1 0 0 2 1 1 0 0 0 0-2zm2 2a1 1 0 1 0 0 2 1 1 0 0 0 0-2z"/></svg>',
    edit: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 17.3V21h3.7l11-11-3.7-3.7zM20.7 7a1 1 0 0 0 0-1.4l-2.3-2.3a1 1 0 0 0-1.4 0l-1.8 1.8 3.7 3.7z"/></svg>',
    log: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M11 7h2v6h-2zm0 8h2v2h-2zM12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z"/></svg>'
  };

  var root = document.createElement('div'); root.id = 'rp';
  root.innerHTML =
    '<div class="bar"><button class="tb x" data-t="log" title="Журнал ошибок">' + ICON.log + '</button>' +
    '<button class="tb x" data-t="eight">8D</button><button class="tb x" data-t="edit">' + ICON.edit + '</button>' +
    '<button class="tb" data-t="pad">' + ICON.pad + '</button></div>' +
    '<div class="pan"><select data-p="key"></select><button data-p="shape">◯/▭</button><button data-p="minus">−</button><button data-p="plus">+</button>' +
    '<button class="del" data-p="del">Удалить</button><button data-p="add">+ Кнопка</button>' +
    '<label>Прозрачность<input type="range" min="15" max="100" data-p="op"></label>' +
    '<button data-p="reset">Сброс</button><button class="ok" data-p="done">Готово</button></div>' +
    '<div class="log"></div>';
  var bar = root.querySelector('.bar'), pan = root.querySelector('.pan'), logBox = root.querySelector('.log');
  var keySel = pan.querySelector('[data-p=key]');
  keySel.innerHTML = NAMES.map(function (n) { return '<option>' + n + '</option>'; }).join('');

  function mount() { if (document.body) document.body.appendChild(root); else setTimeout(mount, 50); }
  mount();

  /* ---------- error log ---------- */
  var logs = [];
  window.__rpgmLog = function (m) {
    logs.push(String(m)); if (logs.length > 80) logs.shift();
    logBox.textContent = logs.join('\n');
    var b = bar.querySelector('[data-t=log]'); b.style.background = '#c0392b';
  };
  window.addEventListener('error', function (e) {
    if (e.target && e.target !== window && (e.target.src || e.target.href)) window.__rpgmLog('Не загрузился: ' + (e.target.src || e.target.href));
    else window.__rpgmLog('Ошибка: ' + e.message + (e.filename ? ' (' + e.filename.split('/').pop() + ':' + e.lineno + ')' : ''));
  }, true);
  window.addEventListener('unhandledrejection', function (e) { window.__rpgmLog('Ошибка: ' + (e.reason && e.reason.message || e.reason)); });
  var ce = console.error; console.error = function () { try { window.__rpgmLog('console: ' + Array.prototype.join.call(arguments, ' ')); } catch (x) {} return ce.apply(console, arguments); };

  /* ---------- controls ---------- */
  function stop(e) { e.stopPropagation(); if (e.cancelable) e.preventDefault(); }

  function render() {
    Array.prototype.forEach.call(root.querySelectorAll('.c'), function (n) { n.remove(); });
    root.classList.toggle('hide', !cfg.visible);
    root.classList.toggle('edit', edit);
    bar.querySelector('[data-t=pad]').classList.toggle('act', cfg.visible);
    bar.querySelector('[data-t=edit]').classList.toggle('act', edit);
    bar.querySelector('[data-t=eight]').classList.toggle('act', !!cfg.eight);
    pan.querySelector('[data-p=op]').value = Math.round(cfg.opacity * 100);
    cfg.items.forEach(function (it) {
      var n = document.createElement('div');
      n.className = 'c ' + (it.type === 'dpad' ? 'dpad' : 'btn ' + (it.shape === 'rect' ? 'rect' : ''));
      if (it === sel) n.classList.add('sel');
      var w = it.type === 'btn' && it.shape === 'rect' ? it.s * 2.6 : it.s;
      n.style.cssText = 'left:' + it.x + 'vw;top:' + it.y + 'vh;width:' + w + 'px;height:' + it.s + 'px;opacity:' + cfg.opacity +
        (it.type === 'btn' ? ';font-size:' + Math.max(12, Math.round(it.s * (it.key.length > 4 ? 0.24 : 0.4))) + 'px' : '');
      if (it.type === 'dpad') n.innerHTML = '<i class="u">▲</i><i class="d">▼</i><i class="l">◀</i><i class="r">▶</i>';
      else n.textContent = it.key.toUpperCase();
      root.insertBefore(n, bar);
      if (edit) bindEdit(n, it); else if (it.type === 'dpad') bindPad(n); else bindBtn(n, it);
    });
    if (sel) { keySel.value = sel.key || 'Enter'; keySel.disabled = sel.type === 'dpad'; }
    pan.querySelector('[data-p=del]').disabled = !sel;
  }

  function bindBtn(n, it) {
    var code = KEYS[it.key] || 13;
    n.addEventListener('touchstart', function (e) { stop(e); n.classList.add('on'); key('keydown', code); }, { passive: false });
    var up = function (e) { stop(e); if (e.targetTouches && e.targetTouches.length) return; n.classList.remove('on'); key('keyup', code); };
    n.addEventListener('touchend', up, { passive: false });
    n.addEventListener('touchcancel', up, { passive: false });
  }

  function bindPad(n) {
    var cur = [];
    var arrows = { 38: n.querySelector('.u'), 40: n.querySelector('.d'), 37: n.querySelector('.l'), 39: n.querySelector('.r') };
    function dirs(t) {
      var r = n.getBoundingClientRect(), dx = t.clientX - (r.left + r.width / 2), dy = t.clientY - (r.top + r.height / 2);
      if (dx * dx + dy * dy < (r.width * 0.12) * (r.width * 0.12)) return [];
      var a = Math.atan2(dy, dx) * 180 / Math.PI, out = [];
      if (cfg.eight) {
        if (a > -67.5 && a < 67.5) out.push(39); if (a > 112.5 || a < -112.5) out.push(37);
        if (a > 22.5 && a < 157.5) out.push(40); if (a < -22.5 && a > -157.5) out.push(38);
      } else out.push(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 39 : 37) : (dy > 0 ? 40 : 38));
      return out;
    }
    function set(nw) {
      cur.forEach(function (c) { if (nw.indexOf(c) < 0) { key('keyup', c); arrows[c].classList.remove('on'); } });
      nw.forEach(function (c) { if (cur.indexOf(c) < 0) { key('keydown', c); arrows[c].classList.add('on'); } });
      cur = nw;
    }
    n.addEventListener('touchstart', function (e) { stop(e); set(dirs(e.targetTouches[0])); }, { passive: false });
    n.addEventListener('touchmove', function (e) { stop(e); set(dirs(e.targetTouches[0])); }, { passive: false });
    n.addEventListener('touchend', function (e) { stop(e); if (!e.targetTouches.length) set([]); }, { passive: false });
    n.addEventListener('touchcancel', function (e) { stop(e); set([]); }, { passive: false });
  }

  function bindEdit(n, it) {
    var sx, sy, ox, oy;
    n.addEventListener('touchstart', function (e) {
      stop(e); var t = e.targetTouches[0]; sx = t.clientX; sy = t.clientY; ox = it.x; oy = it.y;
      if (sel !== it) { sel = it; render(); }
    }, { passive: false });
    n.addEventListener('touchmove', function (e) {
      stop(e); var t = e.targetTouches[0];
      it.x = Math.max(0, Math.min(100, ox + (t.clientX - sx) / innerWidth * 100));
      it.y = Math.max(0, Math.min(100, oy + (t.clientY - sy) / innerHeight * 100));
      n.style.left = it.x + 'vw'; n.style.top = it.y + 'vh';
    }, { passive: false });
    n.addEventListener('touchend', function (e) { stop(e); saveCfg(); }, { passive: false });
  }

  function tap(el, fn) {
    el.addEventListener('touchstart', stop, { passive: false });
    el.addEventListener('touchend', function (e) { stop(e); fn(e); }, { passive: false });
    el.addEventListener('click', function (e) { stop(e); fn(e); });
  }
  tap(bar.querySelector('[data-t=pad]'), function () { releaseAll(); cfg.visible = !cfg.visible; if (!cfg.visible) edit = false; saveCfg(); render(); });
  tap(bar.querySelector('[data-t=edit]'), function () { releaseAll(); edit = !edit; sel = null; render(); });
  tap(bar.querySelector('[data-t=eight]'), function () { cfg.eight = !cfg.eight; saveCfg(); render(); });
  tap(bar.querySelector('[data-t=log]'), function () { logBox.classList.toggle('show'); if (!logs.length) logBox.textContent = 'Ошибок нет.'; });

  pan.addEventListener('touchstart', function (e) { e.stopPropagation(); }, { passive: true });
  pan.addEventListener('touchend', function (e) { e.stopPropagation(); }, { passive: true });
  keySel.addEventListener('change', function () { if (sel && sel.type === 'btn') { sel.key = keySel.value; saveCfg(); render(); } });
  pan.querySelector('[data-p=op]').addEventListener('input', function (e) { cfg.opacity = e.target.value / 100; saveCfg(); render(); });
  function act(p, fn) { pan.querySelector('[data-p=' + p + ']').addEventListener('click', function (e) { e.stopPropagation(); fn(); saveCfg(); render(); }); }
  act('shape', function () { if (sel && sel.type === 'btn') sel.shape = sel.shape === 'rect' ? 'round' : 'rect'; });
  act('minus', function () { if (sel) sel.s = Math.max(36, sel.s - 8); });
  act('plus', function () { if (sel) sel.s = Math.min(300, sel.s + 8); });
  act('del', function () { if (sel) { cfg.items.splice(cfg.items.indexOf(sel), 1); sel = null; } });
  act('add', function () { var it = { id: 'b' + Date.now(), type: 'btn', shape: 'round', key: 'Enter', x: 50, y: 55, s: 66 }; cfg.items.push(it); sel = it; });
  act('reset', function () { var v = cfg.visible; cfg = JSON.parse(JSON.stringify(DEF)); cfg.visible = v; sel = null; });
  act('done', function () { edit = false; sel = null; });

  window.addEventListener('blur', releaseAll);
  render();
})();
