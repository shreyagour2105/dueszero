"""Small, bounded retry budget for read-only provider requests."""
import asyncio

import httpx


async def post(client, url, *, budget, **kwargs):
    async with asyncio.timeout(budget):
        for attempt in range(2):
            try:
                async with asyncio.timeout(budget * 0.6):
                    response = await client.post(url, **kwargs)
                    response.raise_for_status()
                    return response
            except httpx.HTTPStatusError as error:
                transient = error.response.status_code in {429, 502, 503, 504}
                if attempt or not transient:
                    raise
            except (httpx.ConnectError, httpx.TimeoutException, TimeoutError):
                if attempt:
                    raise
            await asyncio.sleep(0.25)
