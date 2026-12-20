CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY CHECK (length(user_id) BETWEEN 1 AND 80),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    UNIQUE(user_id, name_key),
    UNIQUE(user_id, supplier_id)
);
CREATE TABLE IF NOT EXISTS products (
    product_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    UNIQUE(user_id, name_key),
    UNIQUE(user_id, product_id)
);
CREATE TABLE IF NOT EXISTS supplier_offers (
    offer_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    supplier_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    unit_price NUMERIC(14,2) NOT NULL CHECK(unit_price > 0),
    currency CHAR(3) NOT NULL CHECK(currency IN ('EGP','USD','EUR','SAR','AED','GBP')),
    source TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (user_id, supplier_id) REFERENCES suppliers(user_id, supplier_id),
    FOREIGN KEY (user_id, product_id) REFERENCES products(user_id, product_id),
    UNIQUE(user_id, offer_id)
);
CREATE TABLE IF NOT EXISTS purchase_requests (
    request_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    offer_id BIGINT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 1000000),
    unit_price NUMERIC(14,2) NOT NULL CHECK(unit_price > 0),
    currency CHAR(3) NOT NULL,
    total NUMERIC(20,2) GENERATED ALWAYS AS (quantity * unit_price) STORED,
    status TEXT NOT NULL DEFAULT 'approved_internal' CHECK(status = 'approved_internal'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (user_id, offer_id) REFERENCES supplier_offers(user_id, offer_id)
);
CREATE TABLE IF NOT EXISTS preferences (
    user_id TEXT NOT NULL REFERENCES users(user_id),
    preference_key TEXT NOT NULL,
    preference_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY(user_id, preference_key)
);
CREATE TABLE IF NOT EXISTS approvals (
    event_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(user_id),
    action TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('approved','rejected')),
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS offers_by_user ON supplier_offers(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS requests_by_user ON purchase_requests(user_id, created_at DESC);
