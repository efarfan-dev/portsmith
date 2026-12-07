"""source saved in an older encoding -> read it as what it is, keep a UTF-8 copy.

the bytes alone can't say the encoding: the same bytes are valid Chinese, Cyrillic and
Western European. so we pick one for the whole project, only when exactly one reading looks real:

* every non-UTF-8 file decodes with no error
* the letters come out the way that language writes them
* enough of that language's commonest letters show up

none or two pass -> no guess, the upload is refused.
"""

import re
from typing import Optional

# commonest letters per language, to tell real text from bytes that just decode.
_SIMPLIFIED = set(
    "的一是不了人我在有他这为之大来以个中上们到说国和地也子时道出而要于就下得可你年生自会那后能对着事其里所去行过家十用发天如然作方成者多日都三小"
    "二无同么经法当起与好看学进种将还分此心前面又定见只主没公从数入表点结函指针节链组元素插删查找输返回值初始化空间长度位置顺序存储构建操作算法栈队列树图"
)
_TRADITIONAL = set(
    "的一是不了人我在有他這為之大來以個中上們到說國和地也子時道出而要於就下得可你年生自會那後能對著事其裡所去行過家十用發天如然作方成者多日都三小"
    "二無同麼經法當起與好看學進種將還分此心前面又定見只主沒公從數入表點結函指針節鏈組元素插刪查找輸返回值初始化空間長度位置順序存儲構建操作演算法堆疊佇列樹圖"
)
_HANGUL = set("이다는을의에가하한를로고서도지기리으인과해있었것수들그정자아나대시부어사전제일")
_CYRILLIC_COMMON = set("оеаинтсрвлкмдпуяыьгзбчйхжшюцщэфъё")
_WESTERN = set("áàâãäåæçéèêëíìîïñóòôõöøúùûüýÿßÁÀÂÃÄÅÆÇÉÈÊËÍÌÎÏÑÓÒÔÕÖØÚÙÛÜÝ")
_WESTERN_MARKS = set("¡¿ºª«»°€“”‘’–—…·´¨`^~ ")


def _high(text: str) -> list[str]:
    return [character for character in text if ord(character) > 127]


def _share(characters: list[str], wanted) -> float:
    return sum(1 for character in characters if wanted(character)) / len(characters) if characters else 0.0


def _cjk(character: str) -> bool:
    code = ord(character)
    return 0x4E00 <= code <= 0x9FFF or 0x3000 <= code <= 0x303F or 0xFF00 <= code <= 0xFFEF


def _kana(character: str) -> bool:
    return 0x3040 <= ord(character) <= 0x30FF


def _hangul(character: str) -> bool:
    return 0xAC00 <= ord(character) <= 0xD7AF


def _cyrillic(character: str) -> bool:
    return 0x0400 <= ord(character) <= 0x045F


def _beside(text: str, wanted, neighbour) -> float:
    """share of `wanted` letters with a `neighbour` letter right before or after."""
    found = [
        (index > 0 and neighbour(text[index - 1])) or (index + 1 < len(text) and neighbour(text[index + 1]))
        for index, character in enumerate(text)
        if wanted(character)
    ]
    return sum(found) / len(found) if found else 0.0


def _plain_letter(character: str) -> bool:
    return character.isascii() and character.isalpha()


# asked twice: all files together (strict) and each file alone (looser, one short file isn't
# typical text). limits set from real Chinese, Portuguese and Spanish projects.
def _chinese(text: str, common: set, alone: bool) -> bool:
    high = _high(text)
    return (
        _share(high, _cjk) >= (0.9 if alone else 0.98)
        # Portuguese read as GBK -> all hanzi, none of the common ones. weakest real file: 34%.
        and _share(high, common.__contains__) >= (0.15 if alone else 0.25)
        and _share(high, _kana) < (0.1 if alone else 0.02)
    )


def _japanese(text: str, alone: bool) -> bool:
    high = _high(text)
    return _share(high, lambda c: _cjk(c) or _kana(c)) >= (0.9 if alone else 0.98) and _share(high, _kana) >= (
        0.1 if alone else 0.2
    )


def _korean(text: str, alone: bool) -> bool:
    high = _high(text)
    return _share(high, lambda c: _hangul(c) or _cjk(c)) >= (0.9 if alone else 0.98) and _share(
        high, _HANGUL.__contains__
    ) >= (0.1 if alone else 0.2)


def _russian(text: str, alone: bool) -> bool:
    high = _high(text)
    letters = [character for character in high if _cyrillic(character)]
    return (
        _share(high, _cyrillic) >= (0.9 if alone else 0.95)
        and _share(letters, str.islower) >= (0.5 if alone else 0.6)
        and _share([c.lower() for c in letters], _CYRILLIC_COMMON.__contains__) >= (0.9 if alone else 0.95)
        # lone Cyrillic letter inside a plain word -> a misread accented letter
        and _beside(text, _cyrillic, _cyrillic) >= (0.6 if alone else 0.8)
        and _beside(text, _cyrillic, _plain_letter) < (0.5 if alone else 0.3)
    )


def _western(text: str, alone: bool) -> bool:
    high = _high(text)
    letters = [character for character in high if character in _WESTERN]
    return (
        _share(high, lambda c: c in _WESTERN or c in _WESTERN_MARKS) >= (0.9 if alone else 0.98)
        and bool(letters)
        # accented letter inside a plain word. Chinese read this way: 16%. weakest real Portuguese: 50%.
        and _beside(text, _WESTERN.__contains__, _plain_letter) >= (0.4 if alone else 0.6)
    )


# (Python's name, what people call it, the test its text must pass), tried in order.
READINGS = (
    ("gb18030", "GBK (Simplified Chinese)", lambda text, alone: _chinese(text, _SIMPLIFIED, alone)),
    ("big5", "Big5 (Traditional Chinese)", lambda text, alone: _chinese(text, _TRADITIONAL, alone)),
    ("shift_jis", "Shift-JIS (Japanese)", _japanese),
    ("euc_jp", "EUC-JP (Japanese)", _japanese),
    ("euc_kr", "EUC-KR (Korean)", _korean),
    ("cp1251", "Windows-1251 (Cyrillic)", _russian),
    ("koi8_r", "KOI8-R (Cyrillic)", _russian),
    ("cp1252", "Windows-1252 (Western European)", _western),
)
NAMES = {reading[0]: reading[1] for reading in READINGS}
ENOUGH = 4  # fewer non-English letters than this -> too little to tell


def is_utf8(raw: bytes) -> bool:
    """can these bytes be read as UTF-8?"""
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return True


def recognise(raws: list[bytes]) -> tuple[Optional[str], list[str]]:
    """the one encoding these files use, and every reading that passed.

    encoding is None unless exactly one passed.
    """
    passed = []
    for encoding, _, looks_like_the_language in READINGS:
        try:
            texts = [raw.decode(encoding) for raw in raws]
        except UnicodeDecodeError:
            continue
        # together and file by file: one odd file among many would get drowned out.
        # a file with too little to tell only has to decode.
        whole = "\n".join(texts)
        each = [text for text in texts if len(_high(text)) >= ENOUGH]
        if (
            len(_high(whole)) >= ENOUGH
            and looks_like_the_language(whole, False)
            and all(looks_like_the_language(text, True) for text in each)
        ):
            passed.append(encoding)
    return (passed[0] if len(passed) == 1 else None), passed


def prints_it(text: str) -> bool:
    """true when non-English text is outside comments: in printed text or in a name.

    a comment changes nothing. text in quotes changes what the program prints, so we say it apart.
    """
    from mission_control_next.llvm_clang.translation_tokens import INCLUDE_CHECK_TOKENS, tokens

    try:
        read = tokens(text.encode(), INCLUDE_CHECK_TOKENS)
    except (ValueError, UnicodeError):
        return True  # not read to the end -> count it as the case that matters more
    return any(token["kind"] != "comment" and re.search(r"[^\x00-\x7f]", token["text"]) for token in read)


def to_utf8(files: dict[str, bytes], is_source) -> tuple[dict[str, bytes], dict[str, dict]]:
    """convert every non-UTF-8 source file, and say what changed.

    returns (files, {path: {"from": encoding, "prints": bool}}). encoding unknown -> files untouched,
    nothing recorded, the caller refuses them.
    """
    older = {name: raw for name, raw in files.items() if is_source(name) and not is_utf8(raw) and b"\0" not in raw}
    if not older:
        return files, {}
    encoding, _ = recognise(list(older.values()))
    if encoding is None:
        return files, {}
    result, changed = dict(files), {}
    for name, raw in older.items():
        text = raw.decode(encoding)
        result[name] = text.encode()
        changed[name] = {"from": encoding, "prints": prints_it(text)}
    return result, changed


def note(converted: dict[str, dict]) -> Optional[str]:
    """one paragraph on what got converted, for the plan and the run log. None if nothing."""
    if not converted:
        return None
    count = len(converted)
    printed = sum(1 for entry in converted.values() if entry["prints"])
    name = NAMES[next(iter(converted.values()))["from"]]
    text = (
        "%d source file%s saved as %s, not UTF-8. Portsmith reads and builds UTF-8 copies; your upload is kept as it arrived."
        % (
            count,
            " was" if count == 1 else "s were",
            name,
        )
    )
    if printed == 0:
        return text + " The text concerned is all in comments, so nothing the program does changes."
    return text + (
        " In %d of them that text is also inside quotes or names, not only in comments: the program built here "
        "prints it as UTF-8, on the original machine and on the target alike." % printed
    )
