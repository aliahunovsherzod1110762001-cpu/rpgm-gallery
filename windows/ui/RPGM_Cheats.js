//=============================================================================
// RPGM_Cheats.js — in-game cheat panel (F8). Added by Lo Pro RPGM Translator.
// Remove it from the program ("Убрать чит-панель").
//=============================================================================
/*:
 * @plugindesc Чит-панель (Lo Pro RPGM Translator). F8 — открыть/закрыть.
 * @target MZ
 * @author Lo Pro RPGM Translator
 *
 * @param key
 */
(function () {
  'use strict';
  if (typeof Scene_Map === 'undefined') return;
  var P = {};
  try { P = PluginManager.parameters('RPGM_Cheats') || {}; } catch (e) {}
  var KEY = parseInt(P.key || '119', 10) || 119; // F8

  var S = { god: false, through: false, noEncounter: false, speed: 0 };
  try { var saved = JSON.parse(localStorage.getItem('RPGM_Cheats') || '{}'); for (var k in saved) S[k] = saved[k]; } catch (e) {}
  function persist() { try { localStorage.setItem('RPGM_Cheats', JSON.stringify(S)); } catch (e) {} }

  // ---------- game hooks ----------
  var _gainHp = Game_Battler.prototype.gainHp;
  Game_Battler.prototype.gainHp = function (v) { if (S.god && this.isActor() && v < 0) v = 0; return _gainHp.call(this, v); };
  var _setHp = Game_BattlerBase.prototype.setHp;
  Game_BattlerBase.prototype.setHp = function (v) {
    if (S.god && this.isActor && this.isActor() && !panelBusy && v < this.hp) v = this.hp;
    return _setHp.call(this, v);
  };
  var _pay = Game_BattlerBase.prototype.paySkillCost;
  Game_BattlerBase.prototype.paySkillCost = function (skill) { if (S.god && this.isActor()) return; return _pay.call(this, skill); };
  var _canEnc = Game_Player.prototype.canEncounter;
  Game_Player.prototype.canEncounter = function () { return S.noEncounter ? false : _canEnc.call(this); };
  var _isThrough = Game_CharacterBase.prototype.isThrough;
  Game_Player.prototype.isThrough = function () { return S.through || _isThrough.call(this); };
  var _realSpeed = Game_CharacterBase.prototype.realMoveSpeed;
  Game_Player.prototype.realMoveSpeed = function () {
    var base = _realSpeed.call(this);
    return S.speed ? Math.min(7, base + S.speed) : base;
  };

  // ---------- input blocking while the panel is open ----------
  var open = false, panelBusy = false;
  var _inUpd = Input.update;
  Input.update = function () { if (open) { this.clear(); return; } return _inUpd.apply(this, arguments); };
  var _tUpd = TouchInput.update;
  TouchInput.update = function () { if (open) { this.clear(); return; } return _tUpd.apply(this, arguments); };

  // ---------- UI ----------
  var css = document.createElement('style');
  css.textContent =
    '#rc{position:fixed;inset:0;z-index:2147483600;display:none;align-items:center;justify-content:center;background:rgba(0,0,0,.45);font:14px/1.4 "Segoe UI",system-ui,sans-serif;color:#eef0f6}' +
    '#rc.on{display:flex}#rc *{box-sizing:border-box}' +
    '#rc .w{width:min(760px,96vw);height:min(560px,92vh);background:#1d2027;border:1px solid #3a3f4e;border-radius:14px;display:flex;flex-direction:column;box-shadow:0 20px 60px rgba(0,0,0,.6)}' +
    '#rc .h{display:flex;align-items:center;gap:8px;padding:10px 12px;border-bottom:1px solid #353948}' +
    '#rc .h b{flex:1;font-size:16px}#rc .h b span{color:#ffd25a}' +
    '#rc .tabs{display:flex;gap:6px;padding:8px 12px;flex-wrap:wrap}' +
    '#rc button{font:600 13px "Segoe UI",sans-serif;color:#eef0f6;background:#2a2e38;border:1px solid #3a3f4e;border-radius:8px;padding:6px 10px;cursor:pointer}' +
    '#rc button:hover{background:#343947}#rc button.a{background:#ffd25a;color:#1a1300;border-color:#ffd25a}' +
    '#rc button.g{background:#2f6b47;border-color:#2f6b47}#rc button.r{background:#7a2e2e;border-color:#7a2e2e}' +
    '#rc .b{flex:1;overflow:auto;padding:4px 12px 12px}' +
    '#rc input,#rc select{font:14px "Segoe UI",sans-serif;background:#14161b;color:#eef0f6;border:1px solid #3a3f4e;border-radius:7px;padding:5px 8px}' +
    '#rc input[type=number]{width:84px}#rc input[type=search]{width:100%;margin:6px 0}' +
    '#rc table{width:100%;border-collapse:collapse}#rc td{padding:5px 6px;border-top:1px solid #2e323d;vertical-align:middle}' +
    '#rc .card{background:#242731;border:1px solid #353948;border-radius:10px;padding:10px;margin:8px 0}' +
    '#rc .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:4px 0}' +
    '#rc .dim{color:#9aa1b5;font-size:12px}#rc .warn{color:#ffb3b3;font-size:12px}' +
    '#rc label.t{display:flex;gap:8px;align-items:center;padding:6px 0}#rc label.t input{width:18px;height:18px}' +
    '#rc .toast{position:fixed;left:50%;top:14px;transform:translateX(-50%);background:rgba(0,0,0,.8);padding:6px 14px;border-radius:9px;font-weight:600}';
  (document.head || document.documentElement).appendChild(css);

  var root = document.createElement('div');
  root.id = 'rc';
  root.innerHTML = '<div class="w"><div class="h"><b>RPGM <span>Читы</span> <span class="dim">· F8 — закрыть</span></b><button data-x="1">✕</button></div>' +
    '<div class="tabs"><button data-t="party" class="a">Герои</button><button data-t="items">Предметы</button><button data-t="battle">Бой</button><button data-t="world">Мир</button><button data-t="vars">Переменные</button></div>' +
    '<div class="b"></div></div>';
  var body = root.querySelector('.b'), tab = 'party';
  function mount() { if (document.body) document.body.appendChild(root); else setTimeout(mount, 50); }
  mount();
  ['keydown', 'keyup', 'keypress', 'mousedown', 'mouseup', 'mousemove', 'wheel', 'touchstart', 'touchmove', 'touchend', 'pointerdown', 'pointerup'].forEach(function (ev) {
    root.addEventListener(ev, function (e) { if (!(ev === 'keydown' && e.keyCode === KEY)) e.stopPropagation(); }, { passive: ev !== 'wheel' });
  });

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function inGame() { return typeof $gameParty !== 'undefined' && $gameParty && $gameParty.members && $gameParty.members().length > 0; }
  var toastEl = null, toastT = 0;
  function toast(t) {
    if (!toastEl) { toastEl = document.createElement('div'); toastEl.className = 'toast'; root.appendChild(toastEl); }
    toastEl.textContent = t; toastEl.style.display = 'block'; clearTimeout(toastT); toastT = setTimeout(function () { toastEl.style.display = 'none'; }, 1400);
  }
  function guard(fn) { return function () { panelBusy = true; try { fn.apply(this, arguments); } catch (e) { toast('Ошибка: ' + e.message); } panelBusy = false; render(); }; }

  var PARAMS = ['Макс. HP', 'Макс. MP', 'Атака', 'Защита', 'Маг. атака', 'Маг. защита', 'Ловкость', 'Удача'];

  function renderParty() {
    if (!inGame()) return '<div class="card">Начните или загрузите игру — тогда здесь появится отряд.</div>';
    var h = '<div class="row"><button class="g" data-a="healAll">Вылечить всех</button>' +
      '<label class="t"><input type="checkbox" data-s="god"' + (S.god ? ' checked' : '') + '>Бессмертие (урон по героям и расход MP/TP отключены)</label></div>';
    $gameParty.members().forEach(function (a, i) {
      h += '<div class="card"><div class="row"><b style="flex:1">' + esc(a.name()) + '</b><span class="dim">' + esc($dataClasses[a._classId] ? $dataClasses[a._classId].name : '') + '</span></div>' +
        '<div class="row">HP <input type="number" data-f="hp" data-i="' + i + '" value="' + a.hp + '"> / ' + a.mhp +
        ' &nbsp; MP <input type="number" data-f="mp" data-i="' + i + '" value="' + a.mp + '"> / ' + a.mmp +
        ' &nbsp; TP <input type="number" data-f="tp" data-i="' + i + '" value="' + Math.round(a.tp) + '">' +
        ' &nbsp; Уровень <input type="number" data-f="level" data-i="' + i + '" value="' + a.level + '" min="1" max="' + a.maxLevel() + '"></div>' +
        '<div class="row">' + PARAMS.map(function (n, p) {
          return '<span class="dim">' + n + ' ' + a.param(p) + '</span><button data-a="param" data-i="' + i + '" data-p="' + p + '">+' + (p < 2 ? 100 : 10) + '</button>';
        }).join(' ') + '</div></div>';
    });
    return h;
  }

  var itemQ = '', itemKind = 'all';
  function allItems() {
    var out = [];
    [['item', $dataItems, 'Предмет'], ['weapon', $dataWeapons, 'Оружие'], ['armor', $dataArmors, 'Броня']].forEach(function (g) {
      if (itemKind !== 'all' && itemKind !== g[0]) return;
      (g[1] || []).forEach(function (it) { if (it && it.name && it.name.trim()) out.push({ it: it, kind: g[2] }); });
    });
    return out;
  }
  function renderItems() {
    if (!inGame()) return '<div class="card">Начните или загрузите игру.</div>';
    var list = allItems().filter(function (x) { return !itemQ || x.it.name.toLowerCase().indexOf(itemQ.toLowerCase()) >= 0; });
    var h = '<div class="row">Деньги <input type="number" data-f="gold" value="' + $gameParty.gold() + '"> <button data-a="gold">+10 000</button>' +
      ' <select data-f="kind"><option value="all">Всё</option><option value="item">Предметы</option><option value="weapon">Оружие</option><option value="armor">Броня</option></select>' +
      ' <button data-a="giveAll">Выдать всё из списка ×' + 'макс.</button></div>' +
      '<input type="search" data-f="q" placeholder="Поиск предмета" value="' + esc(itemQ) + '">' +
      '<table>' + list.slice(0, 300).map(function (x) {
        return '<tr><td>' + esc(x.it.name) + ' <span class="dim">' + x.kind + (x.it.description ? ' — ' + esc(String(x.it.description).split('\n')[0]).slice(0, 60) : '') + '</span></td>' +
          '<td style="width:180px;text-align:right"><input type="number" min="0" data-f="count" data-k="' + x.kind + '" data-id="' + x.it.id + '" value="' + $gameParty.numItems(x.it) + '"> <button data-a="max" data-k="' + x.kind + '" data-id="' + x.it.id + '">макс.</button></td></tr>';
      }).join('') + '</table>' + (list.length > 300 ? '<div class="dim">Показаны первые 300 — уточните поиск.</div>' : '');
    return h;
  }
  function itemBy(kind, id) { return (kind === 'Оружие' ? $dataWeapons : kind === 'Броня' ? $dataArmors : $dataItems)[id]; }

  function renderBattle() {
    var inB = inGame() && $gameParty.inBattle();
    var h = '<div class="card">' + (inB ? '<b>Идёт бой.</b>' : '<span class="dim">Эти кнопки работают во время боя.</span>') + '</div>' +
      '<div class="row"><button class="r" data-a="killAll"' + (inB ? '' : ' disabled') + '>Победить всех врагов</button>' +
      '<button class="g" data-a="healAll">Вылечить отряд</button></div>';
    if (inB) h += '<table>' + $gameTroop.members().map(function (e, i) {
      return '<tr><td>' + esc(e.name()) + '</td><td>HP ' + e.hp + ' / ' + e.mhp + '</td><td><button data-a="killOne" data-i="' + i + '">Убрать</button></td></tr>';
    }).join('') + '</table>';
    h += '<label class="t"><input type="checkbox" data-s="god"' + (S.god ? ' checked' : '') + '>Бессмертие отряда</label>';
    return h;
  }

  function renderWorld() {
    return '<label class="t"><input type="checkbox" data-s="through"' + (S.through ? ' checked' : '') + '>Ходить сквозь стены</label>' +
      '<label class="t"><input type="checkbox" data-s="noEncounter"' + (S.noEncounter ? ' checked' : '') + '>Без случайных встреч</label>' +
      '<div class="row">Скорость ходьбы <select data-f="speed">' + [0, 1, 2, 3].map(function (v) { return '<option value="' + v + '"' + (S.speed === v ? ' selected' : '') + '>' + (v ? '+' + v : 'обычная') + '</option>'; }).join('') + '</select></div>' +
      '<div class="row"><button data-a="save"' + (inGame() && SceneManager._scene instanceof Scene_Map ? '' : ' disabled') + '>Сохранить игру здесь</button><span class="dim">Работает на карте, даже где сохранение запрещено.</span></div>';
  }

  var varQ = '';
  function renderVars() {
    if (!inGame()) return '<div class="card">Начните или загрузите игру.</div>';
    var h = '<div class="card warn">Осторожно: переключатели и переменные управляют сюжетом и квестами. Неверное значение может сломать прохождение — сохраните игру перед изменением.</div>' +
      '<input type="search" data-f="vq" placeholder="Поиск по названию" value="' + esc(varQ) + '"><table>';
    var n = 0;
    ($dataSystem.switches || []).forEach(function (name, id) {
      if (!id || !name || n > 200 || (varQ && name.toLowerCase().indexOf(varQ.toLowerCase()) < 0)) return; n++;
      h += '<tr><td><span class="dim">S' + id + '</span> ' + esc(name) + '</td><td><label class="t"><input type="checkbox" data-sw="' + id + '"' + ($gameSwitches.value(id) ? ' checked' : '') + '>вкл</label></td></tr>';
    });
    ($dataSystem.variables || []).forEach(function (name, id) {
      if (!id || !name || n > 400 || (varQ && name.toLowerCase().indexOf(varQ.toLowerCase()) < 0)) return; n++;
      h += '<tr><td><span class="dim">V' + id + '</span> ' + esc(name) + '</td><td><input type="number" data-var="' + id + '" value="' + Number($gameVariables.value(id)) + '"></td></tr>';
    });
    return h + '</table>';
  }

  function render() {
    if (!open) return;
    root.querySelectorAll('.tabs button').forEach(function (b) { b.classList.toggle('a', b.dataset.t === tab); });
    var y = body.scrollTop;
    body.innerHTML = { party: renderParty, items: renderItems, battle: renderBattle, world: renderWorld, vars: renderVars }[tab]();
    var k = body.querySelector('select[data-f=kind]'); if (k) k.value = itemKind;
    body.scrollTop = y;
  }

  root.addEventListener('click', function (e) {
    // Form controls report through 'change'; re-rendering here would destroy them first.
    if (e.target.closest('input,select,label,textarea')) return;
    onClick(e);
  });
  var onClick = guard(function (e) {
    var t = e.target;
    if (t.closest('[data-x]')) { toggle(false); return; }
    var tb = t.closest('[data-t]'); if (tb) { tab = tb.dataset.t; return; }
    var b = t.closest('[data-a]'); if (!b || b.disabled) return;
    var a = b.dataset.a, i = +b.dataset.i;
    if (a === 'healAll') { $gameParty.members().forEach(function (m) { m.recoverAll(); }); toast('Отряд вылечен'); }
    if (a === 'param') { var p = +b.dataset.p; $gameParty.members()[i].addParam(p, p < 2 ? 100 : 10); }
    if (a === 'gold') $gameParty.gainGold(10000);
    if (a === 'max') { var it = itemBy(b.dataset.k, +b.dataset.id); $gameParty.gainItem(it, $gameParty.maxItems(it) - $gameParty.numItems(it)); }
    if (a === 'giveAll') { allItems().forEach(function (x) { $gameParty.gainItem(x.it, $gameParty.maxItems(x.it) - $gameParty.numItems(x.it)); }); toast('Выдано'); }
    if (a === 'killAll' || a === 'killOne') {
      $gameTroop.members().forEach(function (en, j) { if (a === 'killAll' || j === i) { en.setHp(0); en.refresh(); if (en.performCollapse) en.performCollapse(); } });
      toast('Готово');
    }
    if (a === 'save') { toggle(false); SceneManager.push(Scene_Save); }
  });
  root.addEventListener('change', guard(function (e) {
    var t = e.target, v = t.type === 'checkbox' ? t.checked : t.value;
    if (t.dataset.s) { S[t.dataset.s] = v; persist(); toast(v ? 'Включено' : 'Выключено'); return; }
    if (t.dataset.sw) { $gameSwitches.setValue(+t.dataset.sw, !!v); return; }
    if (t.dataset.var) { $gameVariables.setValue(+t.dataset.var, Number(v) || 0); return; }
    var f = t.dataset.f, i = +t.dataset.i, n = Math.max(0, Math.floor(Number(v) || 0));
    if (f === 'hp') $gameParty.members()[i].setHp(Math.min(n, $gameParty.members()[i].mhp));
    if (f === 'mp') $gameParty.members()[i].setMp(n);
    if (f === 'tp') $gameParty.members()[i].setTp(n);
    if (f === 'level') { var ac = $gameParty.members()[i]; ac.changeLevel(Math.max(1, Math.min(ac.maxLevel(), n)), false); }
    if (f === 'gold') $gameParty.gainGold(n - $gameParty.gold());
    if (f === 'count') { var it = itemBy(t.dataset.k, +t.dataset.id); $gameParty.gainItem(it, n - $gameParty.numItems(it)); }
    if (f === 'kind') itemKind = t.value;
    if (f === 'speed') { S.speed = +t.value; persist(); }
  }));
  root.addEventListener('input', function (e) {
    var t = e.target;
    if (t.dataset.f === 'q' || t.dataset.f === 'vq') {
      if (t.dataset.f === 'q') itemQ = t.value; else varQ = t.value;
      clearTimeout(t._t); t._t = setTimeout(function () { render(); var s = body.querySelector('input[type=search]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
    }
  });

  function toggle(state) {
    open = state === undefined ? !open : state;
    root.classList.toggle('on', open);
    if (open) render(); else { try { Input.clear(); TouchInput.clear(); } catch (e) {} }
  }
  document.addEventListener('keydown', function (e) { if (e.keyCode === KEY) { e.preventDefault(); toggle(); } }, true);
  window.RPGM_Cheats = { toggle: toggle, state: S };
})();
