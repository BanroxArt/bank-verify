# bank-verify

Is this bank real? Give it what you were handed (a bank name, a routing number, a website, a support number, a saved copy of the page) and it checks each piece against the FDIC's list of insured institutions, a FedACH routing directory you already hold, and signatures of known fake-bank kits. It also groups fake-bank sightings by the things their operators reuse, so a new copy of a kit that reuses them can be linked to the others as soon as it is seen, without waiting for a reputation score.

Built and maintained by Art Akopian, CEO of [Banrox](https://banrox.com).

> **Engineering checklist, not legal advice.** A clean result means the details you gave agree with the registries you loaded. It does not mean the person you are dealing with works for that bank; impostors copy real banks' names, routing numbers and phone numbers. Tested on synthetic data only: every bank, domain, routing number and phone number in the examples and tests is made up, except the indicators quoted from the cited public report.

## Why

On November 16, 2026 Netskope Threat Labs published [One Phishing Kit, 29 Fake Banks](https://threatlabs.netskope.com/blog/2026/11/phishing_kit_bank). It tied 29 fake-bank domains to one campaign. Its IOC table covers September 22 to November 11, 2026, and the first-detection dates in it run from September 23 to November 9. The sites ("Sunray Trust", "Quartz Bank", "Western Future Bank" and so on) have account-opening and online-banking login flows built to collect credentials and personal data.

What the report ties to the kit, and how far each point reaches:

- Pages captured from six of the domains share an identical template: the same layout, tagline, fake routing number (251480576) and support number (1-800-BANKING), with only the bank name swapped. The report lists these as common artifacts across deployments. It does not say every one of the 29 sites showed them, and this package does not assume it.
- One deployment used a one-digit variant of the routing number, 981480576. The report names Western Future Bank as the site with the one-digit variant.
- One sample still carried the kit's original template branding: "EMENDY INVEST, Bitcoin, forex investment and trading php script".
- In Netskope's words, "Roughly one-third of the confirmed fake-bank domains had no VirusTotal detections when we first observed them". One fake bank was first observed one day after its domain was registered.

Two things in that write-up are worth turning into code.

First, the fake banks are checkable against public records. The FDIC publishes every insured bank with the web address the bank reports. Routing numbers have a check digit and a series structure set by the ABA, and the Federal Reserve's directory says which numbers are assigned. 981480576 fails the check digit and sits in a series ABA reserves for future use; no bank can have it. 251480576 passes the check digit but is in the 21-32 thrift series, where ABA has assigned no new numbers since 1985, and a lookup in the directory settles the rest.

Second, the operators throw domains away but keep the kit. Netskope calls the shared artifacts "the most durable link between deployments", and says the template, routing number, support number and naming conventions give defenders a way to identify the next deployment. That is a join, and it is cheap.

Who sees these claims in practice:

- An underwriter looking at a bank statement or a payout account from a bank nobody has heard of.
- An operations analyst checking wire or ACH instructions that name a bank, a routing number and a "verification line".
- A fraud investigator working a complaint where a customer was sent to an "online bank" to collect investment profits or a loan.
- A security team triaging reported phishing pages that pretend to be a bank, theirs or one that does not exist.

## What it checks

| rule | severity | what it means |
|---|---|---|
| BV-RTN-FORMAT | high | the routing number is not nine digits |
| BV-RTN-CHECKSUM | high | the check digit is wrong, so no institution has this number |
| BV-RTN-SERIES | high / warn / info | reserved or internal series (high); traveler's check identifier, not usable for wires or ACH (warn); legacy thrift series (info) |
| BV-RTN-UNLISTED | high | not in the directory you loaded |
| BV-RTN-NAME | high | the directory lists the number under a different institution |
| BV-RTN-RENUMBERED | info | the directory says to route to a newer number (record type 2) |
| BV-RTN-PHONE | info | the phone differs from the directory contact, which is a payments-operations line, so this alone means little |
| BV-DOMAIN-LOOKALIKE | high / warn | not on file, but close to a domain that is (see below); only a warning when the claim reads as a credit union and the near domains belong to banks |
| BV-NAME-DOMAIN | high / warn | the name matches a listed institution of the same kind, but the site is not one it has on file |
| BV-DOMAIN-NAME | warn | the domain is on file, but for a different institution than the one named |
| BV-DOMAIN-UNLISTED, BV-NAME-UNLISTED | warn | nothing on file for this domain or this name |
| BV-NCUA-CHECK | warn | not found, and either the claim reads as a credit union or the registry you loaded has no credit unions; check NCUA's list before calling it fake |
| BV-FDIC-CLAIM | warn | the saved page claims FDIC insurance on a domain not on file for any insured bank; 12 CFR 328.102 prohibits misrepresenting insured status, but banks also run sites on domains they never reported, so this alone is not high |
| BV-LOGIN-UNLISTED | warn | the saved page asks for a password on a domain not on file |
| BV-DOMAIN-AGE | high / warn | registered under 30 days ago (high) or under 90 (warn), from a date you give or an RDAP lookup |
| BV-TLD | info | one of the low-cost TLDs the kit used; honest sites use them too, so it never decides anything |
| BV-KIT | high | matches a known kit on at least one strong indicator (tagline, kit string, routing number, phone, domain) |
| BV-PAGE-RTN | info | the page shows routing numbers other than the one claimed |

Dispositions, worst first: `invalid` (the routing number cannot exist), `likely_fake` (any high finding), `unverified` (warnings only), `consistent`.

A name or website that is only missing from the FDIC list comes back `unverified`, never `likely_fake`. Credit unions, foreign banks, trust companies and fintech apps are not in BankFind, so a miss there says nothing on its own. `likely_fake` needs something positive: a kit indicator, a routing number that belongs to someone else or is not in the directory, a look-alike of a listed bank's domain, a listed bank's name on a site it does not use, or a brand-new domain.

### Look-alike domains

Every label is compared in two forms. The plain form is lower case with accents and hyphens dropped and single look-alike characters folded (`0` to `o`, `1` to `l`, Cyrillic `о` to `o`). The skeleton also folds bank words to one short form (`bank` and `bnk` to `bk`, `federalcreditunion` and `fcu` to `cu`, `national` to `natl`) and multi-letter look-alikes (`rn` to `m`, `vv` to `w`, `cl` to `d`). Folding catches `oakmeadowbnk`; it also hides a typo inside a folded word (`citynaional` no longer folds to `natl`), which is why each test takes the better of the two forms. Then, cheapest first:

1. the same form as a listed domain (`oakmeadowbnk`, `0akmeadowbank`), or the same label under another suffix;
2. a listed name with a word bolted on the front or back (`secure-oakmeadowbank`, `oakmeadowbank-login`); for listed names under eight characters only known bolt-ons count (login, secure, verify, online and the like);
3. optimal string alignment distance: one edit under ten characters, two from ten up. Labels shorter than six characters skip this; every three-letter bank has many honest neighbours. A bigram filter skips most of the list before the distance is computed: one edit removes at most three bigrams, so a listed label missing more than 3k of the claimed label's bigrams is more than k edits away. There is a property test for that bound.

Tests 1 and 2, and a single edit on a long name, are high. Two edits is a warning, because two edits on a short name is often just another bank with a similar name: against the real FDIC list, `northgatebnk.com` from the kit lands two edits from a real bank's domain, which is a coincidence, not an impersonation.

### Kit signatures

`src/bankverify/data/kits.toml` holds one kit today, with every indicator taken from the Netskope report and the report cited. The tagline, routing numbers, phone and kit branding come from the report's list of common artifacts, which it ties to pages captured from six domains; the 29 domains come from its IOC table. A site on that list may not show the tagline or the routing number, which is why the domains are indicators in their own right. A kit matches on any strong indicator; two kinds of strong indicator make it `high` confidence. TLDs only add context. Add your own with `--kits your.toml`; the loader refuses an entry without a source.

### Clustering sightings

`bankverify cluster` links sightings that share a routing number, a phone number, a long sentence (eight words or more, hashed), or a near-identical page template. The template hash is a 64-bit SimHash over four-word shingles of the visible text, with the claimed bank name masked first, so two copies of a kit that differ only in the brand hash the same. Two pages count as one template within six bits. Pages are bucketed on eight 8-bit bands; two hashes within seven bits must agree exactly on one band, so the banding never misses a pair under the threshold (there is a property test for that). For unrelated pages the chance of falling within six bits is about 5 in a trillion.

SimHash is only stable on pages that are nearly the same. Edit a few sentences of a short page and it moves a dozen bits. That is why the sentence hashes, routing numbers and phones are there: they keep linking copies after the template drifts. `--ignore phone:5555550100` drops an artifact that would join everything, such as a real bank's number that scam pages paste in as decoration.

## Use

```sh
pip install .

# One-off checks
bankverify routing 981480576
bankverify routing 042204505 --directory examples/fedach-synthetic.txt
bankverify check --name "Harborline Trust" --routing 251480576 --website harborlinetrust.example \
  --page examples/pages/harborline-trust.html --registered 2026-11-12 \
  --registry examples/registry.csv --directory examples/fedach-synthetic.txt

# A file of claims, one JSON object per line; results as JSON lines, a summary on stderr
bankverify batch examples/claims.jsonl --registry examples/registry.csv --directory examples/fedach-synthetic.txt

# Facts and kit matches from a saved page; group sightings
bankverify scan examples/pages/meridian-crest-bank.html --brand "Meridian Crest Bank"
bankverify cluster examples/sightings.jsonl

# Snapshot of active FDIC-insured institutions (read-only, public API, about a second)
bankverify fetch-fdic --out fdic.json
bankverify check --name "..." --website "..." --registry fdic.json --registry credit-unions.csv
```

Exit codes for `check`: 0 consistent, 3 unverified, 2 likely fake or invalid, 1 bad input. `batch` returns 2 if any claim was likely fake or invalid.

### Registries

- **FDIC.** `fetch-fdic` pages through the BankFind Suite institutions API (`https://api.fdic.gov/banks/institutions`, fields NAME, CERT, WEBADDR, CITY, STALP, filtered to ACTIVE:1) and writes a snapshot stamped with the API's index timestamp. The API needs no key. The raw API JSON also loads directly.
- **Your own CSV** with `id,name,website` (and optionally `city,state,source`) for credit unions, trust companies, foreign banks, or your own counterparties. Pass `--registry` more than once to merge.

Credit unions are not in the FDIC data; they are insured by NCUA. So:

- A name that says credit union (Credit Union, FCU, CU) is never matched to an FDIC bank with the same other words. "Prairie Ash Credit Union" is not "Prairie Ash Bank", and a FedACH entry for one does not vouch for the other.
- A credit union that is not in the registry you loaded comes back `unverified` with BV-NCUA-CHECK, pointing at NCUA's [credit union locator](https://mapping.ncua.gov/ResearchCreditUnion). It is never `likely_fake` for that reason.
- NCUA publishes call report data, including credit union names, as [quarterly downloads](https://ncua.gov/analysis/credit-union-corporate-call-report-data/quarterly-data). Turn the part you use into a CSV with `id,name,website` and load it with a second `--registry`.

The routing directory is a different matter: FedACH lists credit unions alongside banks, so a routing number missing from a FedACH directory you loaded is still BV-RTN-UNLISTED.

### Routing directory

The Federal Reserve Banks give the full E-Payments Routing Directory to FedLine customers, under terms that forbid selling, relicensing or using it for commercial gain. This package ships none of it. If your institution has the FedACH participant file, point `--directory` at it; the 155-character fixed-width layout is parsed field by field, and record type 2 renumbering is followed. A CSV with `routing,name` (and optionally `city,state,phone`) works too.

### Domain age

Pass `--registered YYYY-MM-DD` if you have the date, or `--rdap` to look it up: one GET to the IANA bootstrap file (RFC 9224) and one to the registry's RDAP server, HTTPS only, sending nothing but the domain name. Off by default.

### What is never fetched

The package never opens the suspect site. Give it HTML you already captured in a sandbox or a scanner. The only network calls are `fetch-fdic` and `--rdap`, both opt-in and both to public registries.

## Limits

- Not on file is not proof of fraud. Fintech apps that are not banks, foreign banks, state trust companies and credit unions are absent from the FDIC data, and some banks run product sites on domains they never reported. That is why a miss alone is `unverified`.
- On file is not proof of safety. A real bank's domain can host a compromised page, and a caller can quote a real bank's real routing number.
- Registrable domains use a short built-in list of multi-label suffixes (co.uk, com.ng and similar), not the full Public Suffix List.
- Name matching uses the distinctive words of a name after dropping words like Bank, Trust, National, First and Credit Union, then refuses to pair a credit union with a bank. Two different banks can still share those words; findings say "matches a listed institution", not "is".
- Credit union detection reads the name (Credit Union, FCU, CU), the domain label (ending in `cu`, or containing `creditunion`) and NCUA insurance wording on a saved page. The kit in the report also used credit-union-style names (gulfcoastcu.org, alliancetrustcu.pro); those are still caught by the kit signature.
- The FDIC digital sign rule (12 CFR 328.5) is not enforced until April 1, 2027 under the January 29, 2026 final rule, so a missing sign on a real bank's site is not flagged.
- One kit is on file. The schema takes more, each with its source.
- Look-alike checks against about 4,100 FDIC domains take about 5 ms per claim on one core; see `docs/benchmarks.md`.

## Layout

| file | what |
|---|---|
| `aba.py` | check digit, series table, routing numbers in free text |
| `fedach.py` | FedACH fixed-width and CSV directories, renumbering |
| `registry.py` | FDIC BankFind snapshot and CSV registries, name keys |
| `domains.py` | host normalising, registrable domain, skeletons, look-alikes |
| `page.py` | visible text, password fields, FDIC and NCUA claims, phones (vanity too), SimHash |
| `kits.py`, `data/kits.toml` | kit signatures and matching |
| `verify.py` | the rules and the disposition |
| `cluster.py` | union-find over shared artifacts and banded SimHash |
| `rdap.py` | opt-in registration date lookup |

Standard library only, Python 3.11+. Sources are in `docs/sources.md`.

## Licence

MIT. Copyright (c) 2026 Banrox Inc.
