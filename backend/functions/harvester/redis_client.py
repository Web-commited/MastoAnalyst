import os
import redis
import logging

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())

REDIS_HOST = os.environ.get("REDIS_HOST", "redis.redis.svc.cluster.local")
REDIS_PORT = int(os.environ.get("REDIS_PORT", 6379))
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD")

# Global client instance (managed by Fission lifecycle potentially)
_redis_client = None

def get_redis_client(decode_responses=True) -> redis.Redis:
    """Gets a Redis client instance, creating it if necessary."""
    global _redis_client
    if _redis_client:
        try:
            if _redis_client.ping():
                return _redis_client
            else:
                 logger.warning("Existing Redis connection failed ping. Reconnecting.")
                 _redis_client = None
        except redis.exceptions.ConnectionError:
             logger.warning("Existing Redis connection error on ping. Reconnecting.")
             _redis_client = None
        except Exception as e:
             logger.error(f"Unexpected error checking existing Redis connection: {e}. Reconnecting.")
             _redis_client = None

    logger.info(f"Creating new Redis connection to {REDIS_HOST}:{REDIS_PORT}")
    try:
        _redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=decode_responses,
        )
        _redis_client.ping()
        logger.info("Successfully connected to Redis.")
        return _redis_client
    except redis.exceptions.ConnectionError as e:
        logger.exception(f"FATAL: Could not connect to Redis at {REDIS_HOST}:{REDIS_PORT} - {e}")
        _redis_client = None
        raise

def disconnect_redis():
    """Closes the global Redis connection if it exists."""
    global _redis_client
    if _redis_client:
        logger.info("Closing Redis connection.")
        try:
            _redis_client.close()
        except Exception as e:
             logger.error(f"Error closing Redis connection: {e}")
        finally:
            _redis_client = None
