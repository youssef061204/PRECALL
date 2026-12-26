# PRECALL

**Describe what your car is doing. See how many owners report the same thing, what the carmaker told its dealers, and whether a free repair exists.**

![The home page asks "What is your car doing?" beside a panel of lights, one per owner's report](docs/img/home.png)

The US government publishes every car complaint, recall and dealer bulletin. Almost nobody can find anything in it. PRECALL searches 1.6 million owners' reports by meaning, on your own device, and gives you a two-page file to print for the dealer.

Try "losing coolant, no leak on the ground, white smoke" on a 2017 Ford Escape. 1,768 owners report the same kind of fault. Ford wrote to its dealers about it and ran a repair program, 21N12. No recall covers it.

## What is inside

| | |
|---|---|
| **Search that runs in the browser** | A 22 MB language model turns your words into a vector on your device. Nothing you type is sent anywhere. |
| **A page for 7,056 cars** | Faults grouped from owners' own words, mileage, timeline, bulletins, recalls and other cars that share the part. |
| **A public forecast record** | Fifty faults to watch, frozen every week in a hash-chained log and scored a year later. |
| **Rewind** | 1.2 million reports as points of light, replayed from 2000 to today. |

## How well it works

Every figure comes from a file in [`evidence/`](evidence), with the command that made it.

| Part | Result | Compared with | Target |
|---|---|---|---|
| Matching a question to reports (nDCG@10) | **87.9** | keyword search 77.5, same model untrained 83.7, teacher 26 times larger 85.8 | 5 points over the untrained model: **missed**, 4.1 |
| Grouping reports by fault (B-cubed F1, car kept aside) | **82.0** | NHTSA's own part codes 62.2 | 80: met |
| Spotting free repairs in bulletins (precision) | **93%** | | 90%: met |
| Forecasting government action (top 50, 2023–2025) | **9.0%** | random list 3.2% | 30%: **missed** |

**The forecasting model lost.** A trained model with 40 signals did no better than one simple rule on 2013–2022, and worse on 2023–2025. So the site publishes the rule, shows no probabilities, and [says so](docs/DECISIONS.md).

The labels behind the first three rows were made by an AI model working blind. A person has not checked them yet.

## How it works

```
NHTSA files → checked tables → text encoder → cases + shared-parts graph → weekly forecast → static site
(17 zips)     (dbt, DuckDB)    (PyTorch, ONNX)  (order-respecting clustering)  (hash-chained)    (Astro, WebGL2)
```

- **Data.** Column contracts stop the run if NHTSA changes a file, and personal details are removed before anything is published. 27 table checks run on every build.
- **Encoder.** 23 million parameters, trained from a larger model on complaints about the same car. The browser and Python give the same vectors.
- **No server.** The site is static files. A scheduled job rebuilds it, and it costs nothing to run.

[Explained in plain English](docs/EXPLAIN.md) · [Decisions](docs/DECISIONS.md) · [Model card](docs/MODEL_CARD.md) · [Data card](docs/DATA_CARD.md)

## Run it

Needs [uv](https://docs.astral.sh/uv/), Node 24 and about 6 GB of disk.

```bash
uv sync
uv run precall ingest                                       # download and check NHTSA's files
uv run precall build                                        # build and test the tables
uv run --group train python train/embed.py --weights encoder   # once; about 15 minutes on a laptop GPU
uv run precall site                                         # cases, names, forecast, site files
cd web && pnpm install --frozen-lockfile && pnpm build && node tests/serve.mjs   # http://localhost:4321
```

`uv run precall check` runs the tests. `uv run precall verify` checks that no published forecast was changed. The trained weights are in the repository's `state` release.

## Limits

Owners' reports are not proof of a defect, and PRECALL cannot say whether your car has one or is safe to drive. Popular cars collect more reports, and there are no sales figures here to correct for that. For recalls on your exact car, [check your VIN with NHTSA](https://www.nhtsa.gov/recalls).

Not affiliated with NHTSA or any carmaker. Code is under the MIT licence. NHTSA's data is in the public domain.
