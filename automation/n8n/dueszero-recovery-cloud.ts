import { workflow, node, trigger, expr } from '@n8n/workflow-sdk';

const event0Step0 = trigger({
  type: 'n8n-nodes-base.webhook', version: 2.2,
  config: { name: "Recovery Reminder", position: [0, 0], parameters: {
  "httpMethod": "POST",
  "path": "dueszero-reminder.sent",
  "responseMode": "responseNode"
},
    output: [{"body":{"signed":"sample"},"headers":{"x-dueszero-signature":"sample"}}] }
});

const event0Step1 = node({
  type: 'n8n-nodes-base.httpRequest', version: 4.2,
  config: { name: "Verify Recovery Reminder", position: [280, 0], parameters: {
  "method": "POST",
  "url": expr("{{ ($vars.DUESZERO_BACKEND_ORIGIN || 'https://dueszero.invalid').replace(/\\/$/, '') + '/api/v1/integrations/n8n/receipts/reminder.sent' }}"),
  "sendHeaders": true,
  "headerParameters": {
    "parameters": [
      {
        "name": "x-dueszero-signature",
        "value": expr("{{ $json.headers['x-dueszero-signature'] || '' }}")
      }
    ]
  },
  "sendBody": true,
  "specifyBody": "json",
  "jsonBody": expr("{{ JSON.stringify({ signed: $json.body?.signed ?? '' }) }}"),
  "options": {
    "redirect": {
      "redirect": {
        "followRedirects": false
      }
    },
    "response": {
      "response": {
        "fullResponse": true,
        "neverError": true,
        "responseFormat": "json"
      }
    },
    "timeout": 8000
  }
},
    output: [{"statusCode":200,"body":{"accepted":true,"event_id":"sample"}}] }
});

const event0Step2 = node({
  type: 'n8n-nodes-base.respondToWebhook', version: 1.5,
  config: { name: "Acknowledge Recovery Reminder", position: [560, 0], parameters: {
  "respondWith": "json",
  "responseBody": expr("{{ JSON.stringify($json.statusCode === 200 ? $json.body : { accepted: false }) }}"),
  "options": {
    "responseCode": expr("{{ [200, 400, 401, 409, 422].includes($json.statusCode) ? $json.statusCode : 502 }}")
  }
},
    output: [{"accepted":true,"event_id":"sample"}] }
});

const event1Step0 = trigger({
  type: 'n8n-nodes-base.webhook', version: 2.2,
  config: { name: "Buyer Dispute", position: [0, 220], parameters: {
  "httpMethod": "POST",
  "path": "dueszero-case.disputed",
  "responseMode": "responseNode"
},
    output: [{"body":{"signed":"sample"},"headers":{"x-dueszero-signature":"sample"}}] }
});

const event1Step1 = node({
  type: 'n8n-nodes-base.httpRequest', version: 4.2,
  config: { name: "Verify Buyer Dispute", position: [280, 220], parameters: {
  "method": "POST",
  "url": expr("{{ ($vars.DUESZERO_BACKEND_ORIGIN || 'https://dueszero.invalid').replace(/\\/$/, '') + '/api/v1/integrations/n8n/receipts/case.disputed' }}"),
  "sendHeaders": true,
  "headerParameters": {
    "parameters": [
      {
        "name": "x-dueszero-signature",
        "value": expr("{{ $json.headers['x-dueszero-signature'] || '' }}")
      }
    ]
  },
  "sendBody": true,
  "specifyBody": "json",
  "jsonBody": expr("{{ JSON.stringify({ signed: $json.body?.signed ?? '' }) }}"),
  "options": {
    "redirect": {
      "redirect": {
        "followRedirects": false
      }
    },
    "response": {
      "response": {
        "fullResponse": true,
        "neverError": true,
        "responseFormat": "json"
      }
    },
    "timeout": 8000
  }
},
    output: [{"statusCode":200,"body":{"accepted":true,"event_id":"sample"}}] }
});

const event1Step2 = node({
  type: 'n8n-nodes-base.respondToWebhook', version: 1.5,
  config: { name: "Acknowledge Buyer Dispute", position: [560, 220], parameters: {
  "respondWith": "json",
  "responseBody": expr("{{ JSON.stringify($json.statusCode === 200 ? $json.body : { accepted: false }) }}"),
  "options": {
    "responseCode": expr("{{ [200, 400, 401, 409, 422].includes($json.statusCode) ? $json.statusCode : 502 }}")
  }
},
    output: [{"accepted":true,"event_id":"sample"}] }
});

const event2Step0 = trigger({
  type: 'n8n-nodes-base.webhook', version: 2.2,
  config: { name: "Owner Approval Request", position: [0, 440], parameters: {
  "httpMethod": "POST",
  "path": "dueszero-approval.requested",
  "responseMode": "responseNode"
},
    output: [{"body":{"signed":"sample"},"headers":{"x-dueszero-signature":"sample"}}] }
});

const event2Step1 = node({
  type: 'n8n-nodes-base.httpRequest', version: 4.2,
  config: { name: "Verify Owner Approval Request", position: [280, 440], parameters: {
  "method": "POST",
  "url": expr("{{ ($vars.DUESZERO_BACKEND_ORIGIN || 'https://dueszero.invalid').replace(/\\/$/, '') + '/api/v1/integrations/n8n/receipts/approval.requested' }}"),
  "sendHeaders": true,
  "headerParameters": {
    "parameters": [
      {
        "name": "x-dueszero-signature",
        "value": expr("{{ $json.headers['x-dueszero-signature'] || '' }}")
      }
    ]
  },
  "sendBody": true,
  "specifyBody": "json",
  "jsonBody": expr("{{ JSON.stringify({ signed: $json.body?.signed ?? '' }) }}"),
  "options": {
    "redirect": {
      "redirect": {
        "followRedirects": false
      }
    },
    "response": {
      "response": {
        "fullResponse": true,
        "neverError": true,
        "responseFormat": "json"
      }
    },
    "timeout": 8000
  }
},
    output: [{"statusCode":200,"body":{"accepted":true,"event_id":"sample"}}] }
});

const event2Step2 = node({
  type: 'n8n-nodes-base.respondToWebhook', version: 1.5,
  config: { name: "Acknowledge Owner Approval Request", position: [560, 440], parameters: {
  "respondWith": "json",
  "responseBody": expr("{{ JSON.stringify($json.statusCode === 200 ? $json.body : { accepted: false }) }}"),
  "options": {
    "responseCode": expr("{{ [200, 400, 401, 409, 422].includes($json.statusCode) ? $json.statusCode : 502 }}")
  }
},
    output: [{"accepted":true,"event_id":"sample"}] }
});

const event3Step0 = trigger({
  type: 'n8n-nodes-base.webhook', version: 2.2,
  config: { name: "Owner Approval Decision", position: [0, 660], parameters: {
  "httpMethod": "POST",
  "path": "dueszero-approval.decided",
  "responseMode": "responseNode"
},
    output: [{"body":{"signed":"sample"},"headers":{"x-dueszero-signature":"sample"}}] }
});

const event3Step1 = node({
  type: 'n8n-nodes-base.httpRequest', version: 4.2,
  config: { name: "Verify Owner Approval Decision", position: [280, 660], parameters: {
  "method": "POST",
  "url": expr("{{ ($vars.DUESZERO_BACKEND_ORIGIN || 'https://dueszero.invalid').replace(/\\/$/, '') + '/api/v1/integrations/n8n/receipts/approval.decided' }}"),
  "sendHeaders": true,
  "headerParameters": {
    "parameters": [
      {
        "name": "x-dueszero-signature",
        "value": expr("{{ $json.headers['x-dueszero-signature'] || '' }}")
      }
    ]
  },
  "sendBody": true,
  "specifyBody": "json",
  "jsonBody": expr("{{ JSON.stringify({ signed: $json.body?.signed ?? '' }) }}"),
  "options": {
    "redirect": {
      "redirect": {
        "followRedirects": false
      }
    },
    "response": {
      "response": {
        "fullResponse": true,
        "neverError": true,
        "responseFormat": "json"
      }
    },
    "timeout": 8000
  }
},
    output: [{"statusCode":200,"body":{"accepted":true,"event_id":"sample"}}] }
});

const event3Step2 = node({
  type: 'n8n-nodes-base.respondToWebhook', version: 1.5,
  config: { name: "Acknowledge Owner Approval Decision", position: [560, 660], parameters: {
  "respondWith": "json",
  "responseBody": expr("{{ JSON.stringify($json.statusCode === 200 ? $json.body : { accepted: false }) }}"),
  "options": {
    "responseCode": expr("{{ [200, 400, 401, 409, 422].includes($json.statusCode) ? $json.statusCode : 502 }}")
  }
},
    output: [{"accepted":true,"event_id":"sample"}] }
});

export default workflow('dueszero-recovery-webhooks', 'DuesZero Recovery Webhooks')
  .add(event0Step0).to(event0Step1).to(event0Step2)
  .add(event1Step0).to(event1Step1).to(event1Step2)
  .add(event2Step0).to(event2Step1).to(event2Step2)
  .add(event3Step0).to(event3Step1).to(event3Step2)
  .group('Recovery Reminder Receipt', [event0Step1, event0Step2], { description: 'Verifies the signed event in DuesZero and returns its receipt.' })
  .group('Buyer Dispute Receipt', [event1Step1, event1Step2], { description: 'Verifies the signed event in DuesZero and returns its receipt.' })
  .group('Owner Approval Request Receipt', [event2Step1, event2Step2], { description: 'Verifies the signed event in DuesZero and returns its receipt.' })
  .group('Owner Approval Decision Receipt', [event3Step1, event3Step2], { description: 'Verifies the signed event in DuesZero and returns its receipt.' });
