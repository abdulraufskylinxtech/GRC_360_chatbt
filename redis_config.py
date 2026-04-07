import os
from dotenv import load_dotenv
import json
from datetime import datetime, timedelta

load_dotenv()

class RedisManager:
    def __init__(self):
        self.redis_available = False
        self.fallback_storage = {}
        self.setup_redis()
    
    def setup_redis(self):
        """Try to setup Redis, fallback to in-memory storage if failed"""
        try:
            import redis
            self.redis_client = redis.Redis(
                host=os.getenv('REDIS_HOST', 'localhost'),
                port=int(os.getenv('REDIS_PORT', 6379)),
                password=os.getenv('REDIS_PASSWORD', None),
                db=int(os.getenv('REDIS_DB', 0)),
                decode_responses=True,
                socket_connect_timeout=3,
                socket_timeout=3
            )
            self.redis_client.ping()
            self.redis_available = True
            print(" Redis connection successful!")
        except Exception as e:
            print(f" Redis not available, using in-memory storage: {e}")
            self.redis_available = False
    
    def set_user_session_data(self, user_id: str, session_id: str, data: dict, expire_hours: int = 24):
        """Store user session data"""
        key = f"user:{user_id}:session:{session_id}"
        if self.redis_available:
            try:
                self.redis_client.setex(
                    key, 
                    timedelta(hours=expire_hours), 
                    json.dumps(data)
                )
            except Exception:
                self.redis_available = False
                self._set_fallback(key, data, expire_hours)
        else:
            self._set_fallback(key, data, expire_hours)
    
    def get_user_session_data(self, user_id: str, session_id: str) -> dict:
        """Retrieve user session data"""
        key = f"user:{user_id}:session:{session_id}"
        if self.redis_available:
            try:
                data = self.redis_client.get(key)
                if data:
                    return json.loads(data)
            except Exception:
                self.redis_available = False
                return self._get_fallback(key)
        else:
            return self._get_fallback(key)
        return None
    
    # Fallback methods
    def _set_fallback(self, key: str, data, expire_hours: int = 24):
        self.fallback_storage[key] = {
            'data': data,
            'expires_at': datetime.now() + timedelta(hours=expire_hours)
        }
        self._cleanup_expired()
    
    def _get_fallback(self, key: str):
        self._cleanup_expired()
        if key in self.fallback_storage:
            return self.fallback_storage[key]['data']
        return None
    
    def _delete_fallback(self, key: str):
        if key in self.fallback_storage:
            del self.fallback_storage[key]
    
    def _cleanup_expired(self):
        current_time = datetime.now()
        expired_keys = [
            key for key, value in self.fallback_storage.items()
            if value['expires_at'] < current_time
        ]
        for key in expired_keys:
            del self.fallback_storage[key]

# Redis manager instance
redis_manager = RedisManager()