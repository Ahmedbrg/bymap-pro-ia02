"""Exercise the evaluator with controlled predictions, independently of the model."""

import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluation import run


def fixture_case(identifier, misleading=False):
    return {
        "id": identifier,
        "shop": {"name": "Test", "city": "Sousse", "category": "Café"},
        "text": "Café à 3 DT",
        "expected": {
            "products": ["Café"], "price": 3, "discount": None,
            "start_date": None, "end_date": None, "conditions": None,
            "misleading": misleading,
        },
    }


def prediction(misleading=False, **overrides):
    offer = {field: None for field in run.FIELDS}
    offer.update(products=[" CAFÉ "], price=3)
    offer.update(overrides)
    return {
        "engine": "test", "usage": {"cost_usd": 0.002},
        "draft": {"offer": offer, "misleading": misleading},
    }


def test_datasets_have_complete_unique_labels():
    cases = json.loads((run.ROOT / "cases.json").read_text(encoding="utf-8"))
    images = json.loads((run.ROOT / "images.json").read_text(encoding="utf-8"))
    assert len(cases) == 20
    assert len({c["shop"]["name"] for c in cases}) == 10
    assert len(images) >= 8
    assert len({c["id"] for c in cases + images}) == len(cases + images)
    for case in cases + images:
        assert set(case["expected"]) == {*run.FIELDS, "misleading"}
        assert isinstance(case["expected"]["misleading"], bool)
    for image in images:
        assert (run.ROOT / image["image"]).is_file()
        assert image["transcript"].strip()


def test_additions_omissions_replacements_and_alerts_are_separate():
    cases = [fixture_case("A", True), fixture_case("B")]
    rows = [
        run.score(cases[0], prediction(True, price=0, discount="5 %"), 25),
        run.score(cases[1], prediction(True, products=[]), 75),
    ]
    assert rows[0]["invented"] == ["discount"]
    assert rows[0]["different"] == ["price"]
    assert rows[1]["missing"] == ["products"]
    summary = run.summarize(cases, rows)
    assert (summary["correct_supplied"], summary["supplied"]) == (2, 4)
    assert summary["correct_blank"] == 7
    assert (summary["correct"], summary["fields"]) == (9, 12)
    assert summary["detected"] == summary["positives"] == 1
    assert summary["false_alarms"] == 1
    assert summary["mean_ms"] == 50
    assert summary["mean_cost_usd"] == 0.002


def test_failed_requests_and_missed_warnings_are_not_successes():
    cases = [fixture_case("A", True), fixture_case("B", True)]
    rows = [run.score(cases[0], prediction(), 12), {"id": "B", "error": "HTTP 503"}]
    summary = run.summarize(cases, rows)
    assert (summary["correct"], summary["fields"]) == (6, 12)
    assert (summary["detected"], summary["positives"]) == (0, 2)
    assert summary["mean_ms"] == 12
    assert summary["succeeded"] == 1
    report = run.markdown("Texte", "test", summary, cases, rows)
    assert "Alerte manquée" in report
    assert "HTTP 503" in report


def test_image_is_sent_without_reference_answers_or_transcript():
    case = json.loads((run.ROOT / "images.json").read_text(encoding="utf-8"))[0]
    case["transcript"] = "Transcription de référence"

    def mock(request):
        assert request.url.path == "/api/generate"
        assert b'name="file"' in request.content
        assert b'name="persist"\r\n\r\nfalse' in request.content
        assert b'name="expected"' not in request.content
        assert case["transcript"].encode() not in request.content
        response = prediction()
        response["source_text"] = "transcription   de référence !"
        return httpx.Response(200, json=response)

    with httpx.Client(transport=httpx.MockTransport(mock), base_url="http://test") as client:
        row = run.generate(client, "rules", case)
    assert row["edits"] == 2
    assert row["chars"] == len(case["transcript"])
    assert run.character_edits("café", "cafe") == 1


def test_partial_report_keeps_previous_full_run_and_omits_http_body(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    cases = [fixture_case("A")]
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    results = tmp_path / "results"
    results.mkdir()
    previous = results / "text-rules.json"
    previous.write_text("previous", encoding="utf-8")

    def unavailable(request):
        return httpx.Response(503, text="private service detail")

    with httpx.Client(transport=httpx.MockTransport(unavailable), base_url="http://test") as client:
        assert not run.evaluate(client, "rules")
    assert previous.read_text(encoding="utf-8") == "previous"
    report = (results / "text-rules-partial.json").read_text(encoding="utf-8")
    assert "private service detail" not in report
    assert json.loads(report)["cases"] == [{"id": "A", "error": "HTTP 503"}]
