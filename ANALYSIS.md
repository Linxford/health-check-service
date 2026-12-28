# What happens when one service goes down

## In this service
I stopped the `payments` mock while the monitor was running:
1. Checks to it failed with "Connection refused". The other two stayed `up`.
2. After the third consecutive failure it was marked `down`, about 12 s after the stop, and a JSON `state_change` log was written.
3. `/health` changed to `degraded` (still HTTP 200) and `service_up{service="payments"}` became 0.

With a 5 s interval, a refused connection takes roughly 10-15 s to confirm. A hanging service with a 2 s timeout takes longer, up to about 23 s.

## Detecting it in production
- **Collect:** Prometheus scrapes `/metrics`; Grafana shows status, latency and failures.
- **Alert:** `service_up == 0 for 1m` pages the on-call engineer. Because the status is already 0 until recovery is confirmed, this filters out short outages.
- **Do not rely on the HTTP code alone:** a partial outage returns 200, so alerts must use per-service metrics.
- **Watch the watcher:** alert if the monitor cannot be scraped (`up{job="healthcheck"} == 0`) or `time() - service_last_check_timestamp > 30`.
- **Outside view:** an external probe from another network or region catches DNS, TLS and routing problems that internal checks miss.
- **Early warning:** alert on rising latency and real user error rates, since a service can answer its health check while requests fail.

## Response
Acknowledge the alert, confirm the impact, check recent deployments, logs and dependencies, then roll back or restart. Afterwards, record the cause and the prevention steps.

## Limitations and next steps
- State is in memory and is lost on restart.
- The monitor is a single point of failure; run it apart from the services it checks.
- A 2xx response does not prove the database or other dependencies work; each service should expose a deeper readiness check.
- There is no authentication; keep these endpoints on a private network.
