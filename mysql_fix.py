import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def fix_mysql_config():
    """Fix MySQL configuration to prevent lock timeouts"""
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DB = os.getenv("MYSQL_DB", "grc_ai")
    
    try:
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
            # Kill any sleeping processes that might be holding locks
            cursor.execute("""
                SELECT CONCAT('KILL ', id, ';') 
                FROM information_schema.processlist 
                WHERE Command = 'Sleep' 
                AND Time > 60
            """)
            kill_commands = cursor.fetchall()
            
            for kill_cmd in kill_commands:
                try:
                    cursor.execute(kill_cmd[0])
                    print(f" Killed sleeping process: {kill_cmd[0]}")
                except:
                    pass
            
            # Set session timeouts
            cursor.execute("SET SESSION innodb_lock_wait_timeout = 2")
            cursor.execute("SET SESSION lock_wait_timeout = 2")
            
            print(" MySQL configuration fixed!")
            print(" Lock timeouts set to 2 seconds")
            print(f" Killed {len(kill_commands)} sleeping processes")
            
        connection.close()
        
    except Exception as e:
        print(f" MySQL fix warning: {e}")

def reset_database():
    """Reset database completely"""
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DB = os.getenv("MYSQL_DB", "grc_ai")
    
    try:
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
            cursor.execute(f"DROP DATABASE IF EXISTS {MYSQL_DB}")
            print(f" Dropped database: {MYSQL_DB}")
            
            cursor.execute(f"CREATE DATABASE {MYSQL_DB}")
            print(f" Created database: {MYSQL_DB}")
        
        connection.close()
        print(" Database reset complete!")
        
    except Exception as e:
        print(f" Database reset failed: {e}")

if __name__ == "__main__":
    print(" Fixing MySQL configuration...")
    fix_mysql_config()
    
    print("\n Resetting database...")
    reset_database()
    
    print("\n Now run: python create_database.py")