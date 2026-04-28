import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from fastmcp import FastMCP, Context
from pydantic import BaseModel, ConfigDict, Field

DB_PATH = Path(__file__).parent / "imdb.db"


@asynccontextmanager
async def lifespan(server: FastMCP):
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield {"db": conn}
    finally:
        conn.close()


mcp = FastMCP("imdb_mcp", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _rows_to_markdown(columns: list[str], rows: list) -> str:
    header = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join("---" for _ in columns) + " |"
    body_lines = []
    for row in rows:
        cells = [str(row[col]) if row[col] is not None else "" for col in columns]
        body_lines.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, separator] + body_lines)


def _get_db(ctx: Context) -> sqlite3.Connection:
    return ctx.lifespan_context["db"]


def _validate_select(sql: str) -> bool:
    return sql.strip().upper().startswith("SELECT")


# ---------------------------------------------------------------------------
# Input models
# ---------------------------------------------------------------------------

class SampleDataInput(BaseModel):
    table_name: str = Field(
        ...,
        description="Table name to preview (e.g. 'movies')",
        min_length=1,
        max_length=50,
    )
    limit: int | None = Field(
        default=5,
        description="Number of rows to return",
        ge=1,
        le=20,
    )


class QueryInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    sql: str = Field(
        ...,
        description="A read-only SQL SELECT query to run against the IMDb database",
        min_length=10,
        max_length=2000,
    )
    limit: int | None = Field(
        default=50,
        description="Max rows to return",
        ge=1,
        le=200,
    )


class SearchInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    query: str = Field(
        ...,
        description="Search term — matches against title, director, genre, or cast",
        min_length=1,
        max_length=200,
    )
    min_rating: float | None = Field(
        default=None,
        description="Minimum IMDb rating filter (0.0–10.0)",
        ge=0.0,
        le=10.0,
    )
    limit: int | None = Field(
        default=10,
        description="Max results to return",
        ge=1,
        le=50,
    )


class StatsInput(BaseModel):
    stat_type: str = Field(
        ...,
        description=(
            "Type of stat: 'top_directors', 'top_genres', 'rating_distribution', "
            "'decade_summary', 'top_movies'"
        ),
    )
    limit: int | None = Field(
        default=10,
        description="Number of results to return",
        ge=1,
        le=50,
    )


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def imdb_list_tables(ctx: Context) -> str:
    """List all tables and their columns in the IMDb database. Always call this first before querying."""
    db = _get_db(ctx)
    cursor = db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row["name"] for row in cursor.fetchall()]

    if not tables:
        return "No tables found in the database."

    sections = []
    for table in tables:
        info = db.execute(f"PRAGMA table_info({table})").fetchall()  # noqa: S608 — table name is from sqlite_master, not user input
        columns = [(row["name"], row["type"]) for row in info]
        header = f"## Table: `{table}`\n"
        col_lines = "| Column | Type |\n| --- | --- |\n"
        col_lines += "\n".join(f"| {name} | {typ} |" for name, typ in columns)
        sections.append(header + col_lines)

    return "\n\n".join(sections)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def imdb_sample_data(params: SampleDataInput, ctx: Context) -> str:
    """Preview sample rows from a table to understand the data structure before writing queries."""
    db = _get_db(ctx)

    valid_tables = {
        row["name"]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if params.table_name not in valid_tables:
        return (
            f"Error: Table '{params.table_name}' does not exist. "
            f"Valid tables: {', '.join(sorted(valid_tables))}"
        )

    cursor = db.execute(
        f"SELECT * FROM {params.table_name} LIMIT ?",  # noqa: S608 — table name validated above
        (params.limit,),
    )
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]

    if not rows:
        return f"Table '{params.table_name}' is empty."

    return _rows_to_markdown(columns, rows)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def imdb_query(params: QueryInput, ctx: Context) -> str:
    """Run a read-only SQL SELECT query against the IMDb database. Use imdb_list_tables first to know column names."""
    if not _validate_select(params.sql):
        return "Error: Only SELECT queries are allowed."

    sql = params.sql.rstrip(";").strip()

    if "limit" not in sql.lower():
        sql = f"{sql} LIMIT {params.limit}"

    db = _get_db(ctx)
    try:
        cursor = db.execute(sql)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
    except sqlite3.Error as exc:
        return f"SQL Error: {exc}"

    if not rows:
        return "No results found for this query."

    return _rows_to_markdown(columns, rows)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def imdb_search_movies(params: SearchInput, ctx: Context) -> str:
    """Search movies by title, director, genre or cast name. Optionally filter by minimum rating."""
    db = _get_db(ctx)
    like = f"%{params.query}%"

    conditions = [
        "title LIKE ?",
        "director LIKE ?",
        "genre LIKE ?",
        "star1 LIKE ?",
        "star2 LIKE ?",
        "star3 LIKE ?",
        "star4 LIKE ?",
    ]
    args: list = [like] * len(conditions)

    where_clause = " OR ".join(conditions)

    if params.min_rating is not None:
        where_clause = f"({where_clause}) AND rating >= ?"
        args.append(params.min_rating)

    sql = (
        "SELECT title, year, rating, director, genre "
        f"FROM movies WHERE {where_clause} "
        "ORDER BY rating DESC LIMIT ?"
    )
    args.append(params.limit)

    try:
        cursor = db.execute(sql, args)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
    except sqlite3.Error as exc:
        return f"SQL Error: {exc}"

    if not rows:
        return "No results found for this query."

    return _rows_to_markdown(columns, rows)


@mcp.tool(
    annotations={
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
)
async def imdb_stats(params: StatsInput, ctx: Context) -> str:
    """Get aggregate statistics about the IMDb dataset. Great for insight queries."""
    db = _get_db(ctx)
    valid_stat_types = {
        "top_directors",
        "top_genres",
        "rating_distribution",
        "decade_summary",
        "top_movies",
    }

    if params.stat_type not in valid_stat_types:
        return (
            f"Error: Invalid stat_type '{params.stat_type}'. "
            f"Valid options: {', '.join(sorted(valid_stat_types))}"
        )

    if params.stat_type == "top_directors":
        cursor = db.execute(
            """
            SELECT director, COUNT(*) AS movie_count
            FROM movies
            WHERE director IS NOT NULL
            GROUP BY director
            ORDER BY movie_count DESC
            LIMIT ?
            """,
            (params.limit,),
        )
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        return f"## Top Directors by Movie Count\n\n{_rows_to_markdown(columns, rows)}"

    if params.stat_type == "top_genres":
        all_genres: dict[str, int] = {}
        rows_raw = db.execute(
            "SELECT genre FROM movies WHERE genre IS NOT NULL"
        ).fetchall()
        for row in rows_raw:
            for g in row["genre"].split(","):
                g = g.strip()
                if g:
                    all_genres[g] = all_genres.get(g, 0) + 1
        sorted_genres = sorted(all_genres.items(), key=lambda x: x[1], reverse=True)
        top = sorted_genres[: params.limit]
        lines = ["| Genre | Count |", "| --- | --- |"]
        lines += [f"| {g} | {c} |" for g, c in top]
        return "## Top Genres\n\n" + "\n".join(lines)

    if params.stat_type == "rating_distribution":
        brackets = [
            ("9.0+", 9.0, 10.1),
            ("8.5–8.9", 8.5, 9.0),
            ("8.0–8.4", 8.0, 8.5),
            ("7.5–7.9", 7.5, 8.0),
            ("7.0–7.4", 7.0, 7.5),
            ("Below 7.0", 0.0, 7.0),
        ]
        lines = ["| Rating Bracket | Count |", "| --- | --- |"]
        for label, low, high in brackets:
            count = db.execute(
                "SELECT COUNT(*) AS cnt FROM movies WHERE rating >= ? AND rating < ?",
                (low, high),
            ).fetchone()["cnt"]
            lines.append(f"| {label} | {count} |")
        return "## Rating Distribution\n\n" + "\n".join(lines)

    if params.stat_type == "decade_summary":
        cursor = db.execute(
            """
            SELECT
                (CAST(year AS INTEGER) / 10) * 10 AS decade,
                COUNT(*) AS movie_count,
                ROUND(AVG(rating), 2) AS avg_rating
            FROM movies
            WHERE year IS NOT NULL AND rating IS NOT NULL
            GROUP BY decade
            ORDER BY decade DESC
            LIMIT ?
            """,
            (params.limit,),
        )
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        return f"## Decade Summary\n\n{_rows_to_markdown(columns, rows)}"

    # top_movies
    cursor = db.execute(
        """
        SELECT title, year, rating, director
        FROM movies
        WHERE rating IS NOT NULL
        ORDER BY rating DESC
        LIMIT ?
        """,
        (params.limit,),
    )
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    return f"## Top Movies by Rating\n\n{_rows_to_markdown(columns, rows)}"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
