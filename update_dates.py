import sqlite3
from datetime import date

conn = sqlite3.connect("queue.db")
cursor = conn.cursor()

today = str(date.today())

# Update existing ticket to today's date
cursor.execute(
    """
    UPDATE tickets SET created_date = ? WHERE created_date = '2000-01-01'
""",
    (today,),
)

conn.commit()
print(f"Updated tickets to today ({today})")
print(f"Rows updated: {cursor.rowcount}")

conn.close()
