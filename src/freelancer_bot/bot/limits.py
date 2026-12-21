from datetime import datetime, timezone


class BidGuard:
    def __init__(self, settings, history_store=None):
        self.max_bids_per_cycle = int(settings.max_bids_per_cycle or 0)
        self.max_bids_per_day = int(settings.max_bids_per_day or 0)
        self.min_seconds_between_bids = int(settings.min_seconds_between_bids or 0)
        self.max_daily_bid_value = float(settings.max_daily_bid_value or 0)
        self.history_store = history_store
        self.cycle_bids = 0
        self.last_bid_time = None
        self.daily_bids = self._load_today_from_store()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _parse_time(value):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed

    def _load_today_from_store(self):
        if not self.history_store:
            return []
        today = self._now().date()
        rows = self.history_store.list_bids(limit=5000)
        loaded = []
        for row in rows or []:
            if row.get("status") not in {
                "pending", "shortlisted", "awarded", "completed"
            }:
                continue
            created = self._parse_time(row.get("created_at"))
            if created and created.date() == today:
                loaded.append((created, float(row.get("amount") or 0)))
        loaded.sort(key=lambda item: item[0])
        if loaded:
            self.last_bid_time = loaded[-1][0]
        return loaded

    def start_cycle(self):
        self.cycle_bids = 0

    def can_bid(self, amount):
        now = self._now()
        if self.max_bids_per_cycle > 0 and self.cycle_bids >= self.max_bids_per_cycle:
            return False, f"cycle bid limit reached ({self.max_bids_per_cycle})"
        today = now.date()
        daily = [item for item in self.daily_bids if item[0].date() == today]
        if self.max_bids_per_day > 0 and len(daily) >= self.max_bids_per_day:
            return False, f"daily bid limit reached ({self.max_bids_per_day})"
        daily_value = sum(item[1] for item in daily)
        if (
            self.max_daily_bid_value > 0
            and amount
            and daily_value + float(amount) > self.max_daily_bid_value
        ):
            return False, (
                f"daily bid value limit reached ({self.max_daily_bid_value})"
            )
        if self.min_seconds_between_bids > 0 and self.last_bid_time:
            elapsed = (now - self.last_bid_time).total_seconds()
            if elapsed < self.min_seconds_between_bids:
                return False, (
                    f"waiting {self.min_seconds_between_bids - elapsed:.0f}s "
                    "between bids"
                )
        return True, ""

    def record_bid(self, amount):
        now = self._now()
        self.cycle_bids += 1
        self.last_bid_time = now
        self.daily_bids.append((now, float(amount or 0)))
