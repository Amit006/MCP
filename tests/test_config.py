import os
from unittest.mock import patch


def test_settings_loads_from_env():
    with patch.dict(os.environ, {
        "ANTHROPIC_API_KEY": "test-key",
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": "pass",
        "REDIS_URL": "redis://localhost:6379",
        "JWT_SECRET": "secret-32-chars-minimum-for-hs256x",
    }):
        import importlib, app.core.config as m
        importlib.reload(m)
        s = m.Settings()
        assert s.anthropic_api_key == "test-key"
        assert s.jwt_algorithm == "HS256"
        assert s.access_token_expire_minutes == 30
