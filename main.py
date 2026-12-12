"""Compress verbose law school notes into compact outline form."""

import argparse
import collections
import re

# ---------------------------------------------------------------------------
# Phrase tables. Keys are lowercase; matching is case-insensitive,
# whole-phrase (so "Indiana" never mangles "Indianapolis"), and
# longest-match-first (so "West Virginia" wins over "Virginia").
#
# _FIXED: replacement used verbatim (acronyms, symbols, digits).
# _CASED: replacement's first letter follows the match, so one entry covers
#         both cases ("because" -> "bc", "Because" -> "Bc").
# _DELETIONS: phrases removed entirely.
# Add your own abbreviations to the relevant list; nothing else to change.
# ---------------------------------------------------------------------------

_STATES = [
    ("alabama", "AL"), ("alaska", "AK"), ("arizona", "AZ"), ("arkansas", "AR"),
    ("california", "CA"), ("colorado", "CO"), ("connecticut", "CT"), ("delaware", "DE"),
    ("florida", "FL"), ("georgia", "GA"), ("hawaii", "HI"), ("idaho", "ID"),
    ("illinois", "IL"), ("indiana", "IN"), ("iowa", "IA"), ("kansas", "KS"),
    ("kentucky", "KY"), ("louisiana", "LA"), ("maine", "ME"), ("maryland", "MD"),
    ("massachusetts", "MA"), ("michigan", "MI"), ("minnesota", "MN"), ("mississippi", "MS"),
    ("missouri", "MO"), ("montana", "MT"), ("nebraska", "NE"), ("nevada", "NV"),
    ("new hampshire", "NH"), ("new jersey", "NJ"), ("new mexico", "NM"), ("new york", "NY"),
    ("north carolina", "NC"), ("north dakota", "ND"), ("ohio", "OH"), ("oklahoma", "OK"),
    ("oregon", "OR"), ("pennsylvania", "PA"), ("rhode island", "RI"), ("south carolina", "SC"),
    ("south dakota", "SD"), ("tennessee", "TN"), ("texas", "TX"), ("utah", "UT"),
    ("vermont", "VT"), ("virginia", "VA"), ("washington", "WA"), ("west virginia", "WV"),
    ("wisconsin", "WI"), ("wyoming", "WY"),
]

_FIXED = [
    # Legal terms
    ("personal jurisdiction", "PJ"),
    ("subject matter jurisdiction", "SMJ"),
    ("summary judgment", "SJ"),
    ("supreme court of the united states", "SCOTUS"),
    ("united states supreme court", "SCOTUS"),
    ("u.s. supreme court", "SCOTUS"),
    ("supreme court", "SCOTUS"),  # a state's high court keeps its name: see _sub
    # The Federal Circuit's full name always shortens to just "Fed Circuit".
    ("united states court of appeals for the federal circuit", "Fed Circuit"),
    ("u.s. court of appeals for the federal circuit", "Fed Circuit"),
    ("us court of appeals for the federal circuit", "Fed Circuit"),
    ("court of appeals for the federal circuit", "Fed Circuit"),
    ("section", "§"),  # only before a section number: see _sub
    ("due process", "DP"),
    ("default judgment", "DJ"),
    ("articles of confederation", "AoC"),
    ("adverse possession", "AP"),
    ("intellectual property", "IP"),
    ("model penal code", "MPC"),
    ("attorneys general", "AGs"), ("attorney generals", "AGs"), ("attorney general", "AG"),
    ("united states", "US"),
    *_STATES,
    # Connectors and symbols
    ("and", "+"),
    ("more than", ">"),
    ("less than", "<"),
    ("number", "#"),
    ("percentage", "%"),
    ("percent", "%"),
]

_CASED = [
    # Parties
    ("plaintiffs'", "p's"), ("plaintiff's", "p's"), ("plaintiffs", "p's"), ("plaintiff", "p"),
    ("defendants'", "d's"), ("defendant's", "d's"), ("defendants", "d's"), ("defendant", "d"),
    ("landlords'", "ll's"), ("landlord's", "ll's"), ("landlords", "ll's"), ("landlord", "ll"),
    ("tenants'", "t's"), ("tenant's", "t's"), ("tenants", "t's"), ("tenant", "t"),
    ("hypotheticals", "hypos"), ("hypothetical", "hypo"),
    ("jurisdictions", "jdx's"), ("jurisdiction", "jdx"),
    ("corporations", "corps"), ("corporation", "corp"),
    ("constitutional", "const"), ("constitution", "const"),
    ("administration", "admin"), ("administrative", "admin"),
    ("president", "pres"),
    ("secretaries", "secs"), ("secretary", "sec"),
    ("executives", "execs"), ("executive", "exec"),
    ("legislative", "legis"), ("legislature", "legis"),
    ("judicial", "judic"),
    ("contracts", "k's"), ("contract", "k"),
    ("federal", "fed"),
    ("citizenship", "c-ship"),
    ("arguments", "args"), ("argument", "arg"),
    # Common words
    ("information", "info"),
    ("without", "w/o"), ("with", "w/"),
    ("professors", "profs"), ("professor", "prof"),
    ("governments", "govts"), ("government", "govt"),
    ("introductions", "intros"), ("introduction", "intro"),
    ("people", "ppl"),
    ("organizations", "orgs"), ("organization", "org"),
    ("questions", "q's"), ("question", "q"),
    ("probably", "prob"),
    ("automatically", "auto"),
    ("conversations", "convos"), ("conversation", "convo"),
    ("communications", "comms"), ("communication", "comms"),
    ("combinations", "combos"), ("combination", "combo"),
    ("technology", "tech"),
    ("biochemistry", "biochem"),
    ("chemistry", "chem"),
    ("apartments", "apts"), ("apartment", "apt"),
    ("graduates", "grads"), ("graduate", "grad"),
    ("regarding", "re."),
    ("especially", "esp."),
    ("professional", "prof."),
    ("education", "edu"),
    ("universities", "uni's"), ("university", "uni"),
    ("legitimate", "legit"),
    ("because", "bc"),
    ("therefore", "thus"),
]

# Months shorten to three letters ("September" -> "Sep"; "May" is already
# short). Only the capitalized name is a month: "march", "august" stay.
_MONTHS = [
    ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
    ("june", "jun"), ("july", "jul"), ("august", "aug"), ("september", "sep"),
    ("october", "oct"), ("november", "nov"), ("december", "dec"),
]
_CASED += _MONTHS
_MONTH_NAMES = frozenset(p for p, _ in _MONTHS)
# A month keeps its capital after a joined sentence ("; Dec 5 deadline");
# "May" is left out, as it is more often the verb.
_MONTH_WORDS = _MONTH_NAMES | frozenset(r for _, r in _MONTHS)

# "his" is kept: "her" can't be deleted (it is also an object, "subjects her
# to"), and deleting only one of "his or her" garbles the pair.
_DELETIONS = [
    "the", "a", "an",
    "it", "it's", "it’s",
    "is", "are", "was", "were",
    "hers", "their", "theirs",
    "case example:",
]

# Phrases left verbatim even though a shorter entry inside them would match
# (the course and code name, not "Prof. Responsibility").
_KEEP = [
    "professional responsibility",
]

# "A" is deleted as an article like "the"/"an" only where an article can
# start a sentence: at the start of a line (after indent, list markers and
# formatting) or after sentence punctuation (". A", ": A"). Anywhere else a
# capital "A" is a label ("Inventor A", "shoots A", "identified only as A"),
# as is a grade/answer letter ("answer A"), "vitamin A", "type A", and the
# like, or a lone letter on its own line. Those are preserved verbatim.
_GRADE_BEFORE = re.compile(
    r"(?i)\b(answer|answers|choice|choices|option|options|letter|letters|"
    r"grade|grades|question|questions|vitamin|type|types|plan|plans|"
    r"part|parts|phase|phases|step|steps|stage|stages|group|groups)\s+$"
)

# Punctuation-free symbols: match anywhere (no word boundaries).
_RAW = (("->", "→"), ("<-", "←"))
# Thousands groupings: must follow a digit, must not be followed by one.
_NUM = ((",000,000,000", "B"), (",000,000", "M"), (",000", "K"))

# Generated groups ----------------------------------------------------------
_SUFFIXES = {1: "1st", 2: "2nd", 3: "3rd"}


def _ordinal(n):
    return _SUFFIXES.get(n, f"{n}th")


for _i, _word in enumerate(
    ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), 1
):
    _FIXED.append((_word, str(_i)))

for _i, _word in enumerate(
    ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"), 1
):
    _FIXED.append((_word, _ordinal(_i)))

for _n, _word in enumerate(
    ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth",
     "tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth",
     "seventeenth", "eighteenth", "nineteenth"), 1
):
    _code = f"{_n}A"
    _FIXED.append((f"{_ordinal(_n)} amendment", _code))
    _FIXED.append((f"{_word} amendment", _code))

for _modal in ("would", "should", "could", "might"):
    _CASED.append((_modal + " have", _modal + "'ve"))
for _full, _short in (
    ("does", "doesn't"), ("do", "don't"), ("will", "won't"),
    ("could", "couldn't"), ("would", "wouldn't"), ("should", "shouldn't"),
    ("have", "haven't"), ("can", "can't"), ("did", "didn't"),
):
    _CASED.append((_full + " not", _short))
_CASED.append(("cannot", "can't"))

del _i, _word, _n, _code, _modal, _full, _short

# Single compiled pattern, longest phrase first ------------------------------
_entries = {}
for _phrase, _repl in _FIXED:
    _entries[_phrase] = (_repl, False)
for _phrase, _repl in _CASED:
    _entries[_phrase] = (_repl, True)
for _phrase in _DELETIONS:
    _entries[_phrase] = ("", False)
for _phrase in _KEEP:
    _entries[_phrase] = (None, False)
for _phrase, _repl in _RAW + _NUM:
    _entries[_phrase] = (_repl, False)

# Whole-word matching where "_" (Markdown italic) is punctuation, not a
# letter, so "_People v. Berry_" and "*People v. King*" abbreviate alike.
_NOT_AFTER_WORD = r"(?<![^\W_])"
_NOT_BEFORE_WORD = r"(?![^\W_])"

_word_keys = [p for p in _entries if p not in dict(_RAW + _NUM)]
_parts = [(len(p), _NOT_AFTER_WORD + re.escape(p) + _NOT_BEFORE_WORD) for p in _word_keys]
_parts += [(len(p), re.escape(p)) for p, _ in _RAW]
_parts += [(len(p), r"(?<=\d)" + re.escape(p) + r"(?!\d)") for p, _ in _NUM]
_parts.sort(key=lambda part: -part[0])
_PATTERN = re.compile("|".join(alt for _, alt in _parts), re.IGNORECASE)

# A lone capital "A" may be a grade or another label, not an article. The
# single case-insensitive "a" entry above handles the lowercase article, and
# _replacement routes the uppercase form through _keep_cap_a: deleted unless
# it follows a label word ("answer A") or stands alone on its line.

del _phrase, _repl, _word_keys, _parts


_LINE_START = re.compile(r"""^(?:#{1,6}[ \t]+)?[\s*_"'(>\[\-–—+0-9.)]*(?:\(?[A-Za-z][.)]\s+)?[*_"'(\[]*$""")
_AFTER_SENTENCE = re.compile(r"""[.!?:]["')\]*_]*\s+[*_"'(\[]*$""")

# Quoted text (quotations of rules, statutes, opinions) is never abbreviated.
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
# A deletable word that ends its clause stays ("departed from it,", "how
# strict TSM was:", "what it is"): deleting it leaves "departed from ,".
_CLAUSE_END = re.compile(r"[*_]*(?:[,.;:!?)\]]|[ \t]*(?:\n|$))")
# The verb that opens a question stays ("Is D the direct cause?").
_BE_VERBS = frozenset({"is", "are", "was", "were"})
_QUESTION_REST = re.compile(r"[^.!?\n]*\?")
# A state's own supreme court keeps its name ("Supreme Court of California",
# "Washington Supreme Court", "state supreme court"); only the U.S. Supreme
# Court is SCOTUS. The state name itself is still abbreviated.
_STATE_NAMES = "|".join(re.escape(p).replace(" ", r"\s+") for p, _ in _STATES)
_STATE_COURT_BEFORE = re.compile(
    rf"(?i)(?:{_NOT_AFTER_WORD}(?:{_STATE_NAMES}|hawai['‘’]i|states?)(?:['’]s?)?"
    r"|(?<![^\W_])(?:[A-Z]\.){2})[\s*_]*$"
)
_STATE_COURT_AFTER = re.compile(r"(?i)\s+of\s+(?!the\s+(?:united\s+states|u\.s\.))")
# "section" is "§" only before a section number ("section 112", "Section
# **102(g)**", "section viii"), not "linear section".
_SECTION_NUMBER_AFTER = re.compile(r"(?i)\s+[*_]*\(?(?:\d|[ivxl]+(?![^\W_]))")
# "one" is "1" unless it is the pronoun: "one's", "no one", "the ordinary
# one.", "the broad one that…", "one may…". After a label or count word
# ("step one", "Route one:", "more than one") it is always the number.
_ONE_NUMBER_BEFORE = frozenset(
    "step route claim count prong part phase stage tier level category type group option "
    "question rule day year chapter version scenario example problem page hypo time theory "
    "than least only exactly".split()
)
_ONE_PRONOUN_BEFORE = frozenset("no any every some each that this which".split())
_ONE_PRONOUN_NEXT = frozenset(
    "another who whom whose that which is was may might can could would should must "
    "will does did has had cannot else as than".split()
)
_NEXT_WORD = re.compile(r"[*_]*[ \t]+[*_]*([A-Za-z']+)")
_PREVIOUS_WORD = re.compile(r"([A-Za-z]+)[ \t*_]*$")
# Characters a carried capital skips to reach the next word's first letter.
_CAPITAL_SKIPS = frozenset(" \t*_\"'([“‘")


def _keep_cap_a(match):
    start, end = match.start(), match.end()
    before = match.string[:start].split("\n")[-1]
    line = before + match.string[start:end] + match.string[end:].split("\n")[0]
    if re.sub(r"[^A-Za-z]", "", line) == "A":
        return match.group(0)
    if _GRADE_BEFORE.search(before):
        return match.group(0)
    if _LINE_START.match(before) or _AFTER_SENTENCE.search(before):
        return ""
    return match.group(0)


def _one_is_pronoun(s, start, end):
    previous = _PREVIOUS_WORD.search(s, max(0, start - 40), start)
    previous = previous.group(1).lower() if previous else ""
    if previous in _ONE_NUMBER_BEFORE:
        return False
    if previous in _ONE_PRONOUN_BEFORE:
        return True
    if re.match(r"['’]s" + _NOT_BEFORE_WORD, s[end:end + 3]):
        return True
    if _CLAUSE_END.match(s, end):
        return True
    following = _NEXT_WORD.match(s, end)
    return bool(following and following.group(1).lower() in _ONE_PRONOUN_NEXT)


def _keeps(match):
    """Whether the matched phrase stays verbatim in this context."""
    text = match.group(0)
    low = text.lower()
    s, start, end = match.string, match.start(), match.end()
    if low == "a" and s[start - 1:start] == "(" and s[end:end + 1] == ")":
        return True  # "(a)" list marker, not an article
    if low == "and":
        return s.startswith("/or", end)  # "and/or"
    if low == "section":
        return not _SECTION_NUMBER_AFTER.match(s, end)
    if low == "supreme court":
        return bool(
            _STATE_COURT_AFTER.match(s, end)
            or _STATE_COURT_BEFORE.search(s, max(0, start - 40), start)
        )
    if low == "one":
        return _one_is_pronoun(s, start, end)
    if low in _MONTH_NAMES:
        return not text[0].isupper()  # "march" the verb, "august" the adjective
    repl = _entries[low][0]
    if repl is None:
        return True
    if repl == "":
        if _CLAUSE_END.match(s, end):
            return True
        if low in _BE_VERBS and text[0].isupper() and _QUESTION_REST.match(s, end):
            return True
    return False


def _replacement(match):
    text = match.group(0)
    if text == "A":
        return _keep_cap_a(match)
    repl, cased = _entries[text.lower()]
    if cased and text[0].isupper():
        return repl[0].upper() + repl[1:]
    return repl


def _emit(out, segment, capitalize):
    """Append ``segment``; uppercase its first letter while a capital is carried."""
    if capitalize:
        for i, char in enumerate(segment):
            if char.isalpha():
                segment = segment[:i] + char.upper() + segment[i + 1:]
                capitalize = False
                break
            if char not in _CAPITAL_SKIPS:
                capitalize = False
                break
    out.append(segment)
    return capitalize


def apply_replacements(text):
    """Apply all abbreviation replacements in a single pass.

    Quoted text stays verbatim. A deleted word takes one neighboring space
    with it ("(the rule)" -> "(rule)", "**The Rule**" -> "**Rule**"), and a
    deleted capitalized word passes its capital to the next word ("No. The
    claims" -> "No. Claims").
    """
    quoted = [m.span() for m in _QUOTED.finditer(text)]
    q = 0
    out = []
    pos = 0
    capitalize = False
    for match in _PATTERN.finditer(text):
        start, end = match.span()
        while q < len(quoted) and quoted[q][1] <= start:
            q += 1
        if q < len(quoted) and quoted[q][0] <= start:
            continue
        word = match.group(0)
        repl = word if _keeps(match) else _replacement(match)
        capitalize = _emit(out, text[pos:start], capitalize)
        pos = end
        if repl:
            capitalize = _emit(out, repl, capitalize)
            continue
        if word[0].isupper():
            capitalize = True
        if text[end:end + 1] in (" ", "\t"):
            pos = end + 1
        elif out and out[-1][-1:] in (" ", "\t") and out[-1][-2:-1] not in ("", "\n", " ", "\t"):
            out[-1] = out[-1][:-1]
    _emit(out, text[pos:], capitalize)
    return "".join(out)


# Per-line cleanup ------------------------------------------------------------
_SPACES = re.compile(r"[ \t]{2,}")
_TERMINAL_PERIOD = re.compile(r"\.([\"'\)\]\}*_]*)$")
# A period that ends an abbreviation stays ("AWH Corp._", "U.S.").
_ABBREVIATION_END = re.compile(
    r"(?:(?<![^\W_])(?:Corp|Inc|Co|Ltd|Bros|Mfg|Jr|Sr|Dept|Cir|Supp|App|St|Mr|Mrs|Ms|Dr|al|v|vs)"
    r"|(?<![^\W_])(?:[A-Za-z]\.)+[A-Za-z])$"
)
# Bold markers left empty by a deleted word ("**The** x" -> "**** x").
_EMPTY_BOLD = re.compile(r"(?<!\*)\*\*\*\*(?!\*)")
# Italic markers left empty by a deleted word ("_The_ x" -> "__ x").
_EMPTY_ITALIC = re.compile(r"(?<![\w*])__(?![\w*])")


# Sentence breaks inside one line --------------------------------------------
# A bullet is one run-on thought, so a new sentence inside it joins the last
# with a semicolon: "of asthma. Source doesn't" -> "of asthma; source doesn't".
# Not a break: a period ending an abbreviation or initial ("Fed. Cir.", "J.
# Smith", "U.S. Patent", "Prof. Lemley", "re. Claims"), an ellipsis, a list
# marker ("1. The", "II. Rules"), a period in quoted text, or a heading.
_BREAK = re.compile(
    r"(?<=[^\s.])\.(?P<close>[*_\"'”’)\]]*)(?P<gap>[ \t]+)(?P<open>[*_\"'“‘(\[]*)"
    r"(?P<word>[A-Z][^\W_]*)"
)
_NEXT_NAME = re.compile(r"[ \t]+[A-Z][a-z]")
_BREAK_ABBREVIATIONS = (
    # Names, titles, places
    "Jr Sr Mr Mrs Ms Dr Prof Hon Gen Gov Sen Rep St Mt Ft Ave Cty Twp "
    # Courts, reporters, codes, citations
    "Fed Cir Ct Cl Dist Div Supp App Civ Crim Proc Evid Admin Stat Ann Cong Sess Reg Regs "
    "Rev Art Arts Sec Secs Ch Pt Para Fig Figs Vol Ed Eds Ex Id Cf Re "
    # Parties
    "Corp Inc Co Ltd Bros Mfg Dept Dep't Ass'n Assn Int'l Nat'l Comm'n Gov't Univ Ins Sys "
    "Bd Educ Dev Mgmt Elec Pharm Pharms Indus Sci Lab Labs Chem Prods Hosp Med Serv Servs "
    "Tel Transp Envtl Fin Am Grp "
    # States
    "Ala Ariz Ark Cal Colo Conn Del Fla Ga Haw Ill Ind Kan Ky La Md Mass Mich Minn Miss Mo "
    "Mont Neb Nev Okla Ore Pa Tenn Tex Va Vt Wash Wis Wyo "
    # Lowercase (the outliner's own "re." "esp." "prof." among them)
    "v vs al cf etc esp re prof approx viz id"
).split()
_BREAK_ABBREVIATION_END = re.compile(
    r"(?:(?<![^\W_])(?:" + "|".join(re.escape(a) for a in _BREAK_ABBREVIATIONS) + r")"
    r"|(?<![^\W_])(?:[A-Za-z]\.)*[A-Za-z])$"
)
_LIST_MARKER_ONLY = re.compile(r"\s*(?:[-*+]\s+)?[*_(\[]*(?:\d+|[A-Za-z]|[IVXLC]+|[ivxlc]{1,4})\)?")
_CAPITALIZED = re.compile(r"(?<![^\W_])[A-Z][^\W_]*")
# The rest of a bold/italic run after its first word ("**This** is" -> "").
_FORMATTED_REST = re.compile(r"[^*_\n]*")
# A formatted run that is a name or title: another capitalized word or a
# case-name "v." ("_Smith v. Jones_", "**Rule Against Perpetuities**").
_FORMATTED_NAME = re.compile(r"(?<![^\W_])(?:[A-Z]|vs?\.)")
_LOWERCASE_WORD = re.compile(r"(?<![^\W_])[a-z][^\W_]*")
# Words that open sentences but are never names, however often they appear
# capitalized ("This rule. **This** is" -> "this rule; **this** is").
_NEVER_NAMES = frozenset(
    "this that these those there here then thus it its he she they we you his her their our "
    "but so if when where while although though because since however therefore also "
    "and or not no yes what which who why how each every all any some both either neither "
    "such another other many most much".split()
)
_START_SKIPS = " \t*_\"'“‘([>"


def _starts_sentence(before):
    """Whether a word after ``before`` (its line so far) opens a sentence."""
    rest = before.rstrip(_START_SKIPS)
    if not rest or rest[-1] in ".!?:-–—+":
        return True
    return bool(_LIST_MARKER_ONLY.fullmatch(rest.rstrip(".)")))


def word_usage(text):
    """Count each word's uses on non-heading lines.

    Returns three counters keyed by lowercased word: capitalized mid-sentence,
    capitalized anywhere, and lowercase.
    """
    mid = collections.Counter()
    anywhere = collections.Counter()
    lowercase = collections.Counter()
    for line in text.split("\n"):
        if line.lstrip().startswith("#"):
            continue  # title case says nothing about names
        for match in _CAPITALIZED.finditer(line):
            word = match.group(0).lower()
            anywhere[word] += 1
            if not _starts_sentence(line[:match.start()]):
                mid[word] += 1
        lowercase.update(m.group(0) for m in _LOWERCASE_WORD.finditer(line))
    return mid, anywhere, lowercase


def _keeps_capital(match, usage):
    """A capital after a joined break stays on names, acronyms, quotations and formatted titles."""
    word = match.group("word")
    if len(word) == 1 or not word[1:].islower():
        return True  # "D", "I", "PTO", "McDonald", "F3d"
    if any(c in match.group("open") for c in "\"'“‘"):
        return True  # a quotation
    if any(c in match.group("open") for c in "*_"):
        rest = _FORMATTED_REST.match(match.string, match.end()).group(0)
        if _FORMATTED_NAME.search(rest):
            return True  # an italic case name or bold multi-word title
    mid, anywhere, lowercase = usage
    low = word.lower()
    if low in _NEVER_NAMES:
        return False
    if low in _MONTH_WORDS:
        return True  # "; Dec 5 deadline"
    if lowercase[low]:
        return mid[low] >= lowercase[low]  # "the Court" where mostly so
    if mid[low] > 0 or anywhere[low] > 1:
        return True  # "Gabrielle" again elsewhere, never lowercase
    return bool(_NEXT_NAME.match(match.string, match.end()))  # "Jeffrey Clark"


def sentence_breaks(line, usage):
    """Yield ``(match, lower)`` for each sentence break inside one line.

    ``match`` is a ``_BREAK`` match (the period at ``match.start()``, the
    next word at ``match.start("word")``); ``lower`` says whether that word
    loses its capital. ``usage`` comes from ``word_usage``.
    """
    if line.lstrip().startswith(("#", "|")):
        return
    quoted = [m.span() for m in _QUOTED.finditer(line)]
    for match in _BREAK.finditer(line):
        start = match.start()
        before = line[:start]
        if any(a <= start < b for a, b in quoted):
            continue
        if _BREAK_ABBREVIATION_END.search(before.rstrip("*_")):
            continue
        if _LIST_MARKER_ONLY.fullmatch(before):
            continue
        yield match, not _keeps_capital(match, usage)


def _join_line(line, usage):
    out = []
    pos = 0
    for match, lower in sentence_breaks(line, usage):
        word = match.group("word")
        if lower:
            word = word[0].lower() + word[1:]
        out.append(line[pos:match.start()])
        out.append(match.group("close") + ";" + match.group("gap") + match.group("open") + word)
        pos = match.end()
    out.append(line[pos:])
    return "".join(out)


def join_sentences(text, context=None):
    """Join sentences inside each line with "; ", lowercasing the next word.

    The next word keeps its capital when it is a single letter, has another
    capital ("PTO", "McDonald"), opens quoted text, or opens bold/italic text
    that is a name or title ("_Smith v. Jones_", "**Rule Against
    Perpetuities**"); otherwise bold/italic is no different ("**This** is" ->
    "**this** is"). It also keeps it when it is not a common function word
    ("This", "But") and ``context`` (default ``text``) marks it a name:
    capitalized mid-sentence at least as often as lowercase ("the Court"), or
    never lowercase but capitalized again elsewhere ("Gabrielle"). Lengths are
    preserved: only the period becomes a semicolon (moved past closing
    formatting) and one letter changes case.
    """
    usage = word_usage(text if context is None else context)
    return "\n".join(_join_line(line, usage) for line in text.split("\n"))


def _capitalize_line(line):
    """Uppercase the first letter, skipping a heading marker, formatting + list markers.

    A numbered item ("1. d committed…", "(a) novelty…") capitalizes its first
    word; only a line whose first real word starts with a digit ("1952 Act…",
    "8A limits…") is left alone.
    """
    match = re.match(r"""\s*(?:#{1,6}[ \t]+)?(?:[*_\"'(>\[]+)?(?:\(?(?:[0-9]+|[a-z])[.)]\s+)?(?:[-–—+]\s+)?(?:\(?[a-z][.)]\s+)?(?:[*_\"'(\[]+)?([A-Za-z])""", line)
    if match is None:
        return line
    i = match.start(1)
    return line[:i] + line[i].upper() + line[i + 1:]


def _delete_period_line(line):
    """Drop a terminal period, including one before closing quotes/parens,
    unless it ends an abbreviation."""
    s = line.rstrip()
    match = _TERMINAL_PERIOD.search(s)
    if match is None or _ABBREVIATION_END.search(s, 0, match.start()):
        return s
    return s[:match.start()] + match.group(1)


def _delete_backslash_line(line):
    """Drop a terminal backslash."""
    s = line.rstrip()
    return s[:-1] if s.endswith("\\") else s


def _format_line(line):
    indent = line[: len(line) - len(line.lstrip(" \t"))]
    if indent == " ":
        # Single leading space is deletion residue, not indentation.
        indent = ""
    body = line[len(indent):]
    body = _SPACES.sub(" ", _EMPTY_BOLD.sub("", _EMPTY_ITALIC.sub("", body)).strip())
    body = _delete_backslash_line(_delete_period_line(_capitalize_line(body)))
    return indent + body


def _format_text(text):
    return "\n".join(_format_line(line) for line in text.split("\n"))


def capitalize_first_word(text):
    """Capitalize the first letter of each line, skipping leading formatting."""
    return "\n".join(_capitalize_line(line) for line in text.split("\n"))


def delete_periods(text):
    """Delete periods that end a line, including before closing quotes."""
    return "\n".join(_delete_period_line(line) for line in text.split("\n"))


def delete_trailing_backslashes(text):
    """Delete backslashes that end a line."""
    return "\n".join(_delete_backslash_line(line) for line in text.split("\n"))


def outline_text(text):
    """Compress verbose notes into compact outline form."""
    return join_sentences(_format_text(apply_replacements(text)))



def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Abbreviate law school notes into compact outline form."
    )
    parser.add_argument(
        "--input",
        default="input_text.txt",
        help="Input file path (default: input_text.txt)",
    )
    parser.add_argument(
        "--output",
        default="output_text.txt",
        help="Output file path (default: output_text.txt)",
    )
    args = parser.parse_args(argv)

    try:
        with open(args.input, "r", encoding="utf-8") as f:
            input_text = f.read()
    except FileNotFoundError:
        print(f"Error: input file '{args.input}' not found.")
        raise SystemExit(1)

    output_text = outline_text(input_text)

    try:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_text)
    except OSError as e:
        print(f"Error: could not write '{args.output}': {e}")
        raise SystemExit(1)

    print(f"Processing complete! Output written to {args.output}")


if __name__ == "__main__":
    main()
