# What the research found so far

<img src="img/forward.png" alt="Return of the paper autopilots since 15 October 2026 against BTC" width="100%">

The paper autopilots have been running since 15 October 2026. Bitcoin lost 44 % in that time. The main autopilot is about flat at +0.3 %, because its rules kept it in cash for most of that time. Two experiments that bet on some coins rising and others falling are up 28 % and 21 % since 21 October. Two months is far too short to call that skill, and both failed our strictest test.

<img src="img/research_funnel.png" alt="Trials counted over time and the verdict of every study" width="100%">

The lab has written up 258 studies so far. 128 failed and 2 were stopped before they ran. 16 passed the test they set themselves but are not confirmed yet, 25 are still being judged on paper, and the other 87 are measurements and tools.

<img src="img/scoreboard.png" alt="Out-of-sample Sharpe of the tested strategies against BTC and the noise bar" width="100%">

Why so strict? Try thousands of ideas and some will look brilliant by luck alone. The dashed line is what the best of 7,661 random strategies would score: a Sharpe of about 3.33 (return per unit of risk). Our best books land between about 1 and 1.3, holding Bitcoin 0.74. The thin lines show how far two books move with the fill time and when their model is trained again on practically the same data; one jumps between 1.3 and 1.9. A number like that proves nothing, and that is why they stay on practice money.

<img src="img/by_year.png" alt="Sharpe per year for five books that still run" width="100%">

Every study is written down before its first run and tested on data it has not seen, after costs. All verdicts are in [`research/lab/README.md`](../research/lab/README.md), and [`scripts/readme_charts.py`](../scripts/readme_charts.py) draws these charts and names the source of every number.
