import asyncio, random

async def retry_async(fn, attempts=3, base=1.0):
    last_err = None
    for i in range(attempts):
        try:
            return await fn()
        except Exception as e:
            last_err = e
            if i < attempts - 1:
                await asyncio.sleep(base * (2 ** i) + random.uniform(0, 0.5))
    raise last_err
