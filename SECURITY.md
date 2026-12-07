# Security policy

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub. Open this repository's **Security** tab and choose **Report a vulnerability**. Please don't open a public issue for a security problem, and never include tokens, applicant data or private customer exports in a report.

You can expect an acknowledgement within a few days. Fixes are best effort. You'll be credited in the advisory unless you ask otherwise.

## Supported versions

Only the latest tagged release and the latest commit on `main` are supported.

## Scope

In scope:

- A crafted CSV or result file that makes the helper scripts run code, write outside the chosen output directory, or produce a spreadsheet formula that runs when the output is opened.
- The helper storing or printing a token or other credential.
- `CHECKSUMS.sha256` not matching the files it lists.

Out of scope:

- The hosted Actor on Apify. Please use its Issues tab there.
- Someone with access to your computer reading files you created with the helper.
