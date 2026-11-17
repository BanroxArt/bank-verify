# Sources

Primary sources only. Checked on 2026-11-17.

- Netskope Threat Labs, "One Phishing Kit, 29 Fake Banks", Christopher Talampas, November 16, 2026. Used for: the 29 domains in the IOC table, which covers September 22 to November 11, 2026, with first-detection dates from September 23 to November 9; the six domains whose captured pages share an identical template, tagline, fake routing number (251480576) and support number (1-800-BANKING), listed as common artifacts across deployments; the one-digit routing-number variant 981480576 from one deployment, with Western Future Bank named as the site using a one-digit variant; the leftover "EMENDY INVEST" template branding on one sample; the TLDs; "Roughly one-third of the confirmed fake-bank domains had no VirusTotal detections when we first observed them" (quoted, not restated); and the shared artifacts as "the most durable link between deployments". Re-read on 2026-11-17: https://threatlabs.netskope.com/blog/2026/11/phishing_kit_bank
- American Bankers Association, Routing Number Policy & Procedures, section IV, Routing Number Structure: XXXX YYYY C, and the allocation of the first two digits (00 U.S. Government; 01-12 banks; 13-20 reserved; 21-32 thrift institutions, assignment discontinued in 1985; 33-49 reserved; 50-59 internal process control; 60 reserved; 61-72 Electronic Transaction Identifiers; 73-79 reserved; 80 traveler's checks; 81-99 reserved). Traveler's check identifiers "cannot be used for wire transfers, ACH, or other electronic payments": https://www.aba.com/news-research/analysis-guides/routing-number-policy-procedures
- Federal Reserve Financial Services, FedACH participant directory fields (routing number, office code, record type 0/1/2, new routing number, servicing FRB, status): https://app.frbservices.org/EPaymentsDirectory/achFormat.html
- Federal Reserve Financial Services, E-Payments Routing Directory terms of use (no selling, relicensing or use for commercial gain), and the notice that the complete file was removed from public download: https://www.frbservices.org/resources/e-payments-routing-directory/e-payments-routing-directory-faq/
- FedACH 155-character fixed-width positions, as transcribed from the Federal Reserve format page by the moov-io/fed project: https://moov-io.github.io/fed/FEDACHDIR_FORMAT/
- FDIC BankFind Suite API, institutions endpoint (NAME, CERT, WEBADDR, CITY, STALP, ACTIVE); 4,208 active institutions in the index dated 2026-11-13: https://api.fdic.gov/banks/docs/
- NCUA, Credit Union Locator and Research a Credit Union, where a credit union missing from FDIC data can be checked: https://mapping.ncua.gov/ResearchCreditUnion
- NCUA, Call Report Quarterly Data (comma-delimited files, including credit union names): https://ncua.gov/analysis/credit-union-corporate-call-report-data/quarterly-data
- 12 CFR 328.102, prohibition on misrepresenting insured status: https://www.ecfr.gov/current/title-12/chapter-III/subchapter-B/part-328/subpart-B/section-328.102
- 12 CFR 328.5, signs for digital deposit-taking channels (homepage, login page, first account-opening page): https://www.ecfr.gov/current/title-12/chapter-III/subchapter-B/part-328/subpart-A/section-328.5
- FDIC final rule, FDIC Official Signs, Advertisement of Membership, False Advertising, Misrepresentation of Insured Status, and Misuse of the FDIC's Name or Logo, 91 FR 3801, January 29, 2026; effective March 2, 2026; "Compliance is required by April 1, 2027": https://www.federalregister.gov/documents/2026/01/29/2026-01806/
- OCC, Unauthorized Banking ("any financial institution operating without a license or charter") and how to report one: https://www.occ.gov/topics/supervision-and-examination/bank-operations/financial-crime/unauthorized-banking/index-unauthorized-banking.html
- RFC 9224, Finding the Authoritative RDAP Service (IANA bootstrap at https://data.iana.org/rdap/dns.json); RFC 9083, RDAP JSON responses (events, eventAction "registration").

## Not used as a source

News coverage of the Netskope report and vendor blog posts about fake-bank scams in general.
