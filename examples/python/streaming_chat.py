import asyncio
import os

from afmb import AFMBClient


async def main() -> None:
    worker_path = os.environ.get("AFMB_WORKER_PATH", "afmb-worker")
    async with AFMBClient(worker_cmd=[worker_path]) as client:
        async for event in client.stream_generate(prompt="Write a short greeting"):
            if event.type == "token" and event.payload:
                print(event.payload.get("text", ""), end="")
        print()


if __name__ == "__main__":
    asyncio.run(main())
