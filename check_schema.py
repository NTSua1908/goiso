import sqlite3

conn = sqlite3.connect("queue.db")
cursor = conn.cursor()

# Get table schema
cursor.execute("PRAGMA table_info(tickets)")
columns = cursor.fetchall()
print("Table schema:")
for col in columns:
    print(f"  {col[1]}: {col[2]}")

# Get count of tickets
cursor.execute("SELECT COUNT(*) FROM tickets")
count = cursor.fetchone()[0]
print(f"\nTotal tickets: {count}")

if count > 0:
    cursor.execute("SELECT * FROM tickets LIMIT 1")
    row = cursor.fetchone()
    print(f"\nFirst ticket: {row}")

conn.close()
