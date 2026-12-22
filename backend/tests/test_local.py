"""Exercise the adapter without external data or model downloads."""
import json
from types import SimpleNamespace

import pytest

from app import local
from app.models import Shop
from app.offers import build_draft


SHOP = Shop(name="Le Parc", city="Sfax", category="Café")


def test_unavailable_model_does_not_call_network(monkeypatch):
    monkeypatch.setattr(local, "available", lambda: False)
    with pytest.raises(RuntimeError, match="installé"):
        local.generate(SHOP, "Café")


def test_model_facts_are_grounded(monkeypatch):
    def inference(**kwargs):
        assert kwargs["messages"][-1]["content"] == "Café à 4 DT"
        assert kwargs["response_format"]["type"] == "json_object"
        result = json.dumps({"products": ["chocolat"], "conditions": "livraison offerte"})
        return {"choices": [{"message": {"content": result}}],
                "usage": {"prompt_tokens": 99, "completion_tokens": 12}}

    monkeypatch.setattr(local, "available", lambda: True)
    monkeypatch.setattr(local, "load", lambda: SimpleNamespace(create_chat_completion=inference))
    proposal, usage = local.generate(SHOP, "Café à 4 DT")
    assert proposal.offer.products == ["Café"]
    assert proposal.offer.conditions is None
    assert usage == {"input_tokens": 99, "output_tokens": 12, "cost_usd": 0}


@pytest.mark.skipif(not local.available(), reason="Run python -m app.local for Qwen")
def test_local_inference_preserves_price_and_does_not_make_up_dates():
    text = "Café à 4 DT sur place uniquement"
    try:
        proposal, usage = local.generate(SHOP, text)
        draft = build_draft(SHOP, text, proposal)
        assert usage["output_tokens"] > 0 and usage["cost_usd"] == 0
        assert draft.offer.price == 4 and draft.offer.conditions == "sur place uniquement"
        assert draft.offer.end_date is None and draft.offer.start_date is None
    finally:
        local.close()
