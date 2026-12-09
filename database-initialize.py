import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "pemzi_cfo.db"

with sqlite3.connect(DB_PATH) as conn:

    conn.execute("""
        CREATE TABLE IF NOT EXISTS companies (
            company_id INTEGER PRIMARY KEY,
            company_name TEXT NOT NULL UNIQUE,
            industry TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        INSERT OR IGNORE INTO companies
        (company_name, industry)
        VALUES (?, ?)
    """, ("PEMZI Demo Company", "Consulting"))

    conn.commit()

    companies = conn.execute(
        "SELECT * FROM companies"
    ).fetchall()

    print("Database initialized successfully.")
    print(companies)