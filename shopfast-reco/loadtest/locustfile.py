"""Prueba de carga con Locust.
locust -f loadtest/locustfile.py --host https://<alb-dns> --users 50 --spawn-rate 5 --run-time 5m --headless --csv results/locust
"""
import random

from locust import HttpUser, between, task

KEYS = [f"loadtest-key-{i}" for i in range(10)]  # registrar en API_KEYS para no gatillar el rate limit


class Shopper(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self):
        self.h = {"x-api-key": random.choice(KEYS)}

    @task(8)
    def recomendaciones(self):
        u = random.randint(0, 49_999)
        self.client.get(f"/v1/recommendations/{u}?n=10", headers=self.h, name="/v1/recommendations/[id]")

    @task(2)
    def interaccion(self):
        self.client.post("/v1/interactions", headers=self.h, json={
            "user_hash": "%016x" % random.getrandbits(64), "product_id": random.randint(0, 4999),
            "type": random.choice(["click", "click", "purchase"])})
