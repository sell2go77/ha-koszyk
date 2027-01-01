"""Default categories (order = typical route through a Polish supermarket) and the keyword dictionary.

Keyword notation (after normalisation: lower case, no Polish diacritics):
- "rdzen"          -> prefix of a name token (min. 3 characters),
- "fraza dwoch"    -> every token of the phrase as a prefix of consecutive name tokens
                      (tokens shorter than 3 characters must match exactly, e.g. "w", "do"),
- "=token"         -> exact match of the whole token (e.g. "=maka", so that "mak" does not catch "makaronu").
Key "base" = weight 1, key "modifier" = weight 3 (a modifier wins over a noun).
"""

from __future__ import annotations

from typing import Final

from .keywords_en import CATEGORY_NAMES_EN

# (order, id, name, icon)
DEFAULT_CATEGORIES: Final[list[tuple[int, str, str, str]]] = [
    (10, "warzywa_owoce", "Warzywa i owoce", "mdi:food-apple"),
    (20, "pieczywo", "Pieczywo i ciasta", "mdi:baguette"),
    (30, "nabial", "Nabiał i jaja", "mdi:cheese"),
    (40, "mieso_wedliny", "Mięso i wędliny", "mdi:food-drumstick"),
    (50, "ryby", "Ryby i owoce morza", "mdi:fish"),
    (60, "garmazerka", "Dania gotowe i garmażerka", "mdi:food-takeout-box"),
    (70, "mrozonki", "Mrożonki", "mdi:snowflake"),
    (80, "suche", "Makarony, ryż, kasze", "mdi:pasta"),
    (90, "pieczenie", "Mąka i pieczenie", "mdi:bowl-mix"),
    (100, "konserwy", "Konserwy i słoiki", "mdi:jar"),
    (110, "przyprawy", "Przyprawy, sosy, oleje", "mdi:shaker-outline"),
    (120, "sniadaniowe", "Śniadanie i smarowidła", "mdi:bread-slice"),
    (130, "slodycze", "Słodycze i przekąski", "mdi:candy"),
    (140, "kawa_herbata", "Kawa i herbata", "mdi:coffee"),
    (150, "napoje", "Napoje", "mdi:bottle-soda"),
    (160, "alkohol", "Alkohol", "mdi:glass-wine"),
    (170, "chemia", "Chemia domowa", "mdi:spray-bottle"),
    (180, "papier", "Papier, folie, jednorazowe", "mdi:paper-roll"),
    (190, "higiena", "Higiena i kosmetyki", "mdi:lotion-outline"),
    (200, "dziecko", "Dziecko", "mdi:baby-bottle-outline"),
    (210, "zwierzeta", "Zwierzęta", "mdi:paw"),
    (220, "apteka", "Apteka i zdrowie", "mdi:pill"),
    (230, "dom", "Dom i inne", "mdi:home-outline"),
    (999, "inne", "Inne", "mdi:help-circle-outline"),
]

_NAMES_PL: Final = {cid: name for _, cid, name, _ in DEFAULT_CATEGORIES}


def category_translations(category: dict) -> dict[str, str]:
    """English name of a default category; {} for a custom or renamed one (it stays as the user named it)."""
    cid = category["id"]
    if not category.get("builtin") or category.get("name") != _NAMES_PL.get(cid):
        return {}
    return {"en": CATEGORY_NAMES_EN[cid]}


DEFAULT_KEYWORDS: Final[dict[str, dict[str, list[str]]]] = {
    "warzywa_owoce": {
        "base": [
            "pomidor", "ogor", "ziemniak", "kartofl", "cebul", "czosn", "marchew", "marchw", "papryk",
            "salat", "rukol", "roszpon", "szpinak", "jarmuz", "banan", "jablk", "jablek", "cytryn",
            "limonk", "pomarancz", "mandaryn", "klementyn", "grejpfrut", "gruszk", "winogron", "awokad",
            "brokul", "kalafior", "pietrusz", "koperek", "szczypior", "rzodkiew", "pieczark", "grzyb",
            "kapust", "por", "seler", "burak", "cukini", "baklazan", "dyni", "dynia", "fasolk", "szparag",
            "kalarep", "rabarbar", "truskaw", "borowk", "malin", "jagod", "jezyn", "porzeczk", "agrest",
            "wisni", "czeresn", "sliwk", "brzoskwin", "nektaryn", "morel", "arbuz", "melon", "ananas",
            "mango", "kiwi", "granat", "imbir", "bazyli", "natk", "kielk", "owoc", "warzyw", "kurk",
            "boczniak", "botwin", "pomelo", "physalis", "liczi", "marakuj", "pak choi", "kapusta pekinsk",
            "salata lodowa", "pomidorki koktajl", "ziemniaki mlode",
        ],
    },
    "pieczywo": {
        "base": [
            "chleb", "bulk", "bagietk", "rogal", "kajzerk", "grahamk", "chalk", "drozdzowk", "paczk",
            "bajgl", "tortill", "sernik", "szarlotk", "ciast", "croissant", "ciabatt", "pita", "buleczk",
            "precel", "obwarzan", "babk", "piernik", "keks", "makowiec", "muffin", "mufink", "gofr",
            "tost", "suchar", "pieczyw", "focaccia", "brioszk", "jagodziank", "strucl", "tart", "eklerk",
            "kremowk", "donut", "pumpernikiel", "podplomyk",
        ],
    },
    "nabial": {
        "base": [
            "mlek", "jogurt", "kefir", "maslank", "smietan", "ser", "serek", "twarog", "twarozek",
            "mozzarel", "feta", "parmezan", "gouda", "edam", "brie", "camembert", "gorgonzol", "halloumi",
            "ricott", "mascarpone", "skyr", "masl", "margaryn", "jaj", "jajk", "zsiadl", "cheddar",
            "emmentaler", "ementaler", "bryndz", "oscyp", "actimel", "napoj owsian", "napoj roslinn",
            "napoj sojow", "napoj migdal", "napoj kokosow", "mleko owsian", "mleko bez laktoz",
            "maslo klarowan", "ser zolt", "ser bial", "serek wiejsk", "deser mleczn",
        ],
    },
    "mieso_wedliny": {
        "base": [
            "kurczak", "filet", "piers", "udk", "udziec", "skrzydel", "podudz", "cwiartk", "schab",
            "karkowk", "=mielone", "=mielonego", "=mielonej", "wolow", "wieprzow", "indyk", "kacz", "boczek", "boczk", "szynk",
            "kielbas", "parowk", "salami", "kabanos", "poledwic", "zeberk", "pasztet", "wedlin", "mieso",
            "miesa", "miesn", "watrob", "zoladk", "serca", "golonk", "lopatk", "antrykot", "rostbef",
            "stek", "gulasz", "kotlet", "sznycel", "burger", "metk", "mortadel", "baleron", "chorizo",
            "prosciutto", "salceson", "kaszank", "kiszk", "frankfurter", "pancett", "bekon", "smalec",
            "drobiow", "=drob", "krolik", "jagniec", "cielec", "kurczecia", "szponder",
            "mostek", "ozor", "kark",
        ],
    },
    "ryby": {
        "base": [
            "losos", "dorsz", "sledz", "makrel", "krewetk", "pstrag", "mintaj", "ryb", "karp", "mirun",
            "tilapi", "halibut", "sandacz", "szprot", "sardel", "kalmar", "osmiornic", "malz",
            "owoce morza", "surimi", "krab", "kawior", "ikra", "flader", "morszczuk", "dorada", "okon",
            "filet z dorsz", "filet z losos", "filet z mintaj", "filet z mirun", "filet z pstrag",
            "filet z tilapi", "filet z makrel", "filet z sledz", "paluszki krabow",
        ],
    },
    "garmazerka": {
        "base": [
            "pierog", "golabk", "krokiet", "hummus", "salatka gotow", "zupa w kartonie", "salatk",
            "surowk", "nalesnik", "kopytk", "kluski slask", "pyzy", "uszk", "kolduny", "pizz", "zup",
            "sushi", "kebab", "tzatziki", "danie gotow", "pasta kanapkow", "sajgonk", "zapiekank",
            "lazank", "bigos", "fasolka po bretonsku", "placki ziemniaczan", "gofry gotow",
        ],
    },
    "mrozonki": {
        "base": [
            "lody", "=lod", "lodow", "frytk", "paluszki rybne", "warzywa na patelni", "pizza mrozon",
            "mieszanka warzyw", "mieszanka kompotow", "kostki lodu", "lod w kostkach", "wloszczyzna mrozon",
        ],
        "modifier": ["mrozon", "zamrozon"],
    },
    "suche": {
        "base": [
            "makaron", "spaghetti", "penne", "fusilli", "tagliatelle", "farfalle", "lasagn", "ryz", "kasz",
            "kuskus", "bulgur", "quinoa", "komos", "soczewic", "ciecierzyc", "fasola sucha", "fasol",
            "groch", "klusk", "zupk", "nitk", "jaglan", "peczak", "otreb", "siemie lnian", "chia",
            "ramen", "noodle", "gnocchi", "tortellini", "ravioli", "rigatoni", "conchiglie", "kolank",
            "swiderk", "muszelk", "gryczan", "orkisz", "amarantus", "makaron ryzow",
        ],
    },
    "pieczenie": {
        "base": [
            "=maka", "=maki", "=make", "cukier", "drozdz", "proszek do pieczenia", "soda oczyszczon",
            "cukier puder", "cukier wanili", "wanili", "kakao", "budyn", "galaretk", "zelatyn",
            "bulka tarta", "skrobi", "olejek", "aromat", "posypk", "lukier", "polew", "masa krowkow",
            "kisiel", "erytrytol", "ksylitol", "stewi", "slodzik", "kwasek cytrynow", "=mak", "cukier trzcin",
            "ciasto francusk", "masa makow", "barwnik", "czekolada do pieczenia", "wiorki kokosow", "sezam",
        ],
    },
    "konserwy": {
        "base": [
            "konserw", "kukurydz", "groszek", "passat", "koncentrat", "pomidory krojon", "tunczyk",
            "sardynk", "ogorki kiszon", "ogorki konserw", "mleko kokosow", "kapusta kiszon",
            "pomidory suszon", "oliwk", "kapar", "pulpa", "przecier", "karczoch", "chrzan", "cwikl",
            "pikl", "korniszon", "mielonk", "pasztet z puszki", "fasola czerwona", "fasola w sosie",
            "groszek konserw", "brzoskwinie w syropie", "ananas w puszc", "papryka konserw",
        ],
        "modifier": ["w puszc", "w puszk", "z puszki", "w sloik", "ze sloika", "konserwow"],
    },
    "przyprawy": {
        "base": [
            "sol", "pieprz", "papryka slodk", "papryka ostr", "papryka wedzon", "papryka mielon",
            "oregano", "majeranek", "majeran", "kminek", "kmin", "curry", "cynamon", "ketchup", "keczup",
            "musztard", "majonez", "sos", "ocet", "olej", "oliw", "bulion", "kostk rosolow", "przypraw",
            "tymianek", "rozmaryn", "lisc laurow", "ziele angielsk", "gozdzik", "kurkum", "imbir mielon",
            "czosnek granul", "galka muszkat", "chili", "vegeta", "maggi", "pesto", "tabasco", "sriracha",
            "ziola prowansalsk", "estragon", "kolendr", "anyz", "kardamon", "szafran", "lubczyk",
            "dressing", "pieprz mielon", "sos sojow", "sol himalajsk", "pieprz cayenne", "gochujang", "harissa",
        ],
    },
    "sniadaniowe": {
        "base": [
            "platki owsian", "platki kukurydz", "platki sniadan", "platki gorsk", "platki jaglan",
            "musli", "muesli", "granol", "owsiank", "dzem", "konfitur", "miod", "nutell",
            "krem czekoladow", "maslo orzechow", "powidl", "krem orzechow", "syrop klonow",
            "pasta orzechow", "krem kakaow",
        ],
    },
    "slodycze": {
        "base": [
            "czekolad", "baton", "cukierk", "zelk", "ciastk", "ciasteczk", "wafel", "wafl", "chips",
            "chrupk", "paluszk", "orzeszk", "orzech", "bakali", "rodzynk", "popcorn", "krakers", "lizak",
            "guma do zucia", "draz", "pralin", "trufl", "krowk", "sezamk", "chalw", "marcepan", "lukrecj",
            "mieszanka studenck", "pestk", "migdal", "daktyl", "ptasie mleczko", "precelk", "delicj",
            "chrupki kukurydz", "nachos", "michalk", "kasztank", "pianki", "landrynk", "milka",
            "snickers", "twix", "pringles", "prince polo", "grzank", "suszone owoce", "zurawina suszon",
        ],
    },
    "kawa_herbata": {
        "base": [
            "kaw", "herbat", "kapsulki do kaw", "yerba", "espresso", "cappuccino", "rooibos", "matcha",
            "napar", "rumiank", "melis", "nescafe", "jacobs", "tchibo", "lavazza", "=inka", "cykori",
            "kawa ziarnist", "kawa mielon", "kawa rozpuszczal", "herbata owocow", "ziola do parzenia",
        ],
    },
    "napoje": {
        "base": [
            "wod", "sok", "napoj", "cola", "coca", "pepsi", "sprite", "fanta", "oranzad", "lemoniad",
            "izotonik", "energetyk", "energetyczn", "tonik", "syrop", "nektar", "kompot", "kwas chlebow",
            "mineral", "smoothie", "red bull", "oshee", "tymbark", "kubus", "hortex", "cisowianka",
            "zywiec zdroj", "muszynianka", "naleczowianka", "kropla beskidu", "ice tea",
            "woda gazowan", "woda niegazowan", "schweppes", "mirinda", "lipton",
        ],
    },
    "alkohol": {
        "base": [
            "piw", "win", "wodk", "whisk", "prosecco", "cydr", "=gin", "=rum", "likier", "szampan",
            "brandy", "koniak", "tequil", "nalewk", "aperol", "martini", "jager", "=lech", "tyskie",
            "okocim", "=perla", "warka", "harnas", "carlsberg", "heineken", "desperados", "somersby",
            "radler", "porter", "lager", "=ipa", "miod pitn", "spirytus", "bimber", "sake", "soplica",
            "absolwent", "wyborowa", "zubrowk",
        ],
    },
    "chemia": {
        "base": [
            "plyn do naczyn", "proszek do pran", "kapsulki do pran", "plyn do plukania",
            "tabletki do zmywark", "sol do zmywark", "nablyszczacz", "odplamiacz", "odkamieniacz",
            "plyn do szyb", "domestos", "=cif", "ajax", "worki na smiec", "gabk", "scierk", "zmywak",
            "=mop", "wybielacz", "plyn do podlog", "plyn do mycia", "mleczko do czyszcz", "=kret",
            "udrazniacz", "odswiezacz", "vanish", "persil", "ariel", "lenor", "silan", "fairy",
            "=finish", "somat", "pronto", "harpic", "bref", "kostka do wc", "zel do pran",
            "plyn do pran", "rekawic", "srodek czyszcz", "zmywark", "worki na odpad", "plyn do wc",
            "kapsulki do zmywark", "proszek do zmywark", "spray do czyszcz", "plyn do kuchni",
            "plyn do lazienki", "antykamien", "dywanik do wc",
        ],
    },
    "papier": {
        "base": [
            "papier toaletow", "recznik papier", "chusteczk", "serwet", "folia aluminiow",
            "folia spozywcz", "papier do piecz", "woreczk", "filtry do kaw", "wykalaczk", "jednorazow",
            "slomk", "rekaw do piecz", "pergamin", "papier", "foli", "talerzyki papier", "kubki papier",
            "woreczki do mrozen", "worki do mrozen", "papier sniadaniow", "reczniki kuchenn",
        ],
    },
    "higiena": {
        "base": [
            "szampon", "mydl", "zel pod prysznic", "pasta do zebow", "szczoteczk", "dezodorant",
            "antyperspirant", "krem", "maszynk", "platki kosmetyczn", "patyczk", "podpask", "tampon",
            "chusteczki nawilzan", "nic dentystyczn", "nici dentystyczn", "plyn do plukania ust", "odzywk",
            "balsam", "mleczko do ciala", "tonik do twarz", "perfum", "woda toaletow", "wkladk", "golark",
            "pianka do gol", "zel do gol", "plyn micelarn", "micelar", "lakier do paznok",
            "zmywacz do paznok", "pomadk", "szmink", "tusz do rzes", "puder", "prezerwatyw",
            "sol do kapieli", "plyn do kapieli", "olejek do ciala", "farba do wlosow", "gumki do wlosow",
            "pasta do zeb", "plyn do higieny intymn", "zel do higieny intymn", "peeling", "maseczk",
            "plyn do demakijaz", "krem do rak", "krem do twarzy", "krem z filtrem", "lakier do wlosow",
            "zel do wlosow", "pianka do wlosow",
        ],
    },
    "dziecko": {
        "base": [
            "pieluch", "kaszk", "sloiczek", "mleko modyfikowan", "chusteczki dla dzieci", "pampers",
            "smoczek", "dla dzieci", "dla niemowl", "kleik", "bebiko", "bebilon", "hipp", "gerber",
            "bobovita", "deserek dla", "chusteczki dla niemowl",
        ],
    },
    "zwierzeta": {
        "base": [
            "karma", "zwirek", "przysmak dla psa", "przysmak dla kota", "dla psa", "dla kota", "whiskas",
            "pedigree", "=felix", "sheba", "friskies", "kuwet", "dla psow", "dla kotow", "dla chomika",
            "dla ryb", "dla ptakow", "gryzak",
        ],
    },
    "apteka": {
        "base": [
            "witamin", "plaster", "suplement", "apap", "ibuprom", "ibuprofen", "paracetamol", "aspiryn",
            "polopiryn", "rutinoscorbin", "magnez", "syrop na kaszel", "krople do", "=leki", "=lek",
            "termometr", "bandaz", "=gaza", "woda utlenion", "test ciazow", "probiotyk", "elektrolit",
            "nospa", "strepsils", "gripex", "theraflu", "febrisan", "ketonal", "nurofen", "smecta",
            "stoperan", "omega", "=tran", "wapno", "rutin", "tabletki na", "masc", "zel na",
            "spray do nosa", "krople do oczu", "syrop na",
        ],
    },
    "dom": {
        "base": [
            "bateri", "zarowk", "swieczk", "zapalniczk", "zapalk", "tasm", "swiec", "klej",
            "przedluzacz", "wegiel", "podpalk", "rozpalk", "nawoz", "ziemia do kwiat", "ladowark",
            "filtr do wod", "wklad do filtr", "brita", "dlugopis", "zeszyt", "papier do drukark", "kopert",
            "zarowka led", "kwiat", "doniczk", "sznurek", "spinacz", "gwozdz", "srub", "wkret",
            "olowek", "nozyczk", "pinezk",
        ],
    },
    "inne": {"base": []},
}
