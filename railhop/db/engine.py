"""One connection pool per process.

create_engine() does not connect yet; it builds a pool that hands out connections on
demand and reuses them, so a request never pays for a fresh TCP + auth handshake.
pool_pre_ping checks a pooled connection is still alive before using it, which matters
on RDS where idle connections can be dropped during maintenance or a failover.
"""
from functools import lru_cache

from sqlalchemy import Engine, create_engine


@lru_cache(maxsize=4)
def get_engine(url: str) -> Engine:
    return create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True)
