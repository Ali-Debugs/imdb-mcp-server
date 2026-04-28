# IMDb Natural Language Query — MCP Server

Ask Claude questions about 1,000 top IMDb movies in plain English. No SQL needed.

## Demo queries
- "Which Christopher Nolan film has the highest rating?"
- "Show me all movies with a rating above 8.5 from the 2000s"
- "Which director appears most in the top 1000?"
- "What is the average rating of Action movies vs Drama?"
- "Top 5 movies by gross revenue"

## Built with
- Python 3.10+
- FastMCP (Model Context Protocol)
- SQLite
- IMDb Top 1000 Movies dataset (Kaggle)

## Setup
See SETUP.md for full installation instructions.

## Tools exposed
| Tool | What it does |
|------|-------------|
| imdb_list_tables | Shows database schema |
| imdb_sample_data | Previews rows from any table |
| imdb_query | Runs any read-only SQL query |
| imdb_search_movies | Searches by title, director, genre, cast |
| imdb_stats | Aggregated stats and insights |

## Architecture
Claude Desktop → MCP Protocol → server.py → SQLite (imdb.db)
