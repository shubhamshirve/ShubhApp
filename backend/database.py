"""Database connection module."""
from motor.motor_asyncio import AsyncIOMotorClient
from contextvars import ContextVar
from pathlib import Path
from dotenv import load_dotenv
import logging
import os
from urllib.parse import quote_plus, urlparse

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR.parent / ".env")

def _build_mongo_url(db_name: str) -> str:
    """
    Build MongoDB URL from environment variables.
    
    Priority:
    1. MONGO_URI (use this in Docker environments)
    2. Build from individual components (MONGO_HOST, MONGO_PORT, etc.)
    
    MONGO_URI should be: mongodb://[user:pass@]host:port/database?authSource=admin
    """
    mongo_uri = os.environ.get("MONGO_URI")
    
    # If MONGO_URI is set, use it directly (recommended for Docker)
    if mongo_uri:
        return mongo_uri
    
    # Fallback: Build from individual components
    host = os.environ.get("MONGO_HOST", "localhost")
    port = os.environ.get("MONGO_PORT", "27017")
    username = os.environ.get("MONGO_ROOT_USERNAME") or os.environ.get("MONGO_USERNAME")
    password = os.environ.get("MONGO_ROOT_PASSWORD") or os.environ.get("MONGO_PASSWORD")
    auth_db = os.environ.get("MONGO_AUTH_DB", "admin")

    if username and password:
        return (
            f"mongodb://{quote_plus(username)}:{quote_plus(password)}"
            f"@{host}:{port}/{db_name}?authSource={quote_plus(auth_db)}"
        )

    return f"mongodb://{host}:{port}/{db_name}"


db_name = os.environ.get("DB_NAME", "saas_db")
mongo_url = _build_mongo_url(db_name)

# Extract database name from URL if not set in env
if not os.environ.get("DB_NAME"):
    parsed = urlparse(mongo_url)
    db_name = parsed.path.lstrip("/") or "saas_db"

client = AsyncIOMotorClient(mongo_url)
_default_db = client[db_name]
_scoped_db: ContextVar = ContextVar("scoped_db", default=None)


class _ScopedDBProxy:
    """Resolve `database.db` to a thread/loop-isolated DB when running in a background worker."""

    def _target(self):
        scoped = _scoped_db.get()
        return scoped if scoped is not None else _default_db

    def __getattr__(self, name):
        return getattr(self._target(), name)

    def __getitem__(self, name):
        return self._target()[name]


db = _ScopedDBProxy()


def create_isolated_db():
    """Create a fresh AsyncIOMotorClient/DB pair bound to the caller's running event loop."""
    thread_client = AsyncIOMotorClient(mongo_url)
    return thread_client, thread_client[db_name]


async def ensure_indexes(target_db=None):
    """Ensure required MongoDB indexes exist (called on startup and after restore)."""
    tdb = target_db if target_db is not None else db
    try:
        from pymongo import ASCENDING
        await tdb.whatsapp_message_logs.create_index([("message_id", ASCENDING)], background=True)
        await tdb.webhook_events.create_index([("received_at", ASCENDING)], background=True)
        logger.info("MongoDB indexes ensured for whatsapp_message_logs and webhook_events")
    except Exception as idx_err:
        logger.warning("Index creation warning (non-fatal): %s", idx_err)


async def close_db():
    client.close()
