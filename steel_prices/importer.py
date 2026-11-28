"""Orchestrate independent resources, reporting partial failures."""
import logging

from typing import Any

from .providers import Provider, Resource
from .storage import ObservationStore, SnapshotStore

logger = logging.getLogger(__name__)


def persist_resource(provider: Provider, resource: Resource, payload: Any,
                     store: SnapshotStore, observations: ObservationStore | None) -> int:
    # Commit provenance first: a later parser failure must not lose it.
    snapshot_id = store.save(provider.name, resource.name, payload)
    if observations is None:
        logger.info("Imported raw %s/%s snapshot=%s",
                    provider.name, resource.name, snapshot_id)
        return 0
    existing = observations.existing_dates(provider.name, resource.name)
    rows = provider.parse(payload, existing)
    count = observations.append(provider.name, resource.name, snapshot_id, rows)
    logger.info("Imported %s/%s: inserted=%s, previously_stored_dates=%s, snapshot=%s",
                provider.name, resource.name, count, len(existing), snapshot_id)
    return count


def import_provider(provider: Provider, store: SnapshotStore,
                    resource_name: str | None = None,
                    observations: ObservationStore | None = None) -> int:
    failures = 0
    for resource in provider.resources:
        if resource_name is not None and resource.name != resource_name:
            continue
        try:
            payload = provider.fetch(resource)
            persist_resource(provider, resource, payload, store, observations)
        except Exception:
            failures += 1
            logger.exception("Failed to import %s/%s", provider.name, resource.name)
    return failures
