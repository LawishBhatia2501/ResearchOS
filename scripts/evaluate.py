"""Offline retrieval evaluation using original notes and multi-section reports."""

import argparse
import json
import os
from pathlib import Path

os.environ.update(
    OMP_NUM_THREADS="2",
    OMP_WAIT_POLICY="PASSIVE",
    OPENBLAS_NUM_THREADS="1",
    TOKENIZERS_PARALLELISM="false",
)

from backend import brain, sources, workflow  # noqa: E402

CASES = [
    (
        "Which device converts alternating current into a one-way signal?",
        "A rectifier converts AC to pulsating DC. A capacitor can smooth the ripple.",
    ),
    (
        "What is the purpose of a filter before sampling?",
        "An analog anti-aliasing filter limits high-frequency components before conversion by an ADC.",
    ),
    (
        "What changes when two capacitors are connected in parallel?",
        "Parallel capacitors add directly because each terminal pair sees the same voltage.",
    ),
    (
        "Which modulation technique varies carrier frequency?",
        "In FM the instantaneous frequency of the carrier varies with the message amplitude.",
    ),
    (
        "How do I lower retrieval latency for repeated queries?",
        "Cache the results of frequent searches so the same request can reuse a previous answer.",
    ),
    (
        "How is semantic similarity measured?",
        "Text embeddings represent meaning in vectors. Cosine similarity compares their directions.",
    ),
    (
        "How can a report reader check an assertion?",
        "Each claim has a numbered citation which opens the exact supporting passage in the source.",
    ),
    (
        "How can a digital system remember one bit?",
        "A flip-flop holds one bit of state and updates on a clock transition.",
    ),
    (
        "How does a photovoltaic cell work?",
        "Solar cells convert incident light into electrical energy through the photovoltaic effect.",
    ),
    (
        "What prevents packets circulating indefinitely in a network?",
        "The IP time-to-live field decreases at each router. A datagram is dropped at zero.",
    ),
]


# Related but non-answering notes make keyword-only matching less reliable.
DISTRACTORS = [
    "An inverter converts direct current into alternating current for AC loads.",
    "After sampling, a digital filter can smooth the noise in the recorded samples.",
    "For capacitors connected in series, the reciprocals of their capacitances add.",
    "Amplitude modulation varies the carrier's amplitude while its frequency stays fixed.",
    "Latency is the elapsed time between a search request and the response.",
    "The edit distance counts insertions, deletions and substitutions between strings.",
    "A table of contents helps the reader find a chapter in a report.",
    "An XOR gate takes two input bits and produces one output bit.",
    "A battery cell converts stored chemical energy into electrical energy.",
    "A network switch forwards Ethernet frames to the interface associated with a destination address.",
]


# A separate set, with independent topics and closely related wrong answers.
ADDITIONAL = [
    (
        "Which filter removes frequencies above a cutoff?",
        "A low-pass network attenuates high frequencies while passing the lower band.",
        "A high-pass filter passes frequencies above its cutoff, rejecting lower frequencies.",
    ),
    (
        "What converts digital audio samples to an analog output?",
        "A DAC converts numerical samples to a continuous output voltage.",
        "An analog to digital converter produces digital audio samples from an analog voltage.",
    ),
    (
        "What circuit produces a steady clock signal without an input signal?",
        "An oscillator generates a periodic waveform using feedback or a resonator.",
        "A buffer strengthens a clock signal supplied at its input.",
    ),
    (
        "What happens to an inductor at steady state under DC?",
        "An ideal inductance behaves as a short circuit once current is constant.",
        "At steady state under DC a capacitor acts as an open circuit.",
    ),
    (
        "What is the purpose of a parity bit?",
        "Adding a parity bit allows detection of an odd number of flipped bits.",
        "A stop bit marks the end of a transmitted character.",
    ),
    (
        "How does the Zephyr rover report its location?",
        "The Zephyr rover sends a GPS position packet on the telemetry channel every minute.",
        "The Borealis rover uses a satellite link to report its location.",
    ),
    (
        "Can books be returned outside library opening hours?",
        "Use the outdoor return box for books any time, including when the library is closed.",
        "New members can register at the desk during regular library opening hours.",
    ),
    (
        "How do I avoid duplicate jobs when retrying requests?",
        "A server can remember an idempotency key and return the previous result without repeating the job.",
        "An exponential delay between retries reduces the rate of requests to a busy server.",
    ),
    (
        "How are different sources combined to answer a question?",
        "The model synthesizes a response from passages retrieved from multiple documents.",
        "The question is stored in the user's workspace alongside their uploaded sources.",
    ),
    (
        "What limits a battery's charging current?",
        "The charge controller regulates current to keep it below the cell's safe maximum.",
        "A battery's capacity measures the total charge it can deliver during discharge.",
    ),
]


def notes(cases):
    texts = [v for _, v, _ in cases] + [d for _, _, d in cases]
    passages = [dict(title=f"Note {i}", text=text, doc=str(i)) for i, text in enumerate(texts)]
    questions = [(q, f"Note {i}") for i, (q, _, _) in enumerate(cases)]
    return passages, questions


def reports():
    """Use the same Markdown extractor and section titles as a real upload."""
    root = Path(__file__).with_name("fixtures")
    passages = [
        dict(p, doc=path.stem)
        for path in sorted((root / "reports").glob("*.md"))
        for p in sources.extract(path.name, path.read_bytes())
    ]
    cases = json.loads((root / "questions.json").read_text(encoding="utf-8"))
    questions = [(q, f"{doc}.md · {section}") for doc, section, q in cases]
    return passages, questions


def evaluate(dataset, quick):
    passages, questions = dataset
    vectors = brain.encode([p["text"] for p in passages])
    for p, vector in zip(passages, vectors, strict=True):
        p["vector"] = vector
    positions = []
    for i, (question, target) in enumerate(questions, 1):
        if quick:
            pool = brain.rank(question, passages, limit=18)
            candidates = [p for p in pool if p["score"] >= brain.FILE_THRESHOLD][:5]
        else:
            candidates = workflow.retrieval(
                dict(
                    question=question,
                    channel="Files",
                    mode="Documents",
                    passages=passages,
                    cancel=lambda: None,
                    log=lambda *_: None,
                )
            )["ranked"]
        position = next((n for n, c in enumerate(candidates, 1) if c["title"] == target), None)
        positions.append(position)
        print(f"#{i}  Rank {position or '>5'}  {question}")
    print("Top 1", positions.count(1), "of", len(questions))
    print("Top 3", sum(p is not None and p <= 3 for p in positions), "of", len(questions))
    print("MRR@5", round(sum(1 / p for p in positions if p) / len(positions), 3))
    print(
        "Included in document context", sum(p is not None for p in positions), "of", len(questions)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Measure the hybrid retrieval stage before Qwen prioritizes passages.",
    )
    quick = parser.parse_args().quick
    print("Before Qwen" if quick else "Full document retrieval")
    print("Engineering and research")
    evaluate(
        notes([(q, value, alt) for (q, value), alt in zip(CASES, DISTRACTORS, strict=True)]), quick
    )
    print("Additional questions")
    evaluate(notes(ADDITIONAL), quick)
    print("Multi-section reports")
    evaluate(reports(), quick)


if __name__ == "__main__":
    try:
        main()
    finally:
        brain.release_model()
