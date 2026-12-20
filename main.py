"""Fastest run-length encoder for the make.fun bounty.

Reads each /input/<id>.in file (one line of lowercase letters) and writes
its run-length encoding to /output/<id>.out: aaabbc -> a3b2c1.

Method: whole-line big-integer arithmetic, so the per-letter and per-run
work happens in C rather than in a Python loop.

A sentinel newline is appended first.  With x the line as a big-endian
integer, x ^ (x >> 8) has a zero byte exactly where a letter repeats the
previous one, so translating nonzero bytes to 1 gives a mask with a 1 at
every run start (the sentinel is a final run start that bounds the last
real run).  From that mask:

- the run letters are x masked with 0xff at run starts, zeros deleted;
- the run lengths capped at 10 are a sum of indicator integers, where
  the k-th indicator has a 1 at a run start exactly when that run has
  at least k letters (no new run starts in the next k - 1 places);
- a capped length of 10 is written as a zero marker byte and patched
  afterwards with the true decimal length, found by searching the mask
  for a run start followed by at least nine repeats.

Two shapes get cheaper paths: a line with no repeated letter at all is
just its letters interleaved with "1", and a line with very few runs
relative to its length is walked run by run with mask searches.  If
thousands of runs need the length patch and none reaches 100 letters,
the answer is instead built at stride 3 (letter, tens, ones) and the
unused tens places are compressed away.
"""

try:
    # The C module behind os.listdir; importing it directly is cheaper
    # than importing all of os, and startup time is part of the score.
    from posix import listdir
except ImportError:  # non-POSIX fallback, not expected on the grader
    from os import listdir

# Nonzero byte -> 1, zero byte -> 0.
MASK_TABLE = bytes([0] + [1] * 255)
# Capped run length -> its digit; 10 (meaning "10 or more") -> marker 0.
DIGIT_TABLE = bytes([0] + [48 + i for i in range(1, 10)] + [0] * 246)
# A run start followed by nine repeats: a run of at least ten letters.
LONG_RUN = b"\x01" + b"\x00" * 9
# A run start followed by 99 repeats: a run of at least a hundred.
HUNDRED_RUN = b"\x01" + b"\x00" * 99


def encode(data):
    """Return the run-length encoding of one line of lowercase letters."""
    n = len(data)
    if n == 0:
        return b""
    x = int.from_bytes(data + b"\n", "big")
    mask = (x ^ (x >> 8)).to_bytes(n + 1, "big").translate(MASK_TABLE)
    runs = mask.count(b"\x01") - 1  # the sentinel is not a real run

    if runs == n:
        # No letter repeats: every count is 1.
        out = bytearray(2 * n)
        out[0::2] = data
        out[1::2] = b"1" * n
        return bytes(out)

    if runs * 100 < n:
        # Very long runs: walk the run starts directly.
        parts = []
        start = 0
        for _ in range(runs):
            nxt = mask.find(b"\x01", start + 1)
            parts.append(data[start:start + 1] + str(nxt - start).encode())
            start = nxt
        return b"".join(parts)

    m = int.from_bytes(mask, "big")
    # m * 255 expands each mask 1 to an 0xff byte and keeps zeros at 0,
    # so this keeps the letter at each run start and deletes the rest.
    letters = (x & (m * 255)).to_bytes(n + 1, "big").translate(
        None, delete=b"\x00")[:-1]

    # Sum of indicators: byte at a run start ends as min(run length, 10).
    total = m
    indicator = m
    for k in range(1, 10):
        indicator &= ~(m << (8 * k))
        if not indicator:
            break
        total += indicator
    digits = total.to_bytes(n + 1, "big").translate(
        DIGIT_TABLE, delete=b"\x00")[:-1]

    patches = digits.count(b"\x00")
    if patches > 12000 and HUNDRED_RUN not in mask:
        return encode_stride3(mask, letters)

    out = bytearray(2 * len(letters))
    out[0::2] = letters
    out[1::2] = digits
    if patches == 0:
        return bytes(out)

    # Splice the true length over each zero marker, in order.  The run
    # index of each long run is counted incrementally in the mask.
    parts = []
    last = 0
    search = 0
    counted_to = 0
    run_index = 0
    while True:
        start = mask.find(LONG_RUN, search)
        if start < 0 or start >= n:
            break
        run_index += mask.count(b"\x01", counted_to, start)
        nxt = mask.find(b"\x01", start + 1)
        pos = 2 * run_index + 1
        parts.append(bytes(out[last:pos]))
        parts.append(str(nxt - start).encode())
        last = pos + 1
        counted_to = start
        search = start + 1
    parts.append(bytes(out[last:]))
    return b"".join(parts)


def encode_stride3(mask, letters):
    """Encode when many runs have two-digit lengths and none has three.

    Builds letter/tens/ones triples and compresses away the tens place
    of one-digit runs.
    """
    from itertools import compress

    # Segment lengths between run starts are run length - 1; the first
    # segment (before the first start) and the sentinel's are dropped.
    counts = bytes(map(len, mask.split(b"\x01")[1:-1]))
    tens = bytes(48 + (i + 1) // 10 if 9 <= i <= 98 else 0
                 for i in range(256))
    ones = bytes(48 + (i + 1) % 10 if i <= 98 else 0 for i in range(256))
    has_tens = bytes(1 if 9 <= i <= 98 else 0 for i in range(256))
    runs = len(letters)
    triples = bytearray(3 * runs)
    triples[0::3] = letters
    triples[1::3] = counts.translate(tens)
    triples[2::3] = counts.translate(ones)
    keep = bytearray(3 * runs)
    keep[0::3] = b"\x01" * runs
    keep[1::3] = counts.translate(has_tens)
    keep[2::3] = b"\x01" * runs
    return bytes(compress(triples, keep))


def main():
    for name in listdir("/input"):
        if not name.endswith(".in"):
            continue
        with open("/input/" + name, "rb") as fh:
            data = fh.read().rstrip(b"\r\n")
        with open("/output/" + name[:-3] + ".out", "wb") as fh:
            fh.write(encode(data) + b"\n")


if __name__ == "__main__":
    main()
