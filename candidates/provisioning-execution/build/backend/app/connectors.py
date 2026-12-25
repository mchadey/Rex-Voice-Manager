"""Internal connector contract; transport selection is never supplied by API callers."""
from typing import Protocol
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import text
from . import postgres_adapter
from . import writer_adapter
from .db import engine
from .pbx_registry import get_row

class Connector(Protocol):
    def security_logs(self, row, hours: int): ...
    def customers(self, row, domain: UUID | None = None): ...
    def extensions(self, row, domain: UUID | None = None, extension: UUID | None = None): ...
    def extension_forwarding(self, row, domain: UUID, extension: UUID): ...
    def voicemails(self, row, domain: UUID): ...
    def ring_groups(self, row, domain: UUID, group: UUID | None = None): ...
    def ivrs(self, row, domain: UUID): ...
    def gateways(self, row, domain: UUID | None = None): ...
    def inbound_destinations(self, row, domain: UUID | None = None): ...
    def dialplans(self, row, domain: UUID): ...
    def devices(self, row, domain: UUID): ...
    def emergency_routes(self, row, domain: UUID): ...
    def schedules(self, row, domain: UUID): ...


class Writer(Protocol):
    def provision(self, row, domain: UUID, kind: str, operation: str, payload: dict): ...
    def create_domain(self, row, payload: dict): ...

def select_connector(row) -> Connector:
    if not row["enabled"]:
        raise HTTPException(409,"Server is disabled")
    if row.get("connection_type","postgres") != "postgres":
        raise HTTPException(503,"Unsupported connector")
    return postgres_adapter

def _run(row, operation):
    result=operation(select_connector(row))
    with engine.connect() as db:
        latest=get_row(db,row["id"])
    if not latest["enabled"] or latest["revision"]!=row["revision"]:
        raise HTTPException(409,"Server configuration changed; refresh")
    return result


def _run_writer(row, operation):
    if not row.get("connector_enabled"):
        raise HTTPException(409, "PBX provisioning connector is not enabled")
    with engine.begin() as db:
        db.execute(text("SET LOCAL lock_timeout = '5s'"))
        db.execute(text("SELECT id FROM rex_pbx_servers WHERE id=:id FOR UPDATE"),
                   {"id": row["id"]})
        latest=get_row(db,row["id"])
        if (not latest["enabled"] or not latest.get("connector_enabled")
                or latest["revision"] != row["revision"]):
            raise HTTPException(409,"Server configuration changed; refresh")
        return operation(writer_adapter)


def provision(row, domain, kind, operation, payload):
    return _run_writer(row, lambda c:c.provision(row,domain,kind,operation,payload))


def create_domain(row, payload):
    return _run_writer(row, lambda c:c.create_domain(row,payload))

def customers(row,domain=None):
    return _run(row,lambda c:c.customers(row,domain))

def extensions(row,domain=None,extension=None):
    return _run(row,lambda c:c.extensions(row,domain,extension))

def extension_forwarding(row,domain,extension):
    return _run(row,lambda c:c.extension_forwarding(row,domain,extension))

def voicemails(row,domain):
    return _run(row,lambda c:c.voicemails(row,domain))

def ring_groups(row,domain,group=None):
    return _run(row,lambda c:c.ring_groups(row,domain,group))

def ivrs(row,domain):
    return _run(row,lambda c:c.ivrs(row,domain))

def gateways(row,domain=None):
    return _run(row,lambda c:c.gateways(row,domain))


def security_logs(row, hours):
    return _run(row, lambda adapter: adapter.security_logs(row, hours))


def inbound_destinations(row, domain=None):
    return _run(row, lambda connector: connector.inbound_destinations(row, domain))


def dialplans(row, domain):
    return _run(row, lambda connector: connector.dialplans(row, domain))


def devices(row, domain):
    return _run(row, lambda connector: connector.devices(row, domain))


def emergency_routes(row, domain):
    return _run(row, lambda connector: connector.emergency_routes(row, domain))


def schedules(row, domain):
    return _run(row, lambda connector: connector.schedules(row, domain))
