# Sampling a low-pass signal

These original teaching notes describe the ideal, band-limited case.

A continuous-time signal with no frequency content above B hertz can be reconstructed from uniformly spaced samples at a rate above 2B samples per second. The Nyquist rate is twice the highest signal frequency. A practical design leaves headroom above this rate to allow for real filters.

## Example

A sensor produces a low-pass signal whose highest frequency is 3 kHz. Its Nyquist rate is 6 kHz. An engineer chooses 8 kHz to leave headroom above the 6 kHz minimum for a practical filter. The Nyquist frequency for that sampler is 4 kHz, half its sampling rate.

## Aliasing

Components above half the sampling rate can appear as lower frequencies in the sampled data. An analog anti-aliasing filter before the sampler attenuates these components. A digital filter after sampling cannot generally separate components that have already aliased onto one another.
