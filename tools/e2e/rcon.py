"""A stdlib client for the Source RCON protocol as Minecraft speaks it.

A response longer than 4096 bytes arrives as several packets with the id of the request.
Nothing in the protocol marks the last one, so each command is followed by a packet of an
unknown type: Minecraft answers it with its own packet, and everything before that is the
reply to the command.

Minecraft's RconClient reads at most 1460 bytes at a time and closes the connection when a
read is not exactly one packet. So a packet must fit in 1460 bytes, and the sentinel only
goes out once the command's reply has started: sent straight after the command, the two can
reach a busy server in one read, which is what made connections drop at random.
"""

from __future__ import annotations

import socket
import struct
import time
from dataclasses import dataclass

TYPE_RESPONSE = 0
TYPE_COMMAND = 2
TYPE_LOGIN = 3
# Minecraft answers any type it does not know with "Unknown request <hex type>".
TYPE_SENTINEL = 100
AUTH_FAILED_ID = -1
SERVER_READ_BYTES = 1460


class RconError(Exception):
    pass


@dataclass(frozen=True)
class Packet:
    id: int
    type: int
    body: bytes


def encode_packet(packet_id: int, packet_type: int, body: str | bytes = b"") -> bytes:
    raw = body.encode("utf-8") if isinstance(body, str) else body
    length = 4 + 4 + len(raw) + 2
    return struct.pack("<iii", length, packet_id, packet_type) + raw + b"\x00\x00"


def decode_packets(buffer: bytes) -> tuple[list[Packet], bytes]:
    """Split every complete packet off the front of buffer and return the unread rest."""
    packets = []
    while len(buffer) >= 4:
        (length,) = struct.unpack_from("<i", buffer)
        if length < 10:
            raise RconError(f"malformed packet length {length}")
        if len(buffer) < 4 + length:
            break
        packet_id, packet_type = struct.unpack_from("<ii", buffer, 4)
        packets.append(Packet(packet_id, packet_type, buffer[12:4 + length - 2]))
        buffer = buffer[4 + length:]
    return packets, buffer


def assemble_response(packets: list[Packet], request_id: int, sentinel_id: int) -> str | None:
    """The reply text once the sentinel's answer is among packets, otherwise None."""
    if not any(p.id == sentinel_id for p in packets):
        return None
    body = b"".join(p.body for p in packets if p.id == request_id)
    return body.decode("utf-8", errors="replace")


class Rcon:
    def __init__(self, host: str, port: int, password: str, timeout: float = 60.0):
        self.host, self.port, self.password, self.timeout = host, port, password, timeout
        self._sock: socket.socket | None = None
        self._buffer = b""
        self._next_id = 1

    def __enter__(self) -> Rcon:
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def connect(self, wait: float = 0.0) -> None:
        """Connect and log in, retrying for `wait` seconds while the port is not open yet."""
        deadline = time.monotonic() + wait
        while True:
            try:
                self._sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.5)
        self._buffer = b""
        request = self._take_id()
        self._send(request, TYPE_LOGIN, self.password)
        while True:
            for packet in self._read_packets():
                if packet.type == TYPE_COMMAND and packet.id in (request, AUTH_FAILED_ID):
                    if packet.id == AUTH_FAILED_ID:
                        raise RconError("RCON login refused")
                    return

    def close(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def command(self, text: str) -> str:
        if self._sock is None:
            self.connect()
        request, sentinel = self._take_id(), self._take_id()
        wire = encode_packet(request, TYPE_COMMAND, text)
        if len(wire) > SERVER_READ_BYTES:
            raise RconError(f"the command is {len(wire)} bytes as a packet, and the server reads at most "
                            f"{SERVER_READ_BYTES}: {text[:60]!r}...")
        assert self._sock
        self._sock.sendall(wire)
        packets = self._read_packets()
        self._send(sentinel, TYPE_SENTINEL, "")
        while (reply := assemble_response(packets, request, sentinel)) is None:
            packets.extend(self._read_packets())
        return reply

    def _take_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _send(self, packet_id: int, packet_type: int, body: str) -> None:
        assert self._sock
        self._sock.sendall(encode_packet(packet_id, packet_type, body))

    def _read_packets(self) -> list[Packet]:
        assert self._sock
        while True:
            packets, self._buffer = decode_packets(self._buffer)
            if packets:
                return packets
            try:
                chunk = self._sock.recv(8192)
            except TimeoutError as error:
                raise RconError("timed out waiting for the server's reply") from error
            if not chunk:
                raise RconError("the server closed the RCON connection")
            self._buffer += chunk
