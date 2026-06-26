import sqlite3
from datetime import date

DB_PATH = "queue.db"
today = str(date.today())

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
conn.isolation_level = None

# Test query 1
result = conn.execute(
    "SELECT COUNT(*) as cnt FROM tickets WHERE created_date = ?", (today,)
).fetchone()
print(f"Count query result: {result['cnt'] if result else None}")

# Test query 2
counts = conn.execute(
    """
    SELECT
        SUM(CASE WHEN status = 'Waiting' THEN 1 ELSE 0 END) AS waiting_count,
        SUM(CASE WHEN status = 'Processing' THEN 1 ELSE 0 END) AS processing_count,
        SUM(CASE WHEN status = 'Done' THEN 1 ELSE 0 END) AS done_count
    FROM tickets
    WHERE created_date = ?
    """,
    (today,),
).fetchone()
print(f"Counts query result: {dict(counts)}")

conn.close()
print("Success!")
