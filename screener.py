"""
screener.py 

Other files that are part of this:
- screener_description.py contains the description
- screener_ticker_string_functions.py contains ticker string functions 
"""

# My ticker string helpers 
import screener_ticker_string_functions as tsh  

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import matplotlib.pyplot as plt
import pandas as pd
import yfinance as yf
import exchange_calendars as xcals 
import csv
from pathlib import Path





############################################################################
##### SETTINGS 
############################################################################

### SELECT 
backtesting_mode = False 

### FOR BOTH MODES
interval = "1d" 
required_slump_length = 30

### FOR BACKTESTING MODE 
backtest_mode_period = "2y" 
return_targets = (0.10, 0.15, 0.20)
min_followup_days = 180  # How many calendar days of historical price data must be 
                         # available after an opportunity in order for that opportunity 
                         # to be included in the backtest's success-rate calculations.
show_plots = False  # One per stock
show_summary_for_this_ticker = False  # Summary section for this stock's opportunities 
show_full_details_about_each_opportunity = False  # Fully explain each opportunity 
show_the_future_opportunity = False  # Explain future opportunity 
show_per_stock_watchlist_summary = False  # Prints after the final stock 
show_summary_and_return_target_results = True  # Portfolio-wide analysis 

### FOR FUTURE MODE 
future_mode_file_ouput = True  # Write the output to a file instead of the terminal 
future_mode_period = "3mo"  # Mimimum because the first 20 trading days have no indicators 

### DERIVED (DON'T CHANGE)
return_target_pcts = [round(t * 100) for t in return_targets]
future_mode = not backtesting_mode
future_mode_terminal_ouput = not future_mode_file_ouput





############################################################################
##### WATCHLISTS 
############################################################################

### LOAD THE WATCHLISTS STORED IN CSV FILES 
sp500 = tsh.create_ticker_string_from_file("sp500.csv")  # Only 453 tickers. Also excludes brk.b because of formatting. 
dow30 = tsh.create_ticker_string_from_file("dow30.csv") 
custom = tsh.create_ticker_string_from_file("custom.csv") 
dividend_kings = tsh.create_ticker_string_from_file("dividend_kings.csv") 
dividend_aristocrats = tsh.create_ticker_string_from_file("dividend_aristocrats.csv") 

### HOW I CAN QUICKLY CREATE SOME OTHER CSV STRINGS  
non_csv_list_1 = "WM, HOOD, CRCL, NVDA, PEP, KO, KMB, CVX, MCD, CMG" 
non_csv_list_2 = "WM, HOOD, CRCL, NVDA, PEP, KO, KMB, CVX, MCD, CMG" 

### CREATE COMBINATIONS IF DESIRED
combinationMain = tsh.combine_ticker_strings(sp500, dow30, custom, non_csv_list_1, non_csv_list_2)
combinationDividends = tsh.combine_ticker_strings(dividend_kings, dividend_aristocrats)

### SELECT A WATCHLIST FOR THIS RUN
CHOSEN_WATCHLIST_NAME = dow30 





################################################################################
### CONSTANTS 
################################################################################

# NYSE calendar includes holidays and early closing sessions
XNYS = xcals.get_calendar("XNYS")  # Exchange New York Stock 
EASTERN = ZoneInfo("America/New_York")

# Relative paths from this file to the data/ folder  
DATA_PATH = Path(__file__).parent / "data"
OUTPUT_PATH = DATA_PATH / "output"





################################################################################
### Data preparation
################################################################################

# Downloads a ticker's data as a pandas DataFrame where every row/record is a date
# Adds additional columns related to Bollinger Bands
# period = one of {'1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', '10y', 'max'}
# interval = one of {'1m', '2m', '15m', '30m', '1h', '1d', '1wk', '1mo', '3mo'}
def build_dataframe(ticker, period="2y", interval="1d"):
    df = yf.download(
        ticker,
        period=period,
        interval=interval,
        auto_adjust=True, 
        multi_level_index=False,  # chooses the dataframe structure
        progress=False,
    )

    if df.empty:
        raise ValueError(f"No price data returned for {ticker}.")

    # For daily data, ignore today's unfinished candle before market close. 
    # This prevents the scenario where the stock is in a slump at the close, but 
    #   we downloaded data during the midday rally, so we mistakenly cancel the  
    #   opportunity counter. 
    if interval == "1d":
        now = datetime.now(EASTERN)
        today = pd.Timestamp(now.date())

        # Is today an actual NYSE trading session?
        if XNYS.is_session(today):
            market_close = XNYS.session_close(today)  # In EDT 
            now_utc = pd.Timestamp(datetime.now(timezone.utc))  # In UTC 
            if now_utc < market_close:
                # Usually, the index of a daily Yahoo Finance record represents the session date 
                last_date = pd.Timestamp(df.index[-1]).date()
                # We are mid-day so today's candle has no closing price or it will be wrong. Remove it 
                if last_date == now.date():
                    df = df.iloc[:-1]

    # If today was the only day in the dataframe and we removed it. 
    if df.empty: 
        raise ValueError(f"No completed price data available for {ticker}.")

    # Add new columns to the dataframe. Every row gets some value. 
    df['Ticker'] = ticker  # Store the ticker symbol in every row 
    df['SMA20'] = df['Close'].rolling(window=20).mean()  # Average price ($)
    df['STD20'] = df['Close'].rolling(window=20).std()  # Average volatility of price ($)
    df['Upper'] = df['SMA20'] + 2 * df['STD20']  # Price level ($)
    df['Lower'] = df['SMA20'] - 2 * df['STD20']  # Price level ($)
    return df 





################################################################################
### Opportunity detection
#################################################################################

# Identifies past opportunities within a dataframe. If the program ends while 
#   the stock is in a slump, it also tells you about a future opportunity. 
def identify_opportunities(df, required_slump_length=30):
    opportunities = []
    future_opportunity = {}

    # Current slump 
    slump_length = 0
    date_slump_began = None
    opportunity_recorded = False  # One opportunity per slump 
    lower_band_hits = 0

    # Loop variables 
    previous_date = None  

    for date, row in df.iterrows():
        price = row["Close"]
        sma = row["SMA20"]
        upper = row["Upper"]
        lower = row["Lower"]

        # Skip dates before the 20-day indicators are available.
        if pd.isna(price) or pd.isna(sma) or pd.isna(upper) or pd.isna(lower):
            continue

        price = float(price)
        sma = float(sma)
        upper = float(upper)
        lower = float(lower)

        # Count lower band touches/crosses using today's close 
        if price <= lower:
            lower_band_hits += 1

        if price < sma:
            if slump_length == 0:
                # First day below SMA is calendar day 1.
                slump_length = 1
                date_slump_began = date
                opportunity_recorded = False
                lower_band_hits = 1 if price <= lower else 0
            else:
                # Include weekends and holidays between trading observations.
                slump_length += (date - previous_date).days

            if slump_length >= required_slump_length and not opportunity_recorded:
                opportunities.append({
                    "date": date,
                    "date_slump_began": date_slump_began,
                    "length_of_slump": slump_length,
                    "price": price,
                    "band_hits": lower_band_hits,
                    "reason": "required_slump_length_reached",
                })
                opportunity_recorded = True

        else:
            # A close at or above the SMA ends the slump.
            slump_length = 0
            date_slump_began = None
            opportunity_recorded = False
            lower_band_hits = 0

        previous_date = date


    # If the final data point is still in a slump, report it as a future
    #   opportunity, regardless of whether the past opportunity was recorded.
    if slump_length > 0:
        opportunity_date = date_slump_began + timedelta(
            days=required_slump_length - 1
        )
        final_date_checked = df.index[-1]

        future_opportunity = {
            "final_date_checked": final_date_checked,
            "date_slump_began": date_slump_began,
            "length_of_slump": slump_length,
            "opportunity_date": opportunity_date,
            "days_until_opportunity": max(0, (opportunity_date - final_date_checked).days),
            "band_hits": lower_band_hits,
            "opportunity_already_recorded": opportunity_recorded,
        }

    return opportunities, future_opportunity





################################################################################
### Opportunity followup 
################################################################################ 

# For every PAST opportunity, follow up and check price performance. Expands the dataframe! 
def evaluate_opportunities(df, opps, return_targets, min_followup_days):
    evaluated = []

    for opportunity in opps:
        result = opportunity.copy()
        opportunity_date = opportunity["date"]
        entry_price = opportunity["price"]

        # Find the first available closing price on or after day 180.
        evaluation_cutoff = opportunity_date + pd.Timedelta(days=min_followup_days)

        evaluation_prices = df.loc[df.index >= evaluation_cutoff, "Close"].dropna()

        # Exclude opportunities without a complete evaluation window.
        if evaluation_prices.empty:
            result["eligible_for_success_rate"] = False
            result["followup_days"] = (
                df.index[-1].date() - opportunity_date.date()
            ).days

            for target in return_targets:
                pct = int(round(target * 100))
                result[f"reached_{pct}pct"] = False
                result[f"date_reached_{pct}pct"] = None
                result[f"days_to_{pct}pct"] = None

            result["highest_return_pct"] = None
            result["lowest_return_pct"] = None
            result["final_return_pct"] = None

            evaluated.append(result)
            continue

        # Actual trading day used for the six-month evaluation.
        evaluation_date = evaluation_prices.index[0]
        evaluation_price = float(evaluation_prices.iloc[0])

        result["followup_days"] = (evaluation_date.date() - opportunity_date.date()).days
        result["eligible_for_success_rate"] = True
        result["evaluation_date"] = evaluation_date
        result["evaluation_price"] = evaluation_price

        # All closing prices from purchase through the evaluation date.
        window_prices = df.loc[
            (df.index >= opportunity_date) &
            (df.index <= evaluation_date),
            "Close"
        ].dropna()

        # Calculate percentage returns throughout the window.
        window_returns = (window_prices / entry_price - 1) * 100

        result["highest_return_pct"] = float(window_returns.max())
        result["lowest_return_pct"] = float(window_returns.min())

        # Only prices AFTER the opportunity date count toward reaching the return targets
        future_prices = window_prices[window_prices.index > opportunity_date]

        for target in return_targets:
            target_pct = int(round(target * 100))
            target_price = entry_price * (1 + target)

            reached = future_prices[future_prices >= target_price]
            
            result[f"reached_{target_pct}pct"] = not reached.empty

            if reached.empty:
                result[f"date_reached_{target_pct}pct"] = None
                result[f"days_to_{target_pct}pct"] = None
            else:
                first_date = reached.index[0]
                result[f"date_reached_{target_pct}pct"] = first_date
                result[f"days_to_{target_pct}pct"] = (first_date - opportunity_date).days

        # Only record final return if the 10% target was never reached.
        if not result["reached_10pct"]:
            result["final_return_pct"] = ( (evaluation_price / entry_price) - 1 ) * 100
        else:
            result["final_return_pct"] = None

        evaluated.append(result)

    return evaluated


# For every PAST opportunity, print a summary 
def summarize_opportunities(opportunities, return_targets, min_followup_days):
    """Print target success rates using only sufficiently observed opportunities."""
    total = len(opportunities)
    eligible = [
        opp for opp in opportunities
        if opp["eligible_for_success_rate"]
    ]
    eligible_total = len(eligible)

    print(f"Total opportunities: {total}")
    print(
        f"Opportunities with at least {min_followup_days} calendar days "
        f"of follow-up: {eligible_total}"
    )

    if total == 0:
        print("No opportunities were identified.")
        return

    print("\nForward-return results (eligible opportunities only):")
    for target in return_targets:
        pct = int(round(target * 100))
        successful = [
            opp for opp in eligible
            if opp[f"reached_{pct}pct"]
        ]
        success_count = len(successful)
        success_rate = 100 * success_count / eligible_total if eligible_total else None

        durations = [
            opp[f"days_to_{pct}pct"]
            for opp in successful
            if opp[f"days_to_{pct}pct"] is not None
        ]
        average_days = sum(durations) / len(durations) if durations else None

        rate_text = f"{success_rate:.1f}%" if success_rate is not None else "N/A"
        print(
            f"  {pct}% return: {success_count}/{eligible_total} eligible opportunities "
            f"({rate_text}) reached the target"
        )
        if durations:
            sorted_durations = sorted(durations)
            days_list = ", ".join(str(days) for days in sorted_durations)
            print(f"    Calendar days to target (ascending): {days_list}")
            print(f"    Average calendar days to target: {average_days:.1f}")
        else:
            print("    Calendar days to target (ascending): None")
            print("    Average calendar days to target: N/A (no successes)")





################################################################################
### Plotting
################################################################################

# Plot the dataframe, indicators, and detected opportunities 
def plot_dataframe(df, opportunities=None):
    ticker = str(df["Ticker"].iloc[0])
    plt.figure(figsize=(13, 7))

    plt.plot(df.index, df["Close"], label="Close Price")
    plt.plot(df.index, df["SMA20"], label="SMA20", linestyle="--")
    plt.plot(df.index, df["Upper"], label="Upper Band", linestyle=":")
    plt.plot(df.index, df["Lower"], label="Lower Band", linestyle=":")
    plt.fill_between(
        df.index,
        df["Upper"].to_numpy(dtype=float),
        df["Lower"].to_numpy(dtype=float),
        alpha=0.15,
        label="Bollinger Channel",
    )

    if opportunities:
        dates = [opp["date"] for opp in opportunities]
        prices = [opp["price"] for opp in opportunities]
        plt.scatter(
            dates, prices, marker="^", s=100,
            label="Opportunity detected", zorder=5,
        )

    plt.title(f"Bollinger Band Opportunities for {ticker}")
    plt.xlabel("Date")
    plt.ylabel("Price")
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.show(block=False)





################################################################################
##### Output helpers for the terminal. 
################################################################################

# Print a header block. Prints into the stock's INDIVIDUAL area  
def print_ticker_header(title):
  # AAPL----AAPL----AAPL---- ...
  # ----AAPL----AAPL----AAPL ...
  # AAPL----AAPL----AAPL---- ...

  length = len(title)
  hyphens = "-" * length
  unit = title + hyphens  # 'AAPL----'
  reverse_unit = hyphens + title  # '----AAPL'
  
  # Calculate how many full repetitions are needed to reach at least 70 characters
  unit_repeats = (70 + len(unit) - 1) // len(unit)  # Round down

  row1 = unit * unit_repeats 
  row2 = reverse_unit * unit_repeats 
  row3 = row1
  
  print("\n" * 3  + row1 + "\n" + row2 + "\n" + row3 )


# Print the name of a section 
def print_section_header(title):
    print(f"\n{title}:") 


# Print data about every single past opportunity. Prints into the stock's INDIVIDUAL area  
def print_opportunities(opportunities):
    print_section_header("EVERY OPPORTUNITY")
    if not opportunities:
        print("No completed opportunities in this period.")
        return

    for index, opp in enumerate(opportunities, start=1):
        # Distinguish excluded opportunities from actual failures 
        if not opp["eligible_for_success_rate"]:
            print(
                f"{index}. {opp['date'].date()} | "
                "EXCLUDED: Incomplete 180-day evaluation window"
            )
            continue

        print(
            f"{index}. {opp['date'].date()} | "
            f"close=${opp['price']:.2f} | "
            f"slump began={opp['date_slump_began'].date()} | "
            f"slump length={opp['length_of_slump']} calendar days | "
            f"lower-band touches={opp['band_hits']}"
        )

        for target_pct in (10, 15, 20):
            if opp[f"reached_{target_pct}pct"]:
                date_reached = opp[f"date_reached_{target_pct}pct"].date()
                days = opp[f"days_to_{target_pct}pct"]
                print(
                    f"   {target_pct}% target: reached {date_reached} "
                    f"({days} calendar days later)"
                )
            else:
                print(
                    f"   {target_pct}% target: not reached within "
                    "the available data"
                )
        
        if opp["highest_return_pct"] is not None:
            print(
                f"   Highest return: "
                f"{opp['highest_return_pct']:+.2f}%"
            )
            print(
                f"   Lowest return: "
                f"{opp['lowest_return_pct']:+.2f}%"
            )

        if opp["final_return_pct"] is not None:
            print(
                f"   Final 180-day return (never reached 10%): "
                f"{opp['final_return_pct']:+.2f}%"
            )


# Print data about the future/brewing opportunity. Prints into the stock's INDIVIDUAL area  
def print_future_opportunity(future_opportunity):
    print_section_header("DEVELOPING SLUMP")
    if not future_opportunity:
        print("No unfinished slump below the required duration.")
        return

    opp = future_opportunity
    print(f"Slump began: {opp['date_slump_began'].date()}")
    print(f"Last date checked: {opp['final_date_checked'].date()}")
    print(f"Current slump length: {opp['length_of_slump']} calendar days")
    print(f"Required opportunity date: {opp['opportunity_date'].date()}")

    if opp["opportunity_already_recorded"]: 
        print("Past opportunity threshold reached; slump is still active.")
    elif opp["days_until_opportunity"] > 0:
        print(f"Calendar days remaining: {opp['days_until_opportunity']}")
    else:
        print("The date threshold has passed; check the next available close.")


# Display a final, brief summary at the end. One line per stock. For backtesting mode
def print_per_stock_watchlist_summary(results_by_ticker):
    print_section_header("\n\n\nPER-STOCK WATCHLIST SUMMARY")
    print(
        f"Results include only opportunities with a complete "
        f"{min_followup_days}-day evaluation window."
    )
    for ticker, result in results_by_ticker.items():
        opportunities = result["opportunities"]

        eligible = [
            opp for opp in opportunities
            if opp["eligible_for_success_rate"]
        ]

        eligible_total = len(eligible)
        excluded = len(opportunities) - eligible_total

        print(f"\n{ticker}:")
        print(f"  Total opportunities: {eligible_total}")
        print(f"  Recent opportunities excluded: {excluded}")

        for target_pct in return_target_pcts:
            successful = [
                opp for opp in eligible
                if opp[f"reached_{target_pct}pct"]
            ]
            success_count = len(successful)

            rate = (
                100 * success_count / eligible_total
                if eligible_total else None
            )
            rate_text = (
                f"{rate:.1f}%" if rate is not None else "N/A"
            )

            durations = [
                opp[f"days_to_{target_pct}pct"]
                for opp in successful
                if opp[f"days_to_{target_pct}pct"] is not None
            ]

            average_days = (
                sum(durations) / len(durations)
                if durations else None
            )
            average_text = (
                f"{average_days:.1f} days"
                if average_days is not None else "N/A"
            )

            print(
                f"  {target_pct}% return: "
                f"{success_count}/{eligible_total} "
                f"({rate_text}) | "
                f"Average time: {average_text}"
            )


# Display a summary for the strategy's success over this watchlist. For backtesting mode 
def print_success_over_watchlist(tickers, results_by_ticker):
    print_section_header("\n\n\nOVERALL WATCHLIST RESULTS")
    
    all_opportunities = [
        opportunity
        for result in results_by_ticker.values()
        for opportunity in result["opportunities"]
    ]

    eligible_opportunities = [
        opp for opp in all_opportunities
        if opp["eligible_for_success_rate"]
    ]

    total_opportunities = len(all_opportunities)
    eligible_total = len(eligible_opportunities)

    print(
        f"Stocks successfully analyzed: "
        f"{len(results_by_ticker)}/{len(tickers)}"
    )
    print(f"Total opportunities identified: {total_opportunities}")
    print(
        f"Opportunities with complete {min_followup_days}-day "
        f"evaluation windows: {eligible_total}"
    )
    print(
        f"Recent opportunities excluded: "
        f"{total_opportunities - eligible_total}"
    )

    if eligible_total == 0:
        print("No opportunities had complete evaluation windows.")
    else:
        # Return-target summaries
        for target_pct in (10, 15, 20):
            successful = [
                opp for opp in eligible_opportunities
                if opp[f"reached_{target_pct}pct"]
            ]

            success_count = len(successful)
            success_rate = 100 * success_count / eligible_total

            durations = sorted(
                opp[f"days_to_{target_pct}pct"]
                for opp in successful
                if opp[f"days_to_{target_pct}pct"] is not None
            )

            print(
                f"\n{target_pct}% return: "
                f"{success_count}/{eligible_total} opportunities "
                f"({success_rate:.1f}%)"
            )

            if durations:
                duration_list = ", ".join(
                    str(days) for days in durations
                )
                average_days = sum(durations) / len(durations)

                print(
                    f"    Calendar days to target (ascending): "
                    f"{duration_list}"
                )
                print(
                    f"    Average calendar days to target: "
                    f"{average_days:.1f}"
                )
            else:
                print("    Calendar days to target: None")
                print("    Average calendar days: N/A")

        # Collect every opportunity that failed to reach 10%.
        failed_opportunities = [
            (ticker, opp)
            for ticker, result in results_by_ticker.items()
            for opp in result["opportunities"]
            if (
                opp["eligible_for_success_rate"]
                and opp["final_return_pct"] is not None
            )
        ]

        # Sort from highest final return to lowest final return.
        failed_opportunities.sort(
            key=lambda item: item[1]["final_return_pct"],
            reverse=True
        )

        print_section_header("\n\n\n180-DAY RETURNS FOR OPPORTUNITIES THAT FAILED TO REACH 10%")
        if failed_opportunities:
            print(
                f"{'Ticker':<8} "
                f"{'Opp. Date':<12} "
                f"{'Peak Return':>13} "
                f"{'Lowest Point':>14} "
                f"{'Final Return':>14}"
            )
            print("-" * 65)

            final_returns = []

            for ticker, opp in failed_opportunities:
                peak_return = opp["highest_return_pct"]
                lowest_point = opp["lowest_return_pct"]
                final_return = opp["final_return_pct"]

                final_returns.append(final_return)

                print(
                    f"{ticker:<8} "
                    f"{opp['date'].date()} "
                    f"{peak_return:>12.2f}% "
                    f"{lowest_point:>13.2f}% "
                    f"{final_return:>13.2f}%"
                )

            average_return = sum(final_returns) / len(final_returns)

            print("-" * 65)
            print(f"Average final return: {average_return:+.2f}%")
            print(f"Number of failed opportunities: {len(failed_opportunities)}")

        else:
            print("Every eligible opportunity reached 10%.")





################################################################################
##### Main
##### Backtesting mode: find, analyze, and summarize missed opportunities 
##### Future mode: find brewing/future opportunities  
################################################################################
def main():
    ### Derived settings 
    backtest_print_anything = (show_summary_for_this_ticker or 
                               show_full_details_about_each_opportunity or 
                               show_the_future_opportunity or 
                               show_per_stock_watchlist_summary)

    ### Turn the ticker string into a real list 
    tickers = [ticker.strip() for ticker in CHOSEN_WATCHLIST_NAME.upper().split(',')]  



    ############################################################################
    ##### BACKTESTING MODE 
    ############################################################################
    if backtesting_mode:
        results_by_ticker = {}

        ##### For each stock, calculate and display results  
        for ticker in tickers:
            if backtest_print_anything:
                print_ticker_header(ticker)

            try:
                df = build_dataframe(ticker, period=backtest_mode_period, interval=interval)
                opportunities, future_opportunity = identify_opportunities(df, required_slump_length)

                # See what price does after each opportunity (expands the dataframe)
                opportunities = evaluate_opportunities(df, opportunities, return_targets, min_followup_days)

                # Store the results 
                results_by_ticker[ticker] = {
                    "dataframe": df,
                    "opportunities": opportunities,
                    "future_opportunity": future_opportunity,
                }

                # Print whatever sections the user wants 
                if show_full_details_about_each_opportunity:
                    print_opportunities(opportunities)
                if show_summary_for_this_ticker:
                    summarize_opportunities(opportunities, return_targets, min_followup_days)
                if show_the_future_opportunity:
                    print_future_opportunity(future_opportunity)
                if show_plots:
                    plot_dataframe(df, opportunities)

            except Exception as exc:
                print(f"Could not analyze {ticker}: {exc}")

        ##### Display a large stock-by-stock summary 
        if show_per_stock_watchlist_summary:
            print_per_stock_watchlist_summary(results_by_ticker)

        ##### Display a summary for the strategy's success over this watchlist 
        if show_summary_and_return_target_results:
            print_success_over_watchlist(tickers, results_by_ticker)

        ##### Makes sure any printed charts remain active until main() ends  
        if show_plots:
            plt.show()



    ############################################################################
    ##### FUTURE MODE (TERMINAL OUTPUT)
    ############################################################################
    elif future_mode and future_mode_terminal_ouput:
        results_by_ticker = {}
        # Download its data, check for an active slump, and print the findings
        for ticker in tickers:
            try:
                df = build_dataframe(ticker, period=future_mode_period, interval=interval)
                opportunities, future_opportunity = identify_opportunities(df, required_slump_length)
                # Store the results of all the analysis functions 
                results_by_ticker[ticker] = {
                    "dataframe": df,
                    "opportunities": opportunities,
                    "future_opportunity": future_opportunity,
                }
                # Print successes 
                if future_opportunity:  # If it's not still {}
                    print_ticker_header(ticker)
                    print_future_opportunity(future_opportunity)
 
            except Exception as exc:
                print(f"Could not analyze {ticker}: {exc}")



    ############################################################################
    ##### FUTURE MODE (FILE OUTPUT)
    ############################################################################
    elif future_mode and future_mode_file_ouput:
        output_file = OUTPUT_PATH / "future_opportunities.csv"

        ##### Write everything to the file. One line per stock. 
        with output_file.open("w", newline="") as file:
            writer = csv.writer(file)
            # Write the CSV header
            writer.writerow(["ticker", "slump began", "opportunity date"])

            for ticker in tickers:
                # Download its data, check for an active slump, and record the findings in the CSV 
                try:
                    df = build_dataframe(ticker, period=future_mode_period, interval=interval)
                    opportunities, future_opportunity = identify_opportunities(df, required_slump_length)
                    if future_opportunity:
                        slump_began = future_opportunity["date_slump_began"]
                        opportunity_date = future_opportunity["opportunity_date"]
                        slump_began = slump_began.date().isoformat()
                        opportunity_date = opportunity_date.date().isoformat()
                    else:
                        slump_began = "None"
                        opportunity_date = "None"
                    writer.writerow([ticker, slump_began, opportunity_date])

                except Exception as exc:
                    print(f"Could not analyze {ticker}: {exc}")

        ##### Produce a second file. Only tickers with an opportunity. Earliest slumps first. 
        sorted_output_file = OUTPUT_PATH / "future_opportunities_sorted.csv"
        opportunities_df = pd.read_csv(output_file, na_values=["None", "none", ""])
        # Turn to datetime so I can sort 
        for col in ("slump began", "opportunity date"):
            opportunities_df[col] = pd.to_datetime(opportunities_df[col], errors="coerce")
        # Sort by date 
        opportunities_df = (
            opportunities_df.dropna(subset=["slump began", "opportunity date"], how="all")
            .sort_values(by="slump began", ascending=True, na_position="last")
        )
        # Produce the CSV. to_csv() adds the header automatically
        opportunities_df.to_csv(sorted_output_file, index=False, date_format="%Y-%m-%d")

        # Command-line confirmation that the program worked  
        print(f"Opportunities: {len(opportunities_df)}")

        
##### End of main



# "When I run this file, call main()"
if __name__ == "__main__":
    main()
