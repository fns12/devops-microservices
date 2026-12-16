"""Locust load test for the Notes microservices application.

Simulated users browse notes, open the statistics page (CPU-heavy, served by
the Stats Service) and add notes. The workload increases in steps, defined by
the LOAD_STAGES environment variable as "seconds:users" pairs, for example
"60:5,60:20,120:40" = 5 users for 60 s, then 20 users for 60 s, then 40 users for 120 s.
"""

import os
import uuid

from locust import HttpUser, LoadTestShape, between, task


class NotesUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(3)
    def view_notes(self):
        self.client.get("/", name="GET / (notes page)")

    @task(3)
    def view_statistics(self):
        self.client.get("/stats", name="GET /stats (statistics page)")

    @task(1)
    def add_note(self):
        self.client.post("/add", data={"text": f"Load test note {uuid.uuid4().hex[:6]}"},
                         name="POST /add (add note)")


def parse_stages(spec):
    stages, elapsed = [], 0
    for part in spec.split(","):
        seconds, users = (int(x) for x in part.split(":"))
        elapsed += seconds
        stages.append((elapsed, users))
    return stages


class StepLoadShape(LoadTestShape):
    """Increases the number of users step by step, then stops."""

    stages = parse_stages(os.environ.get("LOAD_STAGES", "60:5,60:20,120:40"))

    def tick(self):
        run_time = self.get_run_time()
        for end_time, users in self.stages:
            if run_time < end_time:
                return users, max(1, users // 5)
        return None
