# Decisions

**Whole numbers in the loops.** The samples are whole numbers, the wave that removes the frequency has 16 steps with
values from -125 to 125, the angle is counted in 2³² parts of a turn, and the code is +1 or -1. So every sum is exact and
the fast engine can be tested for equality instead of "close enough". The price is about 1% of the signal, because of the
16 steps. What remains with fractions is a few steps per millisecond, using only +, -, *, / and the square root. IEEE 754
fixes how these round, so they agree between Python and C++ as long as the compiler does not join two of them into one
(`/fp:precise`, `-ffp-contract=off`).

**The sine of the wrong angle, not the angle.** The usual way takes an arctangent, which differs between system libraries
in the last bit. Q divided by the length needs only a square root, and near zero it is the same.

**Only the changes of the code are visited.** The engine keeps running sums of the samples. The sum over one chip is then
the difference at its two ends, and where the code does not change, neighbours cancel out. About 500 places are left of
1023 chips, for each of the three copies of the code.

**The search uses fractions.** A Fourier transform cannot do without them. The strengths of the two versions differ in the
seventh digit, but what the search hands on are the number of a sample and a step of a fixed grid of frequencies, and
those are equal.

**A peak must stand out twice.** From the noise: the needed strength is calculated so that noise alone reaches it once in
a thousand searches. And from the rest of its own row, by 30%: a strong satellite also fits the code of the others a
little, but then at many places equally well. Without the second rule the recording from Spain gave 25 satellites that
were not there.

Why 30%? In five pieces of that recording, 20% gave no false satellite either, 15% gave one and 10% gave ten. With 15 dB
of added noise, 20% would have found 30 real satellites instead of 26. 30% is the careful side of that trade.

**The search covers 14 kHz to each side.** The satellites cause 5 kHz at most. The radio in Spain was tuned about 8 kHz
off.

**Two sets of inner loops** are compiled on Intel and AMD processors, one with AVX2, and the program picks one when it
starts. An old processor gets the same results, only later.

**The air near the ground** is not part of the specification. The receiver uses Saastamoinen's model with average weather.
The correction for the upper air is used only if the recording contains it. It comes once in 12.5 minutes, and neither of
the two recordings does.

**The first 1.5 seconds give no position.** The search is only right to a fraction of a chip, and the slow code loop needs
that long to find the rest.

**Rather no answer than a wrong one.** A position is only as good as the time it is based on, and the time comes from
counting milliseconds since a subframe that was read. If a piece of the recording is missing, the count is wrong. One
millisecond is 300 kilometres. So the count is trusted only within a stretch in which the signal was followed without a
break, and only if all subframes in it agree. If two do not, nothing between them is used.

**Is the signal still there?** While the loop holds the signal, all of it is in I and only noise is in Q. In pure noise
both are equally strong. This is asked for every 200 milliseconds.

**One satellite against the others.** If the distances contradict each other by more than 50 metres, each satellite is
left out once, and the choice that fits best is taken. That needs six. With five it only shows that something is wrong,
and with four not even that. A mistake smaller than about 50 metres is not noticed at all.
