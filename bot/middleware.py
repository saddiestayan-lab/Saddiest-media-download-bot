import time
from collections import defaultdict, deque

class RateLimiter:
    def __init__(self, per_min=5, per_hour=30, per_day=20):
        self.per_min = per_min
        self.per_hour = per_hour
        self.per_day = per_day
        self._hour = defaultdict(deque)
        self._day = defaultdict(deque)

    def _prune(self, uid, now):
        h = self._hour[uid]
        while h and now - h[0] > 3600: h.popleft()
        d = self._day[uid]
        while d and now - d[0] > 86400: d.popleft()

    def check(self, uid):
        now = time.time()
        self._prune(uid, now)
        mins = sum(1 for t in self._hour[uid] if now - t < 60)
        if mins >= self.per_min: return False, "minute"
        if len(self._hour[uid]) >= self.per_hour: return False, "hour"
        if len(self._day[uid]) >= self.per_day: return False, "day"
        return True, "ok"

    def record(self, uid):
        now = time.time()
        self._hour[uid].append(now)
        self._day[uid].append(now)
