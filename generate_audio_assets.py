"""Generate the original Mystery Port soundtrack and effects as mono PCM WAV."""

from array import array
from math import exp, pi, sin
from pathlib import Path
import sys
import wave

RATE = 22_050
LOOP_SECONDS = 32
OUTPUT = Path(__file__).resolve().parent / "static" / "audio"


def frequency(note):
    return 440 * 2 ** ((note - 69) / 12)


def write_wave(name, samples):
    pcm = array("h", (round(max(-1, min(1, sample)) * 32767) for sample in samples))
    if sys.byteorder == "big":
        pcm.byteswap()
    with wave.open(str(OUTPUT / f"{name}.wav"), "wb") as track:
        track.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        track.writeframes(pcm.tobytes())


def soundtrack():
    length = RATE * LOOP_SECONDS
    # Each ambient component completes a whole number of cycles over the loop.
    music = [
        (0.02 + 0.01 * sin(2 * pi * 3 * index / length))
        * sum(sin(2 * pi * cycles * index / length) for cycles in (1823, 2329, 3911, 4567)) / 4
        for index in range(length)
    ]

    def voice(onset, duration, note, level, plucked=False):
        start = round(onset * RATE)
        size = round(duration * RATE)
        omega = 2 * pi * frequency(note) / RATE
        for index in range(size):
            phase = index / size
            envelope = (sin(pi * phase) ** 2 if not plucked
                        else min(1, index / (RATE * 0.07)) * exp(-4 * phase) * (1 - phase) ** 2)
            tone = sin(omega * index) + 0.14 * sin(2 * omega * index)
            if plucked:
                tone += 0.12 * exp(-8 * phase) * sin(3 * omega * index)
            music[(start + index) % length] += level * envelope * tone

    for offset, chord in enumerate(((45, 52, 57, 60), (41, 48, 55, 57),
                                    (38, 45, 53, 60), (40, 47, 55, 62))):
        for note in chord:
            voice(offset * 8 - 2, 12, note, 0.095)
    for onset, note in ((2, 64), (6, 71), (11, 69), (13.5, 64), (19, 65), (25, 67), (29, 62)):
        voice(onset, 2.6, note, 0.12, plucked=True)
    return music


def chime(notes, length, spacing):
    samples = [0.0] * round((length + spacing * (len(notes) - 1)) * RATE)
    size = round(length * RATE)
    for beat, note in enumerate(notes):
        start = round(beat * spacing * RATE)
        omega = 2 * pi * frequency(note) / RATE
        for index in range(min(size, len(samples) - start)):
            progress = index / size
            envelope = sin(pi * progress) ** 2 * exp(-2 * progress)
            tone = sin(omega * index) + 0.12 * sin(2 * omega * index)
            samples[start + index] += 0.28 * envelope * tone
    return samples


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_wave("harbour", soundtrack())
    effects = {
        "button": ((64,), 0.085, 0),
        "selection": ((69,), 0.11, 0),
        "undo": ((62, 55), 0.105, 0.065),
        "redo": ((55, 62), 0.105, 0.065),
        "hint": ((60, 64, 67), 0.15, 0.08),
        "incorrect": ((57, 53), 0.16, 0.095),
        "victory": ((60, 64, 67, 72), 0.32, 0.12),
        "restart": ((48, 55), 0.20, 0.11),
    }
    for name, (notes, length, spacing) in effects.items():
        write_wave(name, chime(notes, length, spacing))
    print(f"Generated 9 audio assets in {OUTPUT}")


if __name__ == "__main__":
    main()