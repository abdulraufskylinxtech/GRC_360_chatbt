# document_cache.py
import hashlib
import json
import os
from datetime import datetime, timedelta
from redis_config import redis_manager
import logging

logger = logging.getLogger(__name__)

class DocumentCache:
    def __init__(self):
        self.cache_dir = "document_cache"
        os.makedirs(self.cache_dir, exist_ok=True)
        self.fallback_cache = {}
        logger.info(" DocumentCache initialized")
    
    def get_document_hash(self, file_url: str) -> str:
        """Generate unique hash for document URL"""
        return hashlib.md5(file_url.encode()).hexdigest()
    
    def get_cached_document(self, file_url: str):
        """Get cached document text"""
        try:
            doc_hash = self.get_document_hash(file_url)
            
            # First check Redis
            if redis_manager.redis_available:
                redis_key = f"doc_cache:{doc_hash}"
                try:
                    cached_data = redis_manager.redis_client.get(redis_key)
                    if cached_data:
                        logger.info(f" Document found in Redis cache: {doc_hash}")
                        return json.loads(cached_data)
                except Exception as e:
                    logger.warning(f" Redis cache read failed: {e}")
                    redis_manager.redis_available = False
            
            # Check fallback memory cache
            if doc_hash in self.fallback_cache:
                cache_data = self.fallback_cache[doc_hash]
                if cache_data['expires_at'] > datetime.now():
                    logger.info(f" Document found in memory cache: {doc_hash}")
                    return cache_data['data']
                else:
                    del self.fallback_cache[doc_hash]
            
            # Then check file cache
            cache_file = os.path.join(self.cache_dir, f"{doc_hash}.json")
            if os.path.exists(cache_file):
                try:
                    with open(cache_file, 'r', encoding='utf-8') as f:
                        cached_data = json.load(f)
                    logger.info(f" Document found in file cache: {doc_hash}")
                    
                    # Also store in Redis for faster access (if available)
                    if redis_manager.redis_available:
                        try:
                            redis_key = f"doc_cache:{doc_hash}"
                            redis_manager.redis_client.setex(
                                redis_key, 
                                timedelta(hours=24), 
                                json.dumps(cached_data)
                            )
                        except Exception as e:
                            logger.warning(f" Redis cache write failed: {e}")
                            redis_manager.redis_available = False
                    
                    return cached_data
                except Exception as e:
                    logger.error(f" Error reading cache file: {e}")
            
            return None
            
        except Exception as e:
            logger.error(f" Error in get_cached_document: {e}")
            return None
    
    def cache_document(self, file_url: str, extracted_text: str, metadata: dict = None):
        """Cache document text"""
        try:
            doc_hash = self.get_document_hash(file_url)
            cache_data = {
                "extracted_text": extracted_text,
                "file_url": file_url,
                "cached_at": datetime.now().isoformat(),
                "metadata": metadata or {}
            }
            
            # Cache in Redis (if available)
            if redis_manager.redis_available:
                redis_key = f"doc_cache:{doc_hash}"
                try:
                    redis_manager.redis_client.setex(
                        redis_key, 
                        timedelta(hours=24), 
                        json.dumps(cache_data)
                    )
                    logger.info(f" Document cached in Redis: {doc_hash}")
                except Exception as e:
                    logger.warning(f" Redis cache failed: {e}")
                    redis_manager.redis_available = False
            
            # Cache in memory fallback
            self.fallback_cache[doc_hash] = {
                'data': cache_data,
                'expires_at': datetime.now() + timedelta(hours=24)
            }
            
            # Cache in file
            cache_file = os.path.join(self.cache_dir, f"{doc_hash}.json")
            try:
                with open(cache_file, 'w', encoding='utf-8') as f:
                    json.dump(cache_data, f, ensure_ascii=False, indent=2)
                logger.info(f" Document cached in file: {doc_hash}")
            except Exception as e:
                logger.error(f" File cache failed: {e}")
            
            logger.info(f" Document cached successfully: {doc_hash}")
            
        except Exception as e:
            logger.error(f" Error in cache_document: {e}")

# Global cache instance
document_cache = DocumentCache()