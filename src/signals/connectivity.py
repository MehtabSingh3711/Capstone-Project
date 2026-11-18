"""Chain-scoped wallet connectivity features."""

from __future__ import annotations

import networkx as nx
import pandas as pd


def compute_connectivity(transactions: pd.DataFrame) -> pd.DataFrame:
    """Compute distinct-link degrees and counterparties per wallet and chain.

    Endpoints are included even when the other endpoint is missing. Self-loops
    are omitted from links and counterparties.
    """
    graphs: dict[str, nx.DiGraph] = {}
    for row in transactions[["chain", "from_addr", "to_addr"]].itertuples(index=False):
        chain, sender, recipient = row
        graph = graphs.setdefault(chain, nx.DiGraph())
        if pd.notna(sender):
            graph.add_node(sender)
        if pd.notna(recipient):
            graph.add_node(recipient)
        if pd.notna(sender) and pd.notna(recipient) and sender != recipient:
            graph.add_edge(sender, recipient)

    records = []
    for chain, graph in graphs.items():
        for wallet in graph.nodes:
            records.append(
                {
                    "wallet": wallet,
                    "chain": chain,
                    "in_degree": int(graph.in_degree(wallet)),
                    "out_degree": int(graph.out_degree(wallet)),
                    "unique_counterparties": len(set(graph.predecessors(wallet)) | set(graph.successors(wallet))),
                }
            )
    columns = ["in_degree", "out_degree", "unique_counterparties"]
    if not records:
        index = pd.MultiIndex.from_arrays([[], []], names=["wallet", "chain"])
        return pd.DataFrame(columns=columns, index=index, dtype="int64")
    result = pd.DataFrame.from_records(records).set_index(["wallet", "chain"])
    result.index = result.index.set_names(["wallet", "chain"])
    return result[columns].sort_index()
