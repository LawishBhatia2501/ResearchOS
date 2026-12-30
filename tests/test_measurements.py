"""Cited quantities must agree even when the language model is confident."""

from unittest.mock import patch

import pytest

from backend import brain
from backend.measurements import normalize_measurements


@pytest.mark.parametrize(
    "source,claim",
    [
        ("5 milliwatts", "5 watts"),
        ("5 mW", "5 MW"),
        ("12 volts", "-12 volts"),
        ("−12 V", "12 V"),
        ("8 kHz", "8 MHz"),
        ("20 percent", "20"),
        ("14 knots", "14 mph"),
        ("14 mph", "14 knots"),
        ("14 knots", "14"),
        ("14 flurps", "14 glints"),
        ("14 flurps", "14"),
        ("5 hours", "5 minutes"),
        ("5 Mbps", "5 MBps"),
        ("2 m/s²", "2 m/s"),
        ("5 litres per minute", "5 L/s"),
        ("3.5 kWh", "3.5 kW"),
        ("4 million", "4 billion"),
        ("200 mV", "200 V"),
        ("3.000000000000000001 V", "3 V"),
        ("10 °C", "10 °F"),
        ("8 µs", "8 ms"),
        ("9.5e−3 A", "9.5e3 A"),
        ("4.5 GHz", "4500 MHz"),  # Conversion needs review even if valid.
    ],
)
def test_changed_measurements_fall_back_to_original_text(source, claim):
    refs = [{"text": f"The observed value was {source}."}]
    claims = [(f"The observed value was {claim}.", [1])]
    actual = brain.verify(claims, refs)
    with patch("backend.brain.pairs", return_value=[[-1, 10, -1]]):
        overconfident = brain.verify(claims, refs)
    for lines in (actual, overconfident):
        assert lines[0]["check"] != "Matched"
        assert brain.ground(lines, refs) == [dict(text=refs[0]["text"], refs=[1], check="Excerpt")]


@pytest.mark.parametrize(
    "source,claim",
    [
        ("3.0 V", "+3 volts"),
        ("−0.005 A", "-5e-3 amperes"),
        ("1,250 Hz", "1.25e3 hertz"),
        ("3.5 µF", "3.50 microfarads"),
        ("25 μs", "25 us"),
        ("3 Ω", "3 ohms"),
        ("5 litres per minute", "5 L/min"),
        ("24 kilometres per hour", "24 km/h"),
        ("14 knots", "14 kn"),
        ("5.00%", "5 percent"),
        ("14 flurps", "14 flurps"),
    ],
)
def test_same_value_and_unit(source, claim):
    assert brain.quantities(source) == brain.quantities(claim) != set()
    assert normalize_measurements(source) == normalize_measurements(claim)
    refs = [{"text": f"The observed value was {source}."}]
    checked = brain.verify([(f"The observed value was {claim}.", [1])], refs)
    assert checked[0]["check"] == "Matched"


def test_common_unit_aliases_and_scientific_notation():
    assert brain.quantities("2.4 GHz, 5 mW, 12 V, 40%") == brain.quantities(
        "2.4 gigahertz, 5 milliwatts, 12 volts, 40 percent"
    )
    assert brain.quantities("1.6e-4 V") != brain.quantities("1.6e4 V")
    assert (
        brain.verify(
            [("The module draws 5 watts.", [1])], [{"text": "The module draws 5 milliwatts."}]
        )[0]["check"]
        != "Matched"
    )


def test_real_verifier_rejects_speed_swap_and_accepts_decimal_formatting():
    refs = [{"text": "The ship travels at 14 knots."}, {"text": "The battery voltage is 3.0 V."}]
    checked = brain.verify(
        [
            ("The ship travels at 14 mph.", [1]),
            ("The ship travels at 14 knots.", [1]),
            ("The battery voltage is 3 V.", [2]),
        ],
        refs,
    )
    assert [c["check"] for c in checked[1:]] == ["Matched", "Matched"]
    assert brain.ground(checked[:1], refs) == [
        dict(text=refs[0]["text"], refs=[1], check="Excerpt")
    ]


def test_real_verifier_accepts_equivalent_labels_without_changing_the_claim():
    refs = [{"text": "The ship travels at 14 knots."}, {"text": "The current is −0.005 A."}]
    lines = [("The ship travels at 14 kn.", [1]), ("The current is -5e-3 amperes.", [2])]
    checked = brain.verify(lines, refs)
    assert [f["check"] for f in checked] == ["Matched", "Matched"]
    assert [f["text"] for f in checked] == [text for text, _ in lines]


def test_unit_and_value_must_belong_to_the_same_cited_quantity():
    refs = [{"text": "The meter reads 5 V at 2 A."}, {"text": "A second meter reads 5 A."}]
    with patch("backend.brain.pairs", return_value=[[-1, 10, -1]]):
        result = brain.verify([("The meter reads 5 A.", [1])], refs)
    assert result[0]["check"] != "Matched"


def test_negative_number_at_start_of_a_generated_finding_is_preserved():
    text = "-12 V is the required bias."
    with (
        patch("backend.brain.generate", return_value="[1] " + text),
        patch("backend.brain.pairs", return_value=[[-1, 10, -1]]),
    ):
        findings = brain.write("What is the bias?", [{"text": text}], lambda: None)
    assert findings == [dict(text=text, refs=[1], check="Matched")]


def test_numeric_formatting_is_bounded_and_does_not_change_display_text():
    assert normalize_measurements("−1.20e-3 A, +40.00 V") == "-0.0012 A, 40 V"
    assert normalize_measurements("1e1000000 V") == "1e1000000 V"
    refs = [{"text": "The voltage is +3.00 V."}]
    with patch("backend.brain.pairs", return_value=[[-1, 10, -1]]) as model:
        line = brain.verify([("The voltage is 3.0 V.", [1])], refs)[0]
    model.assert_called_once_with("nli", [("The voltage is 3 V.", "The voltage is 3 V.")])
    assert line["text"] == "The voltage is 3.0 V."
    assert refs[0]["text"] == "The voltage is +3.00 V."


def test_measurement_cannot_span_two_unrelated_sources():
    refs = [{"text": "The count was 14"}, {"text": "Knots were measured separately."}]
    with patch("backend.brain.pairs", return_value=[[-1, 10, -1]]):
        checked = brain.verify([("The speed was 14 knots.", [1, 2])], refs)
    assert checked[0]["check"] != "Matched"
