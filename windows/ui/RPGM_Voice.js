//=============================================================================
// RPGM_Voice.js — reads message text aloud with the system voices.
// Added by RPGM Translator. Remove it from the program ("Убрать озвучку").
//=============================================================================
/*:
 * @plugindesc Озвучка сообщений голосами Windows (RPGM Translator). F7 — вкл/выкл.
 * @target MZ
 * @author RPGM Translator
 *
 * @param lang
 * @param voice
 * @param rate
 * @param pitch
 * @param volume
 * @param names
 * @param choices
 * @param stop
 * @param perChar
 */
(function () {
  'use strict';
  var synth = window.speechSynthesis;
  if (!synth || typeof SpeechSynthesisUtterance === 'undefined' || typeof Window_Message === 'undefined') return;

  var P = {};
  try { P = PluginManager.parameters('RPGM_Voice') || {}; } catch (e) {}
  var num = function (v, d) { var n = parseFloat(v); return isNaN(n) ? d : n; };
  var cfg = {
    lang: String(P.lang || ''), voice: String(P.voice || ''),
    rate: num(P.rate, 1), pitch: num(P.pitch, 1), volume: num(P.volume, 1),
    names: P.names !== 'false', choices: P.choices === 'true', stop: P.stop !== 'false', perChar: P.perChar !== 'false'
  };
  var on = true;
  try { on = localStorage.getItem('RPGM_Voice_off') !== '1'; } catch (e) {}

  var voice = null;
  function pickVoice() {
    var vs = synth.getVoices() || [], i;
    voice = null;
    for (i = 0; i < vs.length && !voice; i++) if (vs[i].name === cfg.voice) voice = vs[i];
    if (cfg.lang) for (i = 0; i < vs.length && !voice; i++) if (vs[i].lang && vs[i].lang.toLowerCase().indexOf(cfg.lang.toLowerCase()) === 0) voice = vs[i];
  }
  pickVoice();
  if (synth.addEventListener) synth.addEventListener('voiceschanged', pickVoice);
  else synth.onvoiceschanged = pickVoice;

  function clean(win, text) {
    text = String(text || '');
    try { text = win.convertEscapeCharacters(text); } catch (e) {}
    return text
      .replace(/\x1b[A-Za-z]+\[[^\]]*\]/g, '')
      .replace(/\x1b[A-Za-z]+<[^>]*>/g, '')
      .replace(/\x1b[A-Za-z]+/g, '')
      .replace(/\x1b./g, '')
      .replace(/\\[A-Za-z]+\[[^\]]*\]/g, '')
      .replace(/\\./g, '')
      .replace(/<[^<>]{1,40}>/g, '')
      .replace(/[「」『』【】]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function hash(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return Math.abs(h); }

  /** Each character (by name or face) gets its own voice / pitch; narration uses the main voice. */
  function castFor(who) {
    if (!cfg.perChar || !who) return { voice: voice, pitch: cfg.pitch };
    var h = hash(who), lang = (voice && voice.lang) || cfg.lang, pool = [];
    (synth.getVoices() || []).forEach(function (v) {
      if (lang && v.lang && v.lang.slice(0, 2).toLowerCase() === lang.slice(0, 2).toLowerCase() && v.localService !== false) pool.push(v);
    });
    var v = pool.length ? pool[h % pool.length] : voice;
    var pitches = [0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 0.85];
    return { voice: v, pitch: Math.max(0.1, Math.min(2, cfg.pitch * pitches[(h >> 3) % pitches.length])) };
  }

  function say(text, queue, who) {
    if (!on || !text) return;
    try {
      if (!queue) synth.cancel();
      var u = new SpeechSynthesisUtterance(text), c = castFor(who);
      if (c.voice) { u.voice = c.voice; u.lang = c.voice.lang; } else if (cfg.lang) u.lang = cfg.lang;
      u.rate = cfg.rate; u.pitch = c.pitch; u.volume = cfg.volume;
      synth.speak(u);
    } catch (e) {}
  }

  var _start = Window_Message.prototype.startMessage;
  Window_Message.prototype.startMessage = function () {
    _start.apply(this, arguments);
    try {
      var s = clean(this, $gameMessage.allText());
      var name = $gameMessage.speakerName ? clean(this, $gameMessage.speakerName()) : '';
      var face = $gameMessage.faceName ? $gameMessage.faceName() + '#' + $gameMessage.faceIndex() : '';
      var who = name || face;
      if (!name && cfg.names && s) {
        // MV has no name box: "Name: text" / "【Name】text" / "Name「text」" prefixes are common.
        var m = /^([^:：「」。、.!?]{1,24})[:：]\s*/.exec(s);
        if (m) who = m[1];
      }
      if (cfg.names && name && s) s = name + '. ' + s;
      say(s, false, who);
    } catch (e) {}
  };

  var _term = Window_Message.prototype.terminateMessage;
  Window_Message.prototype.terminateMessage = function () {
    if (cfg.stop) { try { synth.cancel(); } catch (e) {} }
    return _term.apply(this, arguments);
  };

  if (typeof Window_ChoiceList !== 'undefined') {
    var _choice = Window_ChoiceList.prototype.start;
    Window_ChoiceList.prototype.start = function () {
      _choice.apply(this, arguments);
      if (!cfg.choices) return;
      try {
        var self = this, list = $gameMessage.choices().map(function (c) { return clean(self, c); }).filter(Boolean);
        say(list.join('. '), true);
      } catch (e) {}
    };
  }

  var toast = null, toastTimer = 0;
  function showToast(t) {
    try {
      if (!toast) {
        toast = document.createElement('div');
        toast.style.cssText = 'position:fixed;left:50%;top:16px;transform:translateX(-50%);z-index:999;padding:8px 16px;border-radius:10px;background:rgba(0,0,0,.75);color:#fff;font:600 16px sans-serif;pointer-events:none;transition:opacity .3s';
        document.body.appendChild(toast);
      }
      toast.textContent = t; toast.style.opacity = '1';
      clearTimeout(toastTimer); toastTimer = setTimeout(function () { toast.style.opacity = '0'; }, 1500);
    } catch (e) {}
  }
  document.addEventListener('keydown', function (e) {
    if (e.keyCode !== 118) return; // F7
    on = !on;
    try { localStorage.setItem('RPGM_Voice_off', on ? '0' : '1'); } catch (er) {}
    if (!on) { try { synth.cancel(); } catch (er) {} }
    showToast(on ? 'Озвучка: включена (F7)' : 'Озвучка: выключена (F7)');
  });
})();
