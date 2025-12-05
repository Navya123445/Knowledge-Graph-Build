import logging
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from .database import db
from .routes import router

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Create Indexes
    logger.info("Initializing Database Constraints...")
    db.create_indexes()

    # Log the documentation URL for easy access
    logger.info("Swagger API Documentation available at: http://localhost:8001/docs")

    yield
    # Shutdown: Close DB Connection
    db.close()


app = FastAPI(title="Legal Knowledge Graph API", lifespan=lifespan)

# Register the routes from routes.py
app.include_router(router)


@app.get("/", tags=["Health"])
async def root():
    return {"system": "Legal Graph API", "status": "online"}


if __name__ == "__main__":
    # This allows you to run the file directly: python app/main.py
    uvicorn.run("app.main:app", host="localhost", port=8001, reload=True)