-- One material class (cotton textiles), one unit (kg). No implicit conversions.
CREATE TABLE workspace (
    tenant text PRIMARY KEY,
    lineage_version bigint NOT NULL DEFAULT 0,
    stock_version bigint NOT NULL DEFAULT 0
);
CREATE TABLE membership (
    tenant text REFERENCES workspace, username text UNIQUE NOT NULL,
    role text NOT NULL CHECK (role IN ('controller','clerk','auditor')),
    password_hash text NOT NULL,
    PRIMARY KEY (tenant,username)
);
CREATE TABLE session_token (
    digest text PRIMARY KEY, tenant text NOT NULL, username text NOT NULL,
    csrf text NOT NULL, expires_at timestamptz NOT NULL,
    FOREIGN KEY (tenant,username) REFERENCES membership
);
CREATE TABLE lot (
    tenant text REFERENCES workspace, lot text CHECK (lot ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'),
    name text NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    seq bigint GENERATED ALWAYS AS IDENTITY,
    PRIMARY KEY (tenant,lot)
);
CREATE TABLE lineage_edge (
    tenant text, parent text, child text,
    qty bigint NOT NULL CHECK (qty > 0), event uuid NOT NULL,
    PRIMARY KEY (tenant,parent,child), CHECK (parent <> child),
    FOREIGN KEY (tenant,parent) REFERENCES lot,
    FOREIGN KEY (tenant,child) REFERENCES lot
);
-- Only earlier lots may supply material to later lots. No cycle is possible.
CREATE FUNCTION mill_check_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT seq FROM lot WHERE tenant=NEW.tenant AND lot=NEW.parent) >=
       (SELECT seq FROM lot WHERE tenant=NEW.tenant AND lot=NEW.child) THEN
        RAISE EXCEPTION 'A child must be created after its parents' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER ordered_edge BEFORE INSERT ON lineage_edge FOR EACH ROW EXECUTE FUNCTION mill_check_order();
CREATE TYPE mill_location AS ENUM ('MILL','DEPOT','DISPATCH');
CREATE TABLE stock_balance (
    tenant text, lot text, location mill_location,
    available bigint NOT NULL DEFAULT 0 CHECK (available >= 0),
    held bigint NOT NULL DEFAULT 0 CHECK (held >= 0),
    PRIMARY KEY (tenant,lot,location), FOREIGN KEY (tenant,lot) REFERENCES lot
);
CREATE TABLE recall_case (
    tenant text, id uuid, lot text NOT NULL, reason text NOT NULL,
    status text NOT NULL CHECK (status IN ('DRAFT','PREVIEWED','CANCELLED','QUARANTINED','RECONCILING','CLOSED')),
    lineage_version bigint NOT NULL, stock_version bigint NOT NULL,
    scope text[] NOT NULL DEFAULT '{}', seq bigint GENERATED ALWAYS AS IDENTITY,
    PRIMARY KEY (tenant,id), FOREIGN KEY (tenant,lot) REFERENCES lot
);
CREATE UNIQUE INDEX one_open_case ON recall_case (tenant) WHERE status NOT IN ('CANCELLED','CLOSED');
CREATE FUNCTION mill_freeze_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IN ('CLOSED','CANCELLED') THEN
        RAISE EXCEPTION 'Terminal case cannot be changed';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER frozen_case BEFORE UPDATE OR DELETE ON recall_case FOR EACH ROW EXECUTE FUNCTION mill_freeze_history();
CREATE TABLE recall_target (
    tenant text, case_id uuid, lot text, location mill_location,
    qty bigint NOT NULL CHECK (qty > 0),
    PRIMARY KEY (tenant,case_id,lot,location),
    FOREIGN KEY (tenant,case_id) REFERENCES recall_case,
    FOREIGN KEY (tenant,lot,location) REFERENCES stock_balance
);
CREATE TABLE movement_ledger (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant text NOT NULL, event uuid NOT NULL, case_id uuid,
    action text NOT NULL, lot text NOT NULL, src mill_location, dst mill_location,
    from_held boolean NOT NULL, to_held boolean NOT NULL,
    qty bigint NOT NULL CHECK (qty > 0), at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (src IS NOT NULL OR dst IS NOT NULL),
    FOREIGN KEY (tenant,lot) REFERENCES lot,
    FOREIGN KEY (tenant,case_id) REFERENCES recall_case
);
CREATE INDEX mill_ledger_order ON movement_ledger (tenant,seq);
CREATE TABLE audit_event (
    seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant text NOT NULL,
    username text NOT NULL, action text NOT NULL, detail text NOT NULL,
    event uuid NOT NULL, at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (tenant,username) REFERENCES membership
);
CREATE INDEX mill_audit_order ON audit_event (tenant,seq);
CREATE TABLE idempotency_key (
    tenant text, username text, key uuid, fingerprint text NOT NULL,
    PRIMARY KEY (tenant,username,key),
    FOREIGN KEY (tenant,username) REFERENCES membership
);
CREATE FUNCTION mill_no_edits() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Append-only table' USING ERRCODE='23514';
END $$;
CREATE TRIGGER frozen_lots BEFORE UPDATE OR DELETE ON lot FOR EACH ROW EXECUTE FUNCTION mill_no_edits();
CREATE TRIGGER frozen_edges BEFORE UPDATE OR DELETE ON lineage_edge FOR EACH ROW EXECUTE FUNCTION mill_no_edits();
CREATE TRIGGER frozen_ledger BEFORE UPDATE OR DELETE ON movement_ledger FOR EACH ROW EXECUTE FUNCTION mill_no_edits();
CREATE TRIGGER frozen_audit BEFORE UPDATE OR DELETE ON audit_event FOR EACH ROW EXECUTE FUNCTION mill_no_edits();
