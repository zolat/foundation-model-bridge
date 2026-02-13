import { AFMBClient } from "../../typescript-sdk/dist/index.js";

const worker = process.env.AFMB_WORKER_PATH ?? "afmb-worker";
const client = new AFMBClient({ workerCmd: [worker] });

await client.start();
const models = await client.listModels();
console.log("models:", models);

try {
  const result = await client.generate({
    prompt: "Classify this text in one short label: user forgot password",
    tags: { use_case: "content_tagging" }
  });
  console.log("response:", result.text);
} catch (error) {
  console.log("generation error:", String(error));
}

await client.close();
