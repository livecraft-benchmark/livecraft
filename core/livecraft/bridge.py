"""Client for the mod's loopback protocol (see mod/.../Bridge.java)."""
import json
import socket
import struct
import time


class BridgeError(RuntimeError):
    pass


class Bridge:
    def __init__(self, port, connect_timeout=300, alive=lambda: True):
        deadline = time.monotonic() + connect_timeout
        while True:
            try:
                self._sock = socket.create_connection(("127.0.0.1", port), timeout=5)
                break
            except OSError:
                if not alive():
                    raise BridgeError("Minecraft exited before its bridge opened")
                if time.monotonic() > deadline:
                    raise BridgeError(f"No bridge on port {port}")
                time.sleep(0.25)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._sock.settimeout(None)

    def _read(self, n):
        view = memoryview(bytearray(n))
        got = 0
        while got < n:
            chunk = self._sock.recv_into(view[got:], n - got)
            if not chunk:
                raise BridgeError("Minecraft closed the bridge")
            got += chunk
        return view.obj

    def request(self, op, timeout=120, **fields):
        """Send one request; return (header dict, payload bytes)."""
        body = json.dumps({"op": op, **fields}).encode()
        self._sock.settimeout(timeout)
        try:
            self._sock.sendall(struct.pack(">I", len(body)) + body)
            header = json.loads(self._read(struct.unpack(">I", self._read(4))[0]))
            payload = self._read(struct.unpack(">I", self._read(4))[0])
        except socket.timeout as exc:
            raise BridgeError(f"Minecraft did not answer {op!r} within {timeout}s") from exc
        except OSError as exc:
            raise BridgeError(f"Bridge failed during {op!r}: {exc}") from exc
        if "error" in header:
            raise BridgeError(header["error"])
        return header, payload

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass
