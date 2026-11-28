/* RPGM Player — safe text extraction / application for RPG Maker MV & MZ data files.
 *
 * Only player-visible text is touched. Never touched: scripts (355/655/122), plugin
 * commands (356/357), comments (108/408 — plugins parse them), notes, file names,
 * switches/variables, event names, plugin parameters.
 *
 * Usage: TR.collect(files, opt) -> Set of source segments
 *        TR.apply(files, opt, memory) -> { out: {path: newData}, report }
 */
var TR = (function () {
  'use strict';

  // Control codes kept verbatim: \C[2] \N<..> \I[5] \{ \} \. \| \! \> \< \^ \$ \\ , <tags>, %1, \n
  var CODE = /(\\[A-Za-z]+\[[^\]\n]*\]|\\[A-Za-z]+<[^>\n]*>|\\[A-Za-z]+|\\[{}.|!><^$\\]|<\/?[A-Za-z][^<>\n]{0,40}>|%\d+|\n)/g;
  var CJK = /[぀-ヿㇰ-ㇿ㐀-鿿豈-﫿ｦ-ﾟ가-힯]/;
  var LETTER = /[A-Za-zÀ-ɏͰ-ϿЀ-ӿ]/;

  var LATIN = /[A-Za-z\u00c0-\u024f]/, CYR = /[\u0400-\u04ff]/;
  function hasSource(s, src) {
    if (src === 'ja' || src === 'zh' || src === 'ko') return CJK.test(s);
    if (src === 'ru' || src === 'uk') return CYR.test(s);
    if (src === 'auto') return LETTER.test(s) || CJK.test(s);
    return LATIN.test(s);
  }

  /** Splits text into [{code:true,s}|{code:false,s}] parts. */
  function split(s) {
    var parts = [], last = 0, m;
    CODE.lastIndex = 0;
    while ((m = CODE.exec(s))) {
      if (m.index > last) parts.push({ code: false, s: s.slice(last, m.index) });
      parts.push({ code: true, s: m[0] });
      last = m.index + m[0].length;
    }
    if (last < s.length) parts.push({ code: false, s: s.slice(last) });
    return parts;
  }

  /** Visible width: codes are invisible except icons (\I[n] ~ 2 chars). */
  function width(s) {
    var w = 0;
    split(s).forEach(function (p) {
      if (p.code) { if (/^\\I\[/i.test(p.s)) w += 2; }
      else for (var i = 0; i < p.s.length; i++) w += CJK.test(p.s[i]) ? 2 : 1;
    });
    return w;
  }

  function Ctx(mode, opt, memory) {
    this.mode = mode; this.opt = opt; this.mem = memory || {}; this.set = {};
    this.src = opt.src || 'ja';
    this.stats = { blocks: 0, lines: 0, missing: 0, fallback: 0 };
  }

  /** Whole phrase with codes replaced by {0}, {1}… (leading/trailing codes stay outside). */
  function template(s) {
    var parts = split(s), pre = '', suf = '', codes = [], tpl = '', noTpl = false;
    while (parts.length && (parts[0].code || !parts[0].s.trim())) pre += parts.shift().s;
    while (parts.length && (parts[parts.length - 1].code || !parts[parts.length - 1].s.trim())) suf = parts.pop().s + suf;
    parts.forEach(function (p) {
      if (p.code) { tpl += '{' + codes.length + '}'; codes.push(p.s); }
      else { if (/\{\d+\}/.test(p.s)) noTpl = true; tpl += p.s; }
    });
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(tpl);
    return { pre: pre + m[1], core: m[2], suf: m[3] + suf, codes: codes, noTpl: noTpl };
  }

  /** Every placeholder exactly once, no invented ones. */
  function validTpl(t, n) {
    var found = t.match(/\{\d+\}/g) || [];
    if (found.length !== n) return false;
    for (var i = 0; i < n; i++) if (found.indexOf('{' + i + '}') < 0) return false;
    return true;
  }

  function clean(t) { return t.replace(/\s*\n\s*/g, ' ').trim(); }

  /** Translate one string, keeping codes and surrounding whitespace. */
  Ctx.prototype.text = function (s) {
    if (typeof s !== 'string' || !s || !hasSource(s, this.src)) return s;
    var tp = template(s), self = this;
    if (!hasSource(tp.core, this.src)) return s;
    if (this.mode === 'collect') {
      if (tp.noTpl) this.segments(s, true); else this.set[tp.core] = 1;
      return s;
    }
    var t = this.mem[tp.core];
    if (!tp.noTpl && typeof t === 'string' && t.trim() && validTpl(t, tp.codes.length)) {
      return tp.pre + clean(t).replace(/\{(\d+)\}/g, function (_, i) { return tp.codes[+i]; }) + tp.suf;
    }
    // Fallback: the translator lost a code, so translate the pieces between codes.
    if (this.mode === 'need') { if (tp.noTpl || typeof t === 'string') this.segments(s, true); return s; }
    if (typeof t === 'string' && !tp.noTpl) this.stats.fallback++;
    return this.segments(s, false);
  };

  Ctx.prototype.segments = function (s, collectOnly) {
    var self = this, changed = false;
    var out = split(s).map(function (p) {
      if (p.code || !hasSource(p.s, self.src)) return p.s;
      var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(p.s), core = m[2];
      if (collectOnly) { self.set[core] = 1; return p.s; }
      var t = self.mem[core];
      if (typeof t !== 'string' || !t.trim()) { self.stats.missing++; return p.s; }
      changed = true;
      return m[1] + clean(t) + m[3];
    }).join('');
    return changed ? out : s;
  };

  /** Multi-line text (descriptions, profiles): line by line, line count kept. */
  Ctx.prototype.multi = function (s) {
    if (typeof s !== 'string') return s;
    var self = this;
    return s.split('\n').map(function (l) { return self.text(l); }).join('\n');
  };

  function wrap(text, W) {
    var words = text.split(/ +/), lines = [], cur = '';
    words.forEach(function (w) {
      if (!w) return;
      var cand = cur ? cur + ' ' + w : w;
      if (cur && width(cand) > W) { lines.push(cur); cur = w; }
      else cur = cand;
    });
    if (cur) lines.push(cur);
    return lines.length ? lines : [''];
  }

  /** A message block (401/405 lines) -> array of chunks (arrays of lines). */
  Ctx.prototype.block = function (lines, opts) {
    var joinCJK = lines.some(function (l) { return CJK.test(l); });
    var joined = lines.join(joinCJK ? '' : ' ');
    if (!hasSource(joined, this.src)) return [lines];
    if (this.mode !== 'apply') { this.text(joined); return [lines]; }
    var t = this.text(joined);
    if (t === joined) return [lines];
    this.stats.blocks++;
    if (/<WordWrap>/i.test(joined)) return [[t]];
    var W = opts.width, max = opts.scroll ? 1e9 : Math.max(4, lines.length);
    var all = wrap(t, W), chunks = [];
    for (var i = 0; i < all.length; i += max) chunks.push(all.slice(i, i + max));
    this.stats.lines += all.length;
    return chunks;
  };

  function clone(o) { return JSON.parse(JSON.stringify(o)); }

  /** Event command list. Returns a new list. */
  Ctx.prototype.list = function (list) {
    if (!Array.isArray(list)) return list;
    var out = [], i = 0, self = this, dlg = this.opt.dialog;
    while (i < list.length) {
      var c = list[i];
      if (!c || typeof c !== 'object') { out.push(c); i++; continue; }
      if (dlg && (c.code === 101 || c.code === 105)) {
        var lineCode = c.code === 101 ? 401 : 405, j = i + 1, lines = [];
        while (j < list.length && list[j] && list[j].code === lineCode) { lines.push(String(list[j].parameters[0])); j++; }
        var head = clone(c);
        if (c.code === 101 && typeof head.parameters[4] === 'string') head.parameters[4] = self.text(head.parameters[4]);
        if (!lines.length) { out.push(head); i = j; continue; }
        var hasFace = c.code === 101 && head.parameters[0];
        var chunks = self.block(lines, { width: c.code === 105 ? 60 : (hasFace ? 44 : 54), scroll: c.code === 105 });
        var indent = list[i + 1].indent;
        chunks.forEach(function (chunk, k) {
          out.push(k === 0 ? head : clone(head));
          chunk.forEach(function (l) { out.push({ code: lineCode, indent: indent, parameters: [l] }); });
        });
        i = j; continue;
      }
      if (dlg && c.code === 102 && Array.isArray(c.parameters[0])) {
        c = clone(c); c.parameters[0] = c.parameters[0].map(function (s) { return self.text(s); });
      } else if (dlg && c.code === 402 && typeof c.parameters[1] === 'string') {
        c = clone(c); c.parameters[1] = self.text(c.parameters[1]);
      } else if (this.opt.database && (c.code === 320 || c.code === 324 || c.code === 325) && typeof c.parameters[1] === 'string') {
        c = clone(c); c.parameters[1] = c.code === 325 ? self.multi(c.parameters[1]) : self.text(c.parameters[1]);
      }
      out.push(c); i++;
    }
    return out;
  };

  var DB = {
    'actors.json': { text: ['name', 'nickname'], multi: ['profile'] },
    'classes.json': { text: ['name'] },
    'skills.json': { text: ['name', 'message1', 'message2'], multi: ['description'] },
    'items.json': { text: ['name'], multi: ['description'] },
    'weapons.json': { text: ['name'], multi: ['description'] },
    'armors.json': { text: ['name'], multi: ['description'] },
    'enemies.json': { text: ['name'] },
    'states.json': { text: ['name', 'message1', 'message2', 'message3', 'message4'] }
  };

  function base(path) { return path.split('/').pop().toLowerCase(); }

  /** Which files the translator reads. */
  function wanted(path) {
    var b = base(path);
    return /^map\d+\.json$/.test(b) || b === 'commonevents.json' || b === 'troops.json' || b === 'system.json' || !!DB[b];
  }

  Ctx.prototype.file = function (path, data) {
    var b = base(path), self = this, o = this.opt;
    if (/^map\d+\.json$/.test(b)) {
      data = clone(data);
      if (o.system && typeof data.displayName === 'string') data.displayName = self.text(data.displayName);
      (data.events || []).forEach(function (ev) {
        if (ev && ev.pages) ev.pages.forEach(function (pg) { pg.list = self.list(pg.list); });
      });
      return data;
    }
    if (b === 'commonevents.json') {
      return data.map(function (ce) { if (!ce) return ce; ce = clone(ce); ce.list = self.list(ce.list); return ce; });
    }
    if (b === 'troops.json') {
      return data.map(function (t) {
        if (!t) return t; t = clone(t);
        (t.pages || []).forEach(function (pg) { pg.list = self.list(pg.list); });
        return t;
      });
    }
    if (DB[b] && o.database) {
      var f = DB[b];
      return data.map(function (r) {
        if (!r) return r; r = clone(r);
        (f.text || []).forEach(function (k) { if (typeof r[k] === 'string') r[k] = self.text(r[k]); });
        (f.multi || []).forEach(function (k) { if (typeof r[k] === 'string') r[k] = self.multi(r[k]); });
        return r;
      });
    }
    if (b === 'system.json' && o.system) {
      data = clone(data);
      var arr = function (a) { return Array.isArray(a) ? a.map(function (s) { return typeof s === 'string' ? self.text(s) : s; }) : a; };
      if (typeof data.gameTitle === 'string') data.gameTitle = self.text(data.gameTitle);
      if (typeof data.currencyUnit === 'string') data.currencyUnit = self.text(data.currencyUnit);
      ['elements', 'skillTypes', 'weaponTypes', 'armorTypes', 'equipTypes'].forEach(function (k) { data[k] = arr(data[k]); });
      if (data.terms) {
        ['basic', 'commands', 'params'].forEach(function (k) { data.terms[k] = arr(data.terms[k]); });
        var m = data.terms.messages;
        if (m) Object.keys(m).forEach(function (k) { if (typeof m[k] === 'string') m[k] = self.text(m[k]); });
      }
      return data;
    }
    return data;
  };

  /** Structural fingerprint: everything except the text we are allowed to change. */
  function shape(path, data) {
    var codes = [];
    (function walk(x) {
      if (Array.isArray(x)) {
        if (x.length && x[0] && typeof x[0] === 'object' && 'code' in x[0]) {
          x.forEach(function (c) { if (c && c.code !== 401 && c.code !== 405 && c.code !== 101 && c.code !== 105) codes.push(c.code + ':' + c.indent + ':' + (c.code === 102 ? c.parameters[0].length : JSON.stringify(c.code === 402 ? c.parameters[0] : (c.code === 320 || c.code === 324 || c.code === 325) ? c.parameters[0] : c.parameters))); });
        } else x.forEach(walk);
      } else if (x && typeof x === 'object') Object.keys(x).forEach(function (k) { if (k !== 'note') walk(x[k]); });
    })(data);
    return codes.join('|');
  }

  function collect(files, opt) {
    var cx = new Ctx('collect', opt);
    Object.keys(files).forEach(function (p) { if (wanted(p)) cx.file(p, files[p]); });
    return Object.keys(cx.set);
  }

  /** Pieces needed for phrases whose translation lost a code (second round). */
  function need(files, opt, memory) {
    var cx = new Ctx('need', opt, memory);
    Object.keys(files).forEach(function (p) { if (wanted(p)) cx.file(p, files[p]); });
    return Object.keys(cx.set).filter(function (k) { return typeof memory[k] !== 'string'; });
  }

  function apply(files, opt, memory) {
    var cx = new Ctx('apply', opt, memory), out = {}, report = { files: 0, skipped: [] };
    Object.keys(files).forEach(function (p) {
      if (!wanted(p)) return;
      var before = JSON.stringify(files[p]), nd;
      try { nd = cx.file(p, files[p]); } catch (e) { report.skipped.push(p + ': ' + e.message); return; }
      var s = JSON.stringify(nd);
      if (s === before) return;
      try { JSON.parse(s); } catch (e) { report.skipped.push(p + ': JSON'); return; }
      if (shape(p, files[p]) !== shape(p, nd)) { report.skipped.push(p + ': структура'); return; }
      out[p] = s; report.files++;
    });
    report.stats = cx.stats;
    return { out: out, report: report };
  }

  return { collect: collect, need: need, apply: apply, template: template, validTpl: validTpl, wanted: wanted, split: split, width: width, wrap: wrap, hasSource: hasSource };
})();
if (typeof module !== 'undefined') module.exports = TR;
