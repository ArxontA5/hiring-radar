"""Coarse India / Bengaluru location matching.

Deliberately simple and conservative: used for discovery (does a board hire in India?) and quick
counts. Full city normalization with alias tables arrives with enrichment (design §6.1).
"""

import re

from .models import Posting

_INDIA = re.compile(
    r"\b(india|bharat|bengaluru|bangalore|blr|hyderabad|secunderabad|pune|chennai|mumbai|navi mumbai|"
    r"thane|gurugram|gurgaon|noida|greater noida|new delhi|delhi|ncr|kolkata|ahmedabad|jaipur|kochi|"
    r"cochin|coimbatore|thiruvananthapuram|trivandrum|indore|chandigarh|mohali|mysuru|mysore|"
    r"vadodara|nagpur|bhubaneswar|visakhapatnam|karnataka|telangana|maharashtra|tamil nadu|kerala|"
    r"haryana|uttar pradesh|gujarat|west bengal)\b",
    re.IGNORECASE,
)
_BANGALORE = re.compile(r"\b(bengaluru|bangalore|blr)\b", re.IGNORECASE)


def location_text(posting: Posting) -> str:
    return " | ".join([posting.location_raw, *posting.locations_all])


def is_india(text: str) -> bool:
    return bool(_INDIA.search(text or ""))


def is_bangalore(text: str) -> bool:
    return bool(_BANGALORE.search(text or ""))
