from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

load_dotenv()

# Get environment variables
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DB = os.getenv("MYSQL_DB", "grc_ai_2")

# Construct DATABASE_URL
if MYSQL_PASSWORD:
    DATABASE_URL = f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}/{MYSQL_DB}"
else:
    DATABASE_URL = f"mysql+pymysql://{MYSQL_USER}@{MYSQL_HOST}/{MYSQL_DB}"

print(f" Database URL: {DATABASE_URL}")

# Create engine with optimized settings
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,           # Reconnect if MySQL closed the connection
    pool_recycle=3600,            # Recycle connections every hour
    pool_size=5,                  # Maximum number of connections
    max_overflow=10,              # Maximum overflow connections
    echo=False,                   # Set to True for SQL logging
    connect_args={
        'connect_timeout': 10,    # Connection timeout in seconds
    }
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()