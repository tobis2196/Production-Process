import importlib.util
from pathlib import Path
import sys
from unittest.mock import Mock


MODULE_PATH = (
    Path(__file__).parents[1]
    / "video-catalog-svc"
    / "shared"
    / "redis_connection.py"
)
SPEC = importlib.util.spec_from_file_location("video_catalog_redis_connection", MODULE_PATH)
redis_connection = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = redis_connection
SPEC.loader.exec_module(redis_connection)
create_redis_client = redis_connection.create_redis_client


def test_uses_sentinel_when_hosts_are_configured(monkeypatch):
    sentinel = Mock()
    sentinel.master_for.return_value = "sentinel-client"
    sentinel_class = Mock(return_value=sentinel)
    monkeypatch.setattr("video_catalog_redis_connection.Sentinel", sentinel_class)
    monkeypatch.setenv("REDIS_SENTINEL_HOSTS", "sentinel-0:26379,sentinel-1:26380")
    monkeypatch.setenv("REDIS_MASTER_NAME", "video-primary")
    monkeypatch.setenv("REDIS_PASSWORD", "test-password")

    client = create_redis_client(db=1)

    assert client == "sentinel-client"
    sentinel_class.assert_called_once_with(
        [("sentinel-0", 26379), ("sentinel-1", 26380)], socket_timeout=2
    )
    assert sentinel.master_for.call_args.args[0] == "video-primary"
    assert sentinel.master_for.call_args.kwargs["db"] == 1
    assert sentinel.master_for.call_args.kwargs["password"] == "test-password"


def test_uses_default_sentinel_port(monkeypatch):
    sentinel = Mock()
    sentinel.master_for.return_value = "sentinel-client"
    sentinel_class = Mock(return_value=sentinel)
    monkeypatch.setattr("video_catalog_redis_connection.Sentinel", sentinel_class)
    monkeypatch.setenv("REDIS_SENTINEL_HOSTS", "redis-ha-sentinel")

    create_redis_client()

    sentinel_class.assert_called_once_with(
        [("redis-ha-sentinel", 26379)], socket_timeout=2
    )


def test_uses_direct_redis_for_local_development(monkeypatch):
    direct_client = Mock()
    redis_class = Mock(return_value=direct_client)
    monkeypatch.setattr("video_catalog_redis_connection.redis.Redis", redis_class)
    monkeypatch.delenv("REDIS_SENTINEL_HOSTS", raising=False)
    monkeypatch.setenv("REDIS_HOST", "video-db")
    monkeypatch.setenv("REDIS_PORT", "6380")

    client = create_redis_client()

    assert client == direct_client
    assert redis_class.call_args.kwargs["host"] == "video-db"
    assert redis_class.call_args.kwargs["port"] == 6380


def test_can_return_binary_values_for_flask_sessions(monkeypatch):
    redis_class = Mock(return_value="binary-client")
    monkeypatch.setattr("video_catalog_redis_connection.redis.Redis", redis_class)
    monkeypatch.delenv("REDIS_SENTINEL_HOSTS", raising=False)

    client = create_redis_client(db=1, decode_responses=False)

    assert client == "binary-client"
    assert redis_class.call_args.kwargs["decode_responses"] is False
