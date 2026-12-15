import asyncio
import logging
from datetime import datetime, timezone
from functools import lru_cache

import pandas_market_calendars as market_calendars


logger = logging.getLogger("uvicorn.error")


class MarketScheduler:
    def __init__(self, run_cycle):
        self.calendar = market_calendars.get_calendar("NSE")
        self.last_calendar_year = max(day.year for day in self.calendar.adhoc_holidays)
        self.run_cycle = run_cycle

    @lru_cache(maxsize=2)
    def session(self, day):
        if day.year > self.last_calendar_year:
            logger.warning("NSE holiday calendar needs an update for %s", day.year)
            return None
        return self.calendar.schedule(start_date=day, end_date=day)

    def is_open(self, now):
        sessions = self.session(now.astimezone(self.calendar.tz).date())
        if sessions is None or sessions.empty:
            return False
        session = sessions.iloc[0]
        return session["market_open"] <= now < session["market_close"]

    async def run(self, stop):
        logger.info("Local NSE market scheduler enabled")
        while not stop.is_set():
            now = datetime.now(timezone.utc)
            next_minute = (int(now.timestamp()) // 60 + 1) * 60
            try:
                if self.is_open(now):
                    await asyncio.to_thread(self.run_cycle)
            except Exception:
                logger.exception("Scheduled trading cycle failed")

            remaining = max(0, next_minute - datetime.now(timezone.utc).timestamp())
            try:
                await asyncio.wait_for(stop.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                pass
