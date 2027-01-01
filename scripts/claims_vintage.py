"""Claims vintage merge planning.

Raw batches are immutable. Each new claims batch is compared with the current
claim set by stable claim id and row hash. The planner is deliberately pure so
insert, update, no-op, delete, schema drift, replay and backfill behaviour can
be tested on fixtures without Snowflake. The dbt incremental model
int_claim_vintage_history applies the same rules in SQL.
"""

CHANGE_TYPES = ("insert", "update", "no_op", "delete")


def _normalise_type(kind):
    kind = str(kind).strip().lower()
    aliases = {
        "int": "integer",
        "int64": "bigint",
        "float64": "double",
        "float": "double",
        "string": "varchar",
        "text": "varchar",
        "timestamp_ntz": "timestamp",
        "timestamp_tz": "timestamp",
        "timestamp_ltz": "timestamp",
    }
    return aliases.get(kind, kind)


def schema_drift(existing, incoming):
    """Compare {column: type} mappings.

    Added columns are append-only. Removed columns stay in the raw table and
    load as null for the new batch. A type change quarantines the batch: it
    must not be loaded until a person decides the conversion.
    """
    existing = {str(k).lower(): _normalise_type(v) for k, v in existing.items()}
    incoming = {str(k).lower(): _normalise_type(v) for k, v in incoming.items()}
    added = sorted(set(incoming) - set(existing))
    removed = sorted(set(existing) - set(incoming))
    type_changes = {
        name: (existing[name], incoming[name])
        for name in sorted(set(existing) & set(incoming))
        if existing[name] != incoming[name]
    }
    return {
        "added": added,
        "removed": removed,
        "type_changes": type_changes,
        "action": "quarantine" if type_changes else "append" if added else "load",
    }


def classify_batch(previous, incoming, batch_id):
    """Classify one batch against the previous current rows.

    previous and incoming are iterables of mappings with claim_record_id and
    row_hash. Extra fields are carried through on insert and update events.
    Missing previous ids become delete tombstones. The caller must only use
    tombstones when batch_id is the newest vintage; replay() enforces that by
    applying batches in batch_id order.
    """
    prev = {row["claim_record_id"]: row for row in previous}
    seen = set()
    events = []
    for row in incoming:
        claim_id = row["claim_record_id"]
        if claim_id in seen:
            raise ValueError(f"Duplicate claim_record_id {claim_id} in batch {batch_id}")
        seen.add(claim_id)
        old = prev.get(claim_id)
        if old is None:
            change = "insert"
        elif old.get("row_hash") != row.get("row_hash"):
            change = "update"
        else:
            change = "no_op"
        events.append({**row, "vintage_batch_id": batch_id, "change_type": change,
                       "is_tombstone": False})
    for claim_id in sorted(set(prev) - seen):
        events.append({**prev[claim_id], "vintage_batch_id": batch_id,
                       "change_type": "delete", "is_tombstone": True})
    return events


def replay(batches):
    """Apply batches in vintage order and return (history, current).

    batches is an iterable of (batch_id, rows). Replaying a batch_id that was
    already applied is a no-op. Supplying an older backfill batch out of order
    is safe because application order is sorted by batch_id, which is the UTC
    extract timestamp format used for raw batch names.
    """
    history = []
    current = {}
    applied = set()
    for batch_id, rows in sorted(batches, key=lambda item: item[0]):
        if batch_id in applied:
            continue
        applied.add(batch_id)
        events = classify_batch(current.values(), rows, batch_id)
        history.extend(events)
        for event in events:
            if event["is_tombstone"]:
                current.pop(event["claim_record_id"], None)
            else:
                current[event["claim_record_id"]] = {
                    k: v for k, v in event.items()
                    if k not in ("vintage_batch_id", "change_type", "is_tombstone")
                }
    return history, current
