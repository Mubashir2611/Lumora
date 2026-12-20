from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from db.database import AUTO_CREATE_SCHEMA, engine
from db import schema
import os
from api import routes
from graph.neo4j_client import verify_connection, create_indexes

if AUTO_CREATE_SCHEMA:
    schema.Base.metadata.create_all(bind=engine)

if verify_connection():
    create_indexes()

app = FastAPI(
    title="Research Assistant API",
    description="AI research assistant with paper memory",
    version="1.0.0",
    root_path=os.getenv("API_ROOT_PATH", "")
)

app.include_router(routes.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"]
)

@app.get("/")
def health_check():
    return {"status": "running", "message": "Research Assistant API is live"}