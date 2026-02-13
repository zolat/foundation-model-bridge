import { AFMBClient } from "../../typescript-sdk/dist/index.js";

const invoiceSchema = {
  type: "object",
  properties: {
    vendor: { type: "string" },
    total: { type: "number" }
  },
  required: ["vendor", "total"]
};

const worker = process.env.AFMB_WORKER_PATH ?? "afmb-worker";
const client = new AFMBClient({ workerCmd: [worker] });
await client.start();

const result = await client.generateStructured({
  prompt: "Extract invoice fields",
  schema: invoiceSchema,
  tags: { use_case: "invoice_extraction" }
});

console.log(result.object);
await client.close();
