#!/usr/bin/env python3
"""Проверка и оценка заголовков (H1), подзаголовков карточек, SEO-заголовков и H2/H3
для статей hs-manacost.ru по нормам прайма (8 342 статьи) без сети и внешних зависимостей.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
EXAMPLES_PATH = SCRIPT_DIR.parent / "references" / "prime-examples.json"

SEO_TITLE_MAX_PX = 580
SEO_TITLE_MIN_PX = 200
H1_MIN_CHARS = 22
H1_IDEAL_MAX_CHARS = 68
H1_SERIES_MAX_CHARS = 76
SUBTITLE_MIN_CHARS = 65
SUBTITLE_IDEAL_MIN = 85
SUBTITLE_IDEAL_MAX = 185
SUBTITLE_MAX_CHARS = 210
BRAWL_SUBTITLE_MIN = 50
OVERLAP_WARN_PCT = 65.0
MIN_NEW_SUBTITLE_WORDS = 6

VALID_GENRES = {
    "deck_guide",
    "bg_guide",
    "meta_report",
    "deck_collection",
    "tierlist_rating",
    "patch_balance",
    "card_reveal",
    "editorial_feature",
    "news",
    "brawl",
}
EDITORIAL_GENRES = {
    "deck_guide",
    "bg_guide",
    "meta_report",
    "deck_collection",
    "tierlist_rating",
    "card_reveal",
    "editorial_feature",
}

WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
SOFT_HYPHEN = "\u00ad"

# --- Русский стеммер (совместим с IndexPilot / article-seo) ------------------
_RV = re.compile(r"^(.*?[аеиоуыэюя])(.*)$", re.DOTALL)
_PERFECTIVE = re.compile(r"((ив|ивши|ившись|ыв|ывши|ывшись)|((?<=[ая])(в|вши|вшись)))$")
_REFLEXIVE = re.compile(r"(с[яь])$")
_ADJECTIVE = re.compile(
    r"(ее|ие|ые|ое|ими|ыми|ей|ий|ый|ой|ем|им|ым|ом|его|ого|ему|ому|их|ых|ую|юю|ая|яя|ою|ею)$"
)
_PARTICIPLE = re.compile(r"((ивш|ывш|ующ)|((?<=[ая])(ем|нн|вш|ющ|щ)))$")
_VERB = re.compile(
    r"((ила|ыла|ена|ейте|уйте|ите|или|ыли|ей|уй|ил|ыл|им|ым|ен|ило|ыло|ено|ят|ует|уют|ит|ыт|ены|ить|ыть|ишь|ую|ю)"
    r"|((?<=[ая])(ла|на|ете|йте|ли|й|л|ем|н|ло|но|ет|ют|ны|ть|ешь|нно)))$"
)
_NOUN = re.compile(
    r"(а|ев|ов|ие|ье|е|иями|ями|ами|еи|ии|и|ией|ей|ой|ий|й|иям|ям|ием|ем|ам|ом|о|у|ах|иях|ях|ы|ь|ию|ью|ю|ия|ья|я)$"
)
_DERIVATIONAL = re.compile(
    r"[^аеиоуыэюя][аеиоуыэюя]+[^аеиоуыэюя]+[аеиоуыэюя].*(?<=о)сть?$"
)
_DERIVATIONAL_END = re.compile(r"ость?$")
_STEMS: dict[str, str] = {}


def _cut(text: str, pattern: re.Pattern[str]) -> tuple[str, bool]:
    result = pattern.sub("", text, count=1)
    return result, result != text


def russian_stem(word: str) -> str:
    word = word.lower().replace("ё", "е")
    if word in _STEMS:
        return _STEMS[word]
    stem_value = word
    parts = _RV.match(word)
    if parts and parts.group(2):
        start, rv = parts.group(1), parts.group(2)
        rv, cut = _cut(rv, _PERFECTIVE)
        if not cut:
            rv, _ = _cut(rv, _REFLEXIVE)
            rv, cut = _cut(rv, _ADJECTIVE)
            if cut:
                rv, _ = _cut(rv, _PARTICIPLE)
            else:
                rv, cut = _cut(rv, _VERB)
                if not cut:
                    rv, _ = _cut(rv, _NOUN)
        rv, _ = _cut(rv, re.compile(r"и$"))
        if _DERIVATIONAL.search(rv):
            rv, _ = _cut(rv, _DERIVATIONAL_END)
        rv, cut = _cut(rv, re.compile(r"ь$"))
        if not cut:
            rv, _ = _cut(rv, re.compile(r"ейше?$"))
            rv = re.sub(r"нн$", "н", rv)
        stem_value = start + rv
    _STEMS[word] = stem_value
    return stem_value


def stem(word: str) -> str:
    if re.search(r"[А-Яа-яЁё]", word):
        return russian_stem(word)
    w = word.lower()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not re.search(r"(ss|us|is)$", w):
        return w[:-1]
    return w


# --- Ширина заголовка (точная формула IndexPilot / article-seo) --------------
def title_width(text: str) -> int:
    width = 0.0
    for char in text:
        if char in "—–":
            width += 20.0
        elif char in " .,:;!|'`ijltfrI()[]":
            width += 5.6
        elif char in "mwMWжшщмыюЖШЩМЫЮ@%":
            width += 16.0
        elif char in "гт":
            width += 8.6
        elif char.isdigit():
            width += 11.1
        elif char.isupper() and char.lower() != char:
            width += 13.6
        else:
            width += 10.6
    return int(width + 0.5)


# --- Словари классов, стоп-слов и норм Манакоста ----------------------------
CLASSES = {
    "Рыцарь смерти": ["дк"],
    "Охотник на демонов": ["дх"],
    "Друид": ["дру"],
    "Охотник": ["хант"],
    "Маг": [],
    "Паладин": ["пал"],
    "Жрец": ["прист"],
    "Разбойник": ["рога"],
    "Шаман": ["шам"],
    "Чернокнижник": ["лок", "варлок"],
    "Воин": ["вар"],
}
CLASS_FORMS = {
    "дк": ["дк"],
    "дх": ["дх"],
    "дру": ["дру"],
    "бг": ["бг"],
    "хант": ["хант", "ханта", "ханту", "хантом", "ханте", "ханты", "хантов"],
    "пал": ["пал", "палу", "палом", "пале", "палы", "палов"],
    "прист": ["прист", "приста", "присту", "пристом", "присте", "присты", "пристов"],
    "рога": ["рога", "роги", "роге", "рогу", "рогой"],
    "шам": ["шам", "шама", "шаму", "шамом", "шаме", "шамы", "шамов"],
    "лок": ["лок", "лока", "локу", "локом", "локе", "локи", "локов"],
    "вар": ["вар", "вара", "вару", "варом", "варе", "вары", "варов"],
}
STOP_WORDS = {
    "и", "в", "во", "на", "для", "по", "от", "с", "со", "к", "о", "об", "из", "за", "у",
    "но", "а", "же", "ли", "не", "ни", "как", "что", "это", "этот", "эта", "эти", "этой",
    "этом", "этим", "его", "ее", "их", "мы", "вы", "вам", "вас", "все", "уже", "еще", "при",
    "или", "без", "над", "под", "про", "при", "так", "там", "тут", "вот", "даже", "только",
    "гайд", "обзор", "колода", "колоды", "колоду", "колодой", "архетип", "архетипу",
    "поля", "полей", "полях", "сражений", "стандарт", "стандарта", "стандарте",
    "вольный", "вольного", "вольном", "hearthstone", "меты", "мете", "мета",
}
PROPER_WORDS = (
    [w for name in CLASSES for w in name.split()]
    + ["Вольный", "Стандарт", "Арена", "Легенда", "Поля", "Полях", "Дуэли", "Твист", "Наемники"]
)
ALLOWED_CAPS = {
    "ОТК", "АПМ", "МСК", "США", "ФКС", "ПВП", "ПВЕ", "НПЦ",
    "КАТАКЛИЗМ", "КАТАКЛИЗМА", "КАТАКЛИЗМЕ", "КАТАКЛИЗМОВ",
    "ТИТАНЫ", "ТИТАНОВ", "ТИТАНАХ", "МАТРИАРХ", "СМЕРТИ", "МАНАКОСТ",
}

GUIDE_NA_RE = re.compile(
    r"(?<![\w-])гайд(?:а|у|ом|е|ы|ов|ам|ами|ах)?\s+на(?![\w-])",
    re.IGNORECASE,
)
TRUNCATED_END_RE = re.compile(
    r"(?:\.{3}|…|[—–:,-]|(?<![\w-])(?:и|а|в|во|на|по|для|от|с|со|к|о|об|из|за|у|или))\s*$",
    re.IGNORECASE,
)
HTML_OR_ARTIFACT_RE = re.compile(r"<[a-z/][^>]*>|&(?:nbsp|shy|amp|quot|lt|gt);|(?<!\.)\.{2}(?!\.)|  +")
SPACED_HYPHEN_RE = re.compile(r"\s[-–]\s")
MODE_BG_CAPS_RE = re.compile(r"\bПол(?:я|ей|ях|ям|ями)\s+Сражений\b")
MODE_WILD_LOWER_RE = re.compile(
    r"(?<![а-яёa-z])(?:в\s+вольном|вольного\s+(?:формата|режима)|мета\s+вольного|для\s+вольного)\b"
)
ARCHETYPE_HYPHEN_RE = re.compile(
    r"\b(?:квест|фейс|мех|контроль|агро|миракл|хайлендер|спелл|токен|дракон|биг|темпо|рамп|секрет|пират|мурлок|звер|демон|нежить|элем|берн|хэндбафф)"
    r"-(?:маг[ауеом]*|хант[ауеом]*|охотник[ауеом]*|паладин[ауеом]*|воин[ауеом]*|жрец[ауеом]*|прист[ауеом]*|разбойник[ауеом]*|рог[аиеу]*|шаман[ауеом]*|друид[ауеом]*|чернокнижник[ауеом]*|лок[ауеом]*|дк|дх|колод[ауеыой]*|дек[аиеуой]*)\b",
    re.IGNORECASE,
)
EDITORIAL_YO_RE = re.compile(
    r"\b(?:ещё|её|всё|вперёд|отчёт[ауеыом]*|мета-отчёт[ауеыом]*|нём|своём|моём|твоём|"
    r"лёгк[а-я]+|тяжёл[а-я]+|чётн[а-я]+|нечётн[а-я]+|тёмн[а-я]+|придёт[а-я]*|найдёт[а-я]*|"
    r"возьмёт[а-я]*|пойдёт[а-я]*|разберём[а-я]*|вернёт[а-я]*|ждёт[а-я]*|даёт[а-я]*|"
    r"подъём[а-я]*|приём[а-я]*|объём[а-я]*|идёт|принесёт|перевернёт|остаётся|начнёт[а-я]*)\b",
    re.IGNORECASE,
)
BG_FORBIDDEN_RE = [
    ("племя/племена", re.compile(r"\bплемен[а-я]*\b|\bплем[яе]\b", re.IGNORECASE)),
    ("раса/расы (для БГ пишите «тип существ»)", re.compile(r"\bрас(?:а|ы|е|у|ой|ам|ами|ах)?\b", re.IGNORECASE)),
    ("лавка (пишите «таверна»)", re.compile(r"\bлавк(?:а|и|е|у|ой|ам|ами|ах)\b", re.IGNORECASE)),
    ("магазин (пишите «таверна»)", re.compile(r"\bмагазин(?:а|у|е|ом|ы|ов|ам|ами|ах)?\b", re.IGNORECASE)),
    ("доска (пишите «стол»)", re.compile(r"\bдоск(?:а|и|е|у|ой)\b", re.IGNORECASE)),
    ("раскачка таверны (пишите «в фазе вербовки»)", re.compile(r"раскачк[а-я]+\s+таверн", re.IGNORECASE)),
]
SUBTITLE_CLICHES = [
    ("«В этой/данной статье…»", re.compile(r"\bв\s+(?:этой|данной)\s+статье\b", re.IGNORECASE)),
    ("«В этом/данном гайде/материале…»", re.compile(r"\bв\s+(?:этом|данном)\s+(?:гайде|руководстве|материале)\b", re.IGNORECASE)),
    ("«В сегодняшнем материале/гайде…»", re.compile(r"\bв\s+сегодняшн[а-я]+\s+(?:материале|гайде|выпуске|обзоре)\b", re.IGNORECASE)),
    ("«речь пойдет»", re.compile(r"\bречь\s+пойд[её]т\b", re.IGNORECASE)),
    ("штамп «с огромным потенциалом»", re.compile(r"с\s+огромным\s+потенциалом", re.IGNORECASE)),
    ("копипаст-шаблон БГ мета-отчета", re.compile(r"ознакомьтесь\s+с\s+нашим\s+мета-отч[её]том:\s*в\s+н[её]м\s+мы\s+покажем", re.IGNORECASE)),
    ("канцелярское «Ознакомьтесь» (в прайме — «Узнайте/Знакомьтесь/Разбираем»)", re.compile(r"\bознакомьтесь\b", re.IGNORECASE)),
    ("копипаст-шаблон с опечаткой «о положение»", re.compile(r"узнайте\s+о\s+положение\s+класса", re.IGNORECASE)),
    ("штамп «все это и многое другое ждет вас»", re.compile(r"вс[её]\s+это\s+и\s+многое\s+другое\s+жд[её]т\s+вас", re.IGNORECASE)),
    ("канцелярское «вашему вниманию»", re.compile(r"вашему\s+вниманию\s+представлен", re.IGNORECASE)),
]
DRY_CARD_REVEAL_RE = re.compile(
    r"^(?:\([^)]+\)\s*)?\d+\s+нов(?:ых|ые|ая)\s+(?:общих\s+|классовых\s+)?карт[аы]?\b",
    re.IGNORECASE,
)
FORMAT_FIRST_RE = re.compile(
    r"^(?:\([^)]+\)\s*|\{[^}]+\}\s*)?(?:большой\s+|подробный\s+|авторский раздел:\s*|первый\s+|полный\s+)?(?:гайд|обзор|мета-?отч[её]т|руководство)\b",
    re.IGNORECASE,
)
HOOK_BEFORE_FORMAT_RE = re.compile(
    r"[—–:?.!]\s*(?:большой\s+|подробный\s+)?(?:гайд|обзор|мета-?отч[её]т|vicious|анонс)",
    re.IGNORECASE,
)
HERO_PERSONIFICATION_RE = re.compile(
    r"\b(?:гаррош[ауе]?|валир[аыеу]?|гул['’]дан[ауе]?|тралл[ауе]?|утер[ауе]?|рексар[ауе]?|"
    r"малфурион[ауе]?|андуин[ауе]?|джайн[аыеу]?|иллидан[ауе]?|артас[ауе]?)\b",
    re.IGNORECASE,
)
INDEXPILOT_GUIDE_COLLISION_RE = re.compile(
    r"(?<![^\W_])(?:нерф|обновлени|патч|муллиган|мулиган|матчап)",
    re.IGNORECASE,
)
SUPERLATIVE_CLAIM_RE = re.compile(
    r"\b(?:лучш(?:ая|ий|ее|ие|их)\s+(?:колод[а-я]*|стратеги[а-я]*|геро[яевй]+|дек[а-я]*)|"
    r"сильнейш(?:ая|ий|ее|ие|их)|тир[-\s]?1|имб(?:а|у|ы|ой|аланс[а-я]*)|"
    r"лидер(?:ом|ы|а)?\s+(?:меты|класса|ладдера)|"
    r"самым\s+высоким\s+винрейтом|абсолютн(?:ая|ый)\s+лидер)\b",
    re.IGNORECASE,
)
DATA_PROOF_IN_ARTICLE_RE = re.compile(
    r"\b(?:hsreplay|hsguru|firestone|vicious\s+syndicate|d0nkey|топ-\d+|легенд|"
    r"винрейт|\d{2}(?:[.,]\d)?%|счет[а-я]*\s+\d+-\d+|партий|игр|выборк)\b",
    re.IGNORECASE,
)

# --- Рычаги привлечения (хуки прайма) ---------------------------------------
HOOK_DETECTORS: list[tuple[str, re.Pattern[str]]] = [
    ("mechanic_number", re.compile(
        r"(?:\b\d+\s+(?:[а-яё-]+\s+){0,2}(?:ход[ауе]?|хп|урон[а]?|кристалл[а-я]*|побед[а-я]*|карт[а-я]*|колод[а-я]*|стратеги[а-я]*|комбинац[а-я]*|ошибок|причин|существ|нерф[а-я]*|бафф[а-я]*|комплект[а-я]*|геро[яев]+|легендар[а-я]+|аксессуар[а-я]*)|"
        r"\b(?:к|на|за)\s+\d+(?:-\d+)?(?:-?[мй])?\s+ход[ауе]?|\bодной\s+картой\b|\bза\s+один\s+ход\b|\bтоп-\d+\b|\bот\s+худш[а-я]+\s+к\s+лучш|"
        r"\bкак\s+(?:разогнать|собрать|реализовать|комбинировать)\b)",
        re.IGNORECASE,
    )),
    ("proof_rank_pro", re.compile(
        r"(?:\bтоп-?\d+\s+легенд|\bиз\s+топа\s+легенд|\bдля\s+взятия\s+легенд|\b\d{2}(?:[.,]\d)?%\s*винрейт|\bвинрейт[а-я]*\s+\d{2}%|"
        r"\bсчет[а-я]*\s+\d+-\d+|\bза\s+\d{2,}\s+игр|\bот\s+[A-Z][A-Za-z0-9_]{2,}\b|\bот\s+(?:топ-игрока|Дикого Зверя))",
        re.IGNORECASE,
    )),
    ("budget_dust", re.compile(
        r"(?:\b\d{3,5}\s*пыли|\bбюджетн[а-я]+|\bдешев[а-я]+|\bнедорог[а-я]+|\bради\s+пыли|\bкрафт[а-я]*\b|\bнебольшой\s+коллекц)",
        re.IGNORECASE,
    )),
    ("counter_enemy", re.compile(
        r"(?:\bантигайд\b|\bконтр(?:а|ить|колод[а-я]*|-колод[а-я]*)\b|\bответ\s+на\b|\bспособ[а-я]*\s+борьбы\s+с\b|"
        r"\bкак\s+(?:победить|обыграть|сломать|контрить|бороться)|\bгроза\s+[а-я]+|\bразрушитель\s+меты|\bубийца\s+[а-я]+|\bконсид\b)",
        re.IGNORECASE,
    )),
    ("paradox_contrast", re.compile(
        r"(?:\bнедооценен[а-я]*|\bнеобычн[а-я]*|\bнеметов[а-я]*|\bфанов[а-я]*|\bмем\s+или\b|\bи\s+зря\b|\bпротиворечив[а-я]*|"
        r"\bнезаслуженно|\bсквозь\s+свои\s+же\s+нерфы|\bмаксимально\s+просто\s+о\s+самой\s+сложной|"
        r"\bбаффали\s+.+\s+получили|\bно\s+только\s+если|\bв\s+тени\b|\bраньше\s+считал[а-я]*|\bно\s+далеко\s+не|"
        r"\bпока\s+.+,\s+|\bхудших\b|\bвозвращение\s+классики|\bчто\s+не\s+так\s+с\b)",
        re.IGNORECASE,
    )),
    ("urgency_fomo", re.compile(
        r"(?:\bпоследн(?:ий\s+шанс|яя\s+возможность)|\bуспе(?:йте|вайте)|\bдо\s+нерфов|\bуже\s+в\s+игре|"
        r"\bуже\s+(?:сегодня|завтра|в\s+марте|в\s+апреле|в\s+мае|в\s+июне|в\s+июле|в\s+августе|в\s+сентябре|в\s+октябре|в\s+ноябре|в\s+декабре|в\s+январе|в\s+феврале)|"
        r"\bранн(?:его|ий)\s+доступ|\bважно:|\bсрочно\b)",
        re.IGNORECASE,
    )),
    ("pain_question", re.compile(
        r"(?:\?|^(?:надоел|устал|немного\s+устал|приелись|скучаете|сомневаетесь|хотите|давно\s+хотели|всегда\s+хотели|не\s+знаете|ищете|часто\s+встречаете|половина\s+новых))",
        re.IGNORECASE,
    )),
    ("status_challenge", re.compile(
        r"(?:\bсам(?:ая|ый|ое|ые|ых)\s+(?:сложн|требовательн|уникальн|быстр|стабильн|популярн|влиятельн|сильн|интересн)|"
        r"\bспособная\s+победить\s+любого|\bлучший\s+(?:первый\s+ход|лейтгейм|балансный)|"
        r"\bлидер\s+меты|\bтир-1\b|\bглавное\s+открытие|\bбесконечн[а-я]+|\bперевернуть\s+партию)",
        re.IGNORECASE,
    )),
    ("narrative_conflict", re.compile(
        r"(?:\bпал\b|\bда\s+здравству|\bтрон\b|\bкоронац|\bкрах\b|\bупадок\b|\bвозвышен|\bгосподств|"
        r"\bдоминац|\bпереворот|\bперевернул[аи]?\s+мету|\bвосстал|\bмертвы\b|\bсмена\s+лидера|\bпобеда\s+фана|"
        r"\bпрокладывает\s+путь|\bуничтожает\s+мету|\bзахватил[аи]?\s+ладдер)",
        re.IGNORECASE,
    )),
    ("hero_personification", HERO_PERSONIFICATION_RE),
]

# --- Обязательные разделы для H2/H3 (совместимы с article-seo / IndexPilot) --
REQUIRED_SECTIONS = {
    "deck_guide": [
        ("Состав и код колоды", r"колод|дек|код|состав|сборк|список карт"),
        ("Муллиган", r"муллиган|мулиган|стартов"),
        ("Стратегия / как играть", r"стратеги|как играть|план игры|тактик|геймплей"),
        ("Матчапы", r"матчап|против"),
        ("Замены", r"замен|альтернатив|бюджет"),
    ],
    "meta_report": [
        ("Список колод или тиров", r"тир|список|лучшие колоды|топ"),
        ("Что изменилось", r"изменени|что нового|нерф|бафф|тенденц"),
    ],
    "tierlist_rating": [
        ("Тиры / рейтинг", r"тир|список|рейтинг|лучшие|худшие|топ"),
    ],
    "patch_balance": [
        ("Что изменилось", r"изменени|что нового|нерф|бафф|правк"),
        ("Влияние на мету", r"мет|влияни|что это значит|последств"),
    ],
}
GENERIC_SUBHEADINGS = {
    "введение", "вступление", "основная часть", "заключение", "вывод", "выводы", "итог", "итоги",
}


def title_case_words(title: str) -> list[str]:
    proper = {russian_stem(w.lower()) for w in PROPER_WORDS} | {
        form for forms in CLASS_FORMS.values() for form in forms
    }
    words = [w for w in re.findall(r"[^\W\d_]+", title) if re.search(r"[а-яё]", w.lower())]
    content = [
        w for w in words[1:]
        if len(w) >= 3
        and not w.isupper()
        and w.lower() not in proper
        and russian_stem(w.lower()) not in proper
    ]
    capital = [w for w in content if w[0].isupper()]
    if len(capital) >= 3 and len(capital) >= 0.75 * len(content):
        return capital
    return []


def all_caps_words(text: str) -> list[str]:
    found = []
    for word in re.findall(r"\b[А-ЯЁ]{4,}\b", text):
        if word not in ALLOWED_CAPS:
            found.append(word)
    return found


def significant_stems(text: str) -> set[str]:
    words = [w.lower().replace("ё", "е").replace("’", "'") for w in WORD.findall(text)]
    return {
        stem(w)
        for w in words
        if len(w) >= 3 and w not in STOP_WORDS and not w.isdigit()
    }


def sentence_count(text: str) -> int:
    cleaned = text.strip()
    if not cleaned:
        return 0
    parts = [p.strip() for p in re.split(r"[.!?]+(?:\s+|$)", cleaned) if p.strip()]
    return max(1, len(parts))


def canonical_tokens(text: str) -> list[str]:
    syn = {}
    for canonical, aliases in CLASSES.items():
        for alias in aliases:
            for form in CLASS_FORMS.get(alias, [alias]):
                syn[form] = canonical.lower()
    syn.update({"дека": "колода", "деки": "колода", "деку": "колода", "сборка": "колода", "билд": "колода"})
    raw = [w.lower().replace("ё", "е").replace("’", "'") for w in WORD.findall(text)]
    out: list[str] = []
    for w in raw:
        mapped = syn.get(w, w)
        for part in mapped.split():
            out.append(stem(part))
    return out


def keyword_position(text: str, keyword: str) -> int:
    kw = [stem(w.lower().replace("ё", "е").replace("’", "'")) for w in WORD.findall(keyword) if w.lower() not in {"и", "в", "во", "на", "для", "по", "от", "с", "к", "о", "из", "за", "у"}]
    if not kw:
        return -1
    tokens = canonical_tokens(text)
    window = len(kw) + 2
    for i in range(len(tokens)):
        if tokens[i] not in kw:
            continue
        rem = {}
        for item in kw:
            rem[item] = rem.get(item, 0) + 1
        for off in range(window):
            if i + off >= len(tokens):
                break
            cur = tokens[i + off]
            if rem.get(cur):
                rem[cur] -= 1
        if not any(rem.values()):
            return i
    return -1


def detect_hooks(title: str, subtitle: str) -> list[str]:
    combined = f"{title}\n{subtitle}".strip()
    hooks = []
    for name, pattern in HOOK_DETECTORS:
        if pattern.search(combined):
            hooks.append(name)
    return hooks


def extract_headings_from_article(text: str) -> list[tuple[int, str]]:
    headings: list[tuple[int, str]] = []
    if re.search(r"<h[1-6]\b", text, re.IGNORECASE):
        for m in re.finditer(r"<h([1-6])\b[^>]*>(.*?)</h\1>", text, re.IGNORECASE | re.DOTALL):
            clean = re.sub(r"<[^>]+>", " ", m.group(2))
            headings.append((int(m.group(1)), " ".join(clean.split())))
        return headings
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line.strip())
        if m:
            headings.append((len(m.group(1)), m.group(2).strip()))
    return headings


def is_bg_context(genre: str, mode: str, title: str, subtitle: str) -> bool:
    if genre == "bg_guide" or mode.lower() in {"battlegrounds", "bg", "бг"}:
        return True
    hay = f"{title} {subtitle}".lower()
    return bool(re.search(r"пол(?:я|ей|ях|ям)\s+сражений|\bбг\b|battlegrounds", hay))


def evaluate_pair(
    title: str,
    subtitle: str = "",
    *,
    genre: str = "deck_guide",
    mode: str = "",
    keyword: str = "",
    seo_title: str = "",
    has_data_proof: bool | None = None,
    article_text: str | None = None,
) -> dict:
    title = title.strip()
    subtitle = subtitle.strip()
    seo_title = seo_title.strip()
    keyword = keyword.strip()

    checks: list[dict[str, str]] = []

    def add(check_id: str, status: str, message: str) -> None:
        checks.append({"id": check_id, "status": status, "message": message})

    bg = is_bg_context(genre, mode, title, subtitle)

    # 1. H1 nonempty
    if not title:
        add("title_nonempty", "red", "Заголовок (H1) пустой.")
    else:
        add("title_nonempty", "green", f"H1 задан ({len(title)} знаков, ~{title_width(title)} px).")

    # 2. HTML / soft hyphen / double dots
    artifacts = []
    for label, text in [("H1", title), ("подзаголовке", subtitle), ("SEO-заголовке", seo_title)]:
        if not text:
            continue
        if SOFT_HYPHEN in text:
            artifacts.append(f"мягкий перенос (&shy;) в {label}")
        if HTML_OR_ARTIFACT_RE.search(text):
            artifacts.append(f"HTML-тег, двойная точка или лишние пробелы в {label}")
    if artifacts:
        add("no_html_or_artifacts", "red", "Технический мусор: " + "; ".join(artifacts) + ".")
    else:
        add("no_html_or_artifacts", "green", "Нет HTML-тегов, мягких переносов и двойных точек.")

    # 3. Trailing period in H1
    if title.endswith(".") and not title.endswith("..."):
        add("no_trailing_period", "red", "Точка в конце H1 — уберите по норме Манакоста.")
    elif title:
        add("no_trailing_period", "green", "Нет точки в конце H1.")

    # 4. Truncated end in H1
    if title and TRUNCATED_END_RE.search(title):
        add("no_truncated_end", "red", "H1 обрывается на предлоге, тире, запятой или многоточии.")
    elif title:
        add("no_truncated_end", "green", "H1 завершён осмысленно.")

    # 5. "гайд на" vs "гайд по"
    guide_na_hits = []
    for label, text in [("H1", title), ("подзаголовке", subtitle), ("SEO-заголовке", seo_title)]:
        if text and GUIDE_NA_RE.search(text):
            guide_na_hits.append(label)
    if guide_na_hits:
        add("guide_preposition", "red", f"«Гайд на» в {', '.join(guide_na_hits)}: по норме Манакоста пишите «гайд по».")
    else:
        add("guide_preposition", "green", "Предлог «гайд по» соблюдён.")

    # 6. Battlegrounds terminology
    if bg:
        bg_hits = []
        for label, rx in BG_FORBIDDEN_RE:
            if rx.search(title) or rx.search(subtitle) or rx.search(seo_title):
                bg_hits.append(label)
        if bg_hits:
            add("bg_terminology", "red", "Нарушение терминологии Полей сражений: " + "; ".join(bg_hits) + ".")
        else:
            add("bg_terminology", "green", "Терминология Полей сражений чистая.")

    # 7. H1 length (prime + mobile)
    t_len = len(title)
    max_h1 = (
        H1_SERIES_MAX_CHARS
        if genre in {"meta_report", "patch_balance"} or title.startswith("(")
        else H1_IDEAL_MAX_CHARS
    )
    if title:
        if t_len < H1_MIN_CHARS:
            add("h1_length", "orange", f"H1 коротковат: {t_len} знаков (прайм-ориентир 35–68).")
        elif t_len > max_h1:
            add("h1_length", "orange", f"H1 длиннее нормы мобильного экрана: {t_len} знаков (ориентир до {max_h1}, медиана прайма 57–58).")
        else:
            add("h1_length", "green", f"Длина H1 в рабочем окне: {t_len} знаков (ориентир до {max_h1}).")

    # 8. Dash typography
    dash_hits = []
    for label, text in [("H1", title), ("подзаголовке", subtitle), ("SEO-заголовке", seo_title)]:
        if text and SPACED_HYPHEN_RE.search(text):
            dash_hits.append(label)
    if dash_hits:
        add("dash_typography", "orange", f"Дефис « - » или короткое тире « – » в {', '.join(dash_hits)}: используйте длинное тире «—».")
    else:
        add("dash_typography", "green", "Тире оформлено корректно («—»).")

    # 9. Title Case
    tc = title_case_words(title) if title else []
    if tc:
        add("no_title_case", "orange", f"Признак английского Title Case в H1 ({', '.join(tc[:4])}): с заглавной только первое слово и имена собственные.")
    else:
        add("no_title_case", "green", "Нет английского Title Case.")

    # 10. ALL CAPS clickbait
    caps = all_caps_words(f"{title} {subtitle}")
    if caps:
        add("no_all_caps_clickbait", "orange", f"Крикливый КАПС ({', '.join(caps[:4])}): в прайме Манакоста доля капса 0,1% — замените конкретикой.")
    else:
        add("no_all_caps_clickbait", "green", "Нет КАПС-кликбейта.")

    # 11. Editorial "ё"
    yo_hits = sorted({m.group(0) for m in EDITORIAL_YO_RE.finditer(f"{title} {subtitle} {seo_title}")})
    if yo_hits:
        add("no_yo_editorial", "orange", f"Буква «ё» в редакционных словах ({', '.join(yo_hits[:4])}): по СТИЛЬ.md пишем без «ё» (кроме официальных названий карт).")
    else:
        add("no_yo_editorial", "green", "Норма без «ё» в редакционных словах соблюдена.")

    # 12. Mode capitalization
    mode_issues = []
    combined_all = f"{title} {subtitle} {seo_title}"
    if MODE_BG_CAPS_RE.search(combined_all):
        mode_issues.append("«Поля сражений» пишется со строчной «сражений»")
    if MODE_WILD_LOWER_RE.search(combined_all):
        mode_issues.append("режим «Вольный» пишется с заглавной")
    if mode_issues:
        add("mode_capitalization", "orange", "; ".join(mode_issues) + ".")
    else:
        add("mode_capitalization", "green", "Регистр названий режимов в норме.")

    # 13. Archetype hyphenation
    ah = [m.group(0) for m in ARCHETYPE_HYPHEN_RE.finditer(combined_all)]
    if ah:
        add("archetype_hyphen", "orange", f"Дефис в названии архетипа/колоды ({', '.join(ah[:3])}): по СТИЛЬ.md пишем через пробел («Квест Маг», «агро колода»).")
    else:
        add("archetype_hyphen", "green", "Архетипы и описания колод без лишнего дефиса.")

    # 14. IndexPilot material-type collision in guide H1
    if genre in {"deck_guide", "bg_guide"} and title and INDEXPILOT_GUIDE_COLLISION_RE.search(title):
        hit = INDEXPILOT_GUIDE_COLLISION_RE.search(title).group(0)
        add(
            "indexpilot_type_collision",
            "orange",
            f"Слово «{hit}» в H1 гайда переключает тип материала IndexPilot с «Гайд» на «Патч/Муллиган/Матчапы». Вынесите его в подзаголовок или проверьте тип.",
        )

    # 14b. Dry card reveal template (2026 revolution: name 2-3 juicy cards/mechanics first)
    if genre == "card_reveal" and title and DRY_CARD_REVEAL_RE.match(title):
        add(
            "card_reveal_specificity",
            "orange",
            "Устаревший сухой шаблон анонсов («N новых карт…»): по стандарту 2026 вынесите в начало 2–3 самые яркие карты или механики батча до «— анонсы …».",
        )

    # 15. Subtitle length, rhythm & golden ratio (68 + 68)
    s_len = len(subtitle)
    s_parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", subtitle) if p.strip()] if subtitle else []
    s_sent = len(s_parts)
    s1_len = len(s_parts[0]) if s_parts else 0
    s2_len = len(s_parts[1]) if len(s_parts) >= 2 else 0
    min_sub = BRAWL_SUBTITLE_MIN if genre == "brawl" else SUBTITLE_MIN_CHARS
    if not subtitle:
        add("subtitle_length", "orange", "Подзаголовок карточки пустой (в прайме и 2026 заполняется у 83–95% статей).")
    elif s_len < min_sub:
        add("subtitle_length", "orange", f"Подзаголовок короткий: {s_len} знаков (прайм-окно 90–180 знаков).")
    elif s_len > SUBTITLE_MAX_CHARS:
        add("subtitle_length", "orange", f"Подзаголовок слишком длинный: {s_len} знаков — обрежется на карточке (прайм-окно 90–180, предел {SUBTITLE_MAX_CHARS}).")
    elif SUBTITLE_IDEAL_MIN <= s_len <= SUBTITLE_IDEAL_MAX or (genre == "brawl" and s_len >= BRAWL_SUBTITLE_MIN):
        add("subtitle_length", "green", f"Длина подзаголовка в прайм-окне: {s_len} знаков, {s_sent} предл.")
    else:
        add("subtitle_length", "green", f"Длина подзаголовка допустима: {s_len} знаков, {s_sent} предл. (идеал 90–180).")

    if subtitle and genre in EDITORIAL_GENRES:
        if s_sent < 2:
            add("subtitle_rhythm", "info", "В подзаголовке 1 предложение: в прайме 66% редакционных статей используют двухшаговый ритм ~68+68 знаков (зацепка → активный глагол + начинка).")
        elif s1_len > 140:
            add("subtitle_rhythm", "orange", f"1-е предложение подзаголовка перегружено ({s1_len} знаков при медиане прайма 68): сделайте зацепку короче и резче.")

    # Lead positioning (format_first vs hook_first)
    if not title:
        lead_style = "empty"
    elif FORMAT_FIRST_RE.match(title):
        lead_style = "format_first"
    elif HOOK_BEFORE_FORMAT_RE.search(title):
        lead_style = "hook_first"
    else:
        lead_style = "subject_first"

    # 16. Subtitle adds value (anti-tautology vs H1)
    t_stems = significant_stems(title)
    s_stems = significant_stems(subtitle)
    overlap_pct = round((len(t_stems & s_stems) / len(t_stems) * 100.0), 1) if (t_stems and s_stems) else 0.0
    new_words = len(s_stems - t_stems)
    if subtitle:
        t_head = " ".join(WORD.findall(title.lower().replace("ё", "е"))[:5])
        s_head = " ".join(WORD.findall(subtitle.lower().replace("ё", "е"))[:5])
        same_open = bool(t_head and len(t_head.split()) >= 4 and t_head == s_head)
        if same_open or (overlap_pct >= OVERLAP_WARN_PCT and new_words < MIN_NEW_SUBTITLE_WORDS):
            add(
                "subtitle_adds_value",
                "orange",
                f"Подзаголовок дублирует H1 (пересечение {overlap_pct}%, новых значимых слов: {new_words}). Добавьте новую игровую мысль, контраст или вопрос.",
            )
        elif overlap_pct >= 75.0:
            add(
                "subtitle_adds_value",
                "orange",
                f"Высокий повтор слов H1 в подзаголовке ({overlap_pct}%): проверьте, не пересказывает ли первая фраза заголовок.",
            )
        else:
            add(
                "subtitle_adds_value",
                "green",
                f"Подзаголовок дополняет H1 без тавтологии (пересечение {overlap_pct}%, новых слов: {new_words}).",
            )

    # 17. Subtitle cliches & template fatigue
    if subtitle:
        cliche_hits = [label for label, rx in SUBTITLE_CLICHES if rx.search(subtitle)]
        if cliche_hits:
            add("subtitle_no_cliche", "orange", "Канцелярит или затёртый шаблон в подзаголовке: " + "; ".join(cliche_hits) + ".")
        else:
            add("subtitle_no_cliche", "green", "Нет канцелярита и копипастных шаблонов.")

    # 18. Attraction hooks
    hooks = detect_hooks(title, subtitle)
    if hooks:
        add("hook_presence", "green", f"Обнаружены рычаги привлечения: {', '.join(hooks)}.")
    elif genre in EDITORIAL_GENRES:
        add("hook_presence", "orange", "Нет явного рычага привлечения (цифры/механики, пруфа, цены в пыли, контры, парадокса, срочности или вопроса-боли).")
    else:
        add("hook_presence", "info", "Информационный формат без явного эмоционального хука.")

    # 19. Claim honesty (superlatives / tier-1 / best without proof)
    claim_match = SUPERLATIVE_CLAIM_RE.search(f"{title} {subtitle}")
    if claim_match:
        if has_data_proof is False:
            add(
                "claim_honesty",
                "orange",
                f"Оценка силы «{claim_match.group(0)}» без подтверждения данными: по стандарту Манакоста замените на механику/особенность или укажите источник.",
            )
        elif article_text is not None and not DATA_PROOF_IN_ARTICLE_RE.search(article_text):
            add(
                "claim_honesty",
                "orange",
                f"В заголовке есть оценка «{claim_match.group(0)}», но в тексте статьи не найдены данные статистики, ранга или ссылки на про-игрока.",
            )
        else:
            add(
                "claim_honesty",
                "info",
                f"Используется сильная оценка «{claim_match.group(0)}» — убедитесь, что она подтверждена данными в статье.",
            )

    # 20. SEO title & keyword interplay
    if seo_title:
        seo_px = title_width(seo_title)
        if seo_px > SEO_TITLE_MAX_PX:
            add("seo_title_width", "red", f"SEO-заголовок шире выдачи IndexPilot: {seo_px} px из {SEO_TITLE_MAX_PX}.")
        elif seo_px < SEO_TITLE_MIN_PX:
            add("seo_title_width", "orange", f"SEO-заголовок коротковат: {seo_px} px.")
        else:
            add("seo_title_width", "green", f"SEO-заголовок помещается в выдачу: {seo_px} px из {SEO_TITLE_MAX_PX}.")
        if keyword:
            pos = keyword_position(seo_title, keyword)
            if pos < 0:
                add("seo_keyword", "red", f"Главного запроса «{keyword}» нет в SEO-заголовке.")
            elif pos <= 2:
                add("seo_keyword", "green", f"Ключ «{keyword}» в первых трёх словах SEO-заголовка.")
            else:
                add("seo_keyword", "orange", f"Ключ «{keyword}» начинается со слова {pos + 1} в SEO-заголовке; перенесите в первые 3 слова.")
    elif keyword and title:
        pos = keyword_position(title, keyword)
        t_px = title_width(title)
        if pos >= 0 and pos <= 2 and t_px <= SEO_TITLE_MAX_PX:
            add("seo_compat", "green", f"H1 сразу подходит и как SEO-заголовок (ключ в начале, {t_px} px ≤ {SEO_TITLE_MAX_PX}).")
        else:
            reason = []
            if pos < 0:
                reason.append("нет ключа")
            elif pos > 2:
                reason.append(f"ключ со слова {pos + 1}")
            if t_px > SEO_TITLE_MAX_PX:
                reason.append(f"ширина {t_px} px > {SEO_TITLE_MAX_PX}")
            add("seo_compat", "info", f"H1 хорош для витрины, но для IndexPilot нужен отдельный seo_title ({', '.join(reason)}).")

    red = sum(1 for c in checks if c["status"] == "red")
    orange = sum(1 for c in checks if c["status"] == "orange")
    green = sum(1 for c in checks if c["status"] == "green")

    return {
        "title": title,
        "subtitle": subtitle,
        "seo_title": seo_title,
        "genre": genre,
        "lead_style": lead_style,
        "metrics": {
            "title_chars": t_len,
            "title_px": title_width(title),
            "seo_title_px": title_width(seo_title) if seo_title else None,
            "subtitle_chars": s_len,
            "subtitle_sentences": s_sent,
            "s1_chars": s1_len,
            "s2_chars": s2_len,
            "overlap_pct": overlap_pct,
            "new_subtitle_words": new_words,
        },
        "hooks": hooks,
        "summary": {
            "red": red,
            "orange": orange,
            "green": green,
            "verdict": "fail" if red else ("warn" if orange else "pass"),
        },
        "checks": checks,
    }


def evaluate_subheadings(
    subheadings: list[str] | list[tuple[int, str]],
    *,
    genre: str = "deck_guide",
    mode: str = "",
) -> dict:
    checks: list[dict[str, str]] = []

    def add(check_id: str, status: str, message: str) -> None:
        checks.append({"id": check_id, "status": status, "message": message})

    normalized: list[tuple[int, str]] = []
    for item in subheadings:
        if isinstance(item, tuple):
            normalized.append((int(item[0]), str(item[1]).strip()))
        else:
            normalized.append((2, str(item).strip()))

    if not normalized:
        add("subheadings_present", "info", "Подзаголовки H2/H3 не переданы.")
        return {"count": 0, "checks": checks, "summary": {"red": 0, "orange": 0, "green": 0}}

    h1_inside = [text for level, text in normalized if level == 1]
    if h1_inside:
        add("subheadings_no_h1", "red", f"Внутри текста найден H1 ({h1_inside[0]}): заголовок записи уже H1, понизьте до H2.")
    else:
        add("subheadings_no_h1", "green", "Внутри текста нет лишних H1.")

    texts = [text for _, text in normalized]
    guide_na = [t for t in texts if GUIDE_NA_RE.search(t)]
    if guide_na:
        add("subheadings_guide_preposition", "red", f"«Гайд на» в подзаголовке раздела: {guide_na[0]}.")

    bg = genre == "bg_guide" or mode.lower() in {"battlegrounds", "bg", "бг"}
    if bg:
        bad_bg = []
        for t in texts:
            for label, rx in BG_FORBIDDEN_RE:
                if rx.search(t):
                    bad_bg.append(f"«{t}» ({label})")
        if bad_bg:
            add("subheadings_bg_terminology", "red", "Запрещённый термин БГ в H2/H3: " + "; ".join(bad_bg[:3]) + ".")

    generic = [t for t in texts if t.lower().rstrip(".:!?") in GENERIC_SUBHEADINGS]
    if generic:
        add("subheadings_specific", "orange", f"Безликие подзаголовки ({', '.join(generic)}): замените на конкретную игровую задачу раздела.")
    else:
        add("subheadings_specific", "green", "Подзаголовки разделов конкретные, без канцелярских шапок.")

    trailing_dots = [t for t in texts if t.endswith(".") and not t.endswith("...")]
    if trailing_dots:
        add("subheadings_no_dots", "orange", f"Точка в конце H2/H3 ({trailing_dots[0]}): уберите.")

    req = REQUIRED_SECTIONS.get(genre, [])
    if req:
        missing = [
            label
            for label, pat in req
            if not any(re.search(r"(?<![^\W_])(?:" + pat + ")", t.lower()) for t in texts)
        ]
        if missing:
            add("subheadings_seo_sections", "orange", "Для IndexPilot не читаются разделы: " + ", ".join(missing) + ".")
        else:
            add("subheadings_seo_sections", "green", "Все обязательные разделы для IndexPilot читаются в H2/H3.")

    red = sum(1 for c in checks if c["status"] == "red")
    orange = sum(1 for c in checks if c["status"] == "orange")
    green = sum(1 for c in checks if c["status"] == "green")
    return {"count": len(normalized), "checks": checks, "summary": {"red": red, "orange": orange, "green": green}}


def evaluate_pack(pack: dict, *, article_text: str | None = None) -> dict:
    if not isinstance(pack, dict) or not isinstance(pack.get("candidates"), list) or not pack["candidates"]:
        raise ValueError("Файл кандидатов должен содержать непустой массив candidates.")
    genre = str(pack.get("genre", "deck_guide")).strip() or "deck_guide"
    if genre not in VALID_GENRES:
        raise ValueError(f"Неизвестный genre: {genre}. Допустимы: {', '.join(sorted(VALID_GENRES))}.")
    mode = str(pack.get("mode", "")).strip()
    keyword = str(pack.get("keyword", "")).strip()
    has_data_proof = pack.get("has_data_proof")
    if has_data_proof is not None and not isinstance(has_data_proof, bool):
        raise ValueError("Поле has_data_proof должно быть true или false.")

    results = []
    for idx, item in enumerate(pack["candidates"], start=1):
        if not isinstance(item, dict) or not isinstance(item.get("title"), str):
            raise ValueError(f"Кандидат #{idx} должен быть объектом со строковым полем title.")
        res = evaluate_pair(
            item["title"],
            str(item.get("subtitle", "")),
            genre=str(item.get("genre", genre)),
            mode=str(item.get("mode", mode)),
            keyword=str(item.get("keyword", keyword)),
            seo_title=str(item.get("seo_title", "")),
            has_data_proof=item.get("has_data_proof", has_data_proof),
            article_text=article_text,
        )
        res["label"] = str(item.get("label") or f"Вариант {idx}")
        results.append(res)

    # Check diversity across candidates
    pack_notes: list[dict[str, str]] = []
    openings = [" ".join(WORD.findall(r["title"].lower())[:3]) for r in results]
    if len(results) >= 3 and len(set(openings)) < len(openings):
        pack_notes.append({
            "id": "pack_diversity",
            "status": "orange",
            "message": "Несколько вариантов начинаются одинаково — разведите кандидатов по разным рычагам прайма.",
        })
    elif len(results) >= 3:
        all_hooks = set().union(*(set(r["hooks"]) for r in results))
        if len(all_hooks) >= 2:
            pack_notes.append({
                "id": "pack_diversity",
                "status": "green",
                "message": f"Варианты покрывают {len(all_hooks)} разных рычага привлечения: {', '.join(sorted(all_hooks))}.",
            })

    ranked = sorted(
        results,
        key=lambda r: (
            r["summary"]["red"],
            r["summary"]["orange"],
            -len(r["hooks"]),
            -r["summary"]["green"],
        ),
    )

    raw_subs = pack.get("subheadings")
    if not raw_subs and article_text:
        raw_subs = extract_headings_from_article(article_text)
    sub_report = evaluate_subheadings(raw_subs or [], genre=genre, mode=mode)

    total_red = min(r["summary"]["red"] for r in ranked) + sub_report["summary"]["red"]
    return {
        "genre": genre,
        "mode": mode,
        "keyword": keyword,
        "recommended": ranked[0]["label"],
        "candidates": ranked,
        "pack_notes": pack_notes,
        "subheadings": sub_report,
        "summary": {
            "best_red": ranked[0]["summary"]["red"],
            "best_orange": ranked[0]["summary"]["orange"],
            "subheadings_red": sub_report["summary"]["red"],
            "verdict": "fail" if total_red else ("warn" if ranked[0]["summary"]["orange"] or sub_report["summary"]["orange"] else "pass"),
        },
    }


def format_pair_card(report: dict) -> str:
    m = report["metrics"]
    s = report["summary"]
    lines = [
        f"## Заголовок и подзаголовок ({report['genre']})",
        f"- **H1:** {report['title']} ({m['title_chars']} знаков, ~{m['title_px']} px)",
    ]
    if report["subtitle"]:
        lines.append(f"- **Подзаголовок:** {report['subtitle']} ({m['subtitle_chars']} знаков, {m['subtitle_sentences']} предл., пересечение с H1: {m['overlap_pct']}%)")
    else:
        lines.append("- **Подзаголовок:** _(не задан)_")
    if report["seo_title"]:
        lines.append(f"- **SEO-заголовок:** {report['seo_title']} (~{m['seo_title_px']} px / {SEO_TITLE_MAX_PX} px)")
    if report["hooks"]:
        lines.append(f"- **Рычаги прайма:** {', '.join(report['hooks'])}")
    lines.append(f"- **Итог:** red={s['red']}, orange={s['orange']}, green={s['green']}")
    issues = [c for c in report["checks"] if c["status"] in {"red", "orange"}]
    if issues:
        lines.append("\n### Что поправить")
        for c in issues:
            mark = "RED" if c["status"] == "red" else "ORANGE"
            lines.append(f"- [{mark}] `{c['id']}` — {c['message']}")
    infos = [c for c in report["checks"] if c["status"] == "info"]
    if infos:
        lines.append("\n### Заметки")
        for c in infos:
            lines.append(f"- `{c['id']}` — {c['message']}")
    return "\n".join(lines) + "\n"


def format_pack_card(report: dict) -> str:
    lines = [
        f"## Подбор заголовков ({report['genre']}) — фаворит: {report['recommended']}",
        "",
    ]
    for idx, cand in enumerate(report["candidates"], start=1):
        m = cand["metrics"]
        s = cand["summary"]
        tag = " ★" if idx == 1 else ""
        lines.append(f"### {idx}. {cand['label']}{tag} (red={s['red']}, orange={s['orange']})")
        lines.append(f"- **H1:** {cand['title']} ({m['title_chars']} знаков)")
        if cand["subtitle"]:
            lines.append(f"- **Подзаголовок:** {cand['subtitle']} ({m['subtitle_chars']} знаков, H1∩S={m['overlap_pct']}%)")
        if cand["seo_title"]:
            lines.append(f"- **SEO-заголовок:** {cand['seo_title']} (~{m['seo_title_px']} px)")
        if cand["hooks"]:
            lines.append(f"- **Рычаги:** {', '.join(cand['hooks'])}")
        for c in cand["checks"]:
            if c["status"] in {"red", "orange"}:
                lines.append(f"  - [{c['status'].upper()}] `{c['id']}` — {c['message']}")
        lines.append("")
    if report["pack_notes"]:
        lines.append("### Разнообразие подборки")
        for note in report["pack_notes"]:
            lines.append(f"- [{note['status'].upper()}] {note['message']}")
        lines.append("")
    sub = report["subheadings"]
    if sub["count"]:
        lines.append(f"### Подзаголовки разделов H2/H3 ({sub['count']} шт.)")
        for c in sub["checks"]:
            lines.append(f"- [{c['status'].upper()}] `{c['id']}` — {c['message']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def load_examples_bank() -> dict:
    if not EXAMPLES_PATH.is_file():
        raise ValueError(f"Не найден банк примеров: {EXAMPLES_PATH}")
    return json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))


def query_examples(genre: str | None = None, hook: str | None = None, limit: int = 8) -> list[dict]:
    bank = load_examples_bank()
    items = bank.get("examples", [])
    if genre:
        if genre not in VALID_GENRES:
            raise ValueError(f"Неизвестный genre: {genre}. Допустимы: {', '.join(sorted(VALID_GENRES))}.")
        items = [x for x in items if x.get("genre") == genre]
    if hook:
        items = [x for x in items if hook in x.get("hooks", [])]
    return items[: max(1, limit)]


def query_rewrites(transform: str | None = None, limit: int = 18) -> list[dict]:
    bank = load_examples_bank()
    items = bank.get("editorial_rewrites", [])
    if transform:
        items = [x for x in items if x.get("transform") == transform]
    return items[: max(1, limit)]


def query_phases(phase: int | None = None) -> list[dict]:
    bank = load_examples_bank()
    items = bank.get("expansion_phases", [])
    if phase is not None:
        matched = [x for x in items if x.get("phase") == phase]
        if not matched:
            raise ValueError(f"Фаза должна быть от 1 до 8, получено: {phase}.")
        return matched
    return items


def _configure_utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", help="Заголовок статьи (H1)")
    parser.add_argument("--subtitle", default="", help="Подзаголовок карточки (лид/анонс)")
    parser.add_argument("--seo-title", default="", help="Отдельный SEO-заголовок для IndexPilot")
    parser.add_argument("--genre", default="deck_guide", help=f"Жанр: {', '.join(sorted(VALID_GENRES))}")
    parser.add_argument("--mode", default="", help="Режим игры: standard, wild, battlegrounds, arena")
    parser.add_argument("--keyword", default="", help="Главный SEO-запрос (focus_keyword)")
    parser.add_argument("--no-data-proof", action="store_true", help="Нет подтверждённых данных статистики/про-игроков для оценок силы")
    parser.add_argument("--article", type=Path, help="Путь к статье (.md или .html) для проверки пруфов и H2/H3")
    parser.add_argument("--candidates", type=Path, help="JSON-файл с массивом вариантов для сравнения")
    parser.add_argument("--card", action="store_true", help="Вывести читаемую Markdown-карточку вместо JSON")
    parser.add_argument("--title-width", dest="measure_width", help="Посчитать ширину заголовка в пикселях IndexPilot")
    parser.add_argument("--examples", action="store_true", help="Показать проверенные примеры прайма hs-manacost.ru")
    parser.add_argument("--hook", default="", help="Фильтр по рычагу для --examples")
    parser.add_argument("--limit", type=int, default=8, help="Максимум примеров для --examples / --rewrites")
    parser.add_argument("--rewrites", action="store_true", help="Показать реальные редакторские правки URL-черновик → финальный H1")
    parser.add_argument("--transform", default="", help="Фильтр по типу правки для --rewrites")
    parser.add_argument("--phases", action="store_true", help="Показать матрицу 8 фаз цикла дополнения Hearthstone")
    parser.add_argument("--phase", type=int, default=None, help="Показать конкретную фазу цикла дополнения (1–8)")
    parser.add_argument("--benchmarks", action="store_true", help="Показать сводную статистику корпуса (8 342 статьи)")
    args = parser.parse_args(argv)

    try:
        if args.measure_width is not None:
            print(title_width(args.measure_width))
            return 0

        if args.benchmarks:
            bank = load_examples_bank()
            print(json.dumps(bank["source_corpus"], ensure_ascii=False, indent=2))
            return 0

        if args.rewrites:
            items = query_rewrites(transform=args.transform or None, limit=args.limit)
            if args.card:
                for it in items:
                    print(f"- [{it['date']}] ({it['transform']})")
                    print(f"  Черновик (URL): {it['draft_slug']}")
                    print(f"  Финальный H1:   {it['final_title']}")
                    print(f"  Ход редактора:  {it['lesson']}")
            else:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            return 0

        if args.phases or args.phase is not None:
            items = query_phases(phase=args.phase)
            if args.card:
                for ph in items:
                    print(f"### Фаза {ph['phase']}: {ph['name']}")
                    print(f"- **Запрос читателя:** {ph['reader_state']}")
                    print(f"- **Рычаги:** {', '.join(ph['best_hooks'])}")
                    print(f"- **Префикс:** {ph['recommended_prefix']}")
                    print(f"- **Пример H1:** {ph['example_title']}")
                    print(f"- **Пример подзаголовка:** {ph['example_subtitle']}\n")
            else:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            return 0

        if args.examples:
            genre_filter = args.genre if "--genre" in (argv or sys.argv[1:]) else None
            items = query_examples(genre=genre_filter, hook=args.hook or None, limit=args.limit)
            if args.card:
                for it in items:
                    print(f"- [{it['date']}] ({it['genre']} | {', '.join(it['hooks'])})")
                    print(f"  H1: {it['title']}")
                    if it["subtitle"]:
                        print(f"  Подзаголовок: {it['subtitle']}")
                    print(f"  Приём: {it['takeaway']}")
            else:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            return 0

        article_text: str | None = None
        if args.article is not None:
            if not args.article.is_file():
                raise ValueError(f"Файл статьи не найден: {args.article}")
            article_text = args.article.read_text(encoding="utf-8")

        if args.candidates is not None:
            if not args.candidates.is_file():
                raise ValueError(f"Файл кандидатов не найден: {args.candidates}")
            try:
                pack = json.loads(args.candidates.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Некорректный JSON в {args.candidates}: {exc}") from exc
            report = evaluate_pack(pack, article_text=article_text)
            if args.card:
                print(format_pack_card(report), end="")
            else:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1 if report["summary"]["verdict"] == "fail" else 0

        if args.title is None:
            raise ValueError("Передайте --title, --candidates, --examples, --benchmarks или --title-width.")
        if args.genre not in VALID_GENRES:
            raise ValueError(f"Неизвестный genre: {args.genre}. Допустимы: {', '.join(sorted(VALID_GENRES))}.")

        report = evaluate_pair(
            args.title,
            args.subtitle,
            genre=args.genre,
            mode=args.mode,
            keyword=args.keyword,
            seo_title=args.seo_title,
            has_data_proof=False if args.no_data_proof else None,
            article_text=article_text,
        )
        if article_text is not None:
            report["subheadings"] = evaluate_subheadings(
                extract_headings_from_article(article_text),
                genre=args.genre,
                mode=args.mode,
            )
        if args.card:
            print(format_pair_card(report), end="")
        else:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        has_red = report["summary"]["red"] > 0 or (
            isinstance(report.get("subheadings"), dict) and report["subheadings"]["summary"]["red"] > 0
        )
        return 1 if has_red else 0
    except (ValueError, TypeError, OSError) as exc:
        print(f"title_check error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
