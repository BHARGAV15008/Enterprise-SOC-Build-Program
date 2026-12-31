"""Setup file for the SOC build program ingestion module."""
from setuptools import setup, find_packages

setup(
    name="soc-build-program",
    version="1.1.0",
    description="Enterprise SOC + Network Operations Platform — Phase 1 ingestion pipeline",
    packages=find_packages(include=["ingestion*"]),
    python_requires=">=3.12",
    install_requires=[
        "fastapi>=0.115.0",
        "uvicorn[standard]>=0.32.0",
        "redis>=5.0.0",
        "asyncpg>=0.30.0",
        "aiohttp>=3.10.0",
        "pydantic>=2.9.0",
    ],
    extras_require={
        "test": [
            "pytest>=8.0.0",
            "pytest-asyncio>=0.24.0",
            "fakeredis>=2.20.0",
            "httpx>=0.27.0",
        ],
    },
)
