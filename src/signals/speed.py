"""FIFO wallet funding-to-spend timing signal."""

from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation

import pandas as pd


FAST_HOLD_SECONDS = 3600.0


def _column(frame: pd.DataFrame, *names: str) -> str:
    for name in names:
        if name in frame.columns:
            return name
    raise ValueError(f"transactions are missing a required column (one of {names})")


def _amount(value: object) -> Decimal | None:
    if value is None or pd.isna(value):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return amount if amount.is_finite() and amount > 0 else None


def compute_speed(
    transactions: pd.DataFrame, threshold_seconds: float = FAST_HOLD_SECONDS
) -> pd.DataFrame:
    """Compute FIFO funding age for each wallet and chain.

    ``unusually_fast`` means the average matched funding age is below the
    configurable threshold (default one hour). Averages give each matched
    outflow equal weight, including across distinct assets; quantities from
    different assets are never combined. Missing/invalid amounts, NFTs and
    self-transfers are excluded. Timestamp ties retain input row order.
    """
    if threshold_seconds < 0:
        raise ValueError("threshold_seconds must be nonnegative")
    if transactions.empty:
        empty_index = pd.MultiIndex.from_arrays([[], []], names=["wallet", "chain"])
        return pd.DataFrame(
            columns=["avg_hold_seconds", "matched_outflow_count", "unusually_fast"],
            index=empty_index,
        ).astype({"avg_hold_seconds": "float64", "matched_outflow_count": "int64", "unusually_fast": "bool"})

    src = _column(transactions, "from_addr", "from_address", "sender", "from")
    dst = _column(transactions, "to_addr", "to_address", "recipient", "to")
    chain_col = _column(transactions, "chain")
    time_col = _column(transactions, "ts_utc", "timestamp", "timestamp_iso", "block_timestamp")
    amount_col = _column(transactions, "amount", "value", "value_native", "value_eth", "value_trx")
    contract_col = next((x for x in ("token_contract", "asset_contract", "contract_address") if x in transactions), None)
    asset_col = next((x for x in ("asset", "symbol") if x in transactions), None)
    nft_col = next((x for x in ("is_nft", "asset_type") if x in transactions), None)
    kind_col = "kind" if "kind" in transactions else None

    wallets: set[tuple[object, object]] = set()
    events = []
    for position, (_, row) in enumerate(transactions.iterrows()):
        sender, recipient, chain = row[src], row[dst], row[chain_col]
        for wallet in (sender, recipient):
            if pd.notna(wallet) and pd.notna(chain):
                wallets.add((wallet, chain))
        if pd.isna(chain) or pd.isna(row[time_col]):
            continue
        if kind_col is not None and str(row[kind_col]).strip().lower() == "nft":
            continue
        if nft_col is not None:
            marker = row[nft_col]
            if (nft_col == "is_nft" and bool(marker)) or (nft_col == "asset_type" and str(marker).lower() == "nft"):
                continue
        amount = _amount(row[amount_col])
        if amount is None:
            continue
        kind = str(row[kind_col]).strip().lower() if kind_col else None
        asset_value = row[asset_col] if asset_col else "__unknown__"
        asset_label = "__unknown__" if pd.isna(asset_value) or str(asset_value).strip() == "" else str(asset_value).strip().lower()
        contract = row[contract_col] if contract_col else None
        if kind == "native":
            asset = ("native", asset_label)
        elif contract is not None and pd.notna(contract) and str(contract).strip():
            contract_address = str(contract).strip()
            # Ethereum addresses are case-insensitive; preserve TRON's canonical form.
            if str(chain).lower() in {"eth", "ethereum"}:
                contract_address = contract_address.lower()
            asset = ("contract", str(chain).lower(), contract_address)
        else:
            # Contractless assets remain separated by their canonical asset label.
            asset = ("asset", asset_label)
        timestamp = pd.to_datetime(row[time_col], utc=True, errors="coerce")
        if pd.isna(timestamp):
            continue
        if pd.notna(sender) and pd.notna(recipient) and sender == recipient:
            continue
        events.append((timestamp, position, sender, recipient, chain, asset, amount))

    # Stable timestamp ordering means same-time events respect source order.
    events.sort(key=lambda event: (event[0], event[1]))
    lots = defaultdict(deque)
    holds = defaultdict(list)
    for timestamp, _, sender, recipient, chain, asset, amount in events:
        if pd.notna(recipient):
            lots[(recipient, chain, asset)].append([timestamp, amount])
        if pd.notna(sender):
            queue = lots[(sender, chain, asset)]
            remaining = amount
            weighted_age = 0.0
            matched_amount = Decimal(0)
            while remaining > 0 and queue:
                funded_at, available = queue[0]
                consumed = min(remaining, available)
                seconds = (timestamp - funded_at).total_seconds()
                weighted_age += seconds * float(consumed)
                matched_amount += consumed
                remaining -= consumed
                available -= consumed
                if available == 0:
                    queue.popleft()
                else:
                    queue[0][1] = available
            if matched_amount:
                holds[(sender, chain)].append(weighted_age / float(matched_amount))

    rows = []
    for wallet, chain in sorted(wallets, key=lambda item: (str(item[0]), str(item[1]))):
        matched = holds[(wallet, chain)]
        average = sum(matched) / len(matched) if matched else 0.0
        rows.append((wallet, chain, average, len(matched), bool(matched) and average < threshold_seconds))
    result = pd.DataFrame(rows, columns=["wallet", "chain", "avg_hold_seconds", "matched_outflow_count", "unusually_fast"])
    return result.set_index(["wallet", "chain"])
