"""Fast, deterministisk data til testsitene.

Data er bevidst lavet, så nogle opgaver har fælder: den billigste røde
t-shirt er udsolgt i størrelse M, så agenten skal åbne produktsiderne.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Product:
    id: int
    name: str
    category: str  # tshirt | hoodie | bukser | hue
    color: str
    price: int  # hele kroner
    stock: dict[str, int] = field(default_factory=dict)


CATEGORY_LABELS = {
    "tshirt": "T-shirts",
    "hoodie": "Hoodies",
    "bukser": "Bukser",
    "hue": "Huer",
}

PRODUCTS: list[Product] = [
    Product(1, "Klassisk T-shirt hvid", "tshirt", "hvid", 89, {"S": 4, "M": 6, "L": 2}),
    Product(2, "Basis T-shirt rød", "tshirt", "rød", 99, {"S": 3, "M": 0, "L": 5}),
    Product(3, "Hoodie grå", "hoodie", "grå", 249, {"S": 2, "M": 2, "L": 1}),
    Product(4, "Chinos beige", "bukser", "beige", 399, {"S": 1, "M": 3, "L": 3}),
    Product(5, "Klassisk T-shirt sort", "tshirt", "sort", 89, {"S": 0, "M": 8, "L": 4}),
    Product(6, "Hoodie navy", "hoodie", "blå", 299, {"S": 5, "M": 0, "L": 2}),
    Product(7, "Strikhue grøn", "hue", "grøn", 129, {"One size": 10}),
    Product(8, "Jeans mørkeblå", "bukser", "blå", 449, {"S": 2, "M": 2, "L": 0}),
    Product(9, "Sport T-shirt rød", "tshirt", "rød", 149, {"S": 1, "M": 2, "L": 1}),
    Product(10, "Hoodie rød", "hoodie", "rød", 279, {"S": 0, "M": 4, "L": 1}),
    Product(11, "Økologisk T-shirt rød", "tshirt", "rød", 129, {"S": 2, "M": 1, "L": 0}),
    Product(12, "Strikhue sort", "hue", "sort", 119, {"One size": 0}),
    Product(13, "Premium T-shirt rød", "tshirt", "rød", 199, {"S": 3, "M": 3, "L": 3}),
    Product(14, "Hoodie sort", "hoodie", "sort", 329, {"S": 1, "M": 1, "L": 1}),
    Product(15, "Shorts khaki", "bukser", "khaki", 249, {"S": 4, "M": 4, "L": 4}),
    Product(16, "V-hals T-shirt blå", "tshirt", "blå", 109, {"S": 2, "M": 2, "L": 2}),
    Product(17, "Hoodie grøn", "hoodie", "grøn", 289, {"S": 3, "M": 0, "L": 0}),
    Product(18, "Langærmet T-shirt rød", "tshirt", "rød", 139, {"S": 0, "M": 0, "L": 2}),
    Product(19, "Joggingbukser grå", "bukser", "grå", 299, {"S": 6, "M": 6, "L": 6}),
    Product(20, "Uldhue grå", "hue", "grå", 179, {"One size": 3}),
]

PAGE_SIZE = 8


def product_by_id(pid: int) -> Product | None:
    return next((p for p in PRODUCTS if p.id == pid), None)


OPENING_HOURS = {
    "Hovedbiblioteket": {
        "Mandag": "10-19", "Tirsdag": "10-19", "Onsdag": "10-19", "Torsdag": "10-19",
        "Fredag": "10-17", "Lørdag": "10-14", "Søndag": "Lukket",
    },
    "Nordbyen Bibliotek": {
        "Mandag": "12-18", "Tirsdag": "12-18", "Onsdag": "Lukket", "Torsdag": "12-18",
        "Fredag": "12-16", "Lørdag": "Lukket", "Søndag": "Lukket",
    },
    "Havnens Bibliotek": {
        "Mandag": "9-16", "Tirsdag": "9-16", "Onsdag": "9-16", "Torsdag": "9-20",
        "Fredag": "9-15", "Lørdag": "11-15", "Søndag": "11-15",
    },
}

EVENTS = [
    {"title": "Strikkecafé", "date": "8. januar 2027", "place": "Hovedbiblioteket"},
    {"title": "Lektiehjælp for 7.-10. klasse", "date": "14. januar 2027", "place": "Nordbyen Bibliotek"},
    {"title": "Forfattermøde med lokale digtere", "date": "2. februar 2027", "place": "Havnens Bibliotek"},
    {"title": "Børneteater: Den lille drage", "date": "20. februar 2027", "place": "Hovedbiblioteket"},
    # Vises kun efter klik på "Vis flere arrangementer" (hentes med JavaScript)
    {"title": "Foredrag: Rumfart for begyndere", "date": "12. marts 2027", "place": "Havnens Bibliotek"},
    {"title": "Brætspilsaften", "date": "19. marts 2027", "place": "Nordbyen Bibliotek"},
    {"title": "Slægtsforskning for nybegyndere", "date": "6. april 2027", "place": "Hovedbiblioteket"},
]
EVENTS_FIRST_BATCH = 4

FAQ = [
    ("Hvor mange materialer kan jeg låne?", "Du kan have op til 30 materialer lånt ad gangen."),
    ("Hvor lang er lånetiden?", "Den almindelige lånetid er 30 dage. Film og spil kan lånes i 14 dage."),
    ("Koster det noget at reservere?", "Nej, det er gratis at reservere materialer."),
    ("Hvad sker der, hvis jeg afleverer for sent?", "Du får et gebyr på 20 kr. per materiale per påbegyndt uge."),
]

# En lang artikel. Det afgørende faktum står i sidste afsnit, så agenten
# skal scrolle eller bruge extract.
TRAM_ARTICLE_TITLE = "Sporvognenes historie i Byen"
TRAM_ARTICLE = [
    "Byens første hestesporvogn blev indviet i foråret 1884. Den kørte mellem Torvet og Havnen, "
    "og en tur kostede 10 øre. I begyndelsen var der kun to vogne, og de blev trukket af fire heste, "
    "som stod opstaldet i en gård bag rådhuset.",
    "I 1890'erne voksede byen hurtigt, og sporvognsnettet blev udvidet med en linje mod Nordbyen. "
    "Avisen skrev dengang om lange køer ved stoppestederne på markedsdage, og selskabet indkøbte "
    "yderligere seks vogne fra et værksted i Randers.",
    "Elektrificeringen kom i 1911. Den nye elektriske sporvogn kunne køre næsten dobbelt så hurtigt "
    "som hestesporvognen, og køreplanen blev ændret, så der kørte en vogn hvert tiende minut i "
    "myldretiden. Hestene blev solgt til landmænd på egnen.",
    "Under besættelsen var sporvognen byens vigtigste transportmiddel, fordi benzin var rationeret. "
    "Vognene var ofte overfyldte, og der blev indsat ekstra bivogne om morgenen. Flere af de gamle "
    "vogne fra 1911 blev sat i drift igen.",
    "Efter krigen begyndte busserne at overtage. De var billigere i drift og kunne køre ad nye veje "
    "i de voksende forstæder, hvor der ikke lå skinner. Linjen til Nordbyen blev nedlagt i 1958 "
    "og erstattet af bus nummer 3.",
    "Gennem 1960'erne blev der diskuteret meget i byrådet om sporvognens fremtid. Nogle ønskede "
    "at modernisere skinnerne, mens andre mente, at busserne var fremtiden. Til sidst blev det "
    "besluttet at afvikle sporvognsdriften gradvist.",
    "Den sidste tur med sporvognen fandt sted den 1. april 1972, hvor tusindvis af borgere stod "
    "langs ruten for at sige farvel. Vogn nummer 7 er i dag bevaret og kan ses på byens museum.",
]
