import pytest
from pydantic import ValidationError

from app.models import Draft, Offer, Shop
from app.offers import build_draft, compose, extract, review

SHOP = Shop(name="Le Jardin", category="Restaurant", city="Sidi Bouzid")


@pytest.mark.parametrize("bad", [
    {"price": -1}, {"price": True}, {"price": 5.8001},
    {"start_date": "2027-02-29"}, {"end_date": "20270130"},
    {"products": [" "]}, {"published": True},
])
def test_invalid_schema(bad):
    with pytest.raises(ValidationError):
        Offer(**bad)


def test_lot_price_is_total_and_conditions_are_preserved_in_all_languages():
    text = "2 pizzas au thon à 15 DT au total, du 18 au 20 décembre 2026. Sur place uniquement."
    draft = build_draft(SHOP, text)
    assert draft.offer.price == 15
    assert draft.offer.start_date == "2026-12-18"
    assert draft.offer.end_date == "2026-12-20"
    assert draft.offer.conditions == "Lot de 2 ; Sur place uniquement"
    assert "2 pizzas au thon pour 15 DT au total" in draft.posts.fr
    assert "إجمالي" in draft.posts.ar
    assert "الزوز بـ 15" in draft.posts.derja
    assert not draft.missing and not draft.warnings


@pytest.mark.parametrize("text", [
    "Pizza thon 2 achetées 1 offerte ce week-end",
    "2 pizzas achetées, 1 offerte",
    "أشري زوز بيتزا والثالثة بلاش",
    "echri 2 pizza w 1 blech",
    "Buy 2 get 1 free this weekend tuna pizza",
])
def test_conditional_gift_has_no_made_up_price_or_dates(text):
    draft = build_draft(SHOP, text)
    assert draft.offer.discount == "2 + 1 offerte"
    assert draft.offer.price is None
    assert draft.offer.conditions
    assert set(draft.missing) == {"start_date", "end_date"}
    assert not review(SHOP, draft.offer, draft.posts).warnings


def test_price_before_the_quantity():
    draft = build_draft(SHOP, "15 DT pour 2 pizzas au thon")
    assert draft.offer == extract("2 pizzas au thon pour 15 DT")
    assert draft.offer.price == 15 and draft.offer.conditions == "Lot de 2"
    assert draft.offer.products == ["pizzas au thon"]
    assert extract("10 % sur les robes à 20 DT").conditions is None


def test_quantity_change_in_a_single_caption():
    draft = build_draft(SHOP, "2 pizzas au thon pour 15 DT du 08/01/2027 au 10/01/2027")
    draft.posts.fr = draft.posts.fr.replace("2 pizzas", "9 pizzas")
    assert any("quantités" in w for w in review(SHOP, draft.offer, draft.posts).warnings)


def test_gift_requires_matching_purchase_quantity():
    draft = build_draft(SHOP, "Pizza thon 2 achetées 1 offerte")
    draft.offer.discount = "3 + 1 offerte"
    checked = review(SHOP, draft.offer, compose(SHOP, draft.offer))
    assert any("acheter" in w for w in checked.warnings)


def test_missing_terms_and_quantity_do_not_create_a_price():
    draft = build_draft(SHOP, "3 croissants ce week-end")
    assert draft.offer.price is None
    assert set(draft.missing) == {"conditions", "price", "start_date", "end_date"}
    assert "DT" not in draft.posts.fr
    assert not draft.warnings


@pytest.mark.parametrize(("text", "price"), [
    ("قهوة ب٣٫٥٠٠ د.ت", 3.5), ("Café à 750 millimes", 0.75),
    ("Glace 4,250 TND", 4.25), ("tarte b 12dt", 12),
    ("Café 5 EUR", None), ("Café à 3 DT, chocolat à 4 DT", None),
])
def test_currency(text, price):
    assert extract(text).price == price


def test_discount_in_dinars_is_not_an_offer_price():
    draft = build_draft(SHOP, "Remise de 5 DT sur les sandwiches")
    assert draft.offer.discount == "5 DT"
    assert draft.offer.price is None
    assert "خصم 5 د.ت" in draft.posts.ar and not draft.warnings


def test_threshold_is_not_the_price_and_rewording_is_safe():
    draft = build_draft(SHOP, "Café gratuit à partir de 18 DT d'achat")
    assert draft.offer.price is None
    assert draft.offer.conditions == "à partir de 18 DT d'achat"
    assert draft.misleading
    assert "gratuit" not in draft.posts.fr
    assert "18 DT" in draft.posts.fr
    assert not review(SHOP, draft.offer, draft.posts).warnings


def test_invalid_calendar_date_is_never_guessed():
    offer = extract("Sandwich b 8 DT du 31/02/2027 au 05/03/2027")
    assert offer.start_date is None
    assert offer.end_date == "2027-03-05"


def test_changed_terms_require_updated_copy_before_approval():
    draft = build_draft(SHOP, "Glace 8 DT sur place uniquement")
    draft.offer.conditions = "à emporter seulement"
    assert review(SHOP, draft.offer, draft.posts).warnings
    posts = compose(SHOP, draft.offer)
    assert not review(SHOP, draft.offer, posts).warnings
    posts.ar += " أرخص عرض في تونس!"
    assert review(SHOP, draft.offer, posts).misleading


def test_model_numbers_cannot_override_source_even_when_schema_is_valid():
    hallucinated = build_draft(SHOP, "Thé à 8 DT du 14/02/2027 au 16/02/2027 sur réservation")
    draft = build_draft(SHOP, "Thé", hallucinated)
    assert draft.offer.price is draft.offer.start_date is draft.offer.end_date is None
    assert draft.offer.conditions is None and draft.warnings
    assert "8 DT" not in draft.posts.fr


@pytest.mark.parametrize("claim", [
    " à 1 DT", " Offre valable demain.", " Sur réservation.", " -50 %",
    " Livraison offerte.", " Conseillé aux 30 premiers clients.",
])
def test_invented_claim_in_one_language_causes_safe_fallback(claim):
    candidate = build_draft(SHOP, "Thé")
    candidate.posts.derja += claim
    draft = build_draft(SHOP, "Thé", candidate)
    assert draft.warnings
    assert claim not in draft.posts.derja


def test_verbatim_model_condition_and_consistent_copy_can_be_kept():
    source = "Thé 3 DT, carte de fidélité requise"
    offer = extract(source)
    offer.conditions = "carte de fidélité requise"
    candidate = Draft(offer=offer, posts=compose(SHOP, offer))
    candidate.posts.fr = "Thé à 3 DT chez Le Jardin, carte de fidélité requise."
    draft = build_draft(SHOP, source, candidate)
    assert draft.offer.conditions == offer.conditions
    assert draft.posts.fr == candidate.posts.fr


@pytest.mark.parametrize("fragment", ["du 04/02/2027 au 08/02/2027", "-15%", "le moins cher", "18 DT"])
def test_quoted_advertising_detail_is_not_a_condition(fragment):
    text = f"Cappuccino {fragment}"
    proposed = build_draft(SHOP, text)
    proposed.offer.conditions = fragment
    assert build_draft(SHOP, text, proposed).offer.conditions is None


def test_model_can_isolate_the_product_in_a_conversational_request():
    text = "Je voudrais proposer du jus de citron à 6 DT"
    proposed = build_draft(SHOP, "jus de citron à 6 DT")
    assert build_draft(SHOP, text, proposed).offer.products == ["jus de citron"]


def test_arabic_endpoint_is_not_a_start_date():
    offer = extract("كتاب بسعر 12 دينارًا إلى غاية 15/05/2027")
    assert offer.products == ["كتاب"] and offer.price == 12
    assert offer.start_date is None and offer.end_date == "2027-05-15"


def test_french_ordinal_date_range():
    offer = extract("Soldes -50% sur les vestes du 1er au 15 février 2027")
    assert offer.products == ["vestes"]
    assert offer.discount == "50 %"
    assert offer.start_date == "2027-02-01" and offer.end_date == "2027-02-15"


def test_derja_conditions_do_not_cause_self_contradiction():
    draft = build_draft(SHOP, "زوز كسكروت تن ب 10 دنانير، كان على عين المكان")
    assert draft.offer.price == 10
    assert draft.offer.conditions == "Lot de 2 ; كان على عين المكان"
    assert not draft.warnings


def test_arabizi_preposition_3la_is_stripped():
    offer = extract("Remise 20% 3la les chaussures jusqu'au 20/03/2027")
    assert offer.products == ["chaussures"]
    assert offer.discount == "20 %" and offer.end_date == "2027-03-20"


def test_model_isolated_product_preserves_discount_in_title():
    text = "Je voudrais proposer 25 % sur les lunettes de soleil"
    proposed = build_draft(SHOP, "lunettes de soleil -25 %")
    draft = build_draft(SHOP, text, proposed)
    assert draft.offer.products == ["lunettes de soleil"]
    assert draft.offer.title == "lunettes de soleil · 25 %"
