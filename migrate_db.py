import sqlite3

conn = sqlite3.connect("queue.db")
cursor = conn.cursor()

try:
    # Add created_date column
    cursor.execute("""
        ALTER TABLE tickets ADD COLUMN created_date TEXT NOT NULL DEFAULT '2000-01-01'
    """)
    print("Added created_date column")
except sqlite3.OperationalError as e:
    if "duplicate column" in str(e):
        print("Column already exists")
    else:
        raise

try:
    # Add customer_name column
    cursor.execute("""
        ALTER TABLE tickets ADD COLUMN customer_name TEXT
    """)
    print("Added customer_name column")
except sqlite3.OperationalError as e:
    if "duplicate column" in str(e):
        print("customer_name already exists")
    else:
        raise

conn.commit()
conn.close()
print("Database updated!")
