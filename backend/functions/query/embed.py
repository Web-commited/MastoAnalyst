from redis_client import get_redis_client
import requests
import time

def check_rate_limit(redis_client, logger):
    """
    Check if the current request exceeds the rate limit of 1500 requests per minute.
    Uses Redis to track request count in a 60-second window.
    Returns True if request can proceed, False if rate limit is exceeded.
    """
    try:
        # Key for rate limiting - using a 60-second window
        rate_limit_key = "embedding_api_rate_limit"
        # Maximum requests per minute (1500 RPM)
        max_rpm = 1500

        # Increment the counter and set expiry if it doesn't exist
        current_count = redis_client.incr(rate_limit_key)
        if current_count == 1:
            redis_client.expire(rate_limit_key, 60)  # Set 60-second expiry
        elif current_count > 1:
            # If ttl is not set, set it
            # In Redis 2.6 or older the command returns -1 if the key does not exist or if the key exists but has no associated expire.
            # Starting with Redis 2.8 the return value in case of error changed:
            # The command returns -2 if the key does not exist.
            # The command returns -1 if the key exists but has no associated expire.
            if redis_client.ttl(rate_limit_key) == -1:
                redis_client.expire(rate_limit_key, 60)

        # Check if we've exceeded the rate limit
        if current_count > max_rpm:
            logger.warning(f"Rate limit exceeded: {current_count}/{max_rpm} requests in the last minute")
            return False
        return True
    except Exception as e:
        logger.error(f"Error checking rate limit: {str(e)}")
        # In case of Redis errors, allow the request to proceed
        return True

def check_token_rate_limit(redis_client, estimated_tokens, logger):
    """
    Check if the current token usage exceeds the rate limit of 400,000 tokens per minute.
    Uses Redis to track token usage in a 60-second window.
    Returns True if request can proceed, False if token rate limit is exceeded.
    """
    try:
        # Key for token rate limiting - using a 60-second window
        token_rate_limit_key = "embedding_api_token_rate_limit"
        # Maximum tokens per minute (400,000 tokens)
        max_tokens_per_min = 400000

        # Get current token count in the window
        current_tokens = redis_client.get(token_rate_limit_key)
        current_tokens = int(current_tokens) if current_tokens else 0

        # Check if adding estimated_tokens would exceed the limit
        if current_tokens + estimated_tokens > max_tokens_per_min:
            logger.warning(f"Token rate limit would be exceeded: {current_tokens + estimated_tokens}/{max_tokens_per_min} tokens in the last minute")
            return False

        # Add the estimated tokens to the counter
        new_count = redis_client.incrby(token_rate_limit_key, estimated_tokens)
        if current_tokens == 0 or redis_client.ttl(token_rate_limit_key) == -1:  # If this is the first increment in this window or have not set expiry
            redis_client.expire(token_rate_limit_key, 60)  # Set 60-second expiry

        return True
    except Exception as e:
        logger.error(f"Error checking token rate limit: {str(e)}")
        # In case of Redis errors, allow the request to proceed
        return True

def track_token_usage(redis_client, token_count, logger):
    """
    Track the total token usage with an atomic increment operation.
    """
    try:
        # Key for total token usage
        token_usage_key = "embedding_api_total_tokens"
        # Atomically increment the total token count
        redis_client.incrby(token_usage_key, token_count)
    except Exception as e:
        logger.error(f"Error tracking token usage: {str(e)}")

def get_embeddings(texts, logger):
    try:
        redis_client = get_redis_client()

        # Check request rate limit, wait if exceeded
        while not check_rate_limit(redis_client, logger):
            logger.info("Request rate limit exceeded, waiting 1 second before retry...")
            time.sleep(1)  # Wait for 1 second before retrying

        # Estimate token usage (roughly 1.3 tokens per character for multilingual models)
        estimated_tokens = sum(len(text) * 1.3 for text in texts)

        # Check token rate limit, wait if exceeded
        while not check_token_rate_limit(redis_client, int(estimated_tokens), logger):
            logger.info("Token rate limit exceeded, waiting 1 second before retry...")
            time.sleep(1)  # Wait for 1 second before retrying

        # get embedding api key from redis
        embedding_api_key = redis_client.hget("config", "embedding_api_key")
        if embedding_api_key is None:
            raise Exception("embedding_api_key not found in redis")

        url = "https://api.siliconflow.cn/v1/embeddings"
        payload = {
            "model": "BAAI/bge-m3",
            "input": texts,
            "encoding_format": "float"
        }
        headers = {
            'Authorization': 'Bearer ' + embedding_api_key,
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        start_time = time.time()
        response = requests.post(url, json=payload, headers=headers)
        time_take = time.time() - start_time
        if response.status_code != 200:
            logger.error(f"API request failed with status code {response.status_code}: {response.text}")
        response.raise_for_status()
        result = []
        for embedding in response.json().get('data', []):
            result.append(embedding['embedding'])
        token_usage = response.json().get('usage', {
            'total_tokens': 0,
        })
        total_token = token_usage['total_tokens']

        # Track token usage
        track_token_usage(redis_client, total_token, logger)
        logger.info(f"Token usage: {total_token} tokens, time taken: {time_take} seconds")

        return result, time_take, None
    except Exception as e:
        logger.error(f"Failed to get embeddings: {str(e)}")
        return [], 0, str(e)