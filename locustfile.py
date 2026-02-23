import random

from locust import HttpUser, task, between


class ABUser(HttpUser):
    wait_time = between(0.01, 0.05)

    @task
    def check_decide(self):
        with self.client.post("/decide", json={
            "entity_id": f"user_{random.randint(1, 1000000)}",
            "flag_key": "show_discount"
        }, catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Status: {response.status_code}")
