"""Tests for FocusStudy Realtime WebSocket.

Covers Origin checks, authentication, Hello handshake, heartbeat,
frame sequencing, late frame discarding, and single active stream invalidation.
"""

from datetime import datetime, timezone
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.main import app
from backend.app.core.database import Base, open_engine


@pytest.fixture
def ws_setup(tmp_path, monkeypatch):
    """Fixture initializing database, user, and session for WebSocket tests."""
    db_file = tmp_path / "test_realtime.sqlite3"
    docs_dir = tmp_path / "docs"
    monkeypatch.setenv("FOCUSSTUDY_DB", str(db_file))
    monkeypatch.setenv("FOCUSSTUDY_DOCS", str(docs_dir))
    monkeypatch.setenv("FOCUSSTUDY_MODELS", str(tmp_path / "models"))
    monkeypatch.setenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082")

    engine = open_engine(db_file)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as client:
        # Register and log in user
        client.post(
            "/api/v1/auth/register",
            json={"email": "ws_user@example.com", "name": "WS User", "password": "pass1234"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "ws_user@example.com", "password": "pass1234"},
        )
        csrf_token = login_res.json()["csrf_token"]
        session_cookie = client.cookies.get("auth_session")

        # Create study session
        sess_res = client.post(
            "/api/v1/sessions",
            json={"goal": "WS Study", "planned_duration_ms": 1200000, "activity_mode": "reading", "condition": "B"},
            headers={"X-CSRF-Token": csrf_token},
        )
        session_id = sess_res.json()["id"]
        client.post(f"/api/v1/sessions/{session_id}/start", headers={"X-CSRF-Token": csrf_token},
                    json={"event_id": str(uuid4()), "expected_state_version": 0,
                          "client_at": datetime.now(timezone.utc).isoformat()})

        yield {
            "client": client,
            "session_id": session_id,
            "session_cookie": session_cookie,
        }


def test_ws_origin_check(ws_setup):
    """Disallowed origin is rejected with code 1008 before accepting."""
    client: TestClient = ws_setup["client"]
    sid = ws_setup["session_id"]

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/sessions/{sid}/stream",
            headers={"origin": "http://unauthorized-origin.com"},
        ):
            pass
    assert exc_info.value.code == 1008


def test_ws_unauthenticated_rejection(ws_setup):
    """Connecting without auth cookie is rejected with code 1008."""
    sid = ws_setup["session_id"]
    # Fresh unauthenticated client
    with TestClient(app) as unauth_client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with unauth_client.websocket_connect(
                f"/api/v1/sessions/{sid}/stream",
                headers={"origin": "http://localhost:8082"},
            ):
                pass
        assert exc_info.value.code == 1008


def test_ws_hello_and_heartbeat(ws_setup):
    """Authenticated client receives Hello handshake and can exchange heartbeats."""
    client: TestClient = ws_setup["client"]
    sid = ws_setup["session_id"]

    with client.websocket_connect(
        f"/api/v1/sessions/{sid}/stream",
        headers={"origin": "http://localhost:8082"},
    ) as socket:
        # Expect Hello handshake
        hello_msg = socket.receive_json()
        assert hello_msg["type"] == "hello"
        assert hello_msg["protocol_version"] == "0.1.0"
        assert "stream_id" in hello_msg
        assert "limits" in hello_msg

        # Send heartbeat
        socket.send_json({"type": "heartbeat", "sequence": 42})
        heartbeat_ack = socket.receive_json()
        assert heartbeat_ack["type"] == "heartbeat_ack"
        assert heartbeat_ack["sequence"] == 42


def test_ws_frame_sequencing_and_late_discard(ws_setup):
    """Frames must arrive in increasing sequence; late frames are discarded."""
    client: TestClient = ws_setup["client"]
    sid = ws_setup["session_id"]

    with client.websocket_connect(
        f"/api/v1/sessions/{sid}/stream",
        headers={"origin": "http://localhost:8082"},
    ) as socket:
        # Discard Hello message
        _ = socket.receive_json()

        socket.send_json({"type": "camera_status", "status": "on"})
        # Send valid Frame 1
        frame_1 = {
            "type": "frame",
            "frame_id": 1,
            "captured_at_ms": 100,
            "state_version": 1,
            "image_base64": "dummybase64data",
        }
        socket.send_json(frame_1)
        signal_1 = socket.receive_json()
        assert signal_1["type"] == "signal"
        assert signal_1["payload"]["frame_id"] == 1

        # Send duplicate Frame 1 (late / duplicate frame ID)
        socket.send_json(frame_1)

        # Send Frame with older captured_at_ms (late timestamp)
        late_frame = {
            "type": "frame",
            "frame_id": 2,
            "captured_at_ms": 50,  # Older than 100
            "state_version": 1,
            "image_base64": "dummybase64data",
        }
        socket.send_json(late_frame)

        # Send valid Frame 3 with higher timestamp
        frame_3 = {
            "type": "frame",
            "frame_id": 3,
            "captured_at_ms": 200,
            "state_version": 1,
            "image_base64": "dummybase64data",
        }
        socket.send_json(frame_3)

        # Next received signal must be for Frame 3 (duplicate Frame 1 and late Frame 2 were discarded)
        signal_3 = socket.receive_json()
        assert signal_3["type"] == "signal"
        assert signal_3["payload"]["frame_id"] == 3


def test_ws_reconnect_invalidates_previous_connection(ws_setup):
    """A new stream for the same session invalidates and closes previous connection."""
    client: TestClient = ws_setup["client"]
    sid = ws_setup["session_id"]

    with client.websocket_connect(
        f"/api/v1/sessions/{sid}/stream",
        headers={"origin": "http://localhost:8082"},
    ) as socket_1:
        _ = socket_1.receive_json()  # Hello for socket_1

        # Connect a second socket for the same session
        with client.websocket_connect(
            f"/api/v1/sessions/{sid}/stream",
            headers={"origin": "http://localhost:8082"},
        ) as socket_2:
            hello_2 = socket_2.receive_json()
            assert hello_2["type"] == "hello"

            # socket_1 should be disconnected
            with pytest.raises(WebSocketDisconnect) as exc_info:
                socket_1.receive_json()
            assert exc_info.value.code in (1000, 1001)



@pytest.mark.parametrize("action", ["off", "finish", "reconnect", "logout"])
def test_control_invalidates_inflight_before_side_effects(ws_setup, monkeypatch, action):
    import asyncio
    import threading
    import time
    from backend.app.realtime.coordinator import StreamCoordinator
    from backend.app.modules.calibration import service as calibration
    entered, release = threading.Event(), threading.Event()
    effects = []

    async def blocked(self, frame):
        entered.set()
        await asyncio.to_thread(release.wait, 5)
        return self._invalid(frame, ["no_face"])

    monkeypatch.setattr(StreamCoordinator, "_infer", blocked)
    monkeypatch.setattr(calibration, "record_frame", lambda *a: effects.append("calibration"))
    monkeypatch.setattr(StreamCoordinator, "_update_support", lambda *a: effects.append("support"))
    client, sid = ws_setup["client"], ws_setup["session_id"]
    with client.websocket_connect(f"/api/v1/sessions/{sid}/stream", headers={"origin": "http://localhost:8082"}) as ws:
        ws.receive_json()
        ws.send_json({"type": "camera_status", "status": "on"})
        ws.send_json({"type": "frame", "frame_id": 10, "state_version": 1,
                      "captured_at_ms": int(time.time()*1000), "image_base64": "unused"})
        assert entered.wait(2)
        # Receiver must answer while inference is still blocked.
        ws.send_json({"type": "heartbeat", "sequence": 7})
        assert ws.receive_json() == {"type": "heartbeat_ack", "sequence": 7}
        if action == "off":
            ws.send_json({"type": "camera_status", "status": "off"})
        elif action == "reconnect":
            with client.websocket_connect(f"/api/v1/sessions/{sid}/stream", headers={"origin": "http://localhost:8082"}) as other:
                assert other.receive_json()["type"] == "hello"
                release.set()
            assert effects == []
            return
        else:
            csrf = client.cookies.get("csrf_token")
            path = f"/api/v1/sessions/{sid}/finish" if action == "finish" else "/api/v1/auth/logout"
            body = {"event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()}
            assert client.post(path, json=body, headers={"X-CSRF-Token": csrf}).status_code in (200,204)
        release.set()
        ws.send_json({"type": "heartbeat", "sequence": 8})
        assert ws.receive_json() == {"type": "heartbeat_ack", "sequence": 8}
    assert effects == []


def test_uncalibrated_angles_do_not_record_events_and_suppression_can_retry(monkeypatch):
    from backend.app.realtime.coordinator import StreamCoordinator
    from backend.app.modules.vision.schemas import VisionSignal, Head, Branch
    from backend.app.modules.calibration import service as calibration
    c = StreamCoordinator(uuid4(), uuid4(), engine=object())
    events, attempts = [], []
    monkeypatch.setattr(c, "_record_observation", lambda *a: events.append(a[0]))
    monkeypatch.setattr(c, "_close_observation", lambda *a: None)
    monkeypatch.setattr(calibration, "head_baseline", lambda _: (0, 0))
    monkeypatch.setattr(c, "_persist_prompt", lambda reason: attempts.append(reason) or len(attempts)>1)
    def signal(t, calibrated):
        return VisionSignal(session_id=c.session_id,stream_id=c.stream_id,frame_id=t,state_version=1,
            captured_at_ms=t,processed_at=datetime.now(timezone.utc),face_count=1,
            head=Head(valid=True,calibrated=calibrated,reasons=[],yaw_deg=40,pitch_deg=0,roll_deg=0),
            gaze=Branch(valid=False,calibrated=False,reasons=[],yaw_deg=None,pitch_deg=None))
    for t in (1000,10000): c._update_support(signal(t, False))
    assert events == [] and attempts == []
    for t in (11000,20000,21000,22000): c._update_support(signal(t, True))
    assert len(attempts)==2  # blocked once, retry succeeds, then deduplicated


def test_ws_rejects_terminated_session(ws_setup):
    """Connecting WebSocket to a finished or cancelled session is rejected with code 1008."""
    client: TestClient = ws_setup["client"]
    sid = ws_setup["session_id"]
    csrf = client.cookies.get("csrf_token")
    res = client.post(
        f"/api/v1/sessions/{sid}/finish",
        json={"event_id": str(uuid4()), "expected_state_version": 1, "client_at": datetime.now(timezone.utc).isoformat()},
        headers={"X-CSRF-Token": csrf},
    )
    assert res.status_code == 200

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/sessions/{sid}/stream",
            headers={"origin": "http://localhost:8082"},
        ):
            pass
    assert exc_info.value.code == 1008

