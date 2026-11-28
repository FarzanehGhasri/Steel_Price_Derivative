"""Compose available providers and their explicit database destinations."""
from collections.abc import Sequence

import requests

from .providers import Provider, TgjuProvider


def build_providers(session: requests.Session) -> tuple[Provider, ...]:
    # Register future provider adapters here.
    return (TgjuProvider(session),)


def build_table_routes(providers: Sequence[Provider]) -> dict[tuple[str, str], str]:
    routes = {}
    destinations = set()
    for provider in providers:
        for resource in provider.resources:
            key = (provider.name, resource.name)
            if key in routes or resource.table_name in destinations:
                raise ValueError("Each provider/resource must have its own unique table")
            routes[key] = resource.table_name
            destinations.add(resource.table_name)
    return routes


def build_observation_routes(providers: Sequence[Provider]) -> dict[tuple[str, str], str]:
    return {key: f"{table}_observations"
            for key, table in build_table_routes(providers).items()}
