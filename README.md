# nsoromma

**A GPS receiver written from the official specification.** It takes a recording that looks like pure static, finds the
satellites hidden in it, reads what they say, and works out where on Earth the antenna stood. *Nsoromma* is Twi for star.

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
| Spain, 100 s, 7 satellites | 4 million | 13.1 s | 5.9 s | 17 times faster |
| LabSat, 60 s, 12 satellites | 15 million | 24.9 s | 13.2 s | 4.5 times faster |

From the file to the last position, the middle of three rounds, on a laptop with four cores (Intel i7-8665U), measured with
`python scripts/speed.py`. The first 36 seconds from Spain take the engine 3.1 s and the readable version 85 s.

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

## The recordings

They are not part of this repository. Put them into `data/`:

* [Spain](https://sourceforge.net/projects/gnss-sdr/files/data/), 1.2 GB, from the GNSS-SDR project:
  `python -m nsoromma FILE.dat --rate 4e6`
* [LabSat, 1 bit](https://sdr.ion.org/api-sample-data.html), 338 MB, from the Institute of Navigation:
  `python -m nsoromma FILE.LS3W --rate 15e6 --kind 1bit --seconds 60`

The specification is [IS-GPS-200N](https://archive.gps.gov/technical/icwg/IS-GPS-200N.pdf).

MIT License. Made by Edmund Eric Gah.
