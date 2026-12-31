"""EPUB에서 글을 꺼내고, 번역과 어휘를 적은 초안을 검사하고, 결과 파일을 만든다. Python 3.9 이상이면 추가 설치 없이 돈다.

  python gloss.py extract <책.epub> [--out <폴더>]   글을 꺼낸다. 폴더를 정하지 않으면 gloss-output/<EPUB 이름>
  python gloss.py check <폴더> [장 …]                초안을 검사한다. 장을 적지 않으면 모든 장의 상태를 본다
  python gloss.py build <폴더> --model <모델 이름>   끝난 장으로 result/를 만든다
"""
import argparse
import hashlib
import json
import posixpath
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

MAX_SEGMENT = 500
MAX_SHOWN = 60

# ---------------------------------------------------------------- 어휘에서 빼는 단어

EXCLUDED = set("""
a an the this that these those some any all both each every either neither another no
i me you he him she her it we us they them em my your his its our their yours hers ours theirs
myself yourself yourselves himself herself itself ourselves themselves oneself thou thee thy thine ye
nothing something anything everything nobody somebody anybody everybody none someone anyone everyone one ones one's
who whom whose which what whoever whomever whatever whichever
be am is are was were been being tis would could should shall may must ought cannot
of to at from with for into onto upon unto during among amongst against except toward towards beside
in on up out down off over about through round around across along above below under underneath near past by between within
without beyond before after behind inside outside
and or but nor because although though than until till as if while whilst here there away when where why how so
many much more most few fewer less least several other such not
yes aye nay please hey hello hallo hullo goodbye oh ah aha ha ow wow alas er ugh eh huh hm hooray hurrah lo pooh tut sh
two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen
twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion
monday tuesday wednesday thursday friday saturday sunday
january february april june july september october november december
""".split())

# 쓰임에 따라 고르거나 빼는 단어. 스크립트는 쓰임을 알 수 없으므로 빠졌다고 알리지 않는다.
DEPENDS = set("can will might well mine own like have has had having do does did doing done".split())

HONORIFICS = set("""
mr mrs ms dr st prof rev hon capt col gen lt sgt maj miss mister master sir dame lady lord madam madame monsieur doctor captain
colonel general lieutenant sergeant major admiral reverend professor saint king queen prince princess duke duchess uncle aunt
""".split())

EXCLUDED_PATTERN = re.compile(
    r"""^(?:.|\d.*
    |(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-(?:one|two|three|four|five|six|seven|eight|nine)
    |.*n't
    |(?:i|you|he|she|it|we|they|that|there|here|what|who|where|how)'(?:m|re|s|ll|ve|d)|let's)$""", re.X | re.I)
ROMAN = re.compile(r"^(?=[IVXLCDM]{2,}$)M*(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
URL = re.compile(r"(?:https?://|www\.)\S+|[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")
WORD = re.compile(r"\w+(?:['\-]\w+)*")
EXPRESSIONS = {"phrasal_verb", "idiom", "light_verb", "phrasal_preposition", "proverb", "simile"}
PARTS = {"noun", "verb", "adj", "adv", "prep", "conj", "pron", "det", "num", "intj", "prep_phrase", "phrase", "other"}

# ---------------------------------------------------------------- EPUB 읽기

XHTML = "{http://www.w3.org/1999/xhtml}"
OPF = "{http://www.idpf.org/2007/opf}"
DC = "{http://purl.org/dc/elements/1.1/}"
CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
NOT_READING = {"titlepage", "halftitlepage", "imprint", "colophon", "copyright-page", "toc", "loi", "endnotes"}
HEADINGS = {"hgroup", "h1", "h2", "h3", "h4", "h5", "h6"}
BLOCKS = HEADINGS | set("""p div section article aside header footer main nav blockquote pre ul ol li dl dt dd figure figcaption
table caption thead tbody tfoot tr td th""".split())
SPACE = re.compile(r"[^\S\u200A]+")


def name_of(element):
    return element.tag.rsplit("}", 1)[-1]


def has_type(element, *types):
    return any(t in types for t in (element.get(EPUB_TYPE) or "").split(" "))


def is_hidden(element):
    return element.get("hidden") is not None


def normalize(text):
    """줄마다 이어진 공백을 하나로 줄이고 빈 줄과 조판용 문자를 없앤다."""
    lines = text.replace("\u2060", "").replace("\u200A", "").split("\n")
    return "\n".join(line for line in (SPACE.sub(" ", line).strip() for line in lines) if line)


def read_text(element, keep_lines):
    """본문을 읽는다. 미주 번호와 숨긴 요소는 뺀다."""
    if is_hidden(element):
        return ""
    parts = []

    def append(parent):
        parts.append(SPACE.sub(" ", parent.text or ""))
        for child in parent:
            if not has_type(child, "noteref") and not is_hidden(child):
                breaks = name_of(child) == "br" or name_of(child) in BLOCKS
                mark = ("\n" if keep_lines else " ") if breaks else ""
                parts.append(mark)
                append(child)
                parts.append(mark)
            parts.append(SPACE.sub(" ", child.tail or ""))

    append(element)
    return normalize("".join(parts))


def loose_text(element):
    return [t for t in [element.text, *(child.tail for child in element)] if t and normalize(t)]


class ContentReader:
    """파일 하나를 장 하나로 읽는다. 어느 블록에도 들어가지 않은 글은 missing에 남긴다."""

    def __init__(self):
        self.blocks, self.missing, self.chapter = [], [], 0

    def read(self, href, body):
        if is_hidden(body) or any(has_type(e, *NOT_READING) for e in [body, *body]):
            return
        self.href, self.index, self.handled = href, 0, set()
        self.visit(body, "/body[1]", None)
        self.find_missing(body)
        if self.index:
            self.chapter += 1

    def visit(self, parent, parent_path, table):
        counts = {}
        for element in parent:
            name = name_of(element)
            counts[name] = counts.get(name, 0) + 1
            path = f"{parent_path}/{name}[{counts[name]}]"
            if is_hidden(element):
                self.handled.add(element)
            elif name == "table" and not any(c.isalpha() for c in "".join(element.itertext())):
                self.handled.add(element)
            elif name == "tr":
                if any(has_type(cell, "z3998:persona") for cell in table.iter(XHTML + "td")):
                    self.add_drama_row(element, path, list(parent), table)
                else:
                    self.add(element, path)
            elif name in HEADINGS:
                self.add(element, path, heading=True)
            elif any(name_of(e) in BLOCKS for e in element.iter() if e is not element) and not loose_text(element):
                self.visit(element, path, element if name == "table" else table)
            else:
                self.add(element, path)

    def add_drama_row(self, row, path, rows, table):
        cells, above = list(row), rows[:rows.index(row)]
        if len(cells) == 2 and read_text(cells[1], False):
            self.handled.add(cells[0])
            self.add(cells[1], f"{path}/td[2]", speaker=self.speaker(cells[0]))
        elif cells and has_type(cells[0], "z3998:persona"):
            # 대사 없이 이름만 있는 줄의 인물은 바로 윗줄의 대사를 함께 말한다.
            name = self.speaker(cells[0])
            if name and above and any(c in self.handled for c in above[-1]) and self.blocks[-1].get("speaker"):
                self.handled.add(cells[0])
                self.blocks[-1]["speaker"] += f", {name}"
        elif len(cells) == 1 and (persona := self.shared_persona(above)) is not None:
            self.add(cells[0], f"{path}/td[1]", speaker=self.speaker(persona))
        else:
            self.visit(row, path, table)

    @staticmethod
    def shared_persona(above):
        for index, row in enumerate(reversed(above)):
            cell = next((c for c in row if has_type(c, "z3998:persona") and int(c.get("rowspan") or 0) > index + 1), None)
            if cell is not None:
                return cell
        return None

    @staticmethod
    def speaker(persona):
        return read_text(persona, True).replace("\n", ", ") or None

    def add(self, element, path, heading=False, speaker=None):
        text = read_text(element, not heading)
        if not text:
            return
        self.handled.add(element)
        block = {"block": f"ch{self.chapter:02}_b{self.index:03}", "href": self.href, "path": path, "heading": heading, "text": text}
        if speaker:
            block["speaker"] = speaker
        self.blocks.append(block)
        self.index += 1

    def find_missing(self, parent):
        if parent not in self.handled and not is_hidden(parent):
            self.missing += [f"{self.href}: {normalize(t)}" for t in loose_text(parent)]
            for child in parent:
                self.find_missing(child)


def read_epub(path):
    with zipfile.ZipFile(path) as archive:
        load = lambda href: ET.fromstring(archive.read(href))
        opf = load("META-INF/container.xml").find(f".//{CONTAINER}rootfile").get("full-path")
        package = load(opf)
        hrefs = {i.get("id"): i.get("href") for i in package.iter(OPF + "item")}
        reader = ContentReader()
        for item in package.iter(OPF + "itemref"):
            href = posixpath.normpath(posixpath.join(posixpath.dirname(opf), urllib.parse.unquote(hrefs[item.get("idref")])))
            body = load(href).find(XHTML + "body")
            if body is not None:
                reader.read(href, body)
    identifier = next((i.text or "" for i in package.iter(DC + "identifier") if i.get("id") == package.get("unique-identifier")), "")
    title = next((normalize("".join(t.itertext())) for t in package.iter(DC + "title")), "")
    author = ", ".join(normalize("".join(c.itertext())) for c in package.iter(DC + "creator"))
    return {"sourceIdentifier": identifier.strip(), "title": title, "author": author}, reader.blocks, reader.missing


def extract(epub, out):
    out = Path(out) if out else Path("gloss-output") / epub.stem
    sha = hashlib.sha256(epub.read_bytes()).hexdigest()
    saved = out / "source" / "book.json"
    if saved.exists() and json.loads(saved.read_text("utf-8"))["epubSha256"] != sha:
        sys.exit(f"{out}에는 다른 EPUB의 글이 있다. --out으로 다른 폴더를 정한다.")

    info, blocks, missing = read_epub(epub)
    (out / "source").mkdir(parents=True, exist_ok=True)
    (out / "draft").mkdir(exist_ok=True)
    chapters = {}
    for block in blocks:
        chapters.setdefault(block["block"].split("_")[0], []).append(block)
    for chapter, items in chapters.items():
        lines = []
        for b in items:
            mark = " (제목)" if b["heading"] else f" ({b['speaker']})" if "speaker" in b else ""
            lines.append(f"@ {b['block']}{mark}\n{to_line(b['text'])}\n")
        write(out / "source" / f"{chapter}.txt", "\n".join(lines))
    book = {**info, "fileName": epub.name, "epubSha256": sha, "blocks": blocks}
    write(saved, json.dumps(book, ensure_ascii=False, indent=1))
    print(f"{info['title']}, {info['author']}\n폴더: {out}")
    for chapter, items in chapters.items():
        print(f"{chapter}\t{sum(len(b['text']) for b in items):,}자\t{to_line(items[0]['text'])[:60]}")
    for m in missing[:5]:
        print(f"읽지 못한 글({len(missing)}곳): {m}")
    return 1 if missing or not blocks else 0


# ---------------------------------------------------------------- 초안 읽기

def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)


def to_line(text):
    return text.replace("\n", "\\n")


def plain(text):
    """따옴표와 줄표의 모양 차이를 없앤다. 글자 수는 그대로다."""
    return text.translate(str.maketrans("’‘ʼ“”‐‑–—―", "'''\"\"--———"))


def utf16(text, index):
    return len(text[:index].encode("utf-16-le")) // 2


class Glossary:
    """대문자로 적은 용어는 이름이다. 대문자로 쓰인 곳에는 뜻을 달지 않는다."""

    def __init__(self, path, text):
        self.terms, self.style = {}, []
        section = None
        for line in path.read_text("utf-8-sig").splitlines() if path.exists() else []:
            line = line.strip()
            if not line:
                continue
            if line in ("[용어]", "[문체]"):
                section = line
            elif section == "[문체]":
                self.style.append(line)
            elif section and "=" in line:
                source, korean = (p.strip() for p in line.split("=", 1))
                self.terms[source] = korean
            else:
                sys.exit(f"{path}: 읽을 수 없는 줄: {line}")
        names = [source for source in self.terms if source[0].isupper()]
        self.name_pattern = self.pattern(names)
        # 소문자로도 쓰는 말은 문장 첫머리에서 이름인지 알 수 없다. Two days wrong!
        text = plain(text)
        self.common = {n for n in names if " " not in n and self.pattern([n[0].lower() + n[1:]]).search(text)}

    @staticmethod
    def pattern(words):
        words = sorted((re.escape(plain(w)).replace(r"\ ", r"\s+") for w in words), key=len, reverse=True)
        return re.compile(rf"(?<![\w-])(?:{'|'.join(words)})(?:s|es)?(?![\w-])") if words else None

    def name_ranges(self, text):
        """이름과 바로 앞의 호칭이 있는 자리."""
        for match in self.name_pattern.finditer(text) if self.name_pattern else []:
            start = match.start()
            if re.search(r"(?:^|[\n.!?…:;—(\"'])\s*$", text[:start]) and any(re.fullmatch(re.escape(plain(n)) + "(?:s|es)?", match[0]) for n in self.common):
                continue
            before = re.search(r"([A-Z]\w*)\.?\s+$", text[:start])
            yield (before.start() if before and before[1].lower() in HONORIFICS else start), match.end()


class Chapter:
    """장 하나의 초안. problems는 고쳐야 할 것, doubts는 눈으로 볼 것이다."""

    def __init__(self, folder, blocks, glossary):
        self.blocks, self.glossary = blocks, glossary
        self.name = blocks[0]["block"].split("_")[0]
        self.problems, self.doubts, self.result, self.senses, self.words = [], [], [], {}, 0
        path = folder / "draft" / f"{self.name}.txt"
        self.exists = path.exists()
        if self.exists:
            self.read(path.read_text("utf-8-sig"))

    def read(self, text):
        drafts, block, segment = {}, None, None
        for number, line in enumerate(text.splitlines(), 1):
            mark, content = line[:1], line[1:].strip()
            if not line.strip():
                continue
            if mark == "@":
                block = drafts.setdefault(content.split(" ")[0], [])
                segment = None
            elif mark == ">" and block is not None:
                segment = {"line": number, "en": content, "ko": None, "words": [], "skip": []}
                block.append(segment)
            elif mark == "=" and segment and segment["ko"] is None:
                segment["ko"] = content.replace("\\n", "\n")
            elif mark == "-" and segment:
                segment["words"].append((number, [p.strip() for p in content.split("|")]))
            elif mark == "x" and segment:
                segment["skip"] += [(number, w.strip()) for w in content.split("|")]
            else:
                self.problems.append(f"{number}줄: 읽을 수 없는 줄: {line[:60]}")
        known = {b["block"] for b in self.blocks}
        self.problems += [f"원문에 없는 블록이다: {key}" for key in drafts if key not in known]
        for source in self.blocks:
            if source["block"] in drafts:
                self.read_block(source, drafts[source["block"]])
            else:
                self.problems.append(f"{source['block']}: 초안에 없다")

    def read_block(self, source, drafts):
        text, position, segments = source["text"], 0, []
        if source.get("heading") and len(drafts) > 1:
            self.problems.append(f"{source['block']}: 제목은 나누지 않는다")
        for index, draft in enumerate(drafts):
            where = f"{draft['line']}줄"
            english = draft["en"].replace("\\n", "\n")
            while position < len(text) and text[position].isspace():
                position += 1
            end = position + len(english)
            if not english or plain(text[position:end]) != plain(english):
                same = next((i for i, (a, b) in enumerate(zip(plain(text[position:]), plain(english))) if a != b), min(len(english), len(text) - position))
                self.problems.append(f"{where}: 원문과 다르다. 원문은 …{to_line(text[position + max(0, same - 20):position + same + 30])}…")
                return
            if draft["ko"]:
                self.check_translation(where, text[position:end], draft["ko"])
            else:
                self.problems.append(f"{where}: 번역(=)이 없다")
            if len(english) >= MAX_SEGMENT:
                self.problems.append(f"{where}: {len(english)}자다. {MAX_SEGMENT}자보다 짧게 나눈다")
            if end < len(text) and text[end - 1].isalnum() and text[end].isalnum():
                self.problems.append(f"{where}: 단어 가운데에서 나눴다")
            segments.append({
                "key": f"{source['block']}_s{index:02}", "start": utf16(text, position), "end": utf16(text, end),
                "en": text[position:end], "ko": draft["ko"], "words": self.read_words(text, position, end, draft)})
            position = end
        if text[position:].strip():
            self.problems.append(f"{source['block']}: 빠진 원문이 있다: {to_line(text[position:].strip())[:60]}")
        self.result.append({**{k: source[k] for k in ("block", "href", "path", "heading", "speaker") if k in source}, "segments": segments})

    def check_translation(self, where, english, korean):
        if english.count("\n") != korean.count("\n"):
            self.problems.append(f"{where}: 번역의 줄 수(\\n)가 원문과 다르다")
        if any(c.isalpha() for c in english) and not re.search("[가-힣]", korean):
            self.doubts.append(f"{where}: 번역에 한글이 없다")
        for source, target in self.glossary.terms.items():
            if target not in korean and Glossary.pattern([source]).search(plain(english)):
                self.doubts.append(f"{where}: {source}의 역어 ‘{target}’가 없다")

    def read_words(self, text, begin, end, draft):
        segment = plain(text[begin:end])
        used, result, bare = [], [], []
        names = list(self.glossary.name_ranges(segment))
        free = lambda span: all(span[1] <= a or b <= span[0] for a, b in used)

        def find(surface, start=0):
            pattern = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, plain(surface).split())) + r"(?!\w)", re.I)
            return [m.span() for m in pattern.finditer(segment, start) if free(m.span())]

        for number, parts in draft["words"]:
            where, (surface, _, nth) = f"{number}줄", parts[0].partition("@")
            pieces = [p.strip() for p in surface.split("~")]
            if not all(pieces) or len(pieces) > 2 or (nth and not nth.isdigit()):
                self.problems.append(f"{where}: 읽을 수 없는 단어: {parts[0]}")
                continue
            if len(pieces) == 1 and self.is_excluded(surface):
                continue
            if nth:  # 몇 번째인지는 이미 쓴 자리도 세어 정한다.
                kept, used[:] = used[:], []
                spans = find(pieces[0])[int(nth) - 1:int(nth)]
                used[:] = kept
                spans = [s for s in spans if free(s)]
            else:
                # Turtle(이름)과 turtle이 함께 있으면 적은 꼴과 같고 이름이 아닌 자리를 먼저 고른다.
                spans = sorted(find(pieces[0]), key=lambda s: (any(s[0] < b and a < s[1] for a, b in names), segment[s[0]:s[1]] != plain(pieces[0])))
            second = next(iter(find(pieces[1], spans[0][1])), None) if spans and len(pieces) == 2 else None
            if not spans or (len(pieces) == 2 and not second):
                self.problems.append(f"{where}: 이 조각에 ‘{parts[0]}’가 없거나 이미 적었다")
                continue
            sense = self.read_sense(where, parts)
            if len(pieces) == 1 and any(a <= spans[0][0] and spans[0][1] <= b for a, b in names):
                continue  # 이름에 단 뜻은 쓰지 않는다.
            used += [spans[0]] + ([second] if second else [])
            if sense:
                (a, b), item = spans[0], {}
                item["surface"] = text[begin + a:begin + b].replace("\n", " ") + (f" {text[begin + second[0]:begin + second[1]]}" if second else "")
                item["start"], item["end"] = utf16(text, begin + a), utf16(text, begin + b)
                if second:
                    item["start2"], item["end2"] = utf16(text, begin + second[0]), utf16(text, begin + second[1])
                item["sense"] = sense
                result.append(item)
                self.words += 1
            if not nth and len(pieces) == 1 and surface.lower() in DEPENDS:
                bare.append((where, surface))

        # 조동사 had와 본동사 had가 함께 있으면 어느 것인지 알 수 없다.
        for where, surface in bare:
            if find(surface):
                self.problems.append(f"{where}: {surface}가 여러 번 나온다. {surface}@2처럼 몇 번째인지 적는다")
        listed = {parts[0] for _, parts in draft["words"]}
        for number, surface in draft["skip"]:
            spans = find(surface)
            if surface in listed:
                self.problems.append(f"{number}줄: {surface}를 어휘에도 적었다. 어휘 쪽에 {surface}@2처럼 몇 번째인지 적는다")
            elif spans:
                used += spans
            else:
                self.problems.append(f"{number}줄: 뺄 단어 ‘{surface}’가 없다")
        self.find_uncovered(segment, draft, used)
        return sorted(result, key=lambda w: w["start"])

    @staticmethod
    def is_excluded(surface):
        word = plain(surface)
        return word.lower() in EXCLUDED or bool(EXCLUDED_PATTERN.match(word) or ROMAN.match(word))

    def find_uncovered(self, segment, draft, used):
        covered = used + list(self.glossary.name_ranges(segment)) + [m.span() for m in URL.finditer(segment)]
        missing = []
        for match in WORD.finditer(segment):
            word = re.sub(r"'s$", "", match[0], flags=re.I)
            if self.is_excluded(match[0]) or self.is_excluded(word) or word.lower() in DEPENDS or not any(c.isalpha() for c in word):
                continue
            if all(match.end() <= a or b <= match.start() for a, b in covered):
                missing.append(match[0])
        if missing:
            self.problems.append(f"{draft['line']}줄: 뜻이 없는 단어: {', '.join(missing)}")

    def read_sense(self, where, parts):
        """새 뜻이면 저장하고, 앞에서 적은 뜻이면 찾는다. 설명은 적은 자리에만 붙는다."""
        if len(parts) == 2:
            if parts[1] in self.senses:
                return self.senses[parts[1]]
            self.problems.append(f"{where}: 이 장에서 {parts[1]}의 뜻을 아직 적지 않았다")
            return None
        if len(parts) not in (5, 7):
            self.problems.append(f"{where}: 칸은 2개, 5개, 7개 가운데 하나여야 한다: {' | '.join(parts)[:60]}")
            return None
        _, name, kind, korean, english = parts[:5]
        notes = parts[5:]
        lemma, (pos, _, expression) = re.sub(r"#\d+$", "", name), kind.partition("/")
        found = []
        if pos not in PARTS:
            found.append(f"품사는 {', '.join(sorted(PARTS))} 가운데 하나다: {pos}")
        if (" " in lemma) != bool(expression) or (expression and not set(expression.split(",")) <= EXPRESSIONS):
            found.append(f"여러 단어 표현만 품사 뒤에 종류를 적는다({', '.join(sorted(EXPRESSIONS))}): {lemma} {kind}")
        if not re.search("[가-힣]", korean):
            found.append("한국어 뜻이 없다")
        if not re.search("[A-Za-z]", english) or re.search("[가-힣]", english):
            found.append("영어 뜻은 영어로 적는다")
        if notes and not all(notes):
            found.append("설명은 한국어와 영어를 함께 적는다")
        sense = {"lemma": lemma, "pos": pos, **({"expression": expression} if expression else {}), "ko": korean, "en": english.rstrip(".")}
        if name in self.senses and self.senses[name] != sense:
            found.append(f"{name}은 앞에서 다른 뜻으로 적었다. {lemma}#2처럼 번호를 붙인다")
        self.problems += [f"{where}: {f}" for f in found]
        if found:
            return None
        self.senses[name] = sense
        return {**sense, "noteKo": notes[0], "noteEn": notes[1]} if notes else sense


def load(folder):
    book = json.loads((folder / "source" / "book.json").read_text("utf-8"))
    glossary = Glossary(folder / "glossary.txt", "\n".join(b["text"] for b in book["blocks"]))
    chapters = {}
    for block in book["blocks"]:
        chapters.setdefault(block["block"].split("_")[0], []).append(block)
    return book, glossary, chapters


def check(folder, names):
    _, glossary, sources = load(folder)
    failed = False
    for name, blocks in sources.items():
        if names and name not in names:
            continue
        chapter = Chapter(folder, blocks, glossary)
        failed |= bool(chapter.problems) or not chapter.exists
        state = "초안 없음" if not chapter.exists else f"고칠 것 {len(chapter.problems)}" if chapter.problems else "통과"
        print(f"{name}\t{state}\t조각 {sum(len(b['segments']) for b in chapter.result)}\t어휘 {chapter.words}\t볼 것 {len(chapter.doubts)}")
        if names:
            for problem in chapter.problems[:MAX_SHOWN]:
                print(f"  고칠 것 {problem}")
            if len(chapter.problems) > MAX_SHOWN:
                print(f"  … 나머지 {len(chapter.problems) - MAX_SHOWN}개는 고친 뒤 다시 검사하면 나온다")
            for doubt in chapter.doubts[:MAX_SHOWN]:
                print(f"  볼 것 {doubt}")
    unknown = set(names) - set(sources)
    if unknown:
        print(f"없는 장: {', '.join(sorted(unknown))}")
    return 1 if failed or unknown else 0


def build(folder, model):
    book, glossary, sources = load(folder)
    chapters = [Chapter(folder, blocks, glossary) for blocks in sources.values()]
    done = [c for c in chapters if c.exists and not c.problems]
    if not done:
        sys.exit("끝난 장이 없다.")
    result, ids = folder / "result", {}
    (result / "chapters").mkdir(parents=True, exist_ok=True)
    for old in (result / "chapters").glob("ch*.jsonl"):
        old.unlink()
    for chapter in done:
        for word in (w for b in chapter.result for s in b["segments"] for w in s["words"]):
            word["sense"] = ids.setdefault(json.dumps(word["sense"], ensure_ascii=False), len(ids) + 1)
        write(result / "chapters" / f"{chapter.name}.jsonl", "".join(json.dumps(b, ensure_ascii=False, separators=(",", ":")) + "\n" for b in chapter.result))
    write(result / "senses.jsonl", "".join(json.dumps({"id": i, **json.loads(s)}, ensure_ascii=False, separators=(",", ":")) + "\n" for s, i in ids.items()))
    terms = [{"source": s, "translation": t} for s, t in glossary.terms.items()]
    write(result / "glossary.json", json.dumps({"terms": terms, "style": glossary.style}, ensure_ascii=False, indent=2))
    number = lambda c: int(c.name[2:])
    write(result / "book.json", json.dumps({
        "formatVersion": 1, **{k: book[k] for k in ("sourceIdentifier", "title", "author", "fileName", "epubSha256")}, "model": model,
        "exportedAt": datetime.now(timezone.utc).isoformat(), "chapters": [number(c) for c in done],
        "unfinishedChapters": [number(c) for c in chapters if c not in done],
        "segmentCount": sum(len(b["segments"]) for c in done for b in c.result), "wordCount": sum(c.words for c in done), "senseCount": len(ids),
    }, ensure_ascii=False, indent=2))
    print(f"{result}\n장 {len(done)}/{len(chapters)}, 어휘 {sum(c.words for c in done)}, 뜻 {len(ids)}")
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("extract")
    command.add_argument("epub", type=Path)
    command.add_argument("--out")
    command = commands.add_parser("check")
    command.add_argument("folder", type=Path)
    command.add_argument("chapters", nargs="*")
    command = commands.add_parser("build")
    command.add_argument("folder", type=Path)
    command.add_argument("--model", required=True)
    args = parser.parse_args()
    if args.command == "extract":
        return extract(args.epub, args.out)
    if args.command == "check":
        return check(args.folder, args.chapters)
    return build(args.folder, args.model)


if __name__ == "__main__":
    sys.exit(main())
