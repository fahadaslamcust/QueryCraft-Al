import sqlite3
from contextlib import closing
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

ANALYTICS_DB = Path(r"D:\querycraft-ai\backend\analytics.db")

ALLOWED_TABLES = ("budgets", "departments", "expenses", "vendors")

router = APIRouter()

class Column(BaseModel):
    name: str
    type: str
    nullable: bool
    primary_key: bool

class Table(BaseModel):
    name: str
    columns: list[Column]

class SchemaResponse(BaseModel):
    tables: list[Table]

def read_schema() -> list[Table]:
    uri = f"{ANALYTICS_DB.as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as con:
        tables = []
        for table in ALLOWED_TABLES:
            rows = con.execute(
                'SELECT name, type, "notnull", pk FROM pragma_table_info(?)',
                (table,),
            ).fetchall()
            if not rows:
                raise sqlite3.DatabaseError(f"Missing table: {table}")
            tables.append(Table(
                name=table,
                columns=[
                    Column(
                        name=name,
                        type=col_type,
                        nullable=not (notnull or pk),
                        primary_key=bool(pk),
                    )
                    for name, col_type, notnull, pk in rows
                ],
            ))
        return tables

@router.get("/api/schema", response_model=SchemaResponse)
def get_schema():
    try:
        return SchemaResponse(tables=read_schema())
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Schema unavailable")