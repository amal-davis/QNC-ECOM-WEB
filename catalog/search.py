"""Product search for /shop/search/ (PRD page 8, docs/DESIGN.md section 8.14).

It searches the products that the shop lists, from the sample catalogue or the database
(catalog.listing.get_shop): the name, category, product type, material, colour, finish, size and
SKU. The index stays in this process's memory until Shop.search_version() changes.

The rules:
- Every word must match, in any order. Capitals, accents and punctuation don't count, and
  singular and plural are the same, as are "three seater" and "3 seater".
- A word that is a whole word of any product matches whole words only. Otherwise it matches
  the start of words ("almi"). So "cot" does not find cotton cushions.
- OTHER_NAMES adds other words for the same thing.
- A SKU, or the start of one, matches when it is the whole search (find_sku()).
- Order: SKU, then what the product is (the last word of its type: "Dining tables" are tables,
  "Table lamps" are lamps), its name, the rest of its type, and other details. A match through
  another name comes after a customer's own word. Ties keep the shop's Featured order.

The customer's words are never saved or logged.
"""

import re
import unicodedata
from dataclasses import dataclass, field

from catalog.listing import get_shop

MAX_LENGTH = 100  # characters; also the maxlength of the search boxes
MAX_WORDS = 8  # the words after these are ignored
SHOWN_LENGTH = 60  # characters of the search shown in the page's heading

# ---------------------------------------------------------------------------------------
# OTHER NAMES. What customers call things -> what is searched as well as their own word.
# To add one, add a line: small letters, singular, any script (Malayalam script works too).
# Either side may be more than one word; the closest name goes first. No brand names.
OTHER_NAMES = {
    "gray": ["grey"],
    "couch": ["sofa"],
    "settee": ["sofa"],
    "diwan": ["sofa"],
    "divan": ["sofa"],
    "cupboard": ["almirah", "wardrobe"],
    "alamara": ["almirah", "wardrobe"],
    "cot": ["bed"],
    "kattil": ["cot", "bed"],
    "bed": ["cot"],
    "teapoy": ["coffee table"],
    "kasera": ["chair"],
    "mesha": ["table"],
    "dining set": ["dining table"],
    "കട്ടിൽ": ["cot", "bed"],
    "അലമാര": ["almirah", "wardrobe"],
    "കസേര": ["chair"],
    "മേശ": ["table"],
}
# ---------------------------------------------------------------------------------------

NUMBERS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10",
}  # fmt: skip
# Ignored, unless the search has nothing else.
SMALL_WORDS = {"a", "an", "and", "for", "in", "of", "or", "the", "to", "with"}

# Where a word was found, best first.
KIND, NAME, TYPE, OTHER = 4, 3, 2, 1

# Older Malayalam keyboards type these letters as three characters, the last one a joiner.
CHILLU = {
    "\u0d23\u0d4d\u200d": "\u0d7a",
    "\u0d28\u0d4d\u200d": "\u0d7b",
    "\u0d30\u0d4d\u200d": "\u0d7c",
    "\u0d32\u0d4d\u200d": "\u0d7d",
    "\u0d33\u0d4d\u200d": "\u0d7e",
}


def clean(value):
    """The search as typed, on one line, without control characters, up to MAX_LENGTH."""
    value = "".join(" " if unicodedata.category(c) in ("Cc", "Cs") else c for c in value or "")
    return " ".join(value.split())[:MAX_LENGTH].rstrip()


def shown(query):
    """The search for the heading: SHOWN_LENGTH characters, then "…"."""
    if len(query) <= SHOWN_LENGTH:
        return query
    return query[:SHOWN_LENGTH].rstrip() + "…"


def _singular(word):
    if len(word) < 4 or not word.isascii() or word.endswith("ss"):
        return word
    if word.endswith("lves"):
        return word[:-3] + "f"
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


def _split(text):
    """The words of a text as (as typed, for matching)."""
    text = re.sub(r"(?<=\w)['’](?=\w)", "", unicodedata.normalize("NFC", text))
    for old, letter in CHILLU.items():
        text = text.replace(old, letter)
    # Letters, their marks (Malayalam vowel signs) and digits make words. The two joiners
    # some scripts use inside a word (U+200C, U+200D) are dropped.
    kept = []
    for char in text:
        kind = unicodedata.category(char)[0]
        if kind in "LMN":
            kept.append(char)
        elif char not in "\u200c\u200d":
            kept.append(" ")
    # "150cm" is "150 cm".
    text = re.sub(r"(?<=[0-9])(?=[^\W\d_])|(?<=[^\W\d_])(?=[0-9])", " ", "".join(kept))
    words = []
    for typed in text.split():
        word = typed.casefold()
        if not word.isascii() and word[0] < "\u0250":  # Latin letters: "café" is "cafe".
            word = "".join(
                c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c)
            )
        words.append((typed, NUMBERS.get(word) or _singular(word)))
    return words


def words(text):
    return [word for _typed, word in _split(text)]


def _kinds(type_name):
    """What a product type is, as words: "Cots and beds" is [["cot"], ["bed"]], and
    "Table lamps" is [["table", "lamp"]]. The last word of each says what the product is."""
    return [words(part) for part in type_name.split(" and ")]


@dataclass
class Entry:
    """One product's searchable words."""

    slug: str
    fields: list  # [(NAME, TYPE or OTHER, [word, ...])]
    skus: dict  # Letters and digits of each variant's SKU -> the SKU
    kinds: list  # _kinds() of its product type and category

    def level(self, wanted, whole=True):
        """The best place this word is in, or 0."""
        if any(k[-1] == wanted if whole else k[-1].startswith(wanted) for k in self.kinds):
            return KIND
        return max(
            (
                level
                for level, found in self.fields
                if (wanted in found if whole else any(w.startswith(wanted) for w in found))
            ),
            default=0,
        )

    def phrase_level(self, phrase):
        """The best place these words stand together in, or 0."""
        size = len(phrase)
        if any(kind[-size:] == phrase for kind in self.kinds):
            return KIND
        return max(
            (
                level
                for level, found in self.fields
                if any(found[i : i + size] == phrase for i in range(len(found) - size + 1))
            ),
            default=0,
        )


_kept = {}  # {the kind of shop: (its version, its entries)}


def _index(shop=None):
    """Every product's words, in Featured order."""
    shop = shop or get_shop()
    version = shop.search_version()  # before reading: a change meanwhile makes it old again
    kept, entries = _kept.get(type(shop), (None, None))
    if entries is None or version is None or kept != version:
        entries = [_entry(text) for text in shop.search_texts()]
        _kept[type(shop)] = (version, entries)
    return entries


def _entry(text):
    types = [name for place in text.types for name in place]
    return Entry(
        slug=text.slug,
        fields=[
            (NAME, words(text.name)),
            *((TYPE, words(name)) for name in types),
            *((OTHER, words(detail)) for detail in text.details),
        ],
        # The product's own SKU opens its page; a variant's opens that variant.
        skus={_compact(text.sku): "", **{_compact(sku): sku for sku in text.variant_skus}},
        kinds=[kind for name in types for kind in _kinds(name)],
    )


@dataclass
class Term:
    """One word of the search (or a name of more than one, such as "dining set")."""

    label: str  # as typed
    words: list
    others: list  # the other names, each a list of words
    whole: list = field(default_factory=list)  # per word: match whole words only?

    def score(self, entry):
        """How well this product matches, or 0. The customer's own word always scores above
        another name."""
        levels = [entry.level(w, whole) for w, whole in zip(self.words, self.whole, strict=True)]
        if all(levels):
            return KIND + min(levels)
        # The first other name comes a little before the next ("kattil": cots, then beds).
        found = [
            level - place / 10
            for place, phrase in enumerate(self.others)
            if (level := entry.phrase_level(phrase))
        ]
        return max(found, default=0)


def _other_names():
    return {tuple(words(name)): [words(o) for o in also] for name, also in OTHER_NAMES.items()}


def terms(query, entries=None):
    split = _split(query)
    split = [pair for pair in split if pair[1] not in SMALL_WORDS] or split
    split = split[:MAX_WORDS]
    names = _other_names()
    longest = max((len(name) for name in names), default=1)
    entries = _index() if entries is None else entries
    found, start = [], 0
    while start < len(split):
        # The longest name that starts here, otherwise the single word.
        for size in range(min(longest, len(split) - start), 0, -1):
            part = split[start : start + size]
            key = tuple(word for _typed, word in part)
            if size == 1 or key in names:
                break
        term = Term(" ".join(typed for typed, _word in part), list(key), names.get(key, []))
        for word in term.words:
            is_whole = any(entry.level(word) for entry in entries)
            # One letter, or a number, is never the start of a longer word. Nor is a word
            # that has another name: its other name finds the products.
            term.whole.append(is_whole or len(word) < 2 or word.isdigit() or bool(term.others))
        found.append(term)
        start += size
    return found


def _compact(sku):
    return re.sub(r"[^A-Z0-9]", "", sku.upper())


def find_sku(query, entries=None):
    """{slug: SKU, or "" when only the start was given} when the whole search is a SKU or
    the start of one: at least its letters and a digit, with or without the hyphens. A SKU of
    another shape, such as 3D-100, has to be typed in full."""
    code = _compact(query)
    if len(code) < 4 or not re.search("[0-9]", code):
        return {}
    start = re.match(r"[A-Z]+[0-9]", code)
    found = {}
    for entry in _index() if entries is None else entries:
        if code in entry.skus or (start and any(sku.startswith(code) for sku in entry.skus)):
            found[entry.slug] = entry.skus.get(code, "")
    return found


@dataclass
class Result:
    query: str
    slugs: list  # best match first
    skus: dict  # slug -> the variant's SKU, when it was typed in full


def search(query, shop=None) -> Result:
    """The products for a search already through clean()."""
    entries = _index(shop)
    skus = find_sku(query, entries)
    wanted = terms(query, entries)
    scored = []
    for place, entry in enumerate(entries):
        scores = [term.score(entry) for term in wanted]
        score = sum(scores) if scores and all(scores) else 0
        if entry.slug in skus:
            score = 1000
        if score:
            scored.append((-score, place, entry.slug))
    return Result(
        query=query,
        slugs=[slug for _score, _place, slug in sorted(scored)],
        skus={slug: sku for slug, sku in skus.items() if sku},
    )


def single_words(query, shop=None):
    """[(word as typed, number of products)] for a search with no results: each of its words
    that finds something on its own. Empty for a search of one word."""
    entries = _index(shop)
    wanted = terms(query, entries)
    if len(wanted) < 2:
        return []
    found, seen = [], set()
    for term in wanted:
        count = sum(1 for entry in entries if term.score(entry))
        if count and tuple(term.words) not in seen:
            seen.add(tuple(term.words))
            found.append((term.label, count))
    return found
