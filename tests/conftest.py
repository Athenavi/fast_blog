# -*- coding: utf-8 -*-
"""
FastBlog Test Configuration

Shared fixtures and configuration for all tests.
"""

import asyncio
import os
from typing import Generator

import pytest

# Set test environment
# WARNING: These test-only secrets are used ONLY for local unit/integration tests.
# They are NOT the same secrets used in production/staging environments.
# The actual production secrets are loaded from environment variables or .env file.
os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-testing-only")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key")
os.environ.setdefault("DB_NAME", "fast_blog_test")

# 连不上服务时用 127.0.0.1 而不是 localhost：
# Windows 下 localhost 会先解析 ::1 再回 IPv4，一次 `asyncpg.connect` 从 ~2s 变成 ~4s；
# 无 Docker 的本机跑测试时，凡是走到 DB/Redis 的用例都会因此白等（实测单个测试 17s）。
os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("REDIS_HOST", "127.0.0.1")


@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_config() -> dict:
    """Test configuration dictionary."""
    return {
        "database_url": os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/fast_blog_test"
        ),
        "redis_url": os.getenv("REDIS_URL", "redis://127.0.0.1:6379/1"),
        "secret_key": "test-secret-key-for-testing-only",
    }


# Markers for test categorization
def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "slow: Slow tests")
