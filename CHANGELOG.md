# Changelog

## 0.1.0 (2026-11-17)

- First release.
- Routing numbers: check digit, ABA series, FedACH fixed-width and CSV directories, renumbering.
- Registries: FDIC BankFind snapshot (read-only fetch) and CSV.
- Domains: skeleton folding, look-alike tests, severity split.
- Saved pages: visible text, password fields, FDIC and NCUA claims, vanity phones, SimHash, sentence hashes.
- Kit signatures with sources; the kit from Netskope's report on 29 fake-bank domains, with its artifacts described as the report describes them.
- Rules BV-RTN-*, BV-DOMAIN-*, BV-NAME-*, BV-FDIC-CLAIM, BV-LOGIN-UNLISTED, BV-TLD, BV-KIT, BV-PAGE-RTN; dispositions.
- Clustering of sightings on shared artifacts and banded SimHash.
- Opt-in RDAP registration dates.
- Credit unions: never matched to an FDIC bank by name; a claim missing from the FDIC list is unverified with BV-NCUA-CHECK, never likely fake. BV-FDIC-CLAIM is a warning.
