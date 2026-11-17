-- A4 canonical transaction table. Decimal precision is intentionally wide;
-- source native/token amounts are normalized into human units by Python first.
CREATE TABLE raw_transactions (
    chain           VARCHAR(16) NOT NULL CHECK (chain IN ('tron', 'ethereum')),
    tx_hash         VARCHAR(128) NOT NULL,
    ts_utc          TIMESTAMP WITH TIME ZONE NOT NULL,
    from_addr       VARCHAR(128) NOT NULL,
    to_addr         VARCHAR(128),
    asset           VARCHAR(128) NOT NULL,
    amount          DECIMAL(78, 36),
    token_contract  VARCHAR(128),
    kind            VARCHAR(8) NOT NULL CHECK (kind IN ('native', 'token', 'nft')),
    nft_token_id    VARCHAR(128),
    block           BIGINT CHECK (block IS NULL OR block >= 0),
    CHECK (block IS NOT NULL OR (chain = 'tron' AND kind = 'token'))
);

CREATE INDEX raw_transactions_wallet_time
    ON raw_transactions (chain, from_addr, ts_utc);
CREATE INDEX raw_transactions_tx_hash
    ON raw_transactions (chain, tx_hash);

-- Canonical exported projection, with the signed-off order preserved.
SELECT chain, tx_hash, ts_utc, from_addr, to_addr, asset, amount,
       token_contract, kind, nft_token_id, block
FROM raw_transactions;
