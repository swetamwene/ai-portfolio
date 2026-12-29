"""Every limit in one place."""

from dataclasses import dataclass
from datetime import timedelta

SESSION_TTL = timedelta(hours=24)
MAX_TICKETS_PER_SESSION = 20
MAX_SUBJECT_CHARS = 120
MAX_BODY_CHARS = 1000
MAX_NOTE_CHARS = 300

# Stops an agent that goes round in circles. A normal refund ticket takes about 5 calls.
MAX_MODEL_CALLS = 10
MAX_LOOKUP_ROUNDS = 3  # of those, how many may go to collecting facts
MAX_OUTPUT_TOKENS = 1024  # per call, including any thinking tokens

# One request works on a run for at most this long, then stops at a checkpoint. It is shorter
# than maxDuration in vercel.json (120 s), so the function can still save and say goodbye.
RUN_SECONDS = 100
# Longer than maxDuration, so a live request never loses its lease.
LEASE_SECONDS = 150


@dataclass(frozen=True)
class Rate:
    per_ip: int  # short burst limit ...
    ip_window: int  # ... over this many seconds
    per_ip_day: int  # one visitor's share of a day
    per_day: int | None  # all visitors together, to protect the free quota


# Placeholders until the real free-tier quota is read from AI Studio. It is shared with DocuMind.
RATES = {
    "session": Rate(per_ip=10, ip_window=3600, per_ip_day=30, per_day=500),
    "ticket": Rate(per_ip=20, ip_window=3600, per_ip_day=40, per_day=500),
    # Starting or continuing a run: up to MAX_MODEL_CALLS model calls each.
    "run": Rate(per_ip=6, ip_window=60, per_ip_day=20, per_day=60),
    # Deciding also continues the run, usually with one more model call.
    "approval": Rate(per_ip=10, ip_window=60, per_ip_day=40, per_day=None),
}

CLEANUP_BATCH = 500  # sessions per daily run, the most one day can create
