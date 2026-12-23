import os
import asyncpg
from contextlib import asynccontextmanager

class Database:
    def __init__(self, url):
        self.url = url
        self.pool = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(self.url)

    async def close(self):
        if self.pool:
            await self.pool.close()

    async def upsert_user(self, uid, username, first_name):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO users (id, username, first_name)
                VALUES ($1, $2, $3)
                ON CONFLICT (id) DO UPDATE SET username=$2, first_name=$3
            """, uid, username, first_name)

    async def increment_downloads(self, uid):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET downloads = downloads + 1 WHERE id=$1", uid
            )
