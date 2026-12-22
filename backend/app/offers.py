"""Extract explicit facts, prepare editable copy, then check the final revision."""

import re
from datetime import date
from decimal import Decimal

from .models import Draft, Offer, Posts, Shop


def _clean(text: str) -> str:
    digits = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٪−", "0123456789.%-")
    return " ".join(text.translate(digits).split())


def _pattern(expression: str) -> re.Pattern:
    return re.compile(expression, re.IGNORECASE)


# A number alone might be a quantity, size, year or product name.
MONEY = _pattern(
    r"(?<![\d-])(?<!\d[.,])(\d{1,7}(?:[.,]\d{1,3})?)\s*"
    r"(D\.?\s?T|TND|dinars?|دنانير|دينار(?:ات|ً?ا)?|د\.?\s?ت|د|millimes?|مليم)\b"
)
FIXED_DISCOUNT = _pattern(r"(?:remise|réduction|rabais|تخفيض|خصم)\s+(?:de |بـ? )?" + MONEY.pattern)
PERCENT = _pattern(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{1,2})?)\s*%")
GIFT = _pattern(
    r"\b(\d{1,2})\s*(?:(?!achet)([\w -]{1,60}?)\s+)?(achet[ée]e?s?)?\s*[,;+=]?\s*"
    r"(\d{1,2})\s*(?:offert|gratuit)e?s?\b"
)
BUY = _pattern(
    r"\b(?:buy|echri|achetez|[اأ]شت?ري)\s+(\d{1,2}|زوز|zouz|deux)\s+"
    r"(?:([\w -]{1,60}?)\s+)?(?:get|w|et|و)\s*(\d{1,2}|الثالثة|la troisième)"
    r"\s+(?:free|blech|بلاش|مجانا|offerte|gratuite)\b"
)
LOT = _pattern(r"^(?:lot de )?(\d{1,2}|زوز|zouz|deux)\s+(?=[^\d])")
CHEAPEST = _pattern(
    r"\b(?:l[ae]s? moins ch[eè]re?s?|meilleur prix|prix imbattable)"
    r"(?: (?:de|en|dans toute la) tunisie)?\b|[أا]رخص|[أا]حسن سعر|ar5es|arkhes|the cheapest"
)
FREE = _pattern(r"\b(?:gratuit(?:e?s?|ement)|free|بلاش|بلاشْ|مجّ?ان(?:ا|ي|ية)?|bl[eé]ch)\b")
PURCHASE = _pattern(
    r"ach[èe]t|achat|commande|pour \d|[أا]شت?ر|شراء|تشري|مشتريات|echri|techri|buy|purchase"
)
RELATIVE = _pattern(
    r"\b(?:(?:ce |cet |le |du |this |jusqu['’]à )?(?:week[ -]?end|soir|matin|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)"
    r"|demain|aujourd['’]hui|غدوة|اليوم|هالويكاند|ghodwa|lyoum|nhar \w+)\b"
)


def _amount(match: re.Match) -> Decimal:
    value = Decimal(match[1].replace(",", "."))
    if match[2].lower().startswith(("millime", "مليم")):
        value /= 1000
    return value


def _number(value: Decimal | float) -> str:
    return format(Decimal(str(value)).normalize(), "f")


# Expand a written month only when the year is explicit, including shared ranges.
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
WRITTEN_DATE = _pattern(
    r"\b(?:(\d{1,2})(?:er)? au )?(\d{1,2})(?:er)? (" + "|".join(MONTHS) + r") (\d{4})\b"
)
DATE = _pattern(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b")
END = _pattern(r"\b(?:jusqu['’]au|au|[إا]لى(?: غاية)?|حتى|لغاية|7atta|until)\s*$")


def _expand_month(match: re.Match) -> str:
    first, last, month, year = match.groups()
    suffix = f"/{MONTHS.index(month.lower()) + 1}/{year}"
    return (first + suffix + " au " if first else "") + last + suffix


def _iso(raw: str) -> str | None:
    a, b, c = re.split(r"[-/]", raw)
    year, day = (a, c) if len(a) == 4 else (c, a)
    try:
        return date(int(year), int(b), int(day)).isoformat()
    except ValueError:
        return None


def _dates(text: str) -> tuple[str | None, str | None]:
    matches = list(DATE.finditer(text))
    if len(matches) == 2:
        return _iso(matches[0][0]), _iso(matches[1][0])
    if len(matches) == 1:
        before = text[:matches[0].start()]
        day = _iso(matches[0][0])
        if END.search(before):
            return None, day
        return day, day if re.search(r"\b(le|يوم)\s*$", before, re.I) else None
    return None, None


# Keep the merchant's wording in JSON. Translate common restrictions only in posts.
CONDITIONS = [
    (_pattern(r"sur place (?:uniquement|seulement)|في المحل فقط|على عين المكان فقط|كان على عين المكان"),
     ("Sur place uniquement", "داخل المحل فقط", "كان على عين المكان")),
    (_pattern(r"sur place|على عين المكان"), ("Sur place", "داخل المحل", "على عين المكان")),
    (_pattern(r"à emporter (?:uniquement|seulement)|للسفري فقط|كان باش تهزّ? معاك"),
     ("À emporter uniquement", "للطلبات الخارجية فقط", "كان باش تهزّ معاك")),
    (_pattern(r"à emporter"), ("À emporter", "للطلبات الخارجية", "تنجم تهزّ معاك")),
    (_pattern(r"sur réservation|بالحجز المسبق|يلزم تحجز قبل"),
     ("Sur réservation", "بالحجز المسبق", "يلزم تحجز قبل")),
    (_pattern(r"dans la limite des stocks disponibles|jusqu['’]à épuisement du stock"
              r"|7atta nfad (?:el )?stock|حتى نفاد (?:الكمية|المخزون)|لين توفى الكمية"),
     ("Dans la limite des stocks disponibles", "حتى نفاد الكمية", "لين توفى الكمية")),
]
MINIMUM = _pattern(
    r"(?:à partir de|dès|pour (?:tout |un )?achat de|pour toute commande de|ابتداء من|عند شراء بقيمة)"
    r"\s+" + MONEY.pattern + r"(?: d['’]achats?| de commande| minimum)?"
)
OTHER_CONDITION = _pattern(
    r"pour tout achat|(?:à|pour) l['’]achat (?:de |d['’])[^.,;!]+|si vous achetez [^.,;!]+"
    r"|(?:limité|réservé)e?s? (?:à|aux) [^.,;!]+|hors [^.,;!]+|(?:عند شراء|كي تشري) [^،.!]+"
)


def _products(rest: str) -> list[str]:
    # Remove connecting words left behind by dates, amounts and promotion markers.
    rest = re.sub(r"\b(?:promo(?:tion)?|offre|remise|réduction|rabais|soldes?|تخفيض(?:ات)?|بنسبة|عرض|خصم|3anna|عنا)\b(?: de\b)?",
                  " ", rest, flags=re.I)
    rest = re.sub(r"\b(?:à partir du|du|jusqu['’]au|au total|en tout|le lot|من|[إا]لى(?: غاية)?|لغاية|حتى|في تونس)\b", " ", rest, flags=re.I)
    rest = re.sub(r"\b(?:au|pour|le|à|ب|b)\s*(?=[.,;،!?+]|$)", " ", rest, flags=re.I)
    result = []
    for part in re.split(r"\s*(?:[+,;،&]|\bet\b|\bou\b|\sو)\s*", rest, flags=re.I):
        item = " ".join(part.strip(" .,;:!?-").split())
        item = re.sub(r"^(?:(?:sur|la|les?|des?|de|un|une|3la|3ala|3al|على|du|au)\b[\s:-]*)+", "", item, flags=re.I)
        if 0 < len(item) <= 160 and any(c.isalpha() for c in item):
            result.append(item)
    return list(dict.fromkeys(result))[:20]


def _default_title(products: list[str], discount: str | None, conditions: str | None) -> str:
    title = " + ".join(products) if products else ""
    lot = re.match(r"^Lot de (\d+)\b", conditions or "", re.I)
    if lot:
        title = f"{lot[1]} {title}".strip()
    elif discount:
        title = f"{title} · {discount}" if title else discount
    return title[:200]


def extract(text: str) -> Offer:
    """Conservative offline baseline. An unresolved number is not a price."""
    source = WRITTEN_DATE.sub(_expand_month, _clean(text))
    start, end = _dates(source)
    rest = DATE.sub(" ", source)
    restrictions = []
    discount = None

    gift, buy = GIFT.search(rest), BUY.search(rest)
    if buy or (gift and (gift[3] or "+" in gift[0])):
        if buy:
            count, item, extra = buy.groups()
            count = count if count.isdigit() else "2"
            extra = extra if extra.isdigit() else "1"
            verb = "achetés"
            rest = BUY.sub(item or " ", rest)
        else:
            count, item, verb, extra = gift.groups()
            rest = GIFT.sub(item or " ", rest)
        discount = f"{count} + {extra} offerte" + ("s" if int(extra) > 1 else "")
        restrictions.append(f"{count} {verb or 'achetés'}")
    elif FREE.search(rest) and (PURCHASE.search(rest) or MINIMUM.search(rest)):
        discount = "Livraison offerte sous condition" if re.search("livraison", rest, re.I) else "Offert sous condition"
        rest = FREE.sub(" ", rest)

    # Capture thresholds first so they can never become the selling price.
    for rule in [MINIMUM, OTHER_CONDITION, *(p for p, _ in CONDITIONS)]:
        restrictions.extend(m[0] for m in rule.finditer(rest))
        rest = rule.sub(" ", rest)

    fixed = FIXED_DISCOUNT.search(rest)
    if fixed and not discount:
        discount = _number(_amount(fixed)) + " DT"
        rest = FIXED_DISCOUNT.sub(" ", rest)
    amounts = {_amount(m) for m in MONEY.finditer(rest)}
    price = amounts.pop() if len(amounts) == 1 else None
    if price is not None and price.as_tuple().exponent < -3:
        price = None
    rates = [Decimal(m[1].replace(",", ".")) for m in PERCENT.finditer(rest)]
    if not discount and len(rates) == 1 and 0 < rates[0] <= 100:
        discount = _number(rates[0]) + " %"

    # « 15 DT pour 2 pizzas » et « 2 pizzas pour 15 DT » décrivent le même lot.
    leading_price = MONEY.match(rest)
    price_for_lot = False
    if leading_price:
        rest = rest[leading_price.end():].lstrip()
        price_for_lot = rest.lower().startswith("pour ")
        if price_for_lot:
            rest = rest[5:]
    lot = LOT.match(rest) if not PERCENT.match(rest) else None
    grouped = re.search(r"\b(?:pour|au total|le lot|lot de|ب|b|à)\b", rest, re.I)
    per_item = re.search(r"chacun|pièce|unité", rest, re.I)
    if lot and price is not None and (grouped or price_for_lot) and not per_item:
        units = int(lot[1]) if lot[1].isdigit() else 2
        if units > 1:
            restrictions.insert(0, f"Lot de {units}")
            rest = rest[lot.end():]

    rest = re.sub(r"\b(?:à|بسعر|بـ?|b|pour)\s*(?=" + MONEY.pattern + ")", " ", rest, flags=re.I)
    for rule in (MONEY, PERCENT, CHEAPEST, RELATIVE):
        rest = rule.sub(" ", rest)
    products = _products(rest)
    conditions = " ; ".join(dict.fromkeys(restrictions))
    conditions_val = conditions if 0 < len(conditions) <= 800 else None
    title = _default_title(products, discount, conditions_val)
    return Offer(title=title, products=products, price=float(price) if price is not None else None,
                 discount=discount, start_date=start, end_date=end,
                 conditions=conditions_val)


# Small offline glossary. Keep unknown names verbatim, especially brand names.
LABELS = [
    ("pizza au thon", "بيتزا بالتونة", "بيتزا بالتنّ", "pizza thon", "بيتزا تن", "tuna pizza"),
    ("pizzas au thon", "بيتزا بالتونة", "بيتزا بالتنّ", "pizzas thon"),
    ("pizza", "بيتزا", "بيتزا"),
    ("pizzas", "بيتزا", "بيتزا"),
    ("pizza margherita", "بيتزا مارغريتا", "بيتزا مارغريتا"),
    ("pizza quatre fromages", "بيتزا بأربعة أجبان", "بيتزا أربعة أجبان", "pizza 4 fromages"),
    ("thé", "شاي", "تاي"),
    ("thé vert", "شاي أخضر", "تاي أخضر"),
    ("cappuccino", "كابتشينو", "كابوتشينو"),
    ("espresso", "إسبريسو", "إكسبراس", "express"),
    ("burger", "برغر", "برغر"),
    ("sandwich", "شطيرة", "كسكروت"),
    ("café", "قهوة", "قهوة", "9ahwa"),
    ("café crème", "قهوة بالحليب", "قهوة كريمة"),
    ("croissant", "كرواسون", "كرواسون"),
    ("sandwich thon", "شطيرة تونة", "كسكروت تنّ"),
    ("jus d'orange", "عصير برتقال", "جوس برتقال"),
    ("smoothie fraise", "سموذي بالفراولة", "سموذي بالفراز"),
    ("makloub poulet", "مقلوب بالدجاج", "مقلوب دجاج"),
    ("éclairs", "إكلير", "إكلير"),
    ("boîte de makroudh", "علبة مقروض", "علبة مقروض"),
    ("robes", "الفساتين", "الروبات"),
    ("vestes", "السترات", "الفستات"),
    ("manteaux", "المعاطف", "الكبابط"),
    ("chaussures", "الأحذية", "الصبابط"),
    ("pulls en laine", "سترات صوفية", "تريكو صوف"),
    ("livres", "الكتب", "الكتب"),
    ("cahiers", "الكراريس", "الكراريس"),
    ("dictionnaire", "قاموس", "قاموس"),
    ("coupe homme", "قص شعر للرجال", "حجامة للرجال"),
    ("bouquet de roses", "باقة ورد", "بوكي ورد"),
    ("chargeur", "شاحن", "شارجور"),
    ("coques de téléphone", "أغطية الهواتف", "كوكات تليفونات"),
    ("livraison", "التوصيل", "التوصيل"),
]
TRANSLATIONS = {name.casefold(): row[:3] for row in LABELS for name in row}
PLACES = {
    "tunis": "تونس", "sidi bouzid": "سيدي بوزيد", "sfax": "صفاقس", "sousse": "سوسة",
    "kairouan": "القيروان", "bizerte": "بنزرت", "monastir": "المنستير", "nabeul": "نابل",
    "gabès": "قابس", "gafsa": "قفصة", "ariana": "أريانة", "la marsa": "المرسى",
}


def _period(offer: Offer) -> tuple[str, str, str]:
    a, b = ["/".join(day.split("-")[::-1]) if day else "" for day in (offer.start_date, offer.end_date)]
    if a and a == b:
        return f"Le {a}", f"يوم {a}", f"نهار {a}"
    if a and b:
        return f"Du {a} au {b}", f"من {a} إلى {b}", f"من {a} لـ {b}"
    if a:
        return f"À partir du {a}", f"ابتداء من {a}", f"من نهار {a}"
    if b:
        return f"Jusqu’au {b}", f"حتى {b}", f"لنهار {b}"
    return "", "", ""


def _restriction(raw: str) -> tuple[str, str, str]:
    for rule, translations in CONDITIONS:
        if rule.fullmatch(raw):
            return translations
    minimum = MINIMUM.fullmatch(raw)
    if minimum:
        value = _number(_amount(minimum))
        return (raw, f"عند الشراء بقيمة {value} د.ت أو أكثر", f"كي تشري بـ {value} د.ت ولّا أكثر")
    return raw, raw, raw


def _benefit(offer: Offer, labels: list[str], rules: list[str]) -> tuple[str, str, str]:
    fr, ar, tn = labels
    deal = offer.discount or ""
    gift = re.fullmatch(r"(\d+) \+ (\d+) offertes?", deal)
    if gift:
        bought, extra = gift.groups()
        condition = next((r for r in rules if re.fullmatch(bought + r" achet[ée]e?s?", r, re.I)), "")
        if condition:
            rules.remove(condition)
        fr += f" · {condition or bought + ' achetés'}, {extra} offerte" + ("s" if extra != "1" else "")
        ar += f" · اشترِ {bought} واحصل على {extra} هدية"
        count = "زوز" if bought == "2" else bought
        bonus = "الثالثة هديّة" if (bought, extra) == ("2", "1") else f"تاخو {extra} هديّة"
        tn += f" · تشري {count} و{bonus}"
    elif deal in ("Offert sous condition", "Livraison offerte sous condition"):
        fr += " offerte" if deal.startswith("Livraison") else " offert"
        ar += " هدية"
        tn += " علينا"
        if rules:
            restriction = _restriction(rules.pop(0))
            fr += " " + restriction[0]
            ar += " " + restriction[1]
            tn += " " + restriction[2]
    elif PERCENT.fullmatch(deal) or MONEY.fullmatch(deal):
        local = deal.replace("DT", "د.ت")
        fr += f" · {deal} de remise"
        ar, tn = f"خصم {local} على {ar}", f"تنقيص {local} على {tn}"
    elif deal:
        fr, ar, tn = (label + " · " + deal for label in labels)

    if offer.price is not None:
        amount = _number(offer.price)
        lot = next((r for r in rules if re.fullmatch(r"Lot de \d+", r, re.I)), "")
        if lot:
            rules.remove(lot)
            n = lot.split()[-1]
            fr = f"{n} {fr} pour {amount} DT au total"
            ar = f"{n} × {ar} بسعر إجمالي قدره {amount} د.ت"
            tn = f"زوز {tn}، الزوز بـ {amount} د.ت" if n == "2" else f"{n} {tn}، الكلّ بـ {amount} د.ت"
        else:
            fr += f" à {amount} DT"
            ar += f" بسعر {amount} د.ت"
            tn += f" بـ {amount} د.ت"
    return fr[0].upper() + fr[1:], ar, tn


def compose(shop: Shop, offer: Offer) -> Posts:
    """Rebuild the three posts from the edited facts without another API call."""
    names = [TRANSLATIONS.get(p.casefold(), (p, p, p)) for p in offer.products]
    labels = ["Notre offre", "عرضنا", "عرضنا"]
    if names:
        joins = (" et ", " و", " و") if offer.discount else (" + ",) * 3
        labels = [joins[i].join(name[i] for name in names) for i in range(3)]
    rules = [r.strip() for r in (offer.conditions or "").split(";") if r.strip()]
    fr, ar, tn = _benefit(offer, labels, rules)
    city = PLACES.get(shop.city.casefold(), shop.city)
    caption = f"{fr} chez {shop.name} à {shop.city}"
    if fr.endswith("au total"):
        caption = f"Chez {shop.name} à {shop.city}, profitez de {fr}"
    location = [
        caption,
        f"{ar} لدى {shop.name} في {city}",
        f"{tn} عند {shop.name} في {city}",
    ]
    lines = [location, _period(offer), *(_restriction(r) for r in rules)]
    result = [". ".join(s.strip(" .") for s in lang if s) + "." for lang in zip(*lines)]
    return Posts(fr=result[0], ar=result[1], derja=result[2])


def _claims(text: str) -> list[str]:
    warnings = []
    if CHEAPEST.search(text):
        warnings.append("Retirez la comparaison de prix impossible à vérifier.")
    if FREE.search(text) and (PURCHASE.search(text) or MINIMUM.search(text)):
        warnings.append("Un achat est nécessaire. Précisez la condition au lieu d’annoncer la gratuité.")
    return warnings


def _facts(text: str) -> tuple[set, set, list]:
    text = WRITTEN_DATE.sub(_expand_month, _clean(text))
    amounts = {_amount(m) for m in MONEY.finditer(text)}
    rates = {Decimal(m[1].replace(",", ".")) for m in PERCENT.finditer(text)}
    dates = [_iso(m[0]) for m in DATE.finditer(text)]
    return amounts, rates, list(dict.fromkeys(dates))


def _restrictions(text: str) -> set:
    # Check the same common restrictions across all three languages.
    markers = (
        r"sur place|داخل المحل|على عين المكان|في المحل",
        r"à emporter|للسفري|للطلبات الخارجية|تهزّ? معاك",
        r"sur réservation|بالحجز|تحجز قبل",
        r"stocks? disponibles|épuisement du stock|nfad (?:el )?stock|حتى نفاد|توفى الكمية",
    )
    return {marker for marker in markers if re.search(marker, text, re.I)}


def _quantities(text: str) -> list[str]:
    """Compare article counts without treating a date or a price as a quantity."""
    text = WRITTEN_DATE.sub(_expand_month, _clean(text))
    for rule in (DATE, MONEY, PERCENT):
        text = rule.sub(" ", text)
    text = re.sub(r"\b(deux|zouz|زوز)\b", "2", text, flags=re.I)
    return re.findall(r"\d+", text)


def review(shop: Shop, offer: Offer, posts: Posts) -> Draft:
    """Check the current revision independently of earlier generation warnings."""
    missing = [field for field in ("title", "products", "start_date", "end_date", "conditions")
               if not getattr(offer, field)]
    if offer.price is None and not offer.discount:
        missing.append("price")

    terms = " ".join(filter(None, [offer.discount, offer.conditions]))
    warnings = _claims(" ".join([offer.title, *offer.products, terms, *posts.model_dump().values()]))
    misleading = bool(warnings)
    if offer.start_date and offer.end_date and offer.end_date < offer.start_date:
        warnings.append("La date de fin précède la date de début.")
    if offer.discount and "sous condition" in offer.discount.lower() and not offer.conditions:
        warnings.append("Précisez la condition de l’offre.")
    gift = re.fullmatch(r"(\d+) \+ (\d+) offertes?", offer.discount or "")
    if gift and not re.search(rf"\b{gift[1]} achet[ée]e?s?\b", offer.conditions or "", re.I):
        warnings.append("Vérifiez le nombre d’articles à acheter pour obtenir le cadeau.")

    expected_amounts, expected_rates, _ = _facts(terms)
    if offer.price is not None:
        expected_amounts.add(Decimal(str(offer.price)))
    if any(rate <= 0 or rate > 100 for rate in expected_rates):
        warnings.append("La remise doit être comprise entre 0 et 100 %.")
    expected_dates = list(dict.fromkeys(d for d in (offer.start_date, offer.end_date) if d))
    amounts, rates, dates = _facts(offer.title + " " + " ".join(offer.products))
    if amounts - expected_amounts or rates - expected_rates or set(dates) - set(expected_dates):
        warnings.append("Le titre ou les produits contiennent un montant ou une date incompatible avec l’offre.")

    restrictions = _restrictions(terms)
    lot = re.search(r"\bLot de (\d+)\b", offer.conditions or "", re.I)
    reference = compose(shop, offer).model_dump() if lot or gift else None
    title_counts = _quantities(offer.title)
    if lot and title_counts and title_counts[0] != lot[1]:
        warnings.append("Vérifiez la quantité du lot dans le titre.")
    for language, post in posts.model_dump().items():
        amounts, rates, dates = _facts(post)
        if amounts != expected_amounts or rates != expected_rates or dates != expected_dates:
            warnings.append(f"Vérifiez les montants, remises ou dates de la publication ({language}).")
        if _restrictions(post) != restrictions:
            warnings.append(f"Vérifiez les conditions de la publication ({language}).")
        if reference and _quantities(post) != _quantities(reference[language]):
            warnings.append(f"Vérifiez les quantités de la publication ({language}).")
    return Draft(offer=offer, posts=posts, missing=missing, warnings=warnings, misleading=misleading)


def _unverified_copy(shop: Shop, offer: Offer, posts: Posts) -> bool:
    """The structured data and free text have to agree independently."""
    if review(shop, offer, posts).warnings:
        return True
    copy = _clean(" ".join(posts.model_dump().values()))
    baseline = _clean(" ".join(compose(shop, offer).model_dump().values()))
    # Reject extra quantities or promises, including when JSON fields are correct.
    if set(re.findall(r"\d+", copy)) - set(re.findall(r"\d+", baseline)):
        return True
    promises = [RELATIVE, FREE, _pattern(r"livraison|توصيل"), _pattern(r"cadeau|offerte?|هدية|هديّة")]
    return any(rule.search(copy) and not rule.search(baseline) for rule in promises)


def _is_restriction(fragment: str) -> bool:
    """A date, discount or slogan copied from the source is not a new condition."""
    cleaned = _clean(fragment)
    if any(rule.search(cleaned) for rule in (DATE, WRITTEN_DATE, RELATIVE, CHEAPEST, FREE)):
        return False
    if PERCENT.search(cleaned) or MONEY.search(cleaned):
        return False
    return bool(re.search(
        r"\b(uniquement|seulement|réservé\w*|requis\w*|obligatoire|limité\w*|sous|sans|"
        r"minimum|maximum|hors|sauf|achat|présentation|sur place|à emporter|réservation|"
        r"فقط|عند|بشرط|حجز|كان|يلزم|ken|barka)\b", cleaned, re.I
    ))


def build_draft(shop: Shop, text: str, candidate: Draft | None = None) -> Draft:
    """A valid JSON response can still invent facts. Anchor it to the original."""
    offer = extract(text)
    source = _clean(text)
    warnings = _claims(source)
    misleading = bool(warnings)
    posts = None
    if candidate:
        proposed = candidate.offer
        # The model may isolate a product or a restriction missed by the parser.
        # Accept only verbatim fragments. Never take a number on trust.
        quoted = all(p.casefold() in source.casefold() for p in proposed.products)
        condition = proposed.conditions
        quoted_condition = (not condition or condition == offer.conditions
                            or condition.casefold() in source.casefold())
        if not offer.conditions and condition and quoted_condition and _is_restriction(condition):
            offer.conditions = condition

        if proposed.products and quoted and all(extract(p).products for p in proposed.products):
            # A short product name is often buried in a conversational request.
            noisy = any(len(p.split()) > 5 or re.search(
                r"\b(je|voudrais|propose|vend|nouveau|envie|نحب|عندي|نبيع|nheb|3andi)\b", p, re.I
            ) for p in offer.products)
            clean_names = all(not any(_facts(p)) and not _claims(p) for p in proposed.products)
            if clean_names and (not offer.products or noisy):
                offer.products = proposed.products
                offer.title = _default_title(offer.products, offer.discount, offer.conditions)

        same_facts = all(getattr(proposed, key) == getattr(offer, key) for key in (
            "price", "discount", "start_date", "end_date"
        ))
        same_words = proposed.products == offer.products and proposed.conditions == offer.conditions
        if not same_facts or not quoted or not quoted_condition:
            warnings.append("Des détails proposés par le modèle n’ont pas pu être vérifiés et ont été écartés.")
        elif same_words:
            if _unverified_copy(shop, offer, candidate.posts):
                warnings.append("Les textes proposés ont été remplacés après vérification des conditions.")
            else:
                posts = candidate.posts

    draft = review(shop, offer, posts or compose(shop, offer))
    draft.misleading = misleading or draft.misleading
    draft.warnings = list(dict.fromkeys(warnings + draft.warnings))
    return draft
