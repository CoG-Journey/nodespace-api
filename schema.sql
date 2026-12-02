-- Nodespace tables. Run with: psql -d nodespace_api -f schema.sql
-- IF NOT EXISTS skips any table that's already there, so this is safe to run again.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    handle VARCHAR(30) NOT NULL UNIQUE,
    display_name VARCHAR(50),
    email VARCHAR(100) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT true,
    is_admin BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS nodes (
    id SERIAL PRIMARY KEY,
    public_id UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    title VARCHAR(100) NOT NULL,
    node_type VARCHAR(20) NOT NULL
        CHECK (node_type IN ('brand', 'game', 'post', 'person', 'event', 'community', 'link')),
    description TEXT,
    source_url VARCHAR(500),
    source_domain VARCHAR(255),
    content_origin VARCHAR(10) NOT NULL DEFAULT 'original'
        CHECK (content_origin IN ('original', 'external')),
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- a link points at someone else's page, so it can never be "original"
    CHECK (node_type <> 'link' OR content_origin = 'external')
);
CREATE INDEX IF NOT EXISTS nodes_node_type_idx ON nodes (node_type);

CREATE TABLE IF NOT EXISTS node_managers (
    node_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE RESTRICT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    role VARCHAR(10) NOT NULL CHECK (role IN ('creator', 'manager')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (node_id, user_id)
);
CREATE INDEX IF NOT EXISTS node_managers_user_id_idx ON node_managers (user_id);

CREATE TABLE IF NOT EXISTS connections (
    id SERIAL PRIMARY KEY,
    from_node_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE RESTRICT,
    to_node_id INTEGER NOT NULL REFERENCES nodes(id) ON DELETE RESTRICT,
    label VARCHAR(20) NOT NULL
        CHECK (label IN ('published_by', 'remix_of', 'featured_at', 'part_of')),
    created_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (from_node_id, to_node_id, label),
    CHECK (from_node_id <> to_node_id)
);
CREATE INDEX IF NOT EXISTS connections_from_idx ON connections (from_node_id);
CREATE INDEX IF NOT EXISTS connections_to_idx ON connections (to_node_id);
