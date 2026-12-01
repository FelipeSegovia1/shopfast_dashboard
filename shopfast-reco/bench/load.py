"""Generador de carga concurrente (equivalente a Locust headless) – mide p50/p95/p99, RPS y errores."""
import http.client, json, random, sys, threading, time
import numpy as np
def worker(n, lat, errs, key):
    c = http.client.HTTPConnection("127.0.0.1", 8099, timeout=5)
    for _ in range(n):
        u = random.randint(0, 49_999); t0 = time.perf_counter()
        try:
            c.request("GET", f"/v1/recommendations/{u}?n=10", headers={"x-api-key": key}); r = c.getresponse(); r.read()
            lat.append((time.perf_counter() - t0) * 1000)
            if r.status >= 400: errs.append(r.status)
        except Exception:
            errs.append(0); c = http.client.HTTPConnection("127.0.0.1", 8099, timeout=5)
res = []
for users in [1, 10, 25, 50]:
    lat, errs = [], []; per = max(40, 3000 // users)
    ths = [threading.Thread(target=worker, args=(per, lat, errs, "loadtest-key-1")) for _ in range(users)]
    t0 = time.perf_counter(); [t.start() for t in ths]; [t.join() for t in ths]; dur = time.perf_counter() - t0
    a = np.array(lat); tot = len(lat) + sum(1 for e in errs if e == 0)
    row = {"usuarios": users, "solicitudes": tot, "rps": round(tot / dur, 1), "p50": round(float(np.percentile(a, 50)), 1),
           "p95": round(float(np.percentile(a, 95)), 1), "p99": round(float(np.percentile(a, 99)), 1),
           "error_pct": round(100 * len(errs) / max(tot, 1), 2)}
    res.append(row); print(row, flush=True)
# prueba de rate limit con una sola API Key normal
c = http.client.HTTPConnection("127.0.0.1", 8099); codes = []
for _ in range(150):
    c.request("GET", "/v1/recommendations/7?n=10", headers={"x-api-key": "dev-key-shopfast"}); r = c.getresponse(); r.read(); codes.append(r.status)
rl = {"200": codes.count(200), "429": codes.count(429)}; print("rate_limit", rl)
c.request("GET", "/v1/recommendations/7", headers={"x-api-key": "mala"}); r = c.getresponse(); r.read(); print("sin_key", r.status)
json.dump({"load": res, "rate_limit": rl, "bad_key_status": r.status, "latencies_sample": []}, open(sys.argv[1], "w"), indent=2)
