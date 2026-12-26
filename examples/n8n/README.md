# Offline n8n workflow test

Install Docker and pull the image recorded in `.n8n-image`.

```bash
docker pull "$(cat .n8n-image)"
./run-test smoke.workflow.json
```

The test uses a disposable n8n container with no network or host workspace mount. The sample calculates a total of **10** and asserts it. The runner expects a Manual Trigger and accepts a single workflow export without credentials.

To divide the work in Hermes, create two profiles with `hermes profile create n8nbuilder` and `hermes profile create n8ntester`. Give Builder the user’s brief and ask it to produce an inactive workflow export, a Manual Trigger test copy with synthetic data, expected results, and a handoff. Give Tester the exact folder and ask it to execute the fixture with this runner, check assertions, and write which scenarios passed, failed or remain untested. Live webhooks and third-party credentials need integration tests on an appropriately configured n8n instance.
