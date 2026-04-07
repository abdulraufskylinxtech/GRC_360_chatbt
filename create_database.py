import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def create_database_and_tables():
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DB = os.getenv("MYSQL_DB", "grc_ai_2")

    try:
        # Connect to MySQL (without database)
        if MYSQL_PASSWORD:
            connection = pymysql.connect(
                host=MYSQL_HOST,
                user=MYSQL_USER,
                password=MYSQL_PASSWORD
            )
        else:
            connection = pymysql.connect(
                host=MYSQL_HOST,
                user=MYSQL_USER
            )
        
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_DB}")
            print(f" Database '{MYSQL_DB}' created")
        
        connection.close()
        
        # Connect to the database
        if MYSQL_PASSWORD:
            connection = pymysql.connect(
                host=MYSQL_HOST,
                user=MYSQL_USER,
                password=MYSQL_PASSWORD,
                database=MYSQL_DB
            )
        else:
            connection = pymysql.connect(
                host=MYSQL_HOST,
                user=MYSQL_USER,
                database=MYSQL_DB
            )
        
        with connection.cursor() as cursor:
            # Create users table. org_id and api_key_hash added
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id VARCHAR(100) UNIQUE NOT NULL,
                    email VARCHAR(255),
                           
                    org_id VARCHAR(100) NULL, 
                    api_key_hash VARCHAR(64) NULL,
                           
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX (user_id)
                )
            """)
            print(" 'users' table created successfully!")
            
            # Create user_sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    session_id VARCHAR(50) UNIQUE NOT NULL,
                    user_id VARCHAR(100) NOT NULL,
                           
                    org_id VARCHAR(100) NULL, 
                    api_key_hash VARCHAR(64) NULL,
                    is_active BOOLEAN DEFAULT TRUE,
                           
                    expires_at DATETIME,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    INDEX (session_id),
                    INDEX (user_id),
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                )
            """)
            print(" 'user_sessions' table created successfully!")
            
            # Create files table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    file_id VARCHAR(36) UNIQUE NOT NULL,
                    user_id VARCHAR(100) NOT NULL,
                    session_id VARCHAR(36) NOT NULL,
                    file_name VARCHAR(255),
                    file_path VARCHAR(500),
                    file_url VARCHAR(500),
                    file_type VARCHAR(50),
                    use_ocr BOOLEAN DEFAULT FALSE,
                    ocr_lang VARCHAR(10) DEFAULT 'eng',
                    extracted_text TEXT,
                    text_embedding TEXT,
                    status VARCHAR(50) DEFAULT 'processing',
                    is_public BOOLEAN DEFAULT TRUE,
                           
                    api_key_hash VARCHAR(64) NULL,
                    org_id VARCHAR(100) NULL,
                    is_active BOOLEAN DEFAULT TRUE,
                    category VARCHAR(100) NULL,
                           
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX (file_id),
                    INDEX (user_id),
                    INDEX (session_id),
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                    FOREIGN KEY (session_id) REFERENCES user_sessions(session_id) ON DELETE CASCADE
                )
            """)
            print(" 'files' table created successfully!")
            
            # Create chats table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chats (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id VARCHAR(100) NOT NULL,
                    session_id VARCHAR(36) NOT NULL,
                    file_id VARCHAR(36),
                    question TEXT,
                    answer TEXT,
                    question_embedding TEXT,
                    used_files TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                    FOREIGN KEY (session_id) REFERENCES user_sessions(session_id) ON DELETE CASCADE,
                    FOREIGN KEY (file_id) REFERENCES files(file_id) ON DELETE SET NULL,
                    INDEX (user_id),
                    INDEX (session_id)
                )
            """)
            print(" 'chats' table created successfully!")
            
            # Create knowledge_chunks table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS knowledge_chunks (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    chunk_id VARCHAR(36) UNIQUE NOT NULL,
                    file_id VARCHAR(36) NOT NULL,
                    content TEXT,
                    embedding TEXT,
                    chunk_index INT,
                           
                    page_number INT,
                    heading TEXT,
                           
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (file_id) REFERENCES files(file_id) ON DELETE CASCADE,
                    INDEX (chunk_id),
                    INDEX (file_id)
                )
            """)
            print(" 'knowledge_chunks' table created successfully!")
        
        connection.commit()
        connection.close()
        print(" All tables created successfully!")
        
    except Exception as e:
        print(f" Error creating database and tables: {e}")

if __name__ == "__main__":
    create_database_and_tables()