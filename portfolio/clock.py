"""The book's one clock.

Singapore has had no DST since 1982, so a fixed offset is the whole rule — no tzdata, which
matters because this also runs on Vercel. `sg_today()` is the one "today": price rows, the
fold, the option parser and recurring-spend detection use it. A UTC host's `date.today()`
is the previous Singapore date between 16:00 and 24:00 UTC, which is when the price cron fires.
"""
import datetime as dt

SGT = dt.timezone(dt.timedelta(hours=8))


def sg_today():
    """Today in SGT — the date every price/FX row is stamped with.

    On a local run this is just the calendar date. It exists for the scheduled Vercel Cron
    run, whose clock is UTC: it fires at 23:15 UTC, which is already the next SGT day, and
    date.today() there would stamp the row a day behind the identical local 06:15 SGT run.
    """
    return dt.datetime.now(SGT).date()


def yahoo_symbol(ticker, market):
    if market == "SG":
        return f"{ticker}.SI"
    if market == "HK":
        return f"{int(ticker):04d}.HK"     # 00010 -> 0010.HK
    if market == "MY":
        return f"{ticker}.KL"              # Bursa Malaysia, e.g. 3255.KL
    return ticker                          # US
