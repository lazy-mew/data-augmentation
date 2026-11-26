import json
import re
import unicodedata
from pathlib import Path

from .base import Augmenter, Param, register

DATA = Path(__file__).parent / "data"
VI_CHARS = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.I)
WORD_RE = re.compile(r"^(\W*)(.*?)(\W*)$", re.S)


def _build_map(file: str) -> dict:
    groups = json.loads((DATA / file).read_text(encoding="utf-8"))
    m: dict = {}
    for g in groups:
        for w in g:
            m.setdefault(w, set()).update(x for x in g if x != w)
    return {k: sorted(v) for k, v in m.items()}


SYN = {"en": _build_map("synonyms_en.json"), "vi": _build_map("synonyms_vi.json")}
_wn = None


def _wordnet():
    global _wn
    if _wn is None:
        try:
            from nltk.corpus import wordnet  # tuỳ chọn
            wordnet.ensure_loaded()
            _wn = wordnet
        except Exception:
            _wn = False
    return _wn


def detect_lang(text: str, forced: str = "auto") -> str:
    if forced in ("en", "vi"):
        return forced
    return "vi" if VI_CHARS.search(text) else "en"


def synonyms(key: str, lang: str) -> list:
    syns = set(SYN[lang].get(key, ()))
    if lang == "en" and " " not in key:
        wn = _wordnet()
        if wn:
            for s in wn.synsets(key)[:2]:
                for lem in s.lemmas():
                    n = lem.name().lower()
                    if n.isalpha() and n != key:
                        syns.add(n)
    return sorted(syns)


def split_word(w: str):
    m = WORD_RE.match(w)
    return m.group(1), m.group(2), m.group(3)


def match_case(orig: str, new: str) -> str:
    if len(orig) > 1 and orig.isupper():
        return new.upper()
    if orig[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def candidates(words, lang):
    """Các vị trí có đồng nghĩa: (start, length, [synonyms]); thử cụm 2 từ trước rồi từ đơn."""
    out, i = [], 0
    while i < len(words):
        _, core, suf = split_word(words[i])
        if i + 1 < len(words) and core and not suf:
            _, core2, _ = split_word(words[i + 1])
            s = synonyms(f"{core} {core2}".lower(), lang) if core2 else []
            if s:
                out.append((i, 2, s))
                i += 2
                continue
        s = synonyms(core.lower(), lang) if core else []
        if s:
            out.append((i, 1, s))
        i += 1
    return out


def replace_span(words, start, length, syn):
    pre = split_word(words[start])[0]
    suf = split_word(words[start + length - 1])[2]
    orig = " ".join(split_word(w)[1] for w in words[start:start + length])
    words[start:start + length] = [pre + match_case(orig, syn) + suf]


def _n(ratio, total, minimum=1):
    return max(minimum, round(ratio * total))


@register
class SynonymReplace(Augmenter):
    name, label, media = "synonym_replace", "Thay từ đồng nghĩa", "text"
    description = "Thay một số từ bằng từ đồng nghĩa (từ điển Anh/Việt có sẵn, mở rộng được trong data/*.json)."
    params = [Param("ratio", "Tỉ lệ từ thay", "float", 0.25, 0.05, 1.0, 0.05)]

    def apply(self, text, p, rng):
        lang = detect_lang(text, p["_lang"])
        words = text.split()
        cands = candidates(words, lang)
        if not cands:
            return text
        chosen = rng.sample(cands, min(len(cands), _n(p["ratio"], len(words))))
        for start, length, syns in sorted(chosen, key=lambda c: -c[0]):
            replace_span(words, start, length, rng.choice(syns))
        return " ".join(words)


@register
class RandomDelete(Augmenter):
    name, label, media = "random_delete", "Xoá từ ngẫu nhiên", "text"
    description = "Xoá ngẫu nhiên một số từ (luôn giữ lại ít nhất 1 từ)."
    params = [Param("ratio", "Xác suất xoá mỗi từ", "float", 0.1, 0.02, 0.5, 0.02)]

    def apply(self, text, p, rng):
        words = text.split()
        if len(words) < 2:
            return text
        keep = [w for w in words if rng.random() > p["ratio"]]
        return " ".join(keep or [rng.choice(words)])


@register
class RandomSwap(Augmenter):
    name, label, media = "random_swap", "Đổi chỗ từ", "text"
    description = "Hoán đổi vị trí của các cặp từ ngẫu nhiên."
    params = [Param("n_swaps", "Số lần đổi chỗ", "int", 1, 1, 10, 1)]

    def apply(self, text, p, rng):
        words = text.split()
        if len(words) < 2:
            return text
        for _ in range(p["n_swaps"]):
            i, j = rng.sample(range(len(words)), 2)
            words[i], words[j] = words[j], words[i]
        return " ".join(words)


@register
class RandomInsert(Augmenter):
    name, label, media = "random_insert", "Chèn từ đồng nghĩa", "text"
    description = "Chèn từ đồng nghĩa của một từ có sẵn vào vị trí ngẫu nhiên."
    params = [Param("n_inserts", "Số từ chèn", "int", 1, 1, 10, 1)]

    def apply(self, text, p, rng):
        lang = detect_lang(text, p["_lang"])
        words = text.split()
        for _ in range(p["n_inserts"]):
            cands = candidates(words, lang)
            if not cands:
                break
            _, _, syns = rng.choice(cands)
            words.insert(rng.randint(0, len(words)), rng.choice(syns))
        return " ".join(words)


@register
class CaseChange(Augmenter):
    name, label, media = "case_change", "Đổi hoa/thường", "text"
    description = "Đổi kiểu chữ: thường, HOA, Title Case hoặc ngẫu nhiên."
    params = [Param("mode", "Kiểu", "select", "random", options=["random", "lower", "upper", "title"])]

    def apply(self, text, p, rng):
        mode = p["mode"] if p["mode"] != "random" else rng.choice(["lower", "upper", "title"])
        return {"lower": text.lower, "upper": text.upper, "title": text.title}[mode]()


@register
class Typo(Augmenter):
    name, label, media = "typo", "Nhiễu ký tự (typo)", "text"
    description = "Giả lập lỗi gõ: đổi chỗ, xoá hoặc nhân đôi ký tự."
    params = [Param("ratio", "Tỉ lệ từ bị lỗi", "float", 0.15, 0.02, 0.8, 0.02)]

    def apply(self, text, p, rng):
        words = text.split()
        for k, w in enumerate(words):
            pre, core, suf = split_word(w)
            if len(core) < 3 or rng.random() > p["ratio"]:
                continue
            i = rng.randint(0, len(core) - 2)
            op = rng.choice(["swap", "delete", "dup"])
            if op == "swap":
                core = core[:i] + core[i + 1] + core[i] + core[i + 2:]
            elif op == "delete":
                core = core[:i] + core[i + 1:]
            else:
                core = core[:i + 1] + core[i] + core[i + 1:]
            words[k] = pre + core + suf
        return " ".join(words)


def strip_diacritics(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFC", "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"))


@register
class RemoveDiacritics(Augmenter):
    name, label, media = "remove_diacritics", "Bỏ dấu (tiếng Việt)", "text"
    description = "Bỏ dấu ở một số từ, giả lập người dùng gõ không dấu."
    params = [Param("ratio", "Tỉ lệ từ bị bỏ dấu", "float", 0.5, 0.05, 1.0, 0.05)]

    def apply(self, text, p, rng):
        return " ".join(strip_diacritics(w) if rng.random() <= p["ratio"] else w for w in text.split())
