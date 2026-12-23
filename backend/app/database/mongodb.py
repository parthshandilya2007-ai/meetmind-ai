import logging
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings

logger = logging.getLogger(__name__)


class MongoDBManager:
    def __init__(self) -> None:
        self.client: Optional[MongoClient] = None
        self.db: Optional[Database] = None
        self.connected: bool = False
        self.last_error: Optional[str] = None

    def connect(self) -> bool:
        client = None
        try:
            client = MongoClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=2000,
                connectTimeoutMS=2000,
                socketTimeoutMS=5000,
            )
            client.admin.command("ping")
            self.client = client
            self.db = self.client[settings.mongodb_db_name]
            self.ensure_indexes()
            self.connected = True
            self.last_error = None
            logger.info("Connected to MongoDB database: %s", settings.mongodb_db_name)
            return True
        except Exception as exc:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
            self.client = None
            self.connected = False
            self.db = None
            self.last_error = str(exc)
            logger.warning("MongoDB connection unavailable: %s", exc)
            return False

    def ensure_indexes(self) -> None:
        if self.db is None:
            return
        try:
            # users
            self.db.users.create_index([("id", ASCENDING)], unique=True)
            self.db.users.create_index([("email", ASCENDING)], unique=True)

            # meetings
            self.db.meetings.create_index([("id", ASCENDING)], unique=True)
            self.db.meetings.create_index([("user_id", ASCENDING), ("start_datetime", ASCENDING)])
            self.db.meetings.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
            self.db.meetings.create_index(
                [("user_id", ASCENDING), ("external_event_id", ASCENDING)],
                unique=True,
                partialFilterExpression={"external_event_id": {"$type": "string"}},
            )
            self.db.meetings.create_index(
                [("user_id", ASCENDING), ("source_email_id", ASCENDING)],
                sparse=True,
            )

            # integrations
            self.db.integrations.create_index(
                [("user_id", ASCENDING), ("provider", ASCENDING)],
                unique=True,
            )

            # processed_emails
            self.db.processed_emails.create_index(
                [("user_id", ASCENDING), ("email_id", ASCENDING)],
                unique=True,
            )
            self.db.processed_emails.create_index([("user_id", ASCENDING), ("processed_at", DESCENDING)])

            # automation_logs
            self.db.automation_logs.create_index([("id", ASCENDING)], unique=True)
            self.db.automation_logs.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
        except PyMongoError as exc:
            logger.warning("Could not create MongoDB indexes: %s", exc)

    def disconnect(self) -> None:
        if self.client is not None:
            self.client.close()
        self.client = None
        self.db = None
        self.connected = False

    def status(self) -> Dict[str, Any]:
        is_alive = False
        error = self.last_error
        if self.client is not None:
            try:
                self.client.admin.command("ping")
                is_alive = True
                self.connected = True
                error = None
                if self.db is None:
                    self.db = self.client[settings.mongodb_db_name]
                    self.ensure_indexes()
            except Exception as exc:
                is_alive = False
                self.connected = False
                error = str(exc)
                self.last_error = error
        return {
            "connected": is_alive,
            "database": settings.mongodb_db_name,
            "uri_configured": bool(settings.mongodb_uri),
            "error": error,
        }


mongo_manager = MongoDBManager()


def get_db() -> Database:
    if mongo_manager.db is None or not mongo_manager.connected:
        # Attempt a quick reconnect once in case MongoDB started after app boot
        mongo_manager.connect()
    if mongo_manager.db is None or not mongo_manager.connected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Database connection unavailable. Please configure a valid MONGODB_URI "
                "(MongoDB Atlas or local MongoDB) in backend/.env and ensure it is reachable."
            ),
        )
    return mongo_manager.db
