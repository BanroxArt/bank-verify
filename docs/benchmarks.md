# Benchmarks

`PYTHONPATH=src python bench/run.py [fdic.json]`, one core, Python 3.13, run 2026-11-17.

## Look-alike domains against the real FDIC list

Registry: `bankverify fetch-fdic`, index dated 2026-11-13, 4,208 active institutions, 4,104 distinct registrable domains. The snapshot is public data and is not committed.

| test | result |
|---|---|
| 1,000 typo-squats of listed domains (bank to bnk, o to 0, l to 1, a dropped letter, a swapped pair, `-login`/`online`/`-secure` added) | 994 flagged, 993 of them high |
| 1,000 two-word business names not on file (`maplebakery42.example`) | 0 flagged |
| time per claim | about 4.6 ms |

On a synthetic registry of 2,602 domains: 997 of 1,000 flagged, all high, and 0 of 1,000 business names.

What changed on the way to these numbers, for anyone tuning it:

- Folding "trust" to "tr" flagged 8 in 1,000 business names (`farmerstravel` against `farmerstrust`). Removed; "contains" now needs the listed name at the start or end of the label.
- With the skeleton alone, recall was 950 of 1,000. Most misses were typos inside a folded word (`citynaional`, `centralsavngsbank`), a transposition that created a `cl` (`bancofacl`), or a short bank name with `-login` added. Comparing the plain form as well, and allowing known bolt-ons on short names, brought it to 994.
- The second form made each claim four times slower (25 ms). The bigram filter brought it back to under 5 ms.

## The 29 domains in the report's IOC table

Against the same FDIC list: two of the 29 come within two edits of a listed domain, both as warnings, both coincidences. The rest have no near neighbour. They are caught by the kit signature, not by the look-alike test, which is what you would expect from fake banks with invented names.

## Clustering

20,000 sightings with random template hashes and 500 shared routing numbers: 500 groups in about 4.5 s. The time is the banded template comparison (eight bands of 8 bits gives about 78 pages per bucket at this size).
