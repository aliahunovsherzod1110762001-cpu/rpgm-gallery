"""Russian text normalisation for Silero: it only reads Cyrillic, so digits and Latin words
(names like "Yuki", "HP") are turned into Russian letters instead of failing the whole line."""
import re

_U = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять", "одиннадцать",
      "двенадцать", "тринадцать", "четырнадцать", "пятнадцать", "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_T = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто"]
_H = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот", "восемьсот", "девятьсот"]


def _tri(n, fem=False):
    w = [_H[n // 100]]
    r = n % 100
    if r < 20:
        u = _U[r]
    else:
        w.append(_T[r // 10])
        u = _U[r % 10]
    if fem and u in ("один", "два"):
        u = {"один": "одна", "два": "две"}[u]
    w.append(u)
    return [x for x in w if x]


def _form(n, one, few, many):
    n = n % 100
    if 11 <= n <= 19:
        return many
    n %= 10
    return one if n == 1 else few if 2 <= n <= 4 else many


def number(n: int) -> str:
    if n == 0:
        return "ноль"
    if n >= 10 ** 9:
        return " ".join(number(int(d)) for d in str(n))
    w = []
    m, rest = divmod(n, 10 ** 6)
    if m:
        w += _tri(m) + [_form(m, "миллион", "миллиона", "миллионов")]
    t, u = divmod(rest, 1000)
    if t:
        w += _tri(t, fem=True) + [_form(t, "тысяча", "тысячи", "тысяч")]
    w += _tri(u)
    return " ".join(w)


_DI = [("shch", "щ"), ("sch", "щ"), ("tch", "ч"), ("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"),
       ("ya", "я"), ("yu", "ю"), ("yo", "ё"), ("ye", "е"), ("ee", "и"), ("oo", "у"), ("th", "т"), ("ph", "ф"),
       ("ck", "к"), ("qu", "кв"), ("ai", "ай"), ("ay", "эй"), ("ei", "эй"), ("ey", "эй"), ("ou", "ау")]
_SI = {"a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "х", "i": "и", "j": "дж", "k": "к",
       "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
       "w": "в", "x": "кс", "y": "и", "z": "з"}
_ABBR = {"hp": "эйч пи", "mp": "эм пи", "sp": "эс пи", "tp": "ти пи", "ok": "окей", "exp": "экспа", "lv": "уровень",
         "lvl": "уровень", "atk": "атака", "def": "защита", "vs": "против", "mr": "мистер", "ms": "мисс", "mrs": "миссис"}


def latin_word(w: str) -> str:
    lo = w.lower()
    if lo in _ABBR:
        return _ABBR[lo]
    out, i = [], 0
    while i < len(lo):
        for a, b in _DI:
            if lo.startswith(a, i):
                out.append(b)
                i += len(a)
                break
        else:
            ch = lo[i]
            if ch == "c" and i + 1 < len(lo) and lo[i + 1] in "eiy":
                out.append("с")
            elif ch == "y" and i == 0:
                out.append("й")
            elif ch == "e" and i == len(lo) - 1 and len(lo) > 3:
                pass  # silent final e: "Paige" → "Пэйг"
            else:
                out.append(_SI.get(ch, ch))
            i += 1
    return "".join(out)


def normalize(text: str) -> str:
    t = re.sub(r"\d+", lambda m: " " + number(int(m.group())) + " ", text)
    t = re.sub(r"[A-Za-z]+", lambda m: latin_word(m.group()), t)
    t = t.replace("%", " процентов ").replace("&", " и ").replace("+", " плюс ")
    return re.sub(r"[ \t]+", " ", t).strip()


def speakable(text: str) -> bool:
    return bool(re.search(r"[А-Яа-яЁё]", text))
