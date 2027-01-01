import sqlite3
from pathlib import Path
from fastapi import HTTPException,FastAPI
from app.schema_explorer import router as schema_router
app = FastAPI()
app.include_router(schema_router)
DB_PATH = Path(r"D:\querycraft-ai\backend\analytics.db")
@app.get("/api/health")
def health_check():
    try:
        with sqlite3.connect(
            f"file:{DB_PATH.as_posix()}?mode=ro",
            uri=True
        ) as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}
    except sqlite3.Error:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

