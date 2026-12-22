"""
screener_description.py 

This file has two modes that you adjust using main()'s backtesting_mode variable 

"Backtest mode" tests the historical success rate of the trading strategy by 
  identifying historical opportunities and watching the performance of that 
  stock over the following 6 months. We give each opportunity 6 months to 
  prove itself, so we do not look at any opportunities within the last 6 months 
  of the simulation. 
  For each opportunity, it records:
  - Time to hit a 10% return (or None)
  - Time to hit a 15% return (or None)
  - Time to hit a 20% return (or None)
  - Highest return at any point between purchase and the end of the 6 month window
  - Lowest return it reached between purchase and the end of the 6 month window
  - If it never even hit 10%, what is the final return percent? 
  At the end, there are summaries. 
  For each stock, it calculates and prints: 
  - Total opportunities 
  - The percent of opportunities that achieve a 10, 15, or 20 percent return 
  - The AVERAGE time it took SUCCEEDERS to reach a 10, 15, or 20 percent return
  For the whole portfolio, it calculates and prints: 
  - By return target (10, 15, 20), print what percent of stocks hit that return 
    target, an ascending list of the length it took to hit the target, and the 
    average calendar days it took for a opportunity to hit that target. 
  - For stocks that didn't ever hit 10%, print every end-of-6mo return (descending)

"Future mode" identifies half-formed opportunities so you can act in the future. It
  figures out which stocks are currently in a slump, and for each stock in a slump, 
  it tells you when its 30-day mark is, so you can check up on it. 
The code uses closing prices, so price still has to close below the SMA on the 
  opportunity date (the 30th day) to trigger the signal. If you purchase early 
  in the day on the opportunity date, just know that there have really only been 
  29 consecutive closes below the SMA up to that point. If you wait until like 3:30 
  or 3:50 on the opportunity day and are sure that it's going to close below the 
  SMA again, that is the 30th “close” and you should buy right then. It's set up 
  that way because pushing the opportunity date to the next morning just adds 
  after-hours risk, and if the opportunity date were a Friday, it adds even more time. 

**** SCRIPT-SPECIFIC DETAILS
I use ticker strings instead of actual lists because it's easier to write a new 
  list inside the file as a string, not as a list of strings. 
In backtest mode, an opportunity with under 90 days of follow-up is excluded  
  from the success-rate calculation, rather than being counted as a failure. 
The opportunities.csv file is a hardcoded file path that it rewritten each time 
  the program runs, so if you want to save its contents after a run, make a copy
  of it and move it into a folder named after the date of the final finished 
  candle it used. If you download the data in the middle of a trading day, the 
  code excludes today's candle, so use the date of the previous trading day. 
"""