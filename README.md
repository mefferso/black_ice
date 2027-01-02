# Black Ice v4

Experimental road icing guidance for the NWS New Orleans/Baton Rouge (WFO LIX) area. Black Ice estimates bridge and ground-coupled pavement temperature, liquid film, snow water equivalent and glaze at 30 representative points. The glaze-ice index is an uncalibrated 0–100 research index of precipitation-derived ice. Frost, dew and freezing-fog vapor accumulation are excluded; rain, freezing rain/drizzle and snowmelt/refreezing remain in scope. A separate indicator identifies modeled snow and unassessed snow-related hazards. Use established NWS and transportation agency products for operational decisions.

## Run locally

Python 3.12 and Node.js 22 are used in CI. The test suite uses standard libraries.

```sh
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m blackice.forecast runtime
cp runtime/forecast.json site/forecast.json
python -m http.server 3000 --directory site
```

Open `http://localhost:3000/`. The static site and machine-readable `forecast.json` can be served from any base path. A failed update leaves the previous file available, with a stale status once a newly issued forecast is older than seven hours and an expired status after the forecast period. A stale load opens the current interval while valid. The app checks for a newer cycle every five minutes. The default regional 24-hour outlook distinguishes modeled icing signals, unknown conditions, snow concerns and independently available minimum estimated pavement temperatures. The regional timing matrix and location charts retain hourly Central Time endpoints; interstate and bridge references are geographic context only.

## GitHub Actions and Pages

The [forecast workflow](.github/workflows/forecast.yml) tests pull requests, and runs live acquisition on pushes to the development branch and at 00:23, 06:23, 12:23 and 18:23 UTC once installed on the default branch (six-hour issue cadence; hourly forecast samples remain unchanged). A branch run produces a downloadable `github-pages` artifact for review. The deployment job runs only on `main` and requires the repository's Pages source to be set to **GitHub Actions**. A successful publication is an atomic Pages deployment. A failed acquisition or coverage gate fails the run and retains the last deployment. The local process likewise validates before replacing `runtime/forecast.json`. The existing lightweight GitHub watchdog checks at :53 hourly but requests a recovery only for a missing/invalid publication or one at least eight hours old, subject to in-flight and 45-minute cooldown guards. Exact delivery is not guaranteed. Legacy publications retain their own stale threshold.

The original Apps Script files are in [legacy](legacy). They are executable fixtures for the legacy regression tests. The Google Sheet is independent of this application.

- [Scientific method and publication schema](docs/method.md)
- [Data inventory](docs/data-sources.md)
- [Scientific QA remediation and January 2025 comparison](docs/qa-remediation.md)
- [Pavement observation feasibility](docs/pavement-observations.md)
- [Experimental forcing feasibility](docs/forcing-uncertainty-feasibility.md) (research only)
- [Transportation inventory and reference layers](research/transportation/README.md)
- [Initial v4 validation record](docs/validation.md)

## Development and project continuity

- [Development roadmap and phase tracker index](ROADMAP.md) — start here for current priorities.
- [Developer instructions](AGENTS.md)
- [Independent retrospective audit](docs/retrospective-audit.md)
- [Validation protocol](docs/validation-protocol.md) (proposed, not yet executed)
- [Decision log](docs/decisions.md) · [Current handoff](docs/handoff.md) · [Changelog](CHANGELOG.md)
