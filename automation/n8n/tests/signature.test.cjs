const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHmac } = require("node:crypto");
const workflow = require("../dueszero-recovery-webhook.json");

for (const node of workflow.nodes.filter((item) => item.type === "n8n-nodes-base.code")) {
  test(node.name, () => {
    const verify = new Function("require", "$input", "$env", node.parameters.jsCode);
    const secret = "test-only-webhook-secret";
    const event = node.name.replace("Validate ", "");
    const send = (signed, signature) => verify(require, {
      first: () => ({ json: { body: { signed }, headers: { "x-dueszero-signature": signature } } }),
    }, { N8N_WEBHOOK_SECRET: secret })[0].json;
    const sign = (value) => createHmac("sha256", secret).update(value).digest("hex");
    const packet = { event, event_id: "fixture-id", sent_at: Math.floor(Date.now() / 1000), payload: { test: true } };
    const signed = JSON.stringify(packet);
    assert.equal(send(signed, sign(signed)).code, 200);
    assert.equal(send(signed.replace("fixture-id", "tampered"), sign(signed)).code, 401);
    const stale = JSON.stringify({ ...packet, sent_at: packet.sent_at - 301 });
    assert.equal(send(stale, sign(stale)).code, 401);
    const wrong = JSON.stringify({ ...packet, event: "different.event" });
    assert.equal(send(wrong, sign(wrong)).code, 401);
  });
}
