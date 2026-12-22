import os
from dotenv import load_dotenv
import psycopg
from psycopg.rows import dict_row

load_dotenv(override=True)

DATABASE_URL = os.getenv("DATABASE_URL")

def get_db_connection():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)