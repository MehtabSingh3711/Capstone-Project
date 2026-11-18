"""Chain-local shortest-hop proximity to known-bad wallets."""

from __future__ import annotations

import math

import networkx as nx
import pandas as pd

DEFAULT_MAX_HOPS = 6


def _identity(wallet: object, chain: object) -> tuple[str, str]:
    chain_name = str(chain).lower()
    address = str(wallet)
    if chain_name == "ethereum":
        address = address.lower()
    return address, chain_name


def compute_distance(
    transactions: pd.DataFrame,
    known_bad: pd.DataFrame,
    max_hops: int = DEFAULT_MAX_HOPS,
) -> pd.DataFrame:
    """Return nearest known-bad hop distance and its attenuated risk per wallet.

    Transaction links are treated as undirected and chain-local. Values outside
    ``max_hops`` and disconnected wallets use ``max_hops + 1`` as a distance
    sentinel and receive zero risk. A known-bad seed is distance zero.
    """
    if not isinstance(max_hops, int) or isinstance(max_hops, bool) or max_hops < 0:
        raise ValueError("max_hops must be a nonnegative integer")
    required_tx = {"chain", "from_addr", "to_addr"}
    required_bad = {"wallet", "chain"}
    if not required_tx.issubset(transactions.columns):
        raise ValueError(f"transactions must include {sorted(required_tx)}")
    if not required_bad.issubset(known_bad.columns):
        raise ValueError(f"known_bad must include {sorted(required_bad)}")

    graphs: dict[str, nx.Graph] = {}
    for chain, sender, recipient in transactions[["chain", "from_addr", "to_addr"]].itertuples(
        index=False, name=None
    ):
        if pd.isna(chain):
            continue
        chain_name = str(chain).lower()
        graph = graphs.setdefault(chain_name, nx.Graph())
        for endpoint in (sender, recipient):
            if pd.notna(endpoint):
                graph.add_node(_identity(endpoint, chain_name)[0])
        if pd.notna(sender) and pd.notna(recipient):
            graph.add_edge(_identity(sender, chain_name)[0], _identity(recipient, chain_name)[0])

    seeds: dict[str, set[str]] = {}
    for wallet, chain in known_bad[["wallet", "chain"]].itertuples(index=False, name=None):
        if pd.notna(wallet) and pd.notna(chain):
            address, chain_name = _identity(wallet, chain)
            seeds.setdefault(chain_name, set()).add(address)

    records = []
    unreachable = max_hops + 1
    for chain, graph in graphs.items():
        chain_seeds = seeds.get(chain, set()) & set(graph.nodes)
        distances: dict[str, int] = {}
        for seed in chain_seeds:
            for wallet, distance in nx.single_source_shortest_path_length(
                graph, seed, cutoff=max_hops
            ).items():
                distances[wallet] = min(distance, distances.get(wallet, unreachable))
        for wallet in graph.nodes:
            distance = distances.get(wallet, unreachable)
            records.append(
                {
                    "wallet": wallet,
                    "chain": chain,
                    "distance_to_known_bad": distance,
                    "distance_risk": math.exp(-distance) if distance <= max_hops else 0.0,
                }
            )

    columns = ["distance_to_known_bad", "distance_risk"]
    if not records:
        index = pd.MultiIndex.from_arrays([[], []], names=["wallet", "chain"])
        return pd.DataFrame({column: pd.Series(dtype=dtype) for column, dtype in zip(columns, ["int64", "float64"])}, index=index)
    result = pd.DataFrame.from_records(records).set_index(["wallet", "chain"])
    result.index = result.index.set_names(["wallet", "chain"])
    return result[columns].sort_index()
