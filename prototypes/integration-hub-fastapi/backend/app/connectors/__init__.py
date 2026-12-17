"""Connector registry. Drop a module in this package that defines an @register'ed Connector subclass;
it is discovered at startup. No change to the hub, API or collection engine is needed."""
import importlib
import pkgutil

from .base import REGISTRY, Connector, ConnectorError, FetchResult, NotSupported, TestResult, register  # noqa: F401


def load_all() -> dict:
    for m in pkgutil.iter_modules(__path__):
        if m.name != "base":
            importlib.import_module(f"{__name__}.{m.name}")
    return REGISTRY


load_all()
