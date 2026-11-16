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
