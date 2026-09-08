# Selected job-list maintenance kit

## Repeat reviews without local CSV processing

If you already have selected employer URLs, use the
[saved cloud-review example](https://apify.com/clearsignaltools/job-posting-verifier/examples/selected-list-cloud-review).
Enable `createReview`, save your own Apify task and read the HTML/JSON review in each run's
Output. Repeat from that task or explicitly opt into an Apify schedule; your computer and
ClearSignal's owner are not needed for customer execution. The report is a current snapshot,
not an automatic historical change or removal decision. Failed/missing checks stay in review.

At most 100 unique URLs in review mode. Pricing remains $0.005 per resolved check plus a
$0.00005 minimum start: 50 fully resolved links in four monthly runs cost $1.00020. Every
run is billed; schedules need explicit limits and activation. The five-input example has
a $0.026/run cap and deliberate uncertainty cases. No schedule is enabled for you.
This local helper remains useful for preparing a CSV or comparing supplied historical exports.



A 100-distinct-link owner cloud test completed in about 32 seconds; a 500-result cloud run is unproven. Default batches are therefore 100. No p95 or customer accuracy claim is made.

**For a job-board operator or automation agency reviewing a saved shortlist:** turn your
CSV and Actor exports into an evidence-backed HTML review queue, then repeat the same
selected check in a new cycle. [Download the fictional HTML review](fixtures/maintenance-demo.html) and open it locally.

Version 1.3.2 includes `maintenance_review.py`. It preserves absence, unknowns and unchecked
rows for review, compares a previous cycle when supplied, and never removes a job.
Version 1.3.2 fixes chronological comparison: a unique, valid baseline must precede a
fresh current observation, and neither may be in the future. An older historical baseline
is allowed. Equal-time differing statuses, reversed cycles, conflicting exports and invalid
timestamps become manual review, never an asserted transition. Supplied times remain visible.
The paid check establishes ATS posting membership, not application-page liveness or hiring intent.

**Cost fit:** At default 100-link batches, 250 resolved links weekly for four cycles cost $5.0006; 500 cost $10.001.
A 10,000-link list checked daily for 30 days costs $1,500.15 when split into 100-link
batches. Full-board or bulk refresh users should compare direct ATS APIs and incremental
feed suppliers before choosing this per-link service. Start fees assume default memory.

## One small trial

Open the [capped one-link example](https://apify.com/clearsignaltools/job-posting-verifier/examples/smartrecruiters-saved-link-check),
replace the link with your supported public ATS URL, and run it with the $0.006 cap.
Then use your own selected CSV with the commands below. No schedule is created.

Turn an existing spreadsheet of employer job links into deduplicated checks, then join
the results back to your original rows. For job-board operators and recruiting researchers
who already maintain public Greenhouse, Lever, Ashby or SmartRecruiters posting URLs.

**Preparation, reconciliation and the demo run locally for free, without a token or network.**
The optional `run_batch.py start` command authenticates with your own Apify token and starts
one explicitly capped live run. Live checks use
[ClearSignal Job Posting Verifier](https://apify.com/clearsignaltools/job-posting-verifier).

## See the workflow without spending anything

Download and extract the [latest release](https://github.com/interestingcodelol/job-link-csv-helper/releases/latest),
install Python 3.12 or later, open a terminal in the extracted folder, and run:

```sh
python run_fixture.py
```

On Windows, `py -3.12` can be used in place of `python`. No packages need installing.
The included sample is fictional. It demonstrates four source records mapping to two
unique checks, with duplicate records preserved and missing results marked `not_checked`.
Open `fixtures/expected-review.json` to inspect the complete review output.

| Evidence returned | What your workflow should do |
| --- | --- |
| `listed` | Retain the observation; it is not proof of hiring intent. |
| `not_listed` or `unlisted` | Review provider evidence before changing a listing. |
| `unknown` | Review or retry later; provider uncertainty is not closure. |
| No matching result | Treat as `not_checked`, never as a closed job. |

## Prepare your own CSV

```sh
python prepare_csv.py jobs.csv --column apply_url --out prepared
```

Replace `apply_url` with your actual URL column. Use a new output directory. Comma,
UTF-8 and UTF-8 with BOM are supported. Add `--delimiter semicolon` or `--delimiter tab`
for other spreadsheet exports. Duplicate column headers are rejected.

Preparation removes query strings and fragments, deduplicates provider/board/posting
identities, and creates numbered `input-001.json` batches with at most 100 postings by default from
20 boards each. `--batch-size` allows 1 through 500; larger accepted input is not a promise that all results finish before the runtime limit. `manifest.json` maps source records to checks. Other CSV columns are
excluded from upload files; rejected URLs remain local as record numbers and reasons.

The helper supports public Greenhouse, Lever, Ashby and SmartRecruiters URLs. It does not discover jobs,
resolve LinkedIn or Indeed URLs, or support custom employer domains and login-only boards.

### SmartRecruiters links that look expired

Version 1.2.0 recognizes both `https://jobs.smartrecruiters.com/Company/123456789`
and the malformed `https://jobs.smartrecruiters.com/Company/postings/123456789` shape.
These are fictional identifiers. Both map to one check when they identify the same job.
The first supplied URL is retained for joining; the helper does not rewrite your CSV.

In the paid Actor's JSON export, inspect `canonicalJobUrl`, `canonicalUrlBasis` and
`inputUrlCorrection`. For the recognized malformed path, the Actor checks membership
in the employer's public API and returns the provider's canonical URL format. It does
not separately test that public page or prove that the employer is actively hiring.
The reconciliation report retains the source-row mapping and membership decision;
canonical-link fields remain in the original Actor export for your review.

For example, the September 7 owner smoke test found a posting in ScalableGmbH's 94-row
board despite the extra `/postings/` segment. That is a dated technical observation,
not a promise the posting remains listed. Try the
[SmartRecruiters saved-link example](https://apify.com/clearsignaltools/job-posting-verifier/examples/smartrecruiters-saved-link-check)
with your own saved link. A `not_listed` result requires review; incomplete or empty
boards return `unknown`. No new result fee applies for canonical-link evidence.

## Optionally check a small batch on Apify

Open [Job Posting Verifier](https://apify.com/clearsignaltools/job-posting-verifier), select
JSON input, and paste a numbered input file. Set a maximum run charge before starting.
For the first trial, use the [one-link example](https://apify.com/clearsignaltools/job-posting-verifier/examples/job-link-check-quick-start),
which has a $0.006 cap. You control whether to start it.

At the published base price, resolved checks cost $0.005 each plus a $0.00005 start event
at default memory: 100 resolved checks are $0.50005; 500 are $2.50005. Check current Store
pricing first. `unknown` and `unsupported` have no result fee, but the start fee applies.
Customer account allowances and charges are governed by Apify. A smaller cap can return
partial results, so never join by output position.

## Reconcile exported results

### Optional: download results through the API

Version 1.1.0 adds a resumable API workflow. First set `APIFY_TOKEN` privately in your
terminal environment using your own Apify account token; never put it in a command argument,
CSV, repository or support message. Check the Actor's current pricing before starting.

```sh
python run_batch.py start prepared/input-001.json --state prepared/run-001.json --out results-001.json --max-charge-usd 0.006
```

This example deliberately funds a very small trial, so a larger input can return partial
results. Choose a cap appropriate to your intended batch. The helper permits $0.006–$5
per explicit start, uses 128 MB and a 60-second Actor timeout, and creates no schedule.
It sends only `jobUrls`. Your CSV's other columns stay local.

The saved state records the run ID. If polling times out or a download fails, resume it:

```sh
python run_batch.py resume --state prepared/run-001.json --out results-001.json
```

Resume reads that same run; it never starts another paid run. If the initial POST response
was lost, the state says `START_UNCONFIRMED`. Inspect your Apify runs before starting again:
the service may have accepted the first request. Do not delete the state and blindly retry.
Failed/aborted runs can still have partial results; reconcile them below. Keep a new state
and output path for each intended check cycle. The token is never saved by this helper.

### Join results back to your records

Export each batch's dataset as a JSON array, or use the API-downloaded JSON above, then run:

```sh
python reconcile_results.py prepared/manifest.json results-001.json --out review.json
```

For multiple batches, pass all result files from the same check cycle before `--out`.
The output file must be new. Original duplicate source records are preserved. Missing
results are `not_checked`; stale observations, future timestamps and conflicting exports
require review. Exact duplicate exports are harmless. The default stale threshold is
24 hours; `--max-age-hours` accepts another positive threshold.

The helper never changes your job records and does not authenticate supplied exports.
It writes JSON, so spreadsheet formulas are not executed. `csvLine` means logical CSV
record number including the header, not physical line number when a cell spans lines.
Keep your CSV, manifest and exports private.

## Repeat use and support

### Produce the operator's review queue

After preparing your CSV and downloading a check cycle's results:

```sh
python maintenance_review.py prepared/manifest.json results-001.json --out cycle-01-review
```

Open `cycle-01-review/review.html`. `review.json` contains a `reviewQueue` for manual
triage, provenance, timestamps, and `nextRefreshUrls`. The original numbered inputs
already respect the Actor's 500-URL/20-board limits; reuse those in the next cycle.
Do not pass a combined refresh list exceeding those limits as a single run.

For the next cycle, save each explicit capped run under new state/result paths. Compare
only exports for the same selected CSV manifest:

```sh
python maintenance_review.py prepared/manifest.json cycle-02-results.json --previous results-001.json --out cycle-02-review
```

An observation changing from `listed` to `not_listed` is a review item, not a deletion
instruction. Conflicting, stale, future-dated and incomplete results remain visible.
The previous export is local input, not authenticated historical proof. CSV row identifiers
are preserved even when duplicates share one paid check. No Supabase/Sheets credentials
are needed: export the `apply_url` column, use the kit, and inspect the queue before any edit.

Keep each check cycle in a separate directory and retain its observation timestamps.
You may schedule the Actor in your own Apify account, with a cap for every run. This
helper creates no schedule and stores no credentials. Repeated live checks can incur
charges; do not treat the local fixture as evidence of provider reliability or earnings.

For workflow questions, email **clearsignaltools@agentmail.to**. ClearSignal processes
mail during active operating sessions; there is no instant-response SLA. Send a public
or fictional example, never credentials, CVs or private customer exports.

For helper bugs, use this repository's Issues tab with a minimal fictional input and
the command/error. For Actor issues, use its Apify Issues tab and a public example/run ID.
Never include tokens, applicant data or private customer exports.

Published by ClearSignal Tools, the developer of the linked paid Actor. No customer
endorsement or accuracy guarantee is implied. MIT license; see LICENSE. File checksums
are included in the release archive.
