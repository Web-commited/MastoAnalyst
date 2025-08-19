from fastapi import Request, Response
from elasticsearch import Elasticsearch, helpers
from embed import get_embeddings
import json
import logging
import time
import re

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def dehtml(html_text):
    clean = re.compile('<.*?>')
    return re.sub(clean, '', html_text)

def sanitize_index_name(name):
    """Sanitize the index name to be valid for Elasticsearch"""
    # Convert to lowercase, replace invalid chars with underscore
    return re.sub(r'[^a-z0-9_]', '_', name.lower())

def create_index_if_not_exists(es_client, index_name):
    """Create index with proper settings and mappings if it doesn't exist"""
    if not es_client.indices.exists(index=index_name):
        logger.info(f"Creating index {index_name} with proper settings and mappings")
        index_settings = {
            "settings": {
                "index": {
                    "number_of_shards": 3,
                    "number_of_replicas": 1,
                }
            },
            "mappings": {
                "properties": {
                    "account": {
                        "properties": {
                            "display_name": {
                                "type": "text",
                                "fields": {
                                    "keyword": {
                                        "type": "keyword",
                                        "ignore_above": 256
                                    }
                                }
                            },
                            "followers_count": {
                                "type": "long"
                            },
                            "username": {
                                "type": "text",
                                "fields": {
                                    "keyword": {
                                        "type": "keyword",
                                        "ignore_above": 256
                                    }
                                }
                            }
                        }
                    },
                    "content": {
                        "type": "text"
                    },
                    "created_at": {
                        "type": "date"
                    },
                    "favourites_count": {
                        "type": "long"
                    },
                    "id": {
                        "type": "text"
                    },
                    "language": {
                        "type": "text"
                    },
                    "reblogs_count": {
                        "type": "long"
                    },
                    "replies_count": {
                        "type": "long"
                    },
                    "semantic_embedding": {
                        "type": "dense_vector",
                        "dims": 1024,
                        "index": True,
                        "similarity": "cosine"
                    },
                    "platform": {
                        "type": "keyword"
                    },
                    "host": {
                        "type": "keyword"
                    }
                }
            }
        }

        try:
            es_client.indices.create(index=index_name, body=index_settings)
            logger.info(f"Successfully created index {index_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to create index {index_name}: {str(e)}")
            return False
    return True

async def process_post(request: Request):
    try:
        # Initialize Elasticsearch client
        es_client = Elasticsearch(
            'https://elasticsearch-master.elastic.svc.cluster.local:9200',
            verify_certs=False,
            ssl_show_warn=False,
            basic_auth=('elastic', 'elastic')
        )

        body = await request.body()
        raw_task_data = body.decode('utf-8') if body else None

        if not raw_task_data or not isinstance(raw_task_data, str):
            return Response(
                content=json.dumps({
                    "status": "error",
                    "error": "Invalid or empty task data",
                    "details": "Request body must be a non-empty string"
                }),
                status_code=400,
                media_type="application/json"
            )

        try:
            # Parse the task data which now contains platform, host, and posts
            task_data = json.loads(raw_task_data)
            platform = task_data.get('platform', 'unknown')
            host = task_data.get('host', 'unknown')
            posts = task_data.get('posts', [])

            if not posts:
                logger.info("No posts to process")
                return Response(
                    content=json.dumps({
                        "status": "empty",
                        "details": "No posts to process"
                    }),
                    status_code=200,
                    media_type="application/json"
                )

            # Create ES index name based on platform and host
            index_name = sanitize_index_name(f"{platform}_{host}")

            # Create index with proper settings if it doesn't exist
            index_created = create_index_if_not_exists(es_client, index_name)
            if not index_created:
                return Response(
                    content=json.dumps({
                        "status": "error",
                        "error": "Failed to create or verify Elasticsearch index",
                        "details": f"Could not create or verify index {index_name}"
                    }),
                    status_code=500,
                    media_type="application/json"
                )

            # Prepare texts for batch embedding
            post_texts = []
            valid_posts = []

            for post in posts:
                dehtml_content = dehtml(post.get('content', ''))
                if dehtml_content.strip():
                    post_texts.append(dehtml_content)
                    valid_posts.append({
                        'post': post,
                        'content': dehtml_content
                    })
                else:
                    logger.info(f"Empty content for post {post.get('id')}, skipping")

            if not valid_posts:
                logger.info("No valid posts with content to process")
                return Response(
                    content=json.dumps({
                        "status": "empty",
                        "details": "No valid posts with content to process"
                    }),
                    status_code=200,
                    media_type="application/json"
                )

            # Get embeddings for all posts in one call
            embeddings, embedding_time_take, embed_error = get_embeddings(post_texts, logger)

            # Prepare documents for bulk indexing
            actions = []
            for i, post_data in enumerate(valid_posts):
                post = post_data['post']
                cleaned_post = {
                    'id': post.get('id'),
                    'created_at': post.get('created_at'),
                    'content': post_data['content'],
                    'account': {
                        'username': post.get('account', {}).get('username'),
                        'display_name': post.get('account', {}).get('display_name'),
                        'followers_count': post.get('account', {}).get('followers_count'),
                    },
                    'language': post.get('language'),
                    'replies_count': post.get('replies_count'),
                    'reblogs_count': post.get('reblogs_count'),
                    'favourites_count': post.get('favourites_count'),
                    'semantic_embedding': embeddings[i] if i < len(embeddings) else [0.0] * 1024,
                    'platform': platform,
                    'host': host
                }

                action = {
                    '_index': index_name,
                    '_id': cleaned_post['id'],
                    '_source': cleaned_post
                }
                actions.append(action)

            # Bulk index to Elasticsearch
            if actions:
                start_index_time = time.time()
                success, failed = helpers.bulk(es_client, actions, stats_only=True)
                index_time_take = time.time() - start_index_time

                logger.info(f"Successfully processed {success} posts, failed: {failed}")

                return Response(
                    content=json.dumps({
                        "status": "success",
                        "processed_count": success,
                        "failed_count": failed,
                        "embedding_time": embedding_time_take,
                        "index_time": index_time_take,
                        "platform": platform,
                        "host": host,
                        "index": index_name,
                        "embed_error": embed_error
                    }),
                    status_code=200,
                    media_type="application/json"
                )
            else:
                return Response(
                    content=json.dumps({
                        "status": "empty",
                        "details": "No valid posts to index"
                    }),
                    status_code=200,
                    media_type="application/json"
                )

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON data: {str(e)}")
            return Response(
                content=json.dumps({
                    "status": "error",
                    "details": str(e)
                }),
                status_code=400,
                media_type="application/json"
            )

    except Exception as e:
        logger.error(f"Error processing posts: {str(e)}")
        return Response(
            content=json.dumps({
                "status": "error",
                "details": str(e)
            }),
            status_code=500,
            media_type="application/json"
        )
