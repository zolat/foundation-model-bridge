import asyncio
import os

from pydantic import BaseModel

from afmb import AFMBClient


class Invoice(BaseModel):
    vendor: str
    total: float


async def main() -> None:
    worker_path = os.environ.get("AFMB_WORKER_PATH", "afmb-worker")
    async with AFMBClient(worker_cmd=[worker_path]) as client:
        result = await client.generate_structured(
            prompt="Extract invoice fields",
            schema=Invoice,
            tags={"use_case": "invoice_extraction"},
        )
        print(result.object)


if __name__ == "__main__":
    asyncio.run(main())
