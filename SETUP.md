# Setup Instructions

## Step 1 — Install dependencies
pip install -r requirements.txt

## Step 2 — Download dataset
Go to: https://www.kaggle.com/datasets/harshitshankhdhar/imdb-dataset-of-top-1000-movies-and-tv-shows
Download the CSV and place it in this folder.

## Step 3 — Load data
python load_data.py

## Step 4 — Test the server
python server.py

## Step 5 — Connect to Claude Desktop
Find your Claude Desktop config file:
- macOS: ~/Library/Application Support/Claude/claude_desktop_config.json
- Windows: %APPDATA%\Claude\claude_desktop_config.json

Copy the contents of claude_desktop_config_snippet.json into it.
Replace /FULL/PATH/TO/ with the actual absolute path to this folder.
Restart Claude Desktop.

## Step 6 — Test in Claude Desktop
Type: "List the tables in my IMDb database"
Then: "Show me the top 10 highest rated movies"
Then: "Which director appears most in the dataset?"
