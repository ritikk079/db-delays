# Will you make your connection? Reliability at 100 large German stations

**[Watch the launch video](https://ritikk079.github.io/assets/video/db.mp4)**

I built an interactive page ([`index.html`](index.html)) from 16.4 million planned train arrivals, November 2025 to October 2026.

**[Open the live page](https://ritikk079.github.io/db-delays/)**

It asks when and where arrivals are least reliable, and how risky a short transfer is.

![Overview](images/01_top.png)

## What these numbers mean in practice

The table covers ICE arrivals at Köln Hbf, as a share of planned arrivals. Cancellations of 5 to 7% come on top.

| Time of day | Late by 8+ min | Late by 15+ min | Late by 30+ min |
|---|---|---|---|
| Morning (05-10) | 38% | 23% | 10% |
| Midday (10-15) | 50% | 33% | 15% |
| Afternoon (15-20) | 54% | 38% | 20% |
| All day | 52% | 36% | 19% |

### For a traveller

- Do not count on an 8-minute transfer after this train, because about half of arrivals use it up.
- If arriving on time matters, travel in the morning, and check which connection comes next if you miss yours.
- Over the whole day, about one arrival in five used up even 30 minutes.

### For a planner

These are ideas to test. This data does not prove them.

- Long-distance lateness rises from 24.9% at stop 2 to 57.7% at stop 10, so check where along routes recovery time would help most.
- Rank stations within one train category and use the margins, so that effort does not go into differences that may be chance.

## Findings

| Finding | Number |
|---|---|
| Arrivals 6+ minutes late | 23.5% |
| Long distance / regional / S-Bahn | 48.8% / 25.8% / 12.8% |
| Planned arrivals cancelled | 4.5% |
| Long distance, late share at stop 2 / stop 10 of the journey | 24.9% / 57.7% |
| ICE at Köln Hbf, 8+ minutes late | 52% of planned arrivals |
| Long distance in April / July 2026 | 40.9% / 54.5% |

![Departure board](images/02_board.png)

![Delay clock](images/03_clock.png)

![Transfer checker](images/04_transfer.png)

## Check against Deutsche Bahn's published figures

On-time share (under 6 minutes late) for ICE, IC, EC and ECE, and for all other trains. Official values were read on 2 December 2026 from [Deutsche Bahn's punctuality page](https://www.deutschebahn.com/de/konzern/konzernprofil/zahlen_fakten/puenktlichkeitswerte-6878476).

| Comparison with the official monthly value | Average gap | Correlation over 12 months |
|---|---|---|
| Long distance, all stations in the archive | 3.4 points lower | 0.99 |
| Long distance, the 100 large stations | 5.5 points lower | 0.99 |
| Other trains, all stations (official: DB Nahverkehr incl. S-Bahn) | 3.2 points lower | 0.97 |
| Other trains, the 100 large stations | 7.8 points lower | 0.95 |

![Comparison](images/05_official.png)

Choosing large stations accounts for about 2.1 points of the gap for long distance and 4.6 for other trains (the difference between each pair of rows above). Coverage differs too. DB counts its own passenger trains at all intermediate and final stops, while this data counts arrivals found in a public archive, and the comparison for other trains here also contains other operators.

I cannot explain the remaining gap of about 3 points. The last time recorded in the archive may differ from DB's final measurement, or cancelled, extra and replacement stops may be handled differently. I did not test either.

## Why was July worse than April for long distance?

| Measure | April 2026 | July 2026 |
|---|---|---|
| Late 6+ minutes | 40.9% | 54.5% |
| Late 60+ minutes | 3.3% | 6.5% |
| Cancelled | 3.6% | 6.3% |
| Days with 55% or more late | 0 of 30 | 14 of 31 |

The rise was widespread: 64 of 67 stations with at least 200 arrivals in April got worse, and so did early stops (23.4% to 34.7%) and later ones (8th onwards, 50.9% to 65.2%). A different station mix does not explain it, since July would still be 54.0% with April's mix. Long distance was hit hardest. Regional trains went from 22.8% to 27.2% and S-Bahn from 11.2% to 12.5%.

Heat days explain only part of it, because July is still 52.8% late without 1-3 and 28-31 July. According to [press reports of DB's July statement](https://www.tagesspiegel.de/wirtschaft/quote-bleibt-gering-im-juli-war-erneut-fast-jeder-zweite-fernzug-der-deutschen-bahn-unpunktlich-15911935.html), DB pointed to more infrastructure faults, a high volume of construction work and heat waves in late June and late July. This data has no information on faults, construction or temperature, so it cannot say how much each contributed.

## The page

The page has a departure board that ranks stations, a delay clock by weekday and hour, charts of lateness by stop number and by month, a transfer checker, a prediction check and a comparison with DB's figures.

## Prediction

The model predicts whether an arrival will be 6+ minutes late, using only what is known a day ahead. I tested it on September and October 2026.

| Method | Brier (lower is better) | AUC |
|---|---|---|
| Always the average | 0.182 | 0.500 |
| Past late rate of the same station, train type and hour | 0.152 | 0.764 |
| Gradient boosting | 0.146 | 0.785 |

The model is only modestly better than the baseline (3.8% lower Brier score), and it tends to predict slightly too much risk.

## Pipeline

| File | What it does |
|---|---|
| `download.py` | Downloads 12 monthly files, about 4.3 GB |
| `prepare.py` | Picks 100 stations present in all months, ranked by long-distance and regional arrivals; writes `data_quality.md` |
| `analyse.py` | Removes buses and missing hours, aggregates into `results/`, lists the holes in `gaps.csv` |
| `compare.py` | Compares monthly on-time shares with `reference/db_official.csv` |
| `july.py` | Breaks down July against April |
| `model.py` | Time-ordered training and testing |
| `build_page.py` | Builds `index.html` from `page_template.html` |
| `screenshots.py` | Saves the pictures in `images/` using Microsoft Edge |
| `tests.py` | 7 tests, including a pandas recalculation of two transfer groups from the downloaded files |

## How to run

```bash
pip install -r requirements.txt
python download.py
python prepare.py
python analyse.py
python compare.py
python july.py
python model.py
python build_page.py
python tests.py
python screenshots.py
```

## Limits

- "Late" is 6 or more minutes after planned arrival, among arrivals that ran. It is not Deutsche Bahn's official punctuality figure.
- The actual time is the last value recorded in the archive, which may differ from what really happened.
- 100 stations only. Rail replacement buses are excluded.
- 171 hours the archive largely missed (9,518 arrivals) are removed. An hour counts as missing below 10% of its usual volume.
- The transfer checker ignores walking time and delays of the connecting train.
- The board hides station groups under 3,000 arrivals and the transfer checker hides groups under 1,000.
- Board margins (95%) treat whole days as independent. Neighbouring days are often alike, so real uncertainty may be somewhat larger.

## Data and license

Source: Deutsche Bahn, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via [piebro/deutsche-bahn-data](https://huggingface.co/datasets/piebro/deutsche-bahn-data). Filtered and aggregated here. Independent study, not affiliated with Deutsche Bahn.
