#!/usr/bin/env python3
"""Python 3.8+, standard-library-only manual transport test client.

Remote requests occur only when this program is explicitly run. Claim/event
requests change backend state. This program never runs models or robot code.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid


DEFAULT_BASE = "https://prebot-jetson-api-61695552.vercel.app"
DEFAULT_DB = Path(__file__).resolve().parent / "connection-state.sqlite3"
EVENTS = ("received", "started", "completed", "failed")


class ClientError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward authentication headers to a redirected endpoint.
        return None


class HTTPTransport:
    def __init__(self, base, token, bypass, timeout=15):
        parsed = urlsplit(base)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.username
                or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ("", "/")):
            raise ClientError("PREBOT_API_BASE_URL은 경로·인증값 없는 HTTPS 주소여야 합니다.")
        if not token or not bypass:
            raise ClientError("JETSON_DEVICE_TOKEN과 VERCEL_AUTOMATION_BYPASS_SECRET을 설정하세요.")
        self.base = base.rstrip("/")
        self.headers = {
            "Authorization": "Bearer " + token,
            "x-vercel-protection-bypass": bypass,
            "Accept": "application/json",
        }
        self.timeout = timeout
        self.opener = build_opener(NoRedirect())

    def request(self, method, path, body=None):
        headers = dict(self.headers)
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = response.status
                if status == 204:
                    return status, None
                raw = response.read(2 * 1024 * 1024 + 1)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            # Never print request headers, secrets, or untrusted response bodies.
            raise ClientError("HTTP %s. 인증·경로·상태 전이를 확인하세요. 재시도 ID는 보존됩니다." % code) from None
        except (URLError, TimeoutError, OSError):
            raise ClientError("네트워크·TLS 연결 오류입니다. 서버 반영 여부는 미확정이며 재시도 ID는 보존됩니다.") from None
        if len(raw) > 2 * 1024 * 1024:
            raise ClientError("API 응답이 예상보다 큽니다. 재시도 ID를 보존합니다.")
        try:
            return status, json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            raise ClientError("JSON 응답이 아닙니다. 배포 보호·API 경로를 확인하세요. 재시도 ID를 보존합니다.") from None


class State:
    def __init__(self, path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=10)
        self.db.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.db.commit()

    def get(self, key):
        row = self.db.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
        return None if row is None else json.loads(row[0])

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO state VALUES (?, ?)",
                        (key, json.dumps(value, ensure_ascii=False)))

    def obtain(self, key, value):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO state VALUES (?, ?)",
                            (key, json.dumps(value, ensure_ascii=False)))
        return self.get(key)

    def close(self):
        self.db.close()


class Client:
    def __init__(self, transport, state):
        self.transport = transport
        self.state = state

    def health(self):
        status, data = self.transport.request("GET", "/api/v1/health")
        if status != 200:
            raise ClientError("health 응답이 200이 아닙니다.")
        return data

    def claim(self):
        active = self.state.get("active_job")
        if active is not None:
            raise ClientError("로컬에 미완료 runId가 있습니다. show로 확인하세요. 새 claim은 보내지 않습니다.")
        pending = self.state.obtain("pending_claim", {"claim_request_id": str(uuid.uuid4())})
        status, data = self.transport.request("POST", "/api/v1/device/jobs/claim", pending)
        if status == 204:
            with self.state.db:
                self.state.db.execute("DELETE FROM state WHERE key = 'pending_claim'")
            return None
        if (status != 200 or not isinstance(data, dict)
                or not isinstance(data.get("runId"), str) or not data["runId"]
                or not isinstance(data.get("order"), dict)):
            raise ClientError("배정 응답 구조를 확인하세요. 같은 배정 요청 ID를 보존합니다.")
        with self.state.db:
            self.state.put("active_job", data)
            self.state.put("last_job", data)
            self.state.put("job:" + data["runId"], data)
            self.state.db.execute("DELETE FROM state WHERE key = 'pending_claim'")
        self._transport_test(data)
        return data

    @staticmethod
    def _transport_test(job):
        if job.get("executionMode") != "transport_test":
            raise ClientError("transport_test 모드가 아닙니다. 배정 기록을 보존하고 중지합니다. 이벤트·로봇 실행은 하지 않습니다.")

    def show(self):
        job = self.state.get("active_job") or self.state.get("last_job")
        if job is None:
            raise ClientError("로컬에 배정된 runId가 없습니다. 다른 터미널에서 받은 작업은 담당자에게 확인하세요.")
        status, data = self.transport.request("GET", "/api/v1/device/jobs/" + quote(job["runId"], safe=""))
        if status != 200:
            raise ClientError("작업 조회 응답이 200이 아닙니다.")
        return data

    def event(self, event_type):
        if event_type not in EVENTS:
            raise ClientError("지원하지 않는 이벤트입니다.")
        job = self.state.get("active_job") or self.state.get("last_job")
        if job is None:
            raise ClientError("로컬에 배정된 작업이 없습니다.")
        self._transport_test(job)
        key = "event:" + job["runId"] + ":" + event_type
        entry = self.state.obtain(key, {
            "body": {
                "event_id": str(uuid.uuid4()),
                "event_type": event_type,
                "reported_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "payload": {
                    "message": "Jetson 통신 검증: " + event_type + " (모델·로봇 미실행)",
                    "robot_executed": False,
                },
            },
            "acknowledged": False,
        })
        if entry["acknowledged"]:
            return {"message": "동일 이벤트는 이미 성공했습니다. 재전송하지 않았습니다.", "runId": job["runId"], "event_type": event_type}
        path = "/api/v1/device/jobs/" + quote(job["runId"], safe="") + "/events"
        status, data = self.transport.request("POST", path, entry["body"])
        if not 200 <= status < 300:
            raise ClientError("이벤트 응답이 성공 코드가 아닙니다. 동일 ID와 본문을 보존합니다.")
        with self.state.db:
            entry["acknowledged"] = True
            self.state.put(key, entry)
            if event_type in ("completed", "failed"):
                self.state.db.execute("DELETE FROM state WHERE key = 'active_job'")
        return data


def main():
    parser = argparse.ArgumentParser(description="Jetson 주문 통신 검증. claim/events는 실제 백엔드 상태를 변경하며 모델·로봇은 실행하지 않습니다.")
    parser.add_argument("command", choices=("health", "claim", "poll", "show", "event"))
    parser.add_argument("event_type", nargs="?", choices=EVENTS)
    parser.add_argument("--state", default=str(DEFAULT_DB), help="재시도 ID와 배정 주문을 보존할 로컬 SQLite 파일")
    parser.add_argument("--interval", type=float, default=5.0, help="poll 간격(초), 기본 5초")
    args = parser.parse_args()
    if args.command == "event" and args.event_type is None:
        parser.error("event 다음에 received/started/completed/failed를 지정하세요.")
    if args.interval < 1:
        parser.error("poll 간격은 1초 이상으로 설정하세요.")
    state = None
    try:
        transport = HTTPTransport(os.environ.get("PREBOT_API_BASE_URL", DEFAULT_BASE),
                                  os.environ.get("JETSON_DEVICE_TOKEN"),
                                  os.environ.get("VERCEL_AUTOMATION_BYPASS_SECRET"))
        state = State(args.state)
        client = Client(transport, state)
        if args.command == "health":
            data = client.health()
        elif args.command == "show":
            data = client.show()
        elif args.command == "event":
            data = client.event(args.event_type)
        else:
            while True:
                data = client.claim()
                if data is not None:
                    break
                print("HTTP 204: 대기 주문이 없거나 기기에 미완료 작업이 있습니다.", flush=True)
                if args.command == "claim":
                    return 0
                time.sleep(args.interval)
            print("주문을 로컬에 보관했습니다. poll은 한 건 배정 후 종료합니다.", flush=True)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    except ClientError as exc:
        print("오류: " + str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("중지했습니다. 로컬 상태와 미확정 재시도 ID는 보존됩니다.", file=sys.stderr)
        return 130
    except (sqlite3.Error, OSError):
        print("로컬 상태 저장 오류입니다. 새 claim을 반복하지 말고 DB 경로와 쓰기 권한을 확인하세요.", file=sys.stderr)
        return 1
    finally:
        if state is not None:
            state.close()


if __name__ == "__main__":
    sys.exit(main())
