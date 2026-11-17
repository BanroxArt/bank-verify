# Security

Report a vulnerability privately through GitHub's "Report a vulnerability" button on this repository (Security tab). Please do not open a public issue for it.

In scope: the bankverify package, its CLI, the kit file and the examples. Out of scope: the FDIC API, RDAP servers and the sites being checked.

Things worth a private report:

- Input that makes a look-alike of a listed domain come back `consistent`.
- A saved page that makes the parser hang or use unbounded memory.
- Any path by which the package fetches a URL taken from a checked page.
