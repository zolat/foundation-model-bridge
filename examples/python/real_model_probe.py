import os

from afmb import AFMBSyncClient


def main() -> None:
    worker_path = os.environ.get("AFMB_WORKER_PATH", "afmb-worker")
    with AFMBSyncClient(worker_cmd=[worker_path]) as client:
        models = client.list_models()
        print("models:", models)
        try:
            result = client.generate(
                prompt="Classify this text in one short label: user forgot password",
                tags={"use_case": "content_tagging"},
            )
            print("response:", result.text)
        except Exception as exc:
            print("generation error:", exc)


if __name__ == "__main__":
    main()
