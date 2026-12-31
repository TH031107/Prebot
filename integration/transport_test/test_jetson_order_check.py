"""Offline retry/state tests. Never connect to the production API."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from jetson_order_check import Client, ClientError, State


def job(mode="transport_test"):
    return {
        "runId": "76491078-bef7-436d-aed3-d1df42f13c02",
        "orderUid": "1eef0cc8-2f48-4608-8644-7c6499dd0150",
        "attemptNo": 1,
        "executionMode": mode,
        "state": "claimed",
        "order": {
            "schemaVersion": 1,
            "orderUid": "1eef0cc8-2f48-4608-8644-7c6499dd0150",
            "orderId": 1,
            "orderDate": "2026-12-02",
            "orderTime": "12:00:00",
            "orderType": "takeout",
            "items": [{"menu": "Americano", "temperature": "ICE", "size": "Venti", "quantity": 1}],
            "supplies": [{"item": "cup", "size": "Venti", "quantity": 1}],
        },
    }


class FakeTransport:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def request(self, method, path, body=None):
        self.requests.append((method, path, copy.deepcopy(body)))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.state = State(self.path)

    def tearDown(self):
        self.state.close()
        self.temp.cleanup()

    def test_claim_retry_after_restart_reuses_saved_request_id(self):
        transport = FakeTransport([ClientError("timeout"), (200, job())])
        with self.assertRaises(ClientError):
            Client(transport, self.state).claim()
        self.state.close()
        self.state = State(self.path)
        result = Client(transport, self.state).claim()
        self.assertEqual(transport.requests[0][2], transport.requests[1][2])
        self.assertEqual(set(transport.requests[0][2]), {"claim_request_id"})
        self.assertEqual(result, self.state.get("active_job"))

    def test_204_is_not_a_job_and_releases_pending_poll_key(self):
        transport = FakeTransport([(204, None), (204, None)])
        client = Client(transport, self.state)
        self.assertIsNone(client.claim())
        self.assertIsNone(self.state.get("active_job"))
        self.assertIsNone(self.state.get("pending_claim"))
        client.claim()
        self.assertNotEqual(transport.requests[0][2], transport.requests[1][2])

    def test_event_retry_reuses_id_timestamp_and_body_across_restart(self):
        transport = FakeTransport([(200, job()), ClientError("response lost"), (200, {"state": "received"})])
        client = Client(transport, self.state)
        client.claim()
        with self.assertRaises(ClientError):
            client.event("received")
        original = transport.requests[-1][2]
        self.state.close()
        self.state = State(self.path)
        client = Client(transport, self.state)
        client.event("received")
        self.assertEqual(original, transport.requests[-1][2])
        self.assertEqual(set(original), {"event_id", "event_type", "reported_at", "payload"})
        self.assertFalse(original["payload"]["robot_executed"])
        count = len(transport.requests)
        client.event("received")
        self.assertEqual(count, len(transport.requests))

    def test_non_test_mode_is_saved_but_events_are_blocked(self):
        transport = FakeTransport([(200, job("robot"))])
        client = Client(transport, self.state)
        with self.assertRaises(ClientError):
            client.claim()
        self.assertIsNotNone(self.state.get("active_job"))
        with self.assertRaises(ClientError):
            client.event("started")
        self.assertEqual(len(transport.requests), 1)

    def test_active_job_prevents_new_claim_until_terminal_ack(self):
        transport = FakeTransport([(200, job()), (200, {"state": "received"}),
                                   (200, {"state": "running"}), (204, None)])
        client = Client(transport, self.state)
        original_job = client.claim()
        with self.assertRaises(ClientError):
            client.claim()
        self.assertEqual(len(transport.requests), 1)
        client.event("received")
        client.event("started")
        client.event("completed")
        self.assertIsNone(self.state.get("active_job"))
        self.assertEqual(self.state.get("job:" + original_job["runId"]), original_job)
        self.assertEqual([request[2]["event_type"] for request in transport.requests[1:]],
                         ["received", "started", "completed"])


if __name__ == "__main__":
    unittest.main()
