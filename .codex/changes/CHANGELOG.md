# Change Log
Format: `- [ ] <task> | <source> | <files> | <what + why>`   ([x] = checker PASS)
- [x] A1 | coder-fast | requirements.txt, .env.example, .gitignore, src/config.py, pytest.ini, ruff.toml and Team A folders | scaffold dependencies, configuration and root-only tooling
- [x] A2 | coder-fast | src/ingest/tron.py, tests/ingest/test_tron.py | paginate and cache TRON transactions and TRC20 transfers
- [x] A3 | coder-fast | src/ingest/ethereum.py, tests/ingest/test_ethereum.py | paginate and cache Ethereum normal, token and NFT transfers
- [x] A5 | coder-fast | src/ingest/elliptic.py, tests/ingest/test_elliptic.py, docs/metrics/elliptic_labels.json | load Elliptic++ CSVs and record measured class distributions
- [x] A3 | coder-fast | src/ingest/ethereum.py, tests/ingest/test_ethereum.py | serve cached wallets even when credentials are absent
- [x] A1 | user | .venv/ (local, ignored) | install pinned Python 3.11 dependencies with CPU PyTorch and verify package consistency
- [x] A1 | user | AGENTS.md, .codex/TASKS.md, .codex/agents/*.toml, pytest.ini, ruff.toml | use actual Team B path, verify anchored ignore rules, and exclude Team B and .venv from tools
- [x] A3 | coder-fast | src/ingest/ethereum.py, tests/ingest/test_ethereum.py | pace requests for Etherscan free-tier quota and retry categorized transient errors observed during live verification
- [x] A2 | checker | src/ingest/tron.py, tests/ingest/test_tron.py | validate provider success and reject repeated pagination tokens before caching, and clear Ruff F401
- [x] A3 | coder-fast | tests/ingest/test_ethereum.py | remove trailing blank lines flagged by staged Git whitespace check
- [x] A4 | coder-deep | docs/DATA_SCHEMA.md, src/schema.py, src/ingest/normalize.py, sql/raw_transactions.sql, tests/test_schema.py, tests/ingest/test_normalize.py | normalize real TRON and ETH transactions into the shared schema and align NFT fields
- [x] A4 | checker | docs/DATA_SCHEMA.md, src/schema.py, src/ingest/normalize.py, sql/raw_transactions.sql, tests/test_schema.py, tests/ingest/test_normalize.py | repair Markdown, represent unknown TRC20 block without a fabricated value, and align Team B NFT quantity semantics
- [x] A4 | checker | docs/DATA_SCHEMA.md, src/ingest/normalize.py, tests/ingest/test_normalize.py | preserve unknown NFT quantity for merged Ethereum cache rows without standard or explicit quantity
- [x] A6 | coder-fast | src/ingest/known_bad.py, tests/ingest/test_known_bad.py, data/known_bad/known_bad.csv | ingest and deduplicate OFAC SDN and public wallet evidence with attributable sources
- [x] A6 | coder-fast | src/ingest/known_bad.py, tests/ingest/test_known_bad.py | parse authoritative SDN digital-currency IDs and Treasury designation notices directly, then verify a populated real export before checker dispatch
- [x] A6 | coder-fast | src/ingest/known_bad.py, tests/ingest/test_known_bad.py | preserve combined source provenance and exercise actual feed formats, safe refresh, and optional CryptoScamDB behavior
- [x] A6 | coder-fast | src/ingest/known_bad.py, tests/ingest/test_known_bad.py | finish Ruff cleanup and verify optional scam-source handling against the published API
- [x] A6 | checker | src/ingest/known_bad.py, tests/ingest/test_known_bad.py | distinguish historical notice-only evidence from current SDN and validate feeds before publishing raw caches
