# Small Business Loan Risk

The Small Business Administration (SBA) guarantees loans for small businesses that have trouble getting one from a bank, which means it covers part of the lender's loss if the borrower defaults. I used federal data on 1.64 million of these loans to see which ones default, and whether a model could predict it before the loan is made.

In this project, a loan defaulted if the lender gave up on collecting the rest of it within 5 years of approval. The SBA calls this a charge off.

**[Try the dashboard here!](https://wliu33.github.io/small-business-loan-risk/)** You can compare years, change what a lender earns, and enter the details of a loan to see its predicted risk.

![Share of loans that defaulted by year](docs/preview.png)

## What I found

- **Default rates depend on the year.** 27.6% of loans approved in 2007 defaulted within 5 years, compared to 3.1% of loans approved in 2013.
- **Smaller loans are riskier.** Loans under $25k have about 1.5 times the odds of defaulting compared to loans between $150k and $350k, while loans over $1M have about a quarter of the odds.
- **Risk also depends on the industry.** Compared to professional services, trucking has about 1.7 times the odds of defaulting and health care has about 0.7 times.
- **The model can tell risky loans from safe ones.** I used it to rank loans that weren't in its training data. 9.0% of the riskiest tenth defaulted, compared to 0.6% of the safest tenth.
- **Reviewing a small share of the money would catch many of the defaults.** If a repaid loan earns the lender 4% over its life, the model flags 20% of loans. These are only 2.9% of the money lent, but they include 41% of the loans that defaulted.

The 4% is an assumption, because the data doesn't include what lenders earn. It can be changed on the dashboard.

## Why loan length isn't in the model

I left out loan length because of data leakage, which is when a model learns from information that wouldn't be available at the time of the prediction. The AUC (1 is perfect, 0.5 is random guessing) is 0.68 to 0.76 without loan length and 0.90 to 0.93 with it.

| Length of loan | Loans (2010 to 2021) | Defaulted |
|---|---|---|
| Whole years, such as 84 months | 452,306 | 0.4% |
| Anything else, such as 62 months | 108,276 | 17.4% |

85% of defaulted loans have a length that isn't a whole number of years. For loans that were approved but not paid out yet, it's only 5%. This suggests that the length is updated after a borrower has trouble paying, so a lender wouldn't have that information when deciding on a loan.

I left out the bank's name for a similar reason, because the data lists the bank that currently has the loan, not the one that approved it. I also trained only on loans from 2010 on. Before that, the collateral column has a similar problem and most of the interest rates are missing.

## How I tested the model

It takes 5 years to know whether a loan defaulted, so the model should only learn from loans that are old enough to have a result. For example, to predict loans from 2021, I trained it on loans approved through 2015, because the 5-year results for later loans wouldn't be available yet. I repeated this for each year from 2016 to 2021:

| Year | Loans tested | AUC | Predicted | Actual |
|---|---|---|---|---|
| 2016 | 56,786 | 0.68 | 3.8% | 3.9% |
| 2017 | 56,078 | 0.69 | 3.5% | 4.3% |
| 2018 | 54,193 | 0.69 | 3.4% | 4.7% |
| 2019 | 45,668 | 0.69 | 3.2% | 3.9% |
| 2020 | 36,461 | 0.73 | 2.9% | 2.6% |
| 2021 | 45,172 | 0.76 | 3.0% | 2.6% |

The model is a logistic regression. I also tried gradient boosted trees, but the AUC was within 0.02 in either direction, so I kept the model that's easier to explain.

## Improving the pipeline

The raw files are 762 MB, which is slow to process. `slow_version.py` is a baseline that uses only pandas, and the final pipeline uses DuckDB and Parquet. `benchmark.py` times both versions and checks that they give the same results:

| | pandas | DuckDB | |
|---|---|---|---|
| Full build | 14.8 s | 3.7 s | 4x faster |
| Rerun with the same files | 14.8 s | 0.4 s | 35x faster |
| Memory | 3.0 GB | 1.3 GB | 55% less |
| Storage | 762 MB | 17 MB | 98% less |

These are the medians of 5 runs on a Linux machine with 2 cores. Most of the improvement comes from reading only the 21 columns I need out of 42, and from skipping the build when the files haven't changed.

Each build also checks the data. Loans with impossible values, such as being paid off before they were approved, are removed and saved separately. This is 52 loans out of 1,639,728. For larger problems, such as a missing column or an unknown loan status, the build stops and keeps the previous table.

## How to run it

1. Install the packages with `pip install -r requirements.txt`
2. Download the three 7(a) files from 2000 on from the [SBA](https://data.sba.gov/dataset/7a-504-foia) and put them in `data/raw/`. I used the September 30, 2026 version.
3. Run `python main.py all`

```bash
python main.py build     # clean the data
python main.py model     # test the model and update the dashboard
python benchmark.py      # compare the two versions
pytest                   # run the tests (pip install -r requirements-dev.txt first)
```

The tests use a small made-up dataset, so they don't need the download. All of the results are saved in `results/`.

## Limitations

- The data only includes loans that were approved, so the results don't apply to applications that were rejected.
- The odds show patterns, not causes. For example, franchises have higher odds of defaulting, but this doesn't mean that being a franchise causes it.
- Some loans from 2020 and 2021 received extra support during COVID, which probably lowered their default rates.
- I only count defaults in the first 5 years, and some loans default later than that.
- Most of the loans the model flags didn't default, and most of them are small. The model should be used to decide which loans to review, not which ones to reject.
- Years are SBA fiscal years, so 2007 means October 2006 to September 2007.

This is a student project and shouldn't be used for real lending decisions.
