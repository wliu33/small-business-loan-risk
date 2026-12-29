# Small Business Loan Risk

When a small business can't get a regular bank loan, the Small Business Administration (SBA) can step in and cover part of it if things go wrong. I wanted to know which of those loans end up defaulting, and if you could tell before making the loan.

Here, a loan "defaulted" if the lender gave up on collecting the rest of it (the SBA calls this a charge off) within 5 years of approving it.

**[Try the dashboard here!](https://wliu33.github.io/small-business-loan-risk/)** You can pick a year, move the slider, and make up your own loan to see what the model thinks.

![Share of loans that defaulted by year](docs/preview.png)

## What I found

- **Timing matters a lot.** 27.6% of loans approved in 2007 defaulted within 5 years. For 2013, it was 3.1%.
- **Smaller loans are riskier.** Loans under $25k have about 1.5 times the odds of defaulting compared to loans between $150k and $350k. Loans over $1M have about a quarter of the odds.
- **Industry matters too.** Trucking has about 1.7 times the odds of professional services, and health care has about 0.7 times.
- **The model can tell risky loans from safe ones.** I had it rank loans it had never seen. 9.0% of the riskiest tenth defaulted, compared to 0.6% of the safest tenth.
- **A few loans need a second look.** If a repaid loan earns the lender 4% over its life, the model flags 20% of loans. They're only 2.9% of the money, but they include 41% of the loans that defaulted.

That 4% is my guess, since the data doesn't say what lenders earn. The slider on the dashboard lets you change it.

## Why loan length isn't in the model

I left out loan length because of data leakage, which is when a model learns from information that wouldn't be available at the time of the prediction. With it, the AUC is 0.90 to 0.93. Without it, the AUC is 0.68 to 0.76.

| Length of loan | Loans (2010 to 2021) | Defaulted |
|---|---|---|
| Whole years, like 84 months | 452,306 | 0.4% |
| Anything else, like 62 months | 108,276 | 17.4% |

85% of defaulted loans have a length that isn't a whole number of years. For loans that were approved but not paid out yet, it's only 5%. This suggests that the length is updated after a borrower has trouble paying, so a lender wouldn't have that information when deciding on a loan.

I left out the bank's name for a similar reason (the data lists the bank that has the loan *now*). I also only trained on loans from 2010 on, because before that the collateral column has the same kind of problem and the interest rate is mostly missing.

## How I tested it

It takes 5 years to find out if a loan defaulted. So to score loans from 2021, the model only gets to learn from loans up to 2015, since that's all you would've known. I did that for every year from 2016 to 2021:

| Year | Loans tested | AUC | Predicted | Actual |
|---|---|---|---|---|
| 2016 | 56,786 | 0.68 | 3.8% | 3.9% |
| 2017 | 56,078 | 0.69 | 3.5% | 4.3% |
| 2018 | 54,193 | 0.69 | 3.4% | 4.7% |
| 2019 | 45,668 | 0.69 | 3.2% | 3.9% |
| 2020 | 36,461 | 0.73 | 2.9% | 2.6% |
| 2021 | 45,172 | 0.76 | 3.0% | 2.6% |

It's a logistic regression. I also tried gradient boosted trees, but they were within 0.02 either way, so I kept the one that's easier to explain.

## Making it faster

The raw files are 762 MB, which is slow to work with. `slow_version.py` does everything in plain pandas, like you would in a notebook, and the real pipeline uses DuckDB and Parquet. `benchmark.py` times both and checks that they give the same answers:

| | pandas | DuckDB | |
|---|---|---|---|
| Full build | 14.8 s | 3.7 s | 4x faster |
| Running it again with the same files | 14.8 s | 0.4 s | 35x faster |
| Memory | 3.0 GB | 1.3 GB | 55% less |
| Storage | 762 MB | 17 MB | 98% less |

(Middle of 5 runs on a Linux machine with 2 cores.) Most of it comes from only reading the 21 columns I need out of 42, and skipping the build if the files haven't changed.

Every build also checks the data. If a loan doesn't make sense, like being paid off before it was approved, it gets set aside. That's 52 loans out of 1,639,728. If something bigger is off, like a missing column or a loan status I haven't seen before, the build stops and the old table stays as it was.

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

The tests use a small made-up dataset, so you don't need the download for those. The numbers behind everything are in `results/`.

## Some things to keep in mind

- This only has loans that were approved. It can't say anything about the ones that got turned down.
- These are patterns, not causes. A franchise having higher odds doesn't mean being a franchise is what made it fail.
- Loans from 2020 and 2021 had extra help during COVID, which probably kept some of them from defaulting.
- I only count defaults in the first 5 years. Some loans fail later than that.
- Most of the loans it flags would've been paid back, and they're mostly tiny loans. It should be a reason to look closer, not to say no.
- Years are SBA fiscal years, so 2007 means October 2006 to September 2007.

Please don't use this to make real lending decisions!
