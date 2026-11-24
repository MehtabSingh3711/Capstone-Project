"""Plain-English rendering for wallet scoring reason strings."""

from __future__ import annotations

import re


def format_reason(chain: str, reason: str) -> str:
    """Render an existing model reason in plain English without adding evidence."""
    chain = str(chain).strip().lower()
    reason = str(reason).strip()
    if chain == "ethereum":
        if reason.startswith("Direct current known-bad list match"):
            return "This address is on the current known-bad list. This is a list match, not an RGCN prediction."
        if reason.startswith("XBlock Ethereum RGCN uncalibrated score;"):
            return "The XBlock Ethereum RGCN score uses its current role labels and cached transfer graph context. It is uncalibrated and is not a general fraud verdict."
    if chain == "tron":
        if reason.startswith("Direct current known-bad list match"):
            return "This address is on the current known-bad list. This is a list match, not a model prediction."
        if reason.startswith("Direct observed transfer to/from current listed wallet"):
            match = re.search(r"tx (.*?); direction (incoming|outgoing)$", reason)
            if match:
                direction = "from" if match.group(2) == "incoming" else "to"
                return f"An observed transfer was {direction} a currently listed wallet (transaction {match.group(1)})."
        if reason.startswith("Direct historical-only known-bad list match"):
            return "This address matches a historical known-bad list entry that is not in the current listed anchors."
        if reason.startswith("One undirected transfer hop from a current listed wallet"):
            return "This address is one transfer hop from a currently listed wallet. Proximity is context, not proof of wrongdoing."
        match = re.match(r"Within (\d+) undirected transfer hops of a current listed wallet", reason)
        if match:
            return f"This address is within {match.group(1)} transfer hops of a currently listed wallet. Proximity is context, not proof of wrongdoing."
        match = re.match(r"FIFO matched outflows unusually fast \(<1 hour average; (\d+) matched\)", reason)
        if match:
            return f"FIFO matching found {match.group(1)} outflows with average holding time under one hour. This is a contextual rule; no listed-wallet link was established."
        if reason.startswith("No configured rule evidence observed"):
            return "No configured rule evidence was observed. This does not establish that the address is safe."
    return reason
