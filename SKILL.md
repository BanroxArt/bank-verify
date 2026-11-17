---
name: bank-verify
description: Check whether a bank someone was sent to is real, using the bankverify package from this repo. Compares a bank name, routing number, website, phone and a saved copy of the page with the FDIC list of insured banks, a FedACH directory the user holds, and known fake-bank kits, and groups fake-bank sightings by reused routing numbers, phones and page templates. Use for odd bank statements, wire or ACH instructions naming an unfamiliar bank, customer complaints about an "online bank", or reported phishing pages. Engineering checklist only, not legal advice.
---

# bank-verify

You help an analyst decide whether a bank in front of them exists and whether the details match it. Say early and plainly that a match is not proof the person is from that bank.

## 1. Collect the claim

- Ask for what they have: bank name, routing number, website, phone, and the page saved as HTML. Do not open the suspect site yourself; ask for a saved copy from their sandbox or scanner.
- If they have the domain's creation date, take it. Otherwise offer `--rdap`, which sends only the domain name to the public registry.

## 2. Load sources

- `bankverify fetch-fdic --out fdic.json` for insured banks. Credit unions are never in it; neither are trust companies or foreign banks. Those need the user's own CSV (`id,name,website`).
- If their institution holds the FedACH directory, use it with `--directory`. Never copy it anywhere else; the Federal Reserve's terms forbid sharing it.

## 3. Check

- `bankverify check --name ... --routing ... --website ... --phone ... --page page.html --registry fdic.json [--directory FedACHdir.txt]`
- Walk through every high finding with the evidence it gives. For BV-RTN-CHECKSUM and reserved series, the number cannot exist; say so directly.
- For `unverified`, say what was missing (not on file is common for credit unions, fintech apps and foreign banks) and what would settle it: for BV-NCUA-CHECK, NCUA's credit union locator; otherwise calling the bank on the number from its regulator listing, not the number on the page. Never call something fake only because it is not in the FDIC list.

## 4. Several sightings

- Put each sighting on a line of JSONL and run `bankverify cluster`. Report the groups with the artifacts that link them. Suggest `--ignore` for a real bank's number pasted on many pages.

## 5. After

- If a page impersonates an insured bank or claims FDIC insurance falsely, the user may report it to the FDIC, to the OCC (unauthorized banking) or to the impersonated bank. You do not send reports; they do.

End with: engineering checklist, not legal advice; tested on synthetic data only.
