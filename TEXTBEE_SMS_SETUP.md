# TextBee SMS integration

The integration is simulation-first. `SMS_ENABLED=False` is the safe default:
publishing records a simulated batch but never constructs the TextBee client or
makes a provider request. Simulated records are excluded from live delivery
analytics.

## Private configuration

Copy the SMS variables from `.env.example` into the private `.env` beside
`manage.py`. Never commit `.env`, paste credentials into a template, or expose
them in browser JavaScript.

```env
SMS_PROVIDER=textbee
SMS_ENABLED=False
TEXTBEE_API_KEY=your-private-api-key
TEXTBEE_DEVICE_ID=your-private-device-id
TEXTBEE_BASE_URL=https://api.textbee.dev/api/v1
SMS_REQUEST_TIMEOUT_SECONDS=10
```

Leave `SMS_ENABLED=False` until the simulation workflow and device setup have
been approved. Credentials may be stored while the integration remains disabled.

## Workflow

1. Step 4 validates the private beneficiary CSV.
2. Step 5 snapshots only those validated seniors and their registered numbers.
3. Publishing creates either a simulation record or, in live mode, a queued
   outbox record after the separate SMS confirmation.
4. A worker submits due live records:

   ```bash
   python3 manage.py process_sms_dispatches
   ```

5. A second command refreshes provider delivery state:

   ```bash
   python3 manage.py sync_sms_dispatches
   ```

These commands make no provider requests when `SMS_ENABLED=False`. In production
they should run from the existing scheduler or process manager rather than from
a web request.

## Reliability notes

- One dispatch row is allowed per announcement version and channel.
- Revisions copy the draft message but do not inherit SMS enablement.
- Timeouts become `unknown` and are not retried automatically because TextBee
  may already have accepted the request.
- Provider acceptance is stored as `submitted`, not `delivered`.
- Removing an announcement cancels a queued request; submitted history remains.
