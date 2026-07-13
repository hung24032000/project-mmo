"""Compatibility shim.

Older experimental code imported `server.database2`. The project now has one
canonical database module: `server.database` (PostgreSQL only). Keep this file as
a re-export so stale imports do not silently use a different engine.
"""

from server.database import Base, DATABASE_URL, SessionLocal, build_database_url, engine
