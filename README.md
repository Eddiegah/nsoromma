# nsoromma

**A GPS receiver written from the official specification.** It takes a recording that looks like pure static, finds the
satellites hidden in it, reads what they say, and works out where on Earth the antenna stood. *Nsoromma* is Twi for star.

![The page in use: three circles meet when the clock is right, a pattern slides along the static until it fits, eight bits are read, and all 197 answers land on one building](docs/nsoromma.gif)

**[Do it yourself, in five steps](https://nsoromma-gps.vercel.app)**. No knowledge of GPS needed: turn a clock, find a signal in static, read a
satellite, then make one lie and see whether the receiver notices.

The recording was made at CTTC, a research centre near Barcelona. **All 197 positions, one every half second, lie on that
building**, although the receiver has no map. The pictures are drawn from its real numbers.

There are two versions of the hard part: a readable one in Python, and a fast one in C++20. They give the same results,
bit for bit.

## Try it

```bash
pip install .               # needs Python 3.11 or newer and a C++20 compiler
python -m nsoromma demo
```

The demo makes 25 seconds of static, as an antenna in Akwatia, Ghana, would have received it, and then finds Akwatia in it.

## Results

| Recording | Satellites | Position found | Compared with |
|---|---:|---|---|
| Real, Castelldefels, Spain, 4 April 2013, 100 s | 7 | 41.274835 N, 1.987695 E, 75 m | 23 m from the coordinates published for the building |
| Simulated by LabSat, first 60 s | 12 | 48.081563 N, 11.636073 E, 103 m | 0.1 m from the stated place on the map, 2.7 m too high |

These are means of one answer every half second. A single answer from the real recording is within 4.2 m of the mean on
the map in 95% of cases. The height is less sure, with a standard deviation of 6.5 m.

**What this does not say:** the exact place of the antenna in Spain is not published, only that of the building. So the
23 metres are not the error of the receiver, and its true error there is unknown. The log that came with the recording,
written by another receiver in 2013, lies 14 m from this result on the map and 17 m lower.

## Speed

| Recording | Samples per second | One thread | Four threads | Four threads, compared with real time |
|---|---:|---:|---:|---:|
| Spain, 100 s, 7 satellites | 4 million | 14.6 s | 6.4 s | 16 times faster |
| LabSat, 60 s, 12 satellites | 15 million | 32.2 s | 12.5 s | 4.8 times faster |

From the file to the last position, the middle of three rounds, on a laptop with four cores (Intel i7-8665U), measured with
`python scripts/speed.py`. The first 36 seconds from Spain take the engine 3.2 s and the readable version 88 s.

## Where it stops working

Measured with `python scripts/limits.py`. Distances are on the map. For the real recording they are counted from the mean
of all its answers, because the true place is not published.

**Weaker signals.** Noise added to 36 seconds of the real recording:

| Added noise | Satellites read | Half of the answers within | Worst answer |
|---:|---:|---:|---:|
| none | 7 | 1.7 m | 3.8 m |
| 6 dB | 7 | 2.6 m | 6.9 m |
| 12 dB | 6 | 4.6 m | 16 m |
| 16 dB | 4 | 14 m | 58 m |
| 18 dB | 2 | no answer | no answer |

In made-up recordings, where the strength is known, it reads all satellites down to 37 dB-Hz and has too few at 33.
Open sky gives about 45. The search gives up first, not the loops: it looks at only 50 milliseconds. Signals can also be
too strong: from 56 dB-Hz on, more than a real sky gives, one satellite can make the search report a second one that is
not there. Up to 53 this did not happen in 36 tries.

**Fewer satellites, and one that is wrong.** Every choice from the seven in the real recording. In the last column, one
of the chosen satellites was made 300 metres wrong:

| Satellites | Half of the answers within | Worst answer | If one is 300 m wrong |
|---:|---:|---:|---|
| 7 | 1.8 m | 3.4 m | found and left out, 18 of 18 times |
| 6 | 2.4 m | 11 m | found and left out, 120 of 126 times. Not noticed 6 times |
| 5 | 3.8 m | 25 m | no answer, 363 of 378 times. Not noticed 15 times, up to 443 m off |
| 4 | 6.8 m | 291 m | **never noticed**: four distances always fit together |

**Damaged recordings.** 60 seconds of the real recording, damaged after 30:

| Damage | Worst answer | Next answer |
|---|---:|---|
| 1 s of noise | 5.4 m | 1.5 s after the noise |
| 10 s of noise | 12 m | 1.5 s after the noise |
| 5 ms missing | 5.7 m | 3 s later |
| 5.3 ms missing | 3.8 m | never: it searches only once, at the beginning |

Before these tests the receiver guessed in such cases, and was up to 563 metres wrong without saying so. Now it says
nothing until the time is certain again.

## How it works

1. [`search.py`](src/nsoromma/search.py): the signal is weaker than the noise, but every satellite repeats a known code
   a thousand times per second. Try all shifts and frequencies, and the right one adds up.
2. [`track.py`](src/nsoromma/track.py): the satellite moves. Two loops follow its frequency and its timing.
3. [`message.py`](src/nsoromma/message.py): the signal flips 50 times per second or not. Those are bits, and they say
   where the satellite is and what time it is.
4. [`position.py`](src/nsoromma/position.py): the later the signal arrives, the further away the satellite. Four
   distances give a place and the error of the receiver's clock.

**Whole numbers.** Like the chips in real receivers, both versions add up whole numbers only. A sum of whole numbers does
not depend on the order, so the engine can work on eight samples at a time, skip most of the code, and use many threads,
and still has to give *exactly* the result of the readable version. [`DECISIONS.md`](docs/DECISIONS.md) has the details.

## Why you can trust it

* The two versions agree to the last bit, on both recordings and on random static with the largest numbers possible. The
  C++ code gives the same bits when compiled with MSVC and with GCC, with and without AVX2.
* The orbits read out of the real static are the same as in the
  [official file](https://igs.bkg.bund.de/root_ftp/IGS/BRDC/2013/094/) of that day, for all seven satellites. The
  satellites end up less than a millimetre apart.
* All 32 codes match both descriptions in the specification.
* Made-up recordings with a known place are solved in Ghana and New Zealand, also with weak signals and a wrong clock.
* No satellite is found in pure noise, and up to three wrong bits in a word are always noticed.
* `python scripts/break_it.py` plants 47 bugs, one at a time, and the tests catch all 47. In the first complete run they
  caught 39, and the missing tests were added.

## The page

The pictures above are [a page that explains GPS in five steps](https://nsoromma-gps.vercel.app). To run it yourself:
`cd web && npm install && npm run dev`. The circles and the first static are made up to explain the idea. Everything after
that is the real recording, and every answer in the last step was given by the receiver. Its data comes from
`python scripts/pictures.py`, which needs the recording from Spain and a street map in `data/map/castelldefels.json`, made
with the [Overpass API](https://overpass-api.de) from OpenStreetMap. It also counts the answers on the building.

## The recordings

They are not part of this repository. Put them into `data/`:

* [Spain](https://sourceforge.net/projects/gnss-sdr/files/data/), 1.2 GB, from the GNSS-SDR project:
  `python -m nsoromma FILE.dat --rate 4e6`
* [LabSat, 1 bit](https://sdr.ion.org/api-sample-data.html), 338 MB, from the Institute of Navigation:
  `python -m nsoromma FILE.LS3W --rate 15e6 --kind 1bit --seconds 60`

The specification is [IS-GPS-200N](https://archive.gps.gov/technical/icwg/IS-GPS-200N.pdf).

MIT License, except for the maps, see [NOTICE.md](NOTICE.md). Made by Edmund Eric Gah.
