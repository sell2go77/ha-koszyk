"""Polish–English dictionary of product names (pure functions, no network or AI).

Used to show a name in the card language and to recognise that "milk" is the existing "mleko".
One line = one concept: Polish names = English names; the first name on each side is the one displayed.
Only certain translations: no brands, receipt abbreviations or ambiguous names.
"""

from __future__ import annotations

import re

from .normalize import norm_name

_TEXT = """
# warzywa i owoce
pomidory = tomatoes
pomidor = tomato
pomidorki koktajlowe, pomidorki = cherry tomatoes
ogórki = cucumbers
ogórek = cucumber
ogórek zielony = green cucumber
ziemniaki = potatoes
ziemniak = potato
bataty = sweet potatoes
cebula = onion
cebule = onions
czerwona cebula, cebula czerwona = red onion
szczypiorek = chives
szczypior, dymka = spring onions, scallions, green onions
czosnek = garlic
marchew = carrots
marchewka = carrot
papryka = bell pepper
papryka czerwona, czerwona papryka = red pepper
sałata = lettuce
sałata lodowa = iceberg lettuce
rukola = rocket, arugula
szpinak = spinach
jarmuż = kale
brokuły = broccoli
kalafior = cauliflower
kapusta = cabbage
kapusta pekińska = napa cabbage, chinese cabbage
kapusta kiszona = sauerkraut
por = leek
seler = celeriac
seler naciowy = celery
buraki = beetroot, beets
cukinia = courgette, zucchini
bakłażan = aubergine, eggplant
dynia = pumpkin
fasolka szparagowa = green beans
szparagi = asparagus
rzodkiewka = radishes, radish
pietruszka, natka pietruszki = parsley
koperek = dill
bazylia = basil
kolendra = coriander, cilantro
mięta = mint
imbir = ginger
pieczarki = button mushrooms
grzyby = mushrooms
awokado = avocado
jabłka = apples
jabłko = apple
gruszki = pears
gruszka = pear
banany = bananas
banan = banana
pomarańcze = oranges
pomarańcza = orange
mandarynki = tangerines, mandarins
mandarynka = tangerine, mandarin
cytryny = lemons
cytryna = lemon
limonki = limes
limonka = lime
grejpfrut = grapefruit
winogrona = grapes
truskawki = strawberries
truskawka = strawberry
maliny = raspberries
borówki = blueberries
jagody = bilberries
jeżyny = blackberries
wiśnie = sour cherries
czereśnie = cherries
śliwki = plums
brzoskwinie = peaches
nektarynki = nectarines
morele = apricots
arbuz = watermelon
ananas = pineapple
granat = pomegranate
owoce = fruit
warzywa = vegetables
włoszczyzna = soup vegetables
# pieczywo
chleb = bread
chleb razowy = wholemeal bread, whole wheat bread
chleb żytni = rye bread
chleb pszenny = wheat bread
chleb tostowy = sandwich bread
bułki = bread rolls, rolls, buns
bułka = bread roll, bun
bagietka = baguette
rogale = croissants
drożdżówki = sweet buns
pączki = doughnuts, donuts
ciasto = cake
sernik = cheesecake
szarlotka = apple pie
tortille = tortillas
# nabiał i jaja
mleko = milk
mleko bez laktozy = lactose-free milk, lactose free milk
mleko owsiane, napój owsiany = oat milk
mleko sojowe, napój sojowy = soy milk
mleko migdałowe, napój migdałowy = almond milk
mleko kokosowe = coconut milk
masło = butter
margaryna = margarine
jajka, jaja = eggs
jajko, jajo = egg
ser = cheese
ser żółty = yellow cheese
ser biały = white cheese
ser pleśniowy = blue cheese
ser kozi = goat cheese
serek wiejski = cottage cheese
serek mascarpone, ser mascarpone = mascarpone cheese, mascarpone
twaróg = curd cheese, quark
serek śmietankowy = cream cheese
jogurt = yoghurt, yogurt
jogurt naturalny = natural yoghurt, plain yogurt, natural yogurt, plain yoghurt
jogurt grecki = greek yoghurt, greek yogurt
skyr pitny = drinking skyr
maślanka = buttermilk
śmietana = sour cream
śmietanka = cream
bita śmietana = whipped cream
parmezan = parmesan
# mięso i ryby
kurczak = chicken
filet z kurczaka = chicken fillet
pierś z kurczaka = chicken breast
udka z kurczaka = chicken legs
skrzydełka z kurczaka = chicken wings
indyk = turkey
podudzie z indyka = turkey drumstick
mięso = meat
mięso mielone = minced meat, ground meat
wołowina = beef
wołowina mielona = minced beef, ground beef
wieprzowina = pork
schab = pork loin
karkówka = pork neck
żeberka = ribs
boczek = bacon
szynka = ham
kiełbasa = sausage
parówki = frankfurters, hot dogs
pasztet = pate
klopsiki = meatballs
stek = steak
wątróbka = liver
kaczka = duck
ryba = fish
łosoś = salmon
łosoś wędzony = smoked salmon
dorsz = cod
śledź = herring
makrela = mackerel
pstrąg = trout
krewetki = shrimp, prawns
tuńczyk = tuna
tuńczyk w puszce = canned tuna, tinned tuna
mrożone filety rybne = frozen fish fillets
paluszki rybne = fish fingers, fish sticks
# mrożonki i dania gotowe
lody = ice cream
frytki = french fries
mrożone warzywa, warzywa mrożone = frozen vegetables
mrożone owoce, owoce mrożone = frozen fruit
kostki lodu = ice cubes
pierogi = dumplings
naleśniki = pancakes
zupa = soup
sałatka = salad
# suche i pieczenie
makaron = pasta
ryż = rice
ryż basmati = basmati rice
kasza = groats
kasza gryczana = buckwheat groats, buckwheat
kasza jaglana = millet groats, millet
kasza manna = semolina
kuskus = couscous
soczewica = lentils
ciecierzyca = chickpeas
fasola = beans
fasola czerwona = red beans, kidney beans
fasola w puszce = canned beans, tinned beans
groch = split peas
płatki owsiane = oats, rolled oats, porridge oats
płatki kukurydziane = corn flakes, cornflakes
płatki śniadaniowe = breakfast cereal, cereal
mąka = flour
mąka pszenna = wheat flour
mąka pszenna tortowa, mąka tortowa = cake flour
cukier = sugar
cukier puder = icing sugar, powdered sugar
cukier brązowy, cukier trzcinowy = brown sugar
cukier waniliowy = vanilla sugar
drożdże = yeast
proszek do pieczenia = baking powder
soda oczyszczona = baking soda, bicarbonate of soda
bułka tarta = breadcrumbs
skrobia ziemniaczana, mąka ziemniaczana = potato starch
skrobia kukurydziana = corn starch, cornstarch, cornflour
kakao = cocoa
budyń = pudding
budyń śmietankowy = cream pudding
galaretka = jelly
żelatyna = gelatine, gelatin
mak = poppy seeds
mak mielony = ground poppy seeds
sezam = sesame seeds
wiórki kokosowe = desiccated coconut, shredded coconut
ciasto francuskie = puff pastry
# konserwy, przyprawy, sosy
kukurydza = sweetcorn, corn
kukurydza w puszce = canned corn, canned sweetcorn, tinned sweetcorn
groszek = peas
passata pomidorowa, passata = tomato passata
koncentrat pomidorowy = tomato paste, tomato puree
pomidory w puszce = canned tomatoes, tinned tomatoes
pomidory suszone, suszone pomidory = sun-dried tomatoes, sun dried tomatoes
ogórki kiszone = pickled cucumbers
oliwki = olives
kapary = capers
chrzan = horseradish
sól = salt
sól morska = sea salt
pieprz = pepper
pieprz czarny, czarny pieprz = black pepper
papryka słodka = sweet paprika
papryka wędzona = smoked paprika
cynamon = cinnamon
kurkuma = turmeric
kminek = caraway seeds, caraway
majeranek = marjoram
tymianek = thyme
rozmaryn = rosemary
liście laurowe, liść laurowy = bay leaves, bay leaf
ziele angielskie = allspice
gałka muszkatołowa = nutmeg
goździki = cloves
przyprawy = spices
przyprawa korzenna = gingerbread spice
keczup = ketchup
musztarda = mustard
majonez = mayonnaise, mayo
sos sojowy = soy sauce
sos pomidorowy = tomato sauce
ocet = vinegar
ocet balsamiczny = balsamic vinegar
ocet jabłkowy = apple cider vinegar, cider vinegar
olej = cooking oil
olej rzepakowy = rapeseed oil, canola oil
olej słonecznikowy = sunflower oil
oliwa z oliwek, oliwa = olive oil
bulion = stock
kostki rosołowe = stock cubes, bouillon cubes
# śniadanie, słodycze, przekąski
dżem = jam
dżem truskawkowy = strawberry jam
miód = honey
masło orzechowe = peanut butter
syrop klonowy = maple syrup
czekolada = chocolate
czekolada gorzka, gorzka czekolada = dark chocolate
czekolada mleczna, mleczna czekolada = milk chocolate
czekolada biała, biała czekolada = white chocolate
cukierki = sweets, candy
ciastka = biscuits, cookies
ciasteczka = small biscuits
wafle = wafers
wafle ryżowe = rice cakes
batony = chocolate bars, candy bars
żelki = gummy bears, gummies
guma do żucia = chewing gum
chipsy = crisps, potato chips, chips
paluszki = pretzel sticks
krakersy = crackers
orzechy = nuts
orzechy włoskie = walnuts
orzechy laskowe = hazelnuts
orzechy nerkowca, nerkowce = cashews, cashew nuts
orzeszki ziemne = peanuts
migdały = almonds
rodzynki = raisins
daktyle = dates
chałwa = halva
suszone owoce = dried fruit
żurawina suszona, suszona żurawina = dried cranberries
pestki dyni = pumpkin seeds
słonecznik = sunflower seeds
# napoje
kawa = coffee
kawa mielona = ground coffee
kawa ziarnista = coffee beans
kawa rozpuszczalna = instant coffee
herbata = tea
herbata czarna, czarna herbata = black tea
herbata zielona, zielona herbata = green tea
woda = water
woda mineralna = mineral water
woda gazowana = sparkling water
napój gazowany = fizzy drink, soda
woda niegazowana = still water
sok = juice
sok jabłkowy = apple juice
sok pomarańczowy = orange juice
sok pomidorowy = tomato juice
lemoniada = lemonade
piwo = beer
piwo bezalkoholowe = alcohol-free beer, non-alcoholic beer
wino = wine
wino czerwone, czerwone wino = red wine
wino białe, białe wino = white wine
wódka = vodka
# chemia, papier, higiena
płyn do naczyń = washing-up liquid, washing up liquid, dish soap
gąbki kuchenne, gąbki = kitchen sponges, sponges
magiczna gąbka = magic eraser
ściereczki = cleaning cloths
tabletki do zmywarki = dishwasher tablets
sól do zmywarki = dishwasher salt
nabłyszczacz do zmywarki = dishwasher rinse aid, rinse aid
żel do prania = laundry gel
proszek do prania = washing powder, laundry powder
płyn do prania = laundry detergent, laundry liquid
kapsułki do prania = laundry capsules, laundry pods
płyn do płukania = fabric softener
płyn do podłóg = floor cleaner
płyn do szyb = window cleaner, glass cleaner
środek do czyszczenia wc, płyn do wc = toilet cleaner
wybielacz = bleach
worki na śmieci = bin bags, trash bags, garbage bags
rękawiczki jednorazowe = disposable gloves
papier toaletowy = toilet paper
papier toaletowy 10 rolek = toilet paper 10 rolls
ręczniki papierowe, ręcznik papierowy = paper towels, kitchen roll
chusteczki higieniczne, chusteczki = tissues
chusteczki nawilżane = wet wipes
serwetki = napkins, serviettes
papier do pieczenia = baking paper, parchment paper
folia aluminiowa = aluminium foil, aluminum foil
folia spożywcza = cling film, plastic wrap
filtry do kawy = coffee filters
filtr do wody = water filter
mydło = soap
mydło w płynie = liquid soap, hand soap
żel pod prysznic = shower gel
szampon = shampoo
odżywka do włosów = hair conditioner, conditioner
pasta do zębów = toothpaste
szczoteczka do zębów = toothbrush
nić dentystyczna = dental floss
płyn do płukania ust = mouthwash
dezodorant = deodorant
antyperspirant = antiperspirant
krem do rąk = hand cream
krem z filtrem = sunscreen
maszynki do golenia = razors
pianka do golenia = shaving foam
płatki kosmetyczne = cotton pads
patyczki higieniczne = cotton buds, cotton swabs
podpaski = sanitary pads
tampony = tampons
pieluchy, pieluszki = nappies, diapers
# dom, apteka, zwierzęta
baterie = batteries
żarówka = light bulb
żarówki = light bulbs
świeczki = candles
zapałki = matches
zapalniczka = lighter
taśma klejąca = sticky tape, adhesive tape
klej = glue
prześcieradło = bed sheet
węgiel drzewny = charcoal
plastry = plasters, band-aids, band aids
witaminy = vitamins
karma dla kota = cat food
karma dla psa = dog food
żwirek dla kota = cat litter
"""

LANGUAGES = ("pl", "en")
_PERCENT_RE = re.compile(r"^(.*\S)\s+(\d+(?:[.,]\d+)?\s?%)$")


def _load() -> dict[str, dict[str, tuple[str, ...]]]:
    """{language: {name key: names in the other language}}."""
    index: dict[str, dict[str, tuple[str, ...]]] = {"pl": {}, "en": {}}
    for line in _TEXT.splitlines():
        if not line or line.startswith("#"):
            continue
        pl, en = (tuple(n.strip() for n in side.split(",")) for side in line.split("="))
        for name in pl:
            index["pl"][norm_name(name)] = en
        for name in en:
            index["en"][norm_name(name)] = pl
    return index


_INDEX = _load()


def counterparts(name: str, source: str) -> tuple[str, ...]:
    """Names of the same product in the other language (`source` = language of the given name)."""
    return _INDEX[source].get(norm_name(name), ())


def translations(name: str) -> dict[str, str]:
    """Name in the other language: {"en": "milk"} for "mleko", {"pl": "mleko"} for "milk"; {} = keep the original."""
    base, suffix = name.strip(), ""
    if m := _PERCENT_RE.match(base):  # "śmietana 18%"
        base, suffix = m.group(1), f" {m.group(2)}"
    for source, target in (("pl", "en"), ("en", "pl")):
        if found := counterparts(base, source):
            text = found[0] + suffix
            return {target: text[:1].upper() + text[1:] if name.strip()[:1].isupper() else text}
    return {}
