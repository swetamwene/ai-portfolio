"""Reciprocal rank fusion (RRF) of several ranked lists.

Vector similarity and full-text rank are on unrelated scales. RRF uses only positions:
each list adds 1 / (k + rank) to an item's score, so nothing needs normalising.
"""

from collections.abc import Hashable, Sequence

# The usual value from the original RRF paper. A larger k flattens the gap between ranks.
RRF_K = 60


def reciprocal_rank_fusion[T: Hashable](
    rankings: Sequence[Sequence[T]], k: int = RRF_K
) -> list[tuple[T, float]]:
    """Return (item, score) pairs, best first. Ties keep the order items were first seen."""
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(dict.fromkeys(ranking), start=1):  # ignore repeats
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
