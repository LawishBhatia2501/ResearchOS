"""Exercise the offline benchmark documents without a network or a generative model."""

from backend import brain
from scripts.evaluate import reports


def test_retrieval_questions_target_unique_sections():
    passages, questions = reports()
    titles = [p["title"] for p in passages]
    assert len({p["doc"] for p in passages}) == 6
    assert len(titles) == len(set(titles)) == 18
    assert len({q for q, _ in questions}) == len(questions) == 12
    assert all(target in titles for _, target in questions)


def test_changed_claims_from_each_report_use_the_cited_excerpt():
    passages, _ = reports()
    changes = [
        ("Coastal trial", "14 knots", "14 mph"),
        ("Bench test", "5 mW", "5 W"),
        ("Cold chamber", "−10 °C", "10 °C"),
        ("Near receiver", "8 Mbps", "8 MB/s"),
        ("Clean filter", "5 litres per minute", "5 litres per second"),
        ("Hybrid retrieval", "62%", "62 participants"),
    ]
    # Test extraction through verification. The altered numbers/units can be
    # plausible elsewhere in the same document, but not in the cited section.
    refs = []
    claims = []
    for heading, original, changed in changes:
        passage = next(p for p in passages if p["title"].endswith(" · " + heading))
        refs.append(passage)
        sentence = passage["text"].split(". ", 1)[0] + "."
        assert original in sentence
        claims.append((sentence.replace(original, changed), [len(refs)]))
    checked = brain.verify(claims, refs)
    assert all(line["check"] != "Matched" for line in checked)
    assert brain.ground(checked, refs) == [
        dict(text=p["text"], refs=[i], check="Excerpt") for i, p in enumerate(refs, 1)
    ]
