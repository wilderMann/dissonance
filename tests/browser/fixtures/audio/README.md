# Tuner test recordings

Real recordings for `tests/browser/test_tuner_audio.py`: a western guitar with steel strings, recorded with a phone
(48 kHz, mono, 16 bit, uncompressed; stored here as lossless FLAC), held about as far away as when tuning.
Recorded for this project by its author; same license as the repository.

| File | What |
|---|---|
| `<string>-in-tune.flac` | the string in tune, plucked a few times (`e2`, `a2`, `d3`, `g3`, `b3`, `e4`) |
| `<string>-high-low-tune.flac` | the string first too high, then too low, then tuned up with a deliberate overshoot and back to the note |

The test decodes them in the browser at 48 kHz (no resampling) and feeds them to the tuner block by block, as the
microphone would (4096 samples every 50 ms).
