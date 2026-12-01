#!/usr/bin/env python3
"""
NFT Wash Trade Detection Engine
Capstone: Cross-Chain Crypto Risk Analytics Platform

Implements graph-theoretic detection of artificial volume and circular self-trading
on Ethereum NFT transfer graphs with protocol exclusion and temporal constraints:

  1. Ping-Pong Loop (A→B→A within 48h) — direct self-trade
  2. Closed Multi-Party Ring (A→B→C→...→A strictly time-ordered within 7 days) — collusive ring
  3. Shared Counterparty / Funder Pair — two wallets trading NFTs that share common non-protocol counterparty

References:
  - Tošić et al. (2025) "Beyond the Surface" — Financial Innovation
  - Wang et al. (2024) "Unveiling Wash Trading in Popular NFT Markets" — ACM WWW '24
  - Indriawan & Rakhmawati (2025) "Detecting Manipulation in NFT Market" — ECTI-CIT
"""

import csv
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from itertools import combinations

import networkx as nx
import numpy as np

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "nft"
CLEANED_CSV = DATA_DIR / "cleaned_nft_transfers.csv"
OUTPUT_JSON = DATA_DIR / "wash_trade_results.json"
OUTPUT_CSV = DATA_DIR / "wash_trade_results.csv"

# ── Detection Parameters ────────────────────────────────────────────────────
PINGPONG_WINDOW_HOURS = 48          # Max time for A→B→A loop
RING_WINDOW_HOURS = 168             # Max time for multi-party ring (7 days)
MAX_RING_LENGTH = 5                 # Max participants in a ring
PRICE_DISPARITY_SIGMA = 3.0        # Z-score threshold for suspicious pricing

# ── Protocol & Infrastructure Allowlist (Fix B9, N11) ────────────────────────
def _load_protocol_allowlist() -> dict[str, str]:
    config_file = Path(__file__).resolve().parent.parent / "config" / "protocols.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                return {k.lower(): v for k, v in cfg.get("protocols", {}).items()}
        except Exception as e:
            print(f"[!] Warning: Could not read {config_file}: {e}")
    return {
        "0x29469395eaf6f95920e59f858042f0e28d98a20b": "Blur: Blend Lending Router",
        "0x000000000000ad05ccc4f10045630fb830b95127": "Blur: Exchange 1.0",
        "0x39da4154b2dd0d82471b191a970391b40d423190": "Blur: Pool",
        "0xb2ecfe4e4f6138a66b29990e5579f64bf6895393": "Blur: Execution Delegate",
        "0x00000000000000adc04c56bf30ac9d3c0aaf14dc": "OpenSea: Seaport 1.5",
        "0x0000000000000068f116a894984e2db1123eb395": "OpenSea: Seaport 1.6",
        "0x00000000006c3852cbef3e08e8df289169ede581": "OpenSea: Seaport 1.1",
        "0x1e0049783f008a0085193e00003d00cd54003c71": "OpenSea: Conduit",
        "0x59728544b08ab483533076417fbbb2fd0b17ce3a": "LooksRare: Exchange",
        "0x0000000000e655fae4d56241588680f86b3b2c71": "LooksRare: Exchange V2",
        "0x74312363e45dc7983c72cc51697784c741814979": "X2Y2: Market",
        "0x49960769aa50b533aa628acdaa054bd5263d0d42": "Moonbirds: Nesting / Escrow Contract",
        "0x0000000000000000000000000000000000000000": "Null Address (Mint)",
        "0x000000000000000000000000000000000000dead": "Burn Address",
        "0x0000000000000000000000000000000000000001": "Burn Address 0x1",
    }

PROTOCOL_ALLOWLIST = _load_protocol_allowlist()


def load_transfers(csv_path: Path) -> list[dict]:
    """Load NFT transfer records from CSV."""
    if not csv_path.exists():
        print(f"[!] Error: {csv_path} not found.")
        sys.exit(1)

    records = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts_str = row.get("timestamp_iso") or row.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            except (ValueError, TypeError):
                ts = None

            val_eth = 0.0
            try:
                v = row.get("value_eth")
                if v and str(v).lower() != "nan":
                    val_eth = float(v)
            except Exception:
                val_eth = 0.0

            records.append({
                "tx_hash": row.get("tx_hash", ""),
                "block_number": int(row.get("block_number", 0) or 0),
                "collection_id": row.get("collection_id", ""),
                "collection_name": row.get("collection_name", ""),
                "contract_address": row.get("contract_address", ""),
                "token_id": row.get("token_id", ""),
                "from_address": (row.get("from_address") or "").lower(),
                "from_entity_type": row.get("from_entity_type", "Wallet"),
                "to_address": (row.get("to_address") or "").lower(),
                "to_entity_type": row.get("to_entity_type", "Wallet"),
                "timestamp": ts,
                "value_eth": val_eth,
                "event_type": row.get("event_type", ""),
                "method_id": row.get("method_id", ""),
                "data_source": row.get("data_source", ""),
            })

    print(f"[+] Loaded {len(records)} NFT transfers from {csv_path.name}")
    return records


def _parse_record_timestamp(rec: dict):
    """Safely extracts a datetime object from a record dictionary."""
    ts = rec.get("timestamp")
    if ts is None and "timestamp_iso" in rec:
        ts = rec.get("timestamp_iso")
    if isinstance(ts, str):
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None
    elif isinstance(ts, datetime):
        return ts
    return None


def build_token_graphs(records: list[dict], exclude_protocols: bool = True) -> dict[str, nx.MultiDiGraph]:
    """
    Build directed multigraphs per token_id.
    Filters out automated protocol contract interactions to prevent false positives (B9).
    """
    token_graphs = defaultdict(nx.MultiDiGraph)
    protocol_filtered_count = 0

    for rec in records:
        tid = f"{rec.get('collection_id', '')}:{rec.get('token_id', '')}"
        from_addr = (rec.get("from_address") or "").lower()
        to_addr = (rec.get("to_address") or "").lower()
        ts = _parse_record_timestamp(rec)

        if not from_addr or not to_addr or not ts:
            continue

        # Protocol Exclusion Filter (B9)
        if exclude_protocols:
            if from_addr in PROTOCOL_ALLOWLIST or to_addr in PROTOCOL_ALLOWLIST:
                protocol_filtered_count += 1
                continue

        token_graphs[tid].add_edge(
            from_addr, to_addr,
            tx_hash=rec.get("tx_hash", ""),
            timestamp=ts,
            value_eth=float(rec.get("value_eth", 0.0) or 0.0),
            block_number=int(rec.get("block_number", 0) or 0),
            collection_id=rec.get("collection_id", ""),
            collection_name=rec.get("collection_name", rec.get("collection_id", "")),
            token_id=str(rec.get("token_id", "")),
            method_id=rec.get("method_id", ""),
        )

    print(f"[+] Built {len(token_graphs)} token graphs (Excluded {protocol_filtered_count} protocol/router transfers)")
    return token_graphs


def build_global_graph(records: list[dict], exclude_protocols: bool = True) -> nx.MultiDiGraph:
    """Build global transfer multigraph across all tokens."""
    G = nx.MultiDiGraph()
    for rec in records:
        from_addr = (rec.get("from_address") or "").lower()
        to_addr = (rec.get("to_address") or "").lower()
        ts = _parse_record_timestamp(rec)
        if not from_addr or not to_addr or not ts:
            continue
        if exclude_protocols and (from_addr in PROTOCOL_ALLOWLIST or to_addr in PROTOCOL_ALLOWLIST):
            continue

        G.add_edge(
            from_addr, to_addr,
            tx_hash=rec.get("tx_hash", ""),
            timestamp=ts,
            value_eth=float(rec.get("value_eth", 0.0) or 0.0),
            collection_id=rec.get("collection_id", ""),
            token_id=str(rec.get("token_id", "")),
        )
    return G


# ── Pattern 1: Ping-Pong Loop Detection ────────────────────────────────────
def detect_pingpong_loops(token_graphs: dict, window_hours: int = PINGPONG_WINDOW_HOURS) -> list[dict]:
    """
    Detects direct round-trip ping-pong loops: A → B → A within window_hours.
    Deduplicates loop pairs to prevent multiple counting of the same cycle (B11).
    """
    flags = []
    window = timedelta(hours=window_hours)
    seen_loops = set()

    for token_key, G in token_graphs.items():
        for u, v in G.edges():
            if not G.has_edge(v, u):
                continue

            forward_edges = [G.edges[u, v, k] for k in G[u][v]]
            reverse_edges = [G.edges[v, u, k] for k in G[v][u]]

            for f_edge in forward_edges:
                for r_edge in reverse_edges:
                    t_f = f_edge["timestamp"]
                    t_r = r_edge["timestamp"]

                    if t_r > t_f:
                        dt = t_r - t_f
                        if dt <= window:
                            loop_key = (token_key, f_edge["tx_hash"], r_edge["tx_hash"])
                            if loop_key in seen_loops:
                                continue
                            seen_loops.add(loop_key)

                            hours_diff = dt.total_seconds() / 3600.0
                            confidence = round(max(0.5, 1.0 - (hours_diff / (window_hours * 2))), 3)

                            flags.append({
                                "pattern_type": "PING_PONG_LOOP",
                                "severity": "HIGH",
                                "confidence": confidence,
                                "token_key": token_key,
                                "collection_id": f_edge.get("collection_id", ""),
                                "collection_name": f_edge.get("collection_name", ""),
                                "token_id": f_edge.get("token_id", ""),
                                "wallet_a": u,
                                "wallet_b": v,
                                "involved_wallets": [u, v],
                                "tx_hash_forward": f_edge["tx_hash"],
                                "tx_hash_reverse": r_edge["tx_hash"],
                                "tx_hashes": [f_edge["tx_hash"], r_edge["tx_hash"]],
                                "timestamp_forward": t_f.isoformat(),
                                "timestamp_reverse": t_r.isoformat(),
                                "loop_duration_hours": round(hours_diff, 2),
                                "explanation": (
                                    f"Direct self-trade loop on {f_edge.get('collection_name')} #{f_edge.get('token_id')}: "
                                    f"Wallet {u[:10]}... transferred to {v[:10]}... and returned in {hours_diff:.2f}h."
                                ),
                            })

    print(f"[+] Pattern 1 (Ping-Pong): Found {len(flags)} validated wash loops")
    return flags


# ── Pattern 2: Strictly Time-Ordered Closed Multi-Party Rings ─────────────
def detect_closed_rings(token_graphs: dict, window_hours: int = RING_WINDOW_HOURS,
                        max_length: int = MAX_RING_LENGTH) -> list[dict]:
    """
    Detect closed multi-party rings: A→B→C→...→A on the same token.
    Enforces strict temporal ordering: t_1 < t_2 < ... < t_k (Fix B10).
    """
    flags = []
    window = timedelta(hours=window_hours)
    seen_cycles = set()

    for token_key, G in token_graphs.items():
        try:
            cycles = list(nx.simple_cycles(G, length_bound=max_length))
        except Exception:
            continue

        for cycle in cycles:
            if len(cycle) < 3:
                continue

            cycle_key = (token_key, tuple(sorted(cycle)))
            if cycle_key in seen_cycles:
                continue

            # Test all cyclic rotations to find if any chronological order exists (Fix B10)
            best_ordered_edges = None
            best_cycle_nodes = None
            n = len(cycle)

            for rot_idx in range(n):
                rotated_cycle = cycle[rot_idx:] + cycle[:rot_idx]
                edge_sequence = []
                valid_cycle = True

                for i in range(n):
                    u = rotated_cycle[i]
                    v = rotated_cycle[(i + 1) % n]
                    if not G.has_edge(u, v):
                        valid_cycle = False
                        break
                    edges = [G.edges[u, v, k] for k in G[u][v]]
                    edge_sequence.append(edges)

                if not valid_cycle:
                    continue

                def find_ordered_path(idx, last_ts, path):
                    if idx == len(edge_sequence):
                        return path
                    for e in edge_sequence[idx]:
                        if e["timestamp"] > last_ts:
                            res = find_ordered_path(idx + 1, e["timestamp"], path + [e])
                            if res:
                                return res
                    return None

                for e0 in edge_sequence[0]:
                    ordered_edges = find_ordered_path(1, e0["timestamp"], [e0])
                    if ordered_edges:
                        best_ordered_edges = ordered_edges
                        best_cycle_nodes = rotated_cycle
                        break

                if best_ordered_edges:
                    break

            # Strictly reject cycles that violate time ordering (Fix B10)
            if not best_ordered_edges:
                continue

            timestamps = [e["timestamp"] for e in best_ordered_edges]
            tx_hashes = [e["tx_hash"] for e in best_ordered_edges]
            total_duration = max(timestamps) - min(timestamps)

            if total_duration > window:
                continue

            seen_cycles.add(cycle_key)
            hours_diff = total_duration.total_seconds() / 3600.0
            confidence = round(max(0.5, 1.0 - (hours_diff / window_hours)), 3)
            first_edge = best_ordered_edges[0]

            # Normalise cycle start to smallest address for deterministic output (Round 4 §3)
            min_idx = best_cycle_nodes.index(min(best_cycle_nodes))
            norm_cycle = best_cycle_nodes[min_idx:] + best_cycle_nodes[:min_idx]

            flags.append({
                "pattern_type": "CLOSED_RING",
                "severity": "CRITICAL" if len(cycle) >= 4 else "HIGH",
                "confidence": confidence,
                "token_key": token_key,
                "collection_id": first_edge.get("collection_id", ""),
                "collection_name": first_edge.get("collection_name", ""),
                "token_id": first_edge.get("token_id", ""),
                "ring_length": len(cycle),
                "involved_wallets": norm_cycle,
                "tx_hashes": tx_hashes,
                "timestamps": [t.isoformat() for t in timestamps],
                "loop_duration_hours": round(hours_diff, 2),
                "temporally_ordered": True,
                "explanation": (
                    f"Strictly ordered {len(cycle)}-wallet wash ring on {first_edge.get('collection_name')} #{first_edge.get('token_id')}: "
                    f"{' → '.join([w[:8]+'..' for w in norm_cycle])} completed in {hours_diff:.1f}h."
                ),
            })

    print(f"[+] Pattern 2 (Closed Ring): Found {len(flags)} strictly ordered rings")
    return flags


# ── Pattern 3: Shared Counterparty Pair Detection (Fix B8) ────────────────
def detect_shared_funders(global_graph: nx.MultiDiGraph, token_graphs: dict) -> list[dict]:
    """
    Identifies trading pairs that share non-protocol counterparty roots.
    Excludes marketplace hubs and routers from being misattributed as funding sources.
    """
    flags = []
    # Identify high-degree hubs to exclude (contracts with in-degree > 15 are infrastructure)
    high_degree_hubs = {
        node for node in global_graph.nodes()
        if global_graph.in_degree(node) > 15 or global_graph.out_degree(node) > 15
        or node in PROTOCOL_ALLOWLIST
    }

    # Map of incoming peer counterparties
    peer_sources = defaultdict(set)
    for u, v, data in global_graph.edges(data=True):
        if u not in high_degree_hubs and v not in high_degree_hubs:
            peer_sources[v].add(u)

    seen_pairs = set()
    for token_key, G in token_graphs.items():
        for u, v, data in G.edges(data=True):
            pair_key = tuple(sorted([u, v]))
            if pair_key in seen_pairs:
                continue

            sources_u = peer_sources.get(u, set())
            sources_v = peer_sources.get(v, set())
            shared = (sources_u & sources_v) - {u, v}

            if shared:
                seen_pairs.add(pair_key)
                first_edge = data
                flags.append({
                    "pattern_type": "SHARED_FUNDER",
                    "severity": "MEDIUM",
                    "confidence": round(min(0.85, 0.5 + 0.1 * len(shared)), 3),
                    "token_key": token_key,
                    "collection_id": first_edge.get("collection_id", ""),
                    "collection_name": first_edge.get("collection_name", ""),
                    "token_id": first_edge.get("token_id", ""),
                    "wallet_a": u,
                    "wallet_b": v,
                    "involved_wallets": [u, v],
                    "shared_funding_sources": list(shared)[:5],
                    "num_shared_funders": len(shared),
                    "tx_hashes": [first_edge.get("tx_hash", "")],
                    "explanation": (
                        f"Shared non-protocol counterparty between {u[:10]}... and {v[:10]}... "
                        f"on {first_edge.get('collection_name')} #{first_edge.get('token_id')} ({len(shared)} common prior nodes)."
                    ),
                })

    print(f"[+] Pattern 3 (Shared Counterparties): Found {len(flags)} Sybil pair clusters")
    return flags


# ── Absolute Wallet Risk Scoring (Fix B12) ─────────────────────────────────
def compute_wallet_risk_scores(all_flags: list[dict], global_graph: nx.MultiDiGraph) -> dict:
    """
    Computes absolute, bounded wallet risk scores (0 to 100).
    Avoids relative local-max normalization that distorts tier assignments (B12).
    """
    wallet_data = defaultdict(lambda: {"score_sum": 0.0, "patterns": set(), "flags_count": 0})
    severity_weights = {"CRITICAL": 25.0, "HIGH": 15.0, "MEDIUM": 8.0, "LOW": 3.0}

    for flag in all_flags:
        base_w = severity_weights.get(flag["severity"], 10.0)
        conf = float(flag.get("confidence", 0.5))
        contribution = base_w * conf

        for w in flag.get("involved_wallets", []):
            if w in PROTOCOL_ALLOWLIST:
                continue
            wallet_data[w]["score_sum"] += contribution
            wallet_data[w]["patterns"].add(flag["pattern_type"])
            wallet_data[w]["flags_count"] += 1

    try:
        pagerank = nx.pagerank(global_graph, alpha=0.85)
    except Exception:
        pagerank = {}

    result = {}
    for wallet, d in wallet_data.items():
        # Absolute scaling: saturates at 100 without dividing by arbitrary local batch max
        pr = pagerank.get(wallet, 0.0)
        raw = d["score_sum"] + (pr * 50.0)
        bounded_score = min(100.0, round(raw, 2))

        if bounded_score >= 70.0:
            tier = "CRITICAL"
        elif bounded_score >= 45.0:
            tier = "HIGH"
        elif bounded_score >= 20.0:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        result[wallet] = {
            "wallet_address": wallet,
            "risk_score": bounded_score,
            "risk_tier": tier,
            "flags_count": d["flags_count"],
            "patterns_involved": list(d["patterns"]),
            "pagerank": round(pr, 8),
        }

    return result


# ── Collection-Level Statistics (Fix B13, N12) ─────────────────────────────
COLLECTION_FLOORS_ETH = {
    "bored_ape_yacht_club": 11.5,
    "mutant_ape_yacht_club": 2.2,
    "azuki": 4.5,
    "pudgy_penguins": 8.8,
    "doodles": 1.6,
    "otherdeed_for_otherside": 0.35,
    "moonbirds": 0.45,
}


def compute_collection_stats(all_flags: list[dict], records: list[dict]) -> dict:
    """Aggregates wash trading statistics per NFT collection with correct units and volume (Fix B13, N12)."""
    collection_transfers = defaultdict(int)
    collection_volume = defaultdict(float)
    collection_names = {}
    tx_values = {}

    for r in records:
        cid = r.get("collection_id", "unknown")
        collection_transfers[cid] += 1
        val = float(r.get("value_eth", 0.0) or 0.0)
        collection_volume[cid] += val
        tx_hash = r.get("tx_hash")
        if tx_hash:
            tx_values[tx_hash] = val
        if r.get("collection_name"):
            collection_names[cid] = r["collection_name"]

    stats = defaultdict(lambda: {
        "total_flags": 0,
        "ping_pong_count": 0,
        "closed_ring_count": 0,
        "shared_funder_count": 0,
        "unique_wallets_flagged": set(),
        "wash_tx_hashes": set(),
    })

    for flag in all_flags:
        cid = flag.get("collection_id", "unknown")
        stats[cid]["total_flags"] += 1
        if flag["pattern_type"] == "PING_PONG_LOOP":
            stats[cid]["ping_pong_count"] += 1
        elif flag["pattern_type"] == "CLOSED_RING":
            stats[cid]["closed_ring_count"] += 1
        elif flag["pattern_type"] == "SHARED_FUNDER":
            stats[cid]["shared_funder_count"] += 1

        for w in flag.get("involved_wallets", []):
            stats[cid]["unique_wallets_flagged"].add(w)

        for tx in flag.get("tx_hashes", []):
            stats[cid]["wash_tx_hashes"].add(tx)

    result = {}
    for cid, data in stats.items():
        total_tx = collection_transfers.get(cid, max(data["total_flags"], 1))
        wash_tx_count = len(data["wash_tx_hashes"])
        wash_ratio = min(100.0, round((wash_tx_count / total_tx) * 100.0, 2))

        # Sum actual on-chain value of wash txs; fall back to collection floor price if missing
        wash_vol = sum(tx_values.get(tx, 0.0) for tx in data["wash_tx_hashes"])
        if wash_vol == 0.0 and wash_tx_count > 0:
            floor_est = COLLECTION_FLOORS_ETH.get(cid, 1.5)
            wash_vol = wash_tx_count * floor_est

        counts_tuple = [
            (data["ping_pong_count"], "PING_PONG_LOOP"),
            (data["closed_ring_count"], "CLOSED_RING"),
            (data["shared_funder_count"], "SHARED_FUNDER"),
        ]
        counts_tuple.sort(reverse=True, key=lambda x: x[0])
        primary_pattern = counts_tuple[0][1] if counts_tuple[0][0] > 0 else "NONE"

        result[cid] = {
            "collection_id": cid,
            "collection_name": collection_names.get(cid, cid.title()),
            "total_transfers": total_tx,
            "wash_transfers_count": wash_tx_count,
            "total_flags": data["total_flags"],
            "ping_pong_count": data["ping_pong_count"],
            "closed_ring_count": data["closed_ring_count"],
            "shared_funder_count": data["shared_funder_count"],
            "unique_wallets_flagged": len(data["unique_wallets_flagged"]),
            "estimated_wash_volume_eth": round(wash_vol, 3),
            "wash_volume_note": "Estimated from collection floor prices; actual on-chain sale prices unavailable in current dataset" if wash_vol > 0 and all(tx_values.get(tx, 0.0) == 0.0 for tx in data["wash_tx_hashes"]) else "Computed from on-chain transaction values",
            "wash_transfer_ratio_pct": wash_ratio,
            "primary_pattern": primary_pattern,
        }

    return result


def compute_actor_clusters(all_flags: list[dict]) -> dict[str, dict]:
    """
    Forensic Wallet Clustering / Actor Consolidation (Audit N2).
    Groups collusive wallets into unified syndicate/actor clusters
    via undirected connected components across all flagged wash trades.
    """
    cluster_graph = nx.Graph()
    for flag in all_flags:
        wallets = [w.lower() for w in flag.get("involved_wallets", []) if w not in PROTOCOL_ALLOWLIST]
        for i in range(len(wallets)):
            cluster_graph.add_node(wallets[i])
            for j in range(i + 1, len(wallets)):
                cluster_graph.add_edge(wallets[i], wallets[j])

    clusters = {}
    for idx, comp in enumerate(nx.connected_components(cluster_graph), 1):
        member_wallets = sorted(list(comp))
        cluster_id = f"ACTOR-SYNDICATE-{idx:02d}"
        cluster_flags = [f for f in all_flags if any(w in member_wallets for w in f.get("involved_wallets", []))]
        clusters[cluster_id] = {
            "cluster_id": cluster_id,
            "wallet_count": len(member_wallets),
            "member_wallets": member_wallets,
            "associated_flags_count": len(cluster_flags),
            "primary_target_tokens": list({f.get("token_key") for f in cluster_flags if f.get("token_key")}),
            "forensic_classification": "Collusive Wallet Cluster / Sybil Syndicate" if len(member_wallets) > 1 else "Solo Self-Trading Wallet"
        }
    return clusters


def main():
    print("=" * 80)
    print("NFT WASH TRADE DETECTION ENGINE")
    print("Graph Cycle & Pattern Traversal with Protocol Exclusion")
    print("=" * 80)

    records = load_transfers(CLEANED_CSV)
    token_graphs = build_token_graphs(records, exclude_protocols=True)
    global_graph = build_global_graph(records, exclude_protocols=True)

    p1_flags = detect_pingpong_loops(token_graphs)
    p2_flags = detect_closed_rings(token_graphs)
    p3_flags = detect_shared_funders(global_graph, token_graphs)

    all_flags = p1_flags + p2_flags + p3_flags
    wallet_scores = compute_wallet_risk_scores(all_flags, global_graph)
    collection_stats = compute_collection_stats(all_flags, records)
    actor_clusters = compute_actor_clusters(all_flags)

    # Save output artifacts
    output_payload = {
        "metadata": {
            "total_transfers_analyzed": len(records),
            "total_flags_raised": len(all_flags),
            "unique_flagged_wallets": len(wallet_scores),
            "unique_actor_clusters": len(actor_clusters),
            "protocol_exclusion_filter_applied": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "flags": all_flags,
        "actor_clusters": actor_clusters,
        "wallet_risk_scores": wallet_scores,
        "collection_statistics": collection_stats,
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, indent=2)

    # Save CSV
    if all_flags:
        flat_flags = []
        for f in all_flags:
            row = dict(f)
            if "involved_wallets" in row:
                row["involved_wallets"] = ";".join(row["involved_wallets"])
            if "tx_hashes" in row:
                row["tx_hashes"] = ";".join(row["tx_hashes"])
            if "timestamps" in row:
                row["timestamps"] = ";".join(row["timestamps"])
            if "shared_funding_sources" in row:
                row["shared_funding_sources"] = ";".join(row["shared_funding_sources"])
            flat_flags.append(row)
        import pandas as pd
        pd.DataFrame(flat_flags).to_csv(OUTPUT_CSV, index=False)

    print(f"\n[✓] Results exported:")
    print(f"    • Total Valid Flags: {len(all_flags)}")
    print(f"    • Flagged Wallets:   {len(wallet_scores)}")
    print(f"    • Saved to:          {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
