"""TradeMind — Made by HAIL.

TradeMind is the trading and market-intelligence terminal of Quantforexe.
HAIL ("HAIL AI infrastructure") is the underlying technology: shared
organisational memory, dual-mode agent autonomy, AI model switching.

The internal Python package keeps the name ``hail``; the product name is
TradeMind.
"""

__version__ = "0.2.0"

PRODUCT_NAME = "TradeMind"
TAGLINE = "Made by HAIL"
ORGANISATION = "Quantforexe"
TECHNOLOGY = "HAIL AI infrastructure"


def product_title() -> str:
    return f"{PRODUCT_NAME} — {TAGLINE}"
