import { AFMBClient } from "../../typescript-sdk/dist/index.js";

const worker = process.env.AFMB_WORKER_PATH ?? "afmb-worker";
const client = new AFMBClient({ workerCmd: [worker] });
await client.start();

for await (const event of client.streamGenerate({ prompt: "Write a short greeting" })) {
  if (event.type === "token" && event.payload) {
    process.stdout.write(String(event.payload.text ?? ""));
  }
}

process.stdout.write("\n");
await client.close();
