(function () {
  if (window.__rpgmPad) return; window.__rpgmPad = 1;
  var K = { up: 38, down: 40, left: 37, right: 39, ok: 13, back: 27, shift: 16, pgup: 33, pgdn: 34 };
  function key(type, code) {
    var e = new KeyboardEvent(type, { bubbles: true, cancelable: true });
    Object.defineProperty(e, 'keyCode', { get: function () { return code; } });
    Object.defineProperty(e, 'which', { get: function () { return code; } });
    document.dispatchEvent(e);
  }
  var css = document.createElement('style');
  css.textContent =
    '#rp{position:fixed;inset:0;z-index:2147483000;pointer-events:none;font:600 14px system-ui,sans-serif;-webkit-user-select:none;user-select:none}' +
    '#rp .b{position:absolute;pointer-events:auto;display:flex;align-items:center;justify-content:center;color:#fff;background:rgba(20,30,80,.35);border:2px solid rgba(255,255,255,.45);border-radius:50%;touch-action:none}' +
    '#rp .b.on{background:rgba(255,210,90,.55)}' +
    '#rp .pad{left:24px;bottom:24px;width:150px;height:150px;border-radius:50%}' +
    '#rp .pad i{position:absolute;width:0;height:0;border:9px solid transparent}' +
    '#rp .pad .u{top:12px;left:66px;border-bottom:12px solid #fff}#rp .pad .d{bottom:12px;left:66px;border-top:12px solid #fff}' +
    '#rp .pad .l{left:12px;top:66px;border-right:12px solid #fff}#rp .pad .r{right:12px;top:66px;border-left:12px solid #fff}' +
    '#rp .a{right:28px;bottom:70px;width:70px;height:70px;font-size:20px}' +
    '#rp .x{right:108px;bottom:24px;width:60px;height:60px;font-size:18px}' +
    '#rp .m{right:16px;top:16px;width:52px;height:40px;border-radius:12px;font-size:13px}' +
    '#rp .t{left:16px;top:16px;width:44px;height:40px;border-radius:12px;font-size:12px;opacity:.7}' +
    '#rp.off .g{display:none}';
  document.head.appendChild(css);
  var root = document.createElement('div'); root.id = 'rp';
  root.innerHTML = '<div class="b pad g"><i class="u"></i><i class="d"></i><i class="l"></i><i class="r"></i></div>' +
    '<div class="b a g" data-k="ok">A</div><div class="b x g" data-k="back">B</div>' +
    '<div class="b m g" data-k="back">Меню</div><div class="b t">Пульт</div>';
  document.body.appendChild(root);
  try { if (localStorage.getItem('rpgmPadOff') === '1') root.classList.add('off'); } catch (e) {}

  function stop(e) { e.stopPropagation(); if (e.cancelable) e.preventDefault(); }
  root.querySelectorAll('[data-k]').forEach(function (b) {
    var code = K[b.getAttribute('data-k')];
    b.addEventListener('touchstart', function (e) { stop(e); b.classList.add('on'); key('keydown', code); }, { passive: false });
    var up = function (e) { stop(e); b.classList.remove('on'); key('keyup', code); };
    b.addEventListener('touchend', up, { passive: false });
    b.addEventListener('touchcancel', up, { passive: false });
  });
  root.querySelector('.t').addEventListener('touchstart', function (e) {
    stop(e); var off = root.classList.toggle('off');
    try { localStorage.setItem('rpgmPadOff', off ? '1' : '0'); } catch (er) {}
  }, { passive: false });

  var pad = root.querySelector('.pad'), cur = 0;
  function dir(t) {
    var r = pad.getBoundingClientRect(), dx = t.clientX - (r.left + r.width / 2), dy = t.clientY - (r.top + r.height / 2);
    if (dx * dx + dy * dy < 200) return 0;
    return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? K.right : K.left) : (dy > 0 ? K.down : K.up);
  }
  function set(c) { if (c === cur) return; if (cur) key('keyup', cur); cur = c; if (cur) key('keydown', cur); pad.classList.toggle('on', !!cur); }
  pad.addEventListener('touchstart', function (e) { stop(e); set(dir(e.targetTouches[0])); }, { passive: false });
  pad.addEventListener('touchmove', function (e) { stop(e); set(dir(e.targetTouches[0])); }, { passive: false });
  pad.addEventListener('touchend', function (e) { stop(e); if (!e.targetTouches.length) set(0); }, { passive: false });
  pad.addEventListener('touchcancel', function (e) { stop(e); set(0); }, { passive: false });
})();
