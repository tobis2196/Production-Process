"""Create either a Sentinel-aware or direct Redis connection."""

import os

import redis
from redis.sentinel import Sentinel


def create_redis_client(db=0, decode_responses=True):
    password = os.getenv("REDIS_PASSWORD")
    sentinel_hosts = os.getenv("REDIS_SENTINEL_HOSTS", "").strip()

    if sentinel_hosts:
        nodes = []
        for address in sentinel_hosts.split(","):
            host, _, port = address.strip().partition(":")
            nodes.append((host, int(port or "26379")))

        sentinel = Sentinel(nodes, socket_timeout=2)
        return sentinel.master_for(
            os.getenv("REDIS_MASTER_NAME", "mymaster"),
            password=password,
            db=db,
            decode_responses=decode_responses,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=10,
        )

    return redis.Redis(
        host=os.getenv("REDIS_HOST", "video-db"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=password,
        db=db,
        decode_responses=decode_responses,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=10,
    )
