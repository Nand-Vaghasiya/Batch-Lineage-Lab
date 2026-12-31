-- Preview replacement is a delete/reinsert inside a locked workspace.
-- Confirming or cancelling seals that snapshot permanently.
CREATE FUNCTION mill_freeze_targets() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    ref recall_target;
BEGIN
    IF TG_OP='UPDATE' THEN
        RAISE EXCEPTION 'Replace preview targets together' USING ERRCODE='23514';
    END IF;
    IF TG_OP='INSERT' THEN
        ref := NEW;
    ELSE
        ref := OLD;
    END IF;
    PERFORM 1 FROM recall_case WHERE tenant=ref.tenant AND id=ref.case_id
        AND status IN ('DRAFT','PREVIEWED') FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Confirmed and terminal snapshots are immutable' USING ERRCODE='23514';
    END IF;
    RETURN ref;
END $$;
CREATE TRIGGER sealed_targets BEFORE INSERT OR UPDATE OR DELETE ON recall_target
FOR EACH ROW EXECUTE FUNCTION mill_freeze_targets();
