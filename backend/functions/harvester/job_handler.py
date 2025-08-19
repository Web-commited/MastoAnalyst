from fastapi import logger, Request, Response
import json
import uuid
import os
from redis_client import get_redis_client
from datetime import datetime, timedelta, timezone
import redis

logger = logger.logger
TASK_QUEUE_NAME = os.environ.get("TASK_QUEUE_NAME", "pending_day_tasks_queue")

# --- Helper Functions ---
def validate_date_str(date_str: str) -> bool:
    try:
        datetime.strptime(date_str, '%Y-%m-%d')
        return True
    except ValueError:
        return False

# --- Main Function ---
async def create_job(request: Request):
    logger.info("RECEIVED JOB REQUEST")
    request_json = await request.json()
    try:
        start_date_str = request_json["start_date"]
        end_date_str = request_json["end_date"]
        host = request_json["host"]
        platform = request_json.get("platform", "mastodon").lower()
    except KeyError as e:
        return Response(json.dumps({
            "error": f"Missing required parameter: {str(e)}"
        }), status_code=400)

    # --- Validation ---
    if not all([start_date_str, end_date_str, host]):
        return Response(json.dumps({
            "error": "Missing parameters (start_date, end_date, host required)"
        }), status_code=400)
    if not validate_date_str(start_date_str) or not validate_date_str(end_date_str):
        return Response(json.dumps({
            "error": "Invalid date format (use YYYY-MM-DD)"
        }), status_code=400)
    if platform != "mastodon":
        return Response(json.dumps({
            "error": f"Unsupported platform: {platform}"
        }), status_code=400)

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
        today_utc = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    except ValueError:
        return Response(json.dumps({
            "error": "Invalid date values"
        }), status_code=400) # Should be caught by validate_date_str

    if start_date > end_date:
        return Response(json.dumps({
            "error": "Start date must be <= end date"
        }), status_code=400)
    if end_date >= today_utc:
        logger.warning(f"Job rejected: End date {end_date_str} is not fully completed in UTC.")
        return Response(json.dumps({
            "error": f"DAY NOT FINISHED: End date {end_date_str} must be before today ({today_utc.strftime('%Y-%m-%d')}) UTC."
        }), status_code=400)

    try:
        redis_client = get_redis_client()
    except redis.exceptions.ConnectionError as e:
        logger.error(f"Failed to connect to Redis: {e}")
        return Response(json.dumps({
            "error": "Service temporarily unavailable (Redis)"
        }), status_code=503)
    except Exception as e:
        logger.error(f"Failed to connect to Redis: {e}")
        return Response(json.dumps({
            "error": "Internal Server Error (Redis init)"
        }), status_code=500)

    job_id = str(uuid.uuid4())
    job_key = f"job:{job_id}"
    day_tasks_key = f"day_tasks:{platform}:{host}"
    days_to_process = []
    current_date = start_date
    while current_date <= end_date:
        days_to_process.append(current_date.strftime('%Y-%m-%d'))
        current_date += timedelta(days=1)

    logger.info(f"Job {job_id}: Processing dates {', '.join(days_to_process)} for {platform}:{host}")

    try:
        # Store job info
        job_info = {
            "job_id": job_id, "start_date": start_date_str, "end_date": end_date_str,
            "host": host, "platform": platform, "status": "queued",
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "total_days": len(days_to_process)
        }
        redis_client.hset(job_key, mapping=job_info)

        # Pipeline HSETNX for day tasks
        pipe = redis_client.pipeline()
        for day_string in days_to_process:
            task_value = { "status": "pending", "job_id": job_id, "attempts": 0, "last_updated": datetime.now(timezone.utc).isoformat() }
            pipe.hsetnx(day_tasks_key, day_string, json.dumps(task_value))
        results = pipe.execute() # List of 0 or 1 for each hsetnx

        # Pipeline LPUSH for newly added tasks
        queue_pipe = redis_client.pipeline()
        tasks_added_count = 0
        tasks_queued_count = 0
        for i, day_string in enumerate(days_to_process):
            if results[i] == 1: # 1 means newly set
                tasks_added_count += 1
                tasks_queued_count += 1
                task_reference = f"{platform}:{host}:{day_string}"
                logger.info(f"Job {job_id}: Queuing task for {day_string}")
                queue_pipe.lpush(TASK_QUEUE_NAME, task_reference)

        if tasks_queued_count > 0:
            queue_pipe.execute()

        logger.info(f"Job {job_id}: {tasks_added_count} new day tasks created. {tasks_queued_count} tasks queued.")

        # Update job status
        final_job_status = 'queued'
        if tasks_added_count > 0: final_job_status = 'processing'
        else: final_job_status = 'completed' # No days requested?
        redis_client.hset(job_key, "status", final_job_status)

        return Response(json.dumps({
            "job_id": job_id,
            "message": f"Job accepted. {tasks_added_count} new tasks created.",
            "initial_status": final_job_status
        }), status_code=202)

    except redis.exceptions.RedisError as e:
        logger.exception(f"JobHandler POST /jobs: Redis error during job creation for {job_id}: {e}")
        # Attempt cleanup?
        try:
            redis_client.delete(job_key)
        except:
            pass
        return Response(json.dumps({
            "error": "Failed to create job state in Redis"
        }), status_code=500)
    except Exception as e:
        logger.exception(f"JobHandler POST /jobs: Unexpected error creating job {job_id}: {e}")
        try:
            redis_client.delete(job_key)
        except:
            pass
        return Response(json.dumps({
            "error": "Internal server error during job creation"
        }), status_code=500)


async def check_job(request: Request):
    logger.info("RECEIVED JOB CHECK REQUEST")
    try:
        id = request.query_params["id"]
    except KeyError:
        return Response(json.dumps({
            "error": "Missing required parameter: id"
        }), status_code=400)

    try:
        redis_client = get_redis_client()
    except redis.exceptions.ConnectionError as e:
        logger.error(f"JobHandler GET /jobs/{id}: Redis connection failed: {e}")
        return Response(json.dumps({
            "error": "Service temporarily unavailable (Redis)"
        }), status_code=503)
    except Exception as e:
        logger.error(f"JobHandler GET /jobs/{id}: Failed to get Redis client: {e}")
        return Response(json.dumps({
            "error": "Internal Server Error (Redis init)"
        }), status_code=500)

    job_key = f"job:{id}"
    logger.info(f"Checking job status for {id}")

    try:
        job_info_raw = redis_client.hgetall(job_key)
        if not job_info_raw:
            return Response(json.dumps({
                "error": "Job not found"
            }), status_code=404)
        job_info = {k: v for k, v in job_info_raw.items()}
        job_info['total_days'] = int(job_info.get('total_days', 0))

        start_date_str = job_info.get('start_date')
        end_date_str = job_info.get('end_date')
        host = job_info.get('host')
        platform = job_info.get('platform')

        if not all([start_date_str, end_date_str, host, platform]):
            return Response(json.dumps({
                "error": "Incomplete job data found"
            }), status_code=500)

        day_tasks_key = f"day_tasks:{platform}:{host}"
        days_to_process = []
        try:
             start_date = datetime.strptime(start_date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
             end_date = datetime.strptime(end_date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc)
             current_date = start_date
             while current_date <= end_date:
                days_to_process.append(current_date.strftime('%Y-%m-%d'))
                current_date += timedelta(days=1)
        except ValueError:
            logger.error(f"Job {id} has invalid dates: {start_date_str}, {end_date_str}")
            return Response(json.dumps({
                "error": "Invalid date format in stored job data"
            }), status_code=500)

        # Get all day statuses
        day_statuses_detail = {}
        completed_count, pending_count, running_count, failed_count = 0, 0, 0, 0
        if days_to_process:
            day_statuses_raw = redis_client.hmget(day_tasks_key, days_to_process)
            for i, day_str in enumerate(days_to_process):
                status_json = day_statuses_raw[i]
                day_status = "unknown"
                details = None
                if status_json:
                    try:
                        details = json.loads(status_json)
                        day_status = details.get("status", "unknown")
                    except json.JSONDecodeError:
                        logger.warning(f"Failed to parse status JSON for {day_str} in job {id}")
                        day_status = "error_parsing"
                else:
                    logger.warning(f"Status missing for expected day {day_str} in job {id}")

                day_statuses_detail[day_str] = details if details else {"status": day_status}
                if day_status == "completed": completed_count += 1
                elif day_status == "pending": pending_count += 1
                elif day_status == "running": running_count += 1
                elif day_status == "failed": failed_count += 1

        # Update overall status
        overall_status = job_info.get('status', 'unknown')
        total_days = len(days_to_process)
        if total_days > 0 and (completed_count + failed_count == total_days):
            overall_status = "completed_with_errors" if failed_count > 0 else "completed"
        elif running_count > 0 or pending_count > 0:
             overall_status = "processing"
        elif overall_status in ['evaluation_needed', 'queued']:
             overall_status = "stalled_or_duplicate"

        if overall_status != job_info.get('status'):
            redis_client.hset(job_key, "status", overall_status)
            job_info['status'] = overall_status

        return Response(json.dumps({
            **job_info,
            "progress": {
                "total_days": total_days,
                "completed_days": completed_count,
                "pending_days": pending_count,
                "running_days": running_count,
                "failed_days": failed_count,
                "days_status": day_statuses_detail
            }
        }), status_code=200)
    except Exception as e:
        logger.error(f"Failed to get job status: {e}")
        return Response(json.dumps({
            "error": "Internal Server Error (Redis)"
        }), status_code=500)

def main(request: Request):
    return Response(content="Hello, World!", status_code=200)