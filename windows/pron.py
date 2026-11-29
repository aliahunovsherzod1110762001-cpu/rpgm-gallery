"""«Произношение»: replacement rules applied to every line before it is spoken.

  слово = замена              whole word, any letter case
  /шаблон/флаги = замена      regular expression (JavaScript style: $1, $2 …; flag i = any case)
  # comment

Example (Google/Windows voices take "пол." for an abbreviation and swallow the pause):
  /([а-яА-ЯёЁa-zA-Z]{2,})\\./ = $1 .
"""
import re

RX = re.compile(r"^/(.+)/([a-z]*)\s*=\s?(.*)$")


def parse(src: str):
    rules, errors = [], []
    for n, line in enumerate((src or "").splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = RX.match(s)
        try:
            if m:
                pat, flags, rep = m.groups()
                f = re.IGNORECASE if "i" in flags else 0
                rep = re.sub(r"\$(\d+)", r"\\g<\1>", rep.replace("\\", "\\\\")).replace("$&", r"\g<0>")
                rules.append((re.compile(pat, f), rep))
            elif "=" in s:
                left, rep = s.split("=", 1)
                left = left.strip()
                if not left:
                    continue
                pat = (r"(?<!\w)" if left[0].isalnum() else "") + re.escape(left) + (r"(?!\w)" if left[-1].isalnum() else "")
                rules.append((re.compile(pat, re.IGNORECASE), rep.strip().replace("\\", "\\\\")))
            else:
                errors.append(f"строка {n}: нет знака «=»")
        except re.error as e:
            errors.append(f"строка {n}: ошибка в шаблоне — {e}")
    return rules, errors


def apply(text: str, rules) -> str:
    for rx, rep in rules:
        try:
            text = rx.sub(rep, text)
        except (re.error, IndexError):
            continue
    return text
