# Tuner test recordings

Real recordings for `tests/browser/test_tuner_audio.py`: a western guitar with steel strings, a classical guitar with nylon strings and a kalimba, recorded with a phone
(48 kHz, mono, 16 bit, uncompressed; stored here as lossless FLAC), held about as far away as when tuning.
Recorded for this project by its author; same license as the repository.

| File | What |
|---|---|
| `<string>-in-tune.flac` | the string in tune, plucked a few times (`e2`, `a2`, `d3`, `g3`, `b3`, `e4`) |
| `<string>-high-low-tune.flac` | the string first too high, then too low, then tuned up with a deliberate overshoot and back to the note |
| `<string>-nylon-high-low-tune.flac` | classical guitar (nylon): the string first too high, then too low, then in tune |
| `kalimba-c4-e6.flac` | a 17-key kalimba, C4 D4 E4 … C6 D6 E6 one after the other (about 1.7 s apart, slightly sharp: +1…+11 ct); only the pitch detection is tested (C4–F5) – there is no kalimba tuning, and G5–E6 are hardly detected (fast decay, neighbouring tines ringing along; E6 = 1318 Hz is above the detector's 1200 Hz) |

The test decodes them in the browser at 48 kHz (no resampling) and feeds them to the tuner block by block, as the
microphone would (4096 samples every 50 ms).
