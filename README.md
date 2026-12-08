# AI Layer 06 · Flood Watch Analyst
**An agentic, read-only evidence workflow for an English flood duty analyst.** It picks the next evidence tool based on the prior results, writes a structured briefing, and records previously observed warning versions in SQLite. No alert dispatch, control inputs, recipient lookup or open-ended network capability. This is a deterministic policy agent, not an LLM.

## A real reviewed case
The included [observed API capture](docs/capture.json), assembled from the two successful official endpoint responses on 8 December 2026 at approximately 00:27 UTC, contains one active severity-3 notice and one withdrawn notice (4). The agent preserved the active official source and flagged its timezone-unspecified source timestamp for analyst review. It retained two context measurements from station 1029TH at 23:45 UTC. These readings are not geographically matched to the warning area and do not validate it. No external actions occurred. Data: [Environment Agency flood-monitoring real-time API](https://environment.data.gov.uk/flood-monitoring/doc/reference), [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Contains Environment Agency information © Environment Agency and/or database right.

## Run it
Python 3.10+; standard library only.

```bash
python -m unittest -v
python agent.py --state :memory: --replay docs/capture.json
python agent.py --state floodwatch.sqlite
```

Open [docs/index.html](docs/index.html) locally to step through the recorded real cycle. The demo stores no personal data and does not call the live API. To create another recorded capture, pass `--record /path/to/new-capture.json`; it refuses overwrites. To rebuild this demo from a reviewed replay, write its output to `docs/report.json`, then run `python render.py`. Do not use a shared state database for test replay.

## Decision limits and verification
1. Read the official warning feed. Treat active severities 1–3 separately from withdrawn notices; inability to fetch is “unknown,” not zero.
2. Read latest river levels from one allowlisted representative station. Require an explicitly timezone-qualified reading timestamp within six hours, a finite numeric level and an official measure identifier. Never predict flood severity from these levels.
3. Only when no suitable recent readings exist, look up station metadata as an availability diagnostic. Maximum three feeds, one call per tool, 15-second socket timeout, 2 MB response cap per feed, no redirects. The timeout is not a strict end-to-end wall-clock deadline.
4. Produce a review-only briefing and mark duplicate sources by identifier/severity/version. SQLite is intentionally local and not a production coordination store. Source text such as warning message bodies is neither executed, sent externally, nor rendered.
5. Five scenario tests cover real workflow contracts using fabricated test rows only: empty and recent, active and deduplication including untrusted text, unavailable feed, stale metadata fallback, and malformed values or identifiers. They demonstrate branch behaviour, not detection accuracy. CI also compares the full real replay output byte-for-byte. The official feeds were fetched directly for the included capture; intermittent API access can produce a legitimate degraded draft.

For current conditions, use the official [GOV.UK flooding service](https://www.gov.uk/check-flooding), not this demonstration.
