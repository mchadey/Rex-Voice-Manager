"""One bounded collection pass. Schedule externally only after source enrollment."""
from sqlalchemy import text

from .calls import BATCH, collect_batch
from .db import engine

MAX_SOURCES=100
MAX_BATCHES_PER_SOURCE=20


def run_once():
    with engine.connect() as db:
        sources=db.execute(text("""SELECT s.server_id,s.domain_uuid
            FROM rex_call_sources s JOIN rex_pbx_servers p ON p.id=s.server_id
            WHERE s.enabled AND p.enabled AND s.revision=p.revision
            ORDER BY s.server_id,s.domain_uuid LIMIT 101""")).mappings().all()
    if len(sources)>MAX_SOURCES:
        raise RuntimeError("Too many enabled call sources for one pass")
    total=0
    for source in sources:
        for _ in range(MAX_BATCHES_PER_SOURCE):
            count=collect_batch(source["server_id"],source["domain_uuid"])
            if count is None:
                break
            total+=count
            if count<BATCH:
                break
    return {"sources":len(sources),"legs_processed":total}


if __name__=="__main__":
    print(run_once())
