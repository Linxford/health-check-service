# Health Check Service
Python 3.8+, standard library only.

## Run
    python mock_service.py 9001    # terminal 1
    python mock_service.py 9002    # terminal 2
    python mock_service.py 9003    # terminal 3
    python monitor.py              # terminal 4
    curl -i http://127.0.0.1:8000/health
    curl http://127.0.0.1:8000/metrics
    python -m unittest             # tests

To simulate an outage, stop terminal 2 (Ctrl+C) and watch /health. Restart it to see recovery.

## Configure (environment variables)
`TARGETS="name=url,name=url,name=url"`, `INTERVAL` (5s), `TIMEOUT` (2s), `PORT` (8000)

## Design choices
- Checks run in the background, so /health answers quickly even if a dependency hangs.
- 3 failures mark a service down and 2 successes mark it up, to avoid flapping.
- /health returns 200 when only some services are down (the monitor still works), and 503 when all are down or results are stale.
