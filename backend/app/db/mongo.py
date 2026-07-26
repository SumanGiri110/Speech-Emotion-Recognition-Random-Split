from motor.motor_asyncio import AsyncIOMotorClient
from fastapi import FastAPI
import os
from pymongo.errors import ConfigurationError
import certifi

def get_client(uri: str) -> AsyncIOMotorClient:
    return AsyncIOMotorClient(uri, tlsCAFile=certifi.where())

def init_db(app: FastAPI) -> None:
    uri = app.state.config.secrets.mongodb_uri
    client = get_client(uri) if uri else None
    app.state.mongo_client = client
    db = None
    if client:
        try:
            db = client.get_default_database()
        except ConfigurationError:
            db_name = os.getenv("MONGODB_DB") or "emotion_db"
            db = client[db_name]
    app.state.db = db

def close_db(app: FastAPI) -> None:
    client = getattr(app.state, "mongo_client", None)
    if client:
        client.close()
