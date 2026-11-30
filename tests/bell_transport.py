"""Loopback relay for sound-service integration tests."""
from contextlib import contextmanager
from http.client import RemoteDisconnected
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from floor.http import create_floor_server
from tests.http_fixture import RelayHandler, request_json, running, server_url


class DetachedRelayHandler(RelayHandler):
    def handle_request(self):
        if self.server.target is None:
            self.write_json(503, {"error": "relay_detached"})
            return
        super().handle_request()


@contextmanager
def sound_relay():
    relay = ThreadingHTTPServer(("127.0.0.1", 0), DetachedRelayHandler)
    relay.target = None
    relay.gate = None
    relay.drop_ack = None
    with running(relay):
        yield relay


def check_relay():
    path = "/standard-format"
    with TemporaryDirectory() as directory, sound_relay() as relay:
        url = server_url(relay)
        if request_json(url, "GET", path) != (503, {"error": "relay_detached"}):
            raise AssertionError("The detached relay still forwards requests")
        with running(create_floor_server(Path(directory) / "floor.sqlite3")) as floor:
            relay.target = server_url(floor)
            expected = request_json(relay.target, "GET", path)
            if expected[0] != 200 or not expected[1]["turns"]:
                raise AssertionError("The standard format was not available")
            if request_json(url, "GET", path) != expected:
                raise AssertionError("The relay changed the standard-format response")
            relay.drop_ack = path
            try:
                request_json(url, "GET", path)
            except RemoteDisconnected:
                pass
            else:
                raise AssertionError("The first reply reached the client")
            if request_json(url, "GET", path) != expected:
                raise AssertionError("Retry did not recover the standard-format response")
    print("Relay detached, forwarded and dropped one reply. The original format was readable on retry.")


if __name__ == "__main__":
    check_relay()
