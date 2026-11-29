"""Source saved in an older encoding, read as what it is and kept as UTF-8.

Half of the real projects with comments in another language that we tried could not be uploaded:
their source is saved as GBK or Windows Western European, not UTF-8. Everything in Portsmith reads
source as UTF-8, so such a project is converted once, at upload, and the conversion is written
down. The original upload is kept as it arrived.

Which encoding a file is in cannot be read off the file: the same bytes are valid Chinese, valid
Cyrillic and valid Western European. So the choice is made for the whole project, from all its
files that are not UTF-8, and only when exactly one reading looks like a language:

* the bytes must decode under it with no error, in every such file;
* the characters that come out must be the kind that language writes, laid out the way it writes
  them (Chinese in pairs of bytes, an accented letter inside a word of plain letters, Cyrillic in
  runs of mostly small letters);
* and they must include enough of that language's commonest characters.

When no reading passes, or two do, nothing is guessed and the upload is refused as before.
"""

import re
from typing import Optional

# The commonest characters of each language, enough to tell real text from bytes that merely decode.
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
    """Of the characters `wanted` picks, the share with a character `neighbour` picks right before or after."""
    found = [
        (index > 0 and neighbour(text[index - 1])) or (index + 1 < len(text) and neighbour(text[index + 1]))
        for index, character in enumerate(text)
        if wanted(character)
    ]
    return sum(found) / len(found) if found else 0.0


def _plain_letter(character: str) -> bool:
    return character.isascii() and character.isalpha()


# Each test is asked twice: of the project's files taken together, strictly, and of each file alone, more
# loosely, because one short file is not typical text ("é" is a whole word in Portuguese). The looser
# figures were set from two real Chinese projects (320 files) and three Portuguese and Spanish ones:
# the weakest real file still stands well clear of the strongest misread one.
def _chinese(text: str, common: set, alone: bool) -> bool:
    high = _high(text)
    return (
        _share(high, _cjk) >= (0.9 if alone else 0.98)
        # A Portuguese file read as GBK is all hanzi and none of the common ones; the weakest real file had 34%.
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
        # Written in runs: a lone Cyrillic letter inside a word of plain letters is an accented letter misread.
        and _beside(text, _cyrillic, _cyrillic) >= (0.6 if alone else 0.8)
        and _beside(text, _cyrillic, _plain_letter) < (0.5 if alone else 0.3)
    )


def _western(text: str, alone: bool) -> bool:
    high = _high(text)
    letters = [character for character in high if character in _WESTERN]
    return (
        _share(high, lambda c: c in _WESTERN or c in _WESTERN_MARKS) >= (0.9 if alone else 0.98)
        and bool(letters)
        # An accented letter sits inside a word of plain letters. Chinese read this way reached 16%;
        # the weakest real Portuguese file, with two such letters, had 50%.
        and _beside(text, _WESTERN.__contains__, _plain_letter) >= (0.4 if alone else 0.6)
    )


# (name Python decodes by, what a person calls it, the test its decoded text must pass), tried in this order.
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
ENOUGH = 4  # with fewer non-English characters than this in all, there is too little to tell by


def is_utf8(raw: bytes) -> bool:
    """Check whether source bytes can be read as UTF-8."""
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return True


def recognise(raws: list[bytes]) -> tuple[Optional[str], list[str]]:
    """The one encoding these files are saved in, and every reading that passed.

    The encoding is None unless exactly one reading passed: with none there is nothing to go on,
    and with two the files could be either.
    """
    passed = []
    for encoding, _, looks_like_the_language in READINGS:
        try:
            texts = [raw.decode(encoding) for raw in raws]
        except UnicodeDecodeError:
            continue
        # Taken together, and file by file: one file in another encoding among many would be drowned out
        # by the rest and read as their language. (A Portuguese file is valid GBK, and comes out as hanzi.)
        # A file with too little to tell by only has to decode.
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
    """True when the file has non-English text outside its comments: in what the program prints, or in a name.

    Converting a comment changes nothing a program does. Converting text inside quotes changes the
    bytes the program prints, so the two are told apart and said separately.
    """
    from mission_control_next.llvm_clang.translation_tokens import INCLUDE_CHECK_TOKENS, tokens

    try:
        read = tokens(text.encode(), INCLUDE_CHECK_TOKENS)
    except (ValueError, UnicodeError):
        return True  # not read to the end: counted as the case that matters more
    return any(token["kind"] != "comment" and re.search(r"[^\x00-\x7f]", token["text"]) for token in read)


def to_utf8(files: dict[str, bytes], is_source) -> tuple[dict[str, bytes], dict[str, dict]]:
    """The files with every source file that is not UTF-8 converted, and what was converted.

    Returns (files, {path: {"from": encoding, "prints": bool}}). When the encoding cannot be told,
    the files come back untouched and nothing is recorded; the caller refuses them as it always did.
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
    """One plain paragraph on what was converted, for the plan and the run's log. None when nothing was."""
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
