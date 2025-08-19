from fastapi import Request, Response
from redis_client import get_redis_client
import redis
import json
import asyncio
import logging
from datetime import datetime, timezone
from mastodon import Mastodon, MastodonNetworkError, MastodonRatelimitError, MastodonAPIError, MastodonNotFoundError, MastodonInternalServerError, MastodonBadGatewayError, MastodonServiceUnavailableError, MastodonGatewayTimeoutError
import time
import os
import requests

# Configure logging
logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())

# Constants
FETCHED_DATA_QUEUE_PREFIX = os.environ.get("FETCHED_DATA_QUEUE_PREFIX", "fetched_posts")
MASTODON_PAGE_LIMIT = int(os.environ.get("MASTODON_PAGE_LIMIT", "40"))
RATE_LIMIT_WAIT_S = int(os.environ.get("RATE_LIMIT_WAIT_S", "60"))  # Default 60s

NETWORK_ERROR_WAIT_S = int(os.environ.get("NETWORK_ERROR_WAIT_S", "30"))  # Default 30s
MAX_NETWORK_ERRORS = int(os.environ.get("MAX_NETWORK_ERRORS", "10"))  # Default 10

CONFIG_KEY = os.environ.get("CONFIG_KEY", "config")

def dump_post(post):
    return json.dumps(post, default=lambda o: o.isoformat() if isinstance(o, datetime) else None)

async def process_day_crawl_task(request: Request):
    """
    Processes a Mastodon crawling task for a specific day.
    Expects request body to be 'platform:host:YYYY-MM-DD' string.
    Uploads each page of data to Redis as it's fetched.
    """
    logger.info("DayCrawler API endpoint invoked")

    # Parse the request body
    try:
        body = await request.body()
        raw_task_data = body.decode('utf-8') if body else None

        if not raw_task_data or not isinstance(raw_task_data, str):
            logger.error("Crawler: Received invalid or empty task data")
            return Response(
                content=json.dumps({"error": "Invalid or empty task data"}),
                status_code=400,
                media_type="application/json"
            )

        logger.info(f"Crawler: Received task reference: {raw_task_data}")

        # Parse task reference
        parts = raw_task_data.strip().split(':')
        if len(parts) != 3:
            logger.error(f"Crawler: Invalid task reference format: {raw_task_data}")
            return Response(
                content=json.dumps({"error": "Invalid task reference format"}),
                status_code=400,
                media_type="application/json"
            )

        platform, host, day_string = parts
        day_tasks_key = f"day_tasks:{platform}:{host}"
        fetched_data_key = f"{FETCHED_DATA_QUEUE_PREFIX}:{platform}:{host}"

        if platform != "mastodon":
            logger.error(f"Crawler: Unsupported platform {platform} in task: {raw_task_data}")
            return Response(
                content=json.dumps({"error": f"Unsupported platform: {platform}"}),
                status_code=400,
                media_type="application/json"
            )

        # Initialize Redis client
        try:
            redis_client = get_redis_client()
        except redis.exceptions.ConnectionError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            return Response(
                content=json.dumps({"error": "Service temporarily unavailable (Redis)"}),
                status_code=503,
                media_type="application/json"
            )

        # Log the task start
        redis_client.lpush("log", f"DayCrawler processing task: {raw_task_data}")

        # Update task status to running
        try:
            current_val_json_bytes = redis_client.hget(day_tasks_key, day_string)
            if current_val_json_bytes:
                current_task_details = json.loads(current_val_json_bytes)

                updated_details = current_task_details.copy()
                updated_details['status'] = 'running'
                updated_details['worker_id'] = f"fastapi-{os.getpid()}"
                updated_details['run_started_at'] = datetime.now(timezone.utc).isoformat()
                updated_details['attempts'] = updated_details.get('attempts', 0) + 1
                updated_details['last_updated'] = datetime.now(timezone.utc).isoformat()
                updated_details['last_error'] = None  # Clear previous error

                redis_client.hset(day_tasks_key, day_string, json.dumps(updated_details))
                logger.info(f"Crawler: Updated task status to running for {raw_task_data}")
        except Exception as e:
            logger.warning(f"Crawler: Could not update task status to running: {e}")
            # Continue processing even if status update fails

        # --- Execute Fetching Logic ---
        fetch_error = None
        posts_fetched_count = 0

        use_proxy = False
        proxy_url = None

        # redis get config
        try:
            proxy_url = redis_client.hget(CONFIG_KEY, "proxy_url")
            if proxy_url and proxy_url.startswith("http"):
                use_proxy = True
        except Exception as e:
            logger.warning(f"Crawler: Could not get config from Redis: {e}")

        try:
            day_start_dt = datetime.strptime(day_string, '%Y-%m-%d').replace(tzinfo=timezone.utc)
            day_end_dt = day_start_dt.replace(hour=23, minute=59, second=59, microsecond=999999)

            logger.info(f"Crawler: Fetching for {host}, Day: {day_string} (UTC)")

            # Initialize Mastodon client
            masto = Mastodon(api_base_url=f"https://{host}")

            min_id = day_start_dt
            max_id = day_end_dt

            network_error_count = 0

            while True:
                try:
                    if use_proxy:
                        logger.info(f"Crawler: Using proxy {proxy_url}")
                        session = requests.Session()
                        session.proxies.update({
                            'http': proxy_url,
                            'https': proxy_url
                        })
                        health_check = session.get('https://health.zeabur.app/')
                        if health_check.status_code != 200:
                            logger.warning(f"Crawler: Proxy {proxy_url} is not healthy")
                        else:
                            logger.info(f"Crawler: Proxy {proxy_url} is healthy, IP: {health_check.text}")
                            masto = Mastodon(api_base_url=f"https://{host}", session=session)
                    else:
                        logger.info("Crawler: Not using proxy")

                    # Fetch public timeline page
                    page = masto.timeline_public(
                        min_id=min_id,
                        max_id=max_id,
                        local=True,
                        remote=False,
                        limit=MASTODON_PAGE_LIMIT
                    )
                    logger.debug(f"Crawler: Fetched page with {len(page)} statuses.")

                    if not page or len(page) == 0:
                        logger.info(f"Crawler: Empty page received for {host}, Day: {day_string}. Stopping.")
                        break

                    oldest_id_in_page = page[0]['id']

                    # pipe = redis_client.pipeline(transaction=False)
                    # for post in page:
                    #     try:
                    #         post_json = dump_post(post)
                    #         pipe.lpush(fetched_data_key, post_json)
                    #         posts_fetched_count += 1

                    #     except Exception as parse_err:
                    #         logger.warning(f"Crawler: Error processing status {post.get('id')}: {parse_err}")
                    #         continue

                    # batch upload posts
                    redis_client.lpush(FETCHED_DATA_QUEUE_PREFIX, dump_post({
                        'platform': platform,
                        'host': host,
                        'posts': page
                    }))
                    posts_fetched_count += len(page)

                    # Update max_id for next iteration
                    min_id = oldest_id_in_page
                    network_error_count = 0
                    # pipe.execute()

                except MastodonRatelimitError:
                    logger.warning(f"Crawler: Rate limit hit for {host}. Waiting {RATE_LIMIT_WAIT_S}s...")
                    await asyncio.sleep(RATE_LIMIT_WAIT_S)  # Use asyncio.sleep in async context
                    # Loop continues, retries same page
                except (MastodonInternalServerError, MastodonBadGatewayError, MastodonServiceUnavailableError, MastodonGatewayTimeoutError) as e:
                    network_error_count += 1
                    if network_error_count > MAX_NETWORK_ERRORS:
                        logger.error(f"Crawler: Max network errors reached for {host}, Day: {day_string}")
                        fetch_error = str(e)
                        break
                    logger.warning(f"Crawler: Mastodon API/Network error fetching page for {host}: {e}, retrying...")
                    await asyncio.sleep(NETWORK_ERROR_WAIT_S)
                    # Loop continues, retries same page
                except (MastodonNetworkError, MastodonAPIError, MastodonNotFoundError) as e:
                    logger.error(f"Crawler: Mastodon API/Network error fetching page for {host}: {e}")
                    fetch_error = str(e)
                    break  # Exit pagination loop on persistent API errors
                except Exception as e:
                    logger.exception(f"Crawler: Unexpected error during Mastodon API call for {host}: {e}")
                    fetch_error = str(e)
                    break  # Exit pagination loop

            # End while continue_paging
            logger.info(f"Crawler: Successfully finished fetching for {host}, Day: {day_string}. Total Posts: {posts_fetched_count}")

        except Exception as e:
            logger.exception(f"Crawler: FAILED fetching for {host}, Day: {day_string}. Error: {e}")
            fetch_error = str(e)

        # --- Update Final Task Status ---
        try:
            current_val_json_bytes = redis_client.hget(day_tasks_key, day_string)
            if current_val_json_bytes:
                current_task_details = json.loads(current_val_json_bytes)

                final_details = current_task_details.copy()
                final_details['status'] = "failed" if fetch_error else "completed"
                final_details['run_ended_at'] = datetime.now(timezone.utc).isoformat()
                final_details['last_error'] = fetch_error[:500] if fetch_error else None  # Truncate error
                final_details['posts_fetched'] = posts_fetched_count
                final_details['last_updated'] = datetime.now(timezone.utc).isoformat()

                redis_client.hset(day_tasks_key, day_string, json.dumps(final_details))
                logger.info(f"Crawler: Final status updated for {raw_task_data} to '{final_details['status']}'")
        except Exception as e:
            logger.exception(f"Crawler: Failed to update final status for {raw_task_data}: {e}")

        # Return appropriate response
        if fetch_error:
            return Response(
                content=json.dumps({
                    "status": "failed",
                    "error": fetch_error[:500],
                    "posts_fetched": posts_fetched_count
                }),
                status_code=500 if posts_fetched_count == 0 else 207,  # 207 Multi-Status if partial success
                media_type="application/json"
            )
        else:
            return Response(
                content=json.dumps({
                    "status": "completed",
                    "posts_fetched": posts_fetched_count,
                    "message": f"Successfully processed {raw_task_data}",
                    "completed_at": datetime.now(timezone.utc).isoformat()
                }),
                status_code=200,
                media_type="application/json"
            )

    except Exception as e:
        logger.exception(f"Crawler: Unhandled error processing request: {e}")
        return Response(
            content=json.dumps({"error": f"Internal server error: {str(e)}"}),
            status_code=500,
            media_type="application/json"
        )
