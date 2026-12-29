"""What a call would cost on Gemini's paid tier. The free tier this demo uses is not billed."""

from app.providers.base import Usage

# USD per million tokens (input, output). From ai.google.dev/gemini-api/docs/pricing,
# checked on 29 December 2026.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
}


def cost_usd(model: str, usage: Usage) -> float | None:
    """None for a model whose price is not listed: no number is better than a wrong one."""
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (usage.tokens_in * price_in + usage.tokens_out * price_out) / 1_000_000
