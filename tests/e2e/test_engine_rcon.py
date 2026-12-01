import socket
import struct
import threading

import pytest

from e2e import rcon


def test_packet_roundtrip():
    wire = rcon.encode_packet(7, rcon.TYPE_COMMAND, "say hé")
    packets, rest = rcon.decode_packets(wire)
    assert rest == b""
    assert packets == [rcon.Packet(7, rcon.TYPE_COMMAND, "say hé".encode())]


def test_decoding_waits_for_the_rest_of_a_packet():
    wire = rcon.encode_packet(1, rcon.TYPE_RESPONSE, "hello") + rcon.encode_packet(2, rcon.TYPE_RESPONSE, "world")
    packets, rest = rcon.decode_packets(wire[:-3])
    assert [p.body for p in packets] == [b"hello"]
    packets, rest = rcon.decode_packets(rest + wire[-3:])
    assert [p.body for p in packets] == [b"world"] and rest == b""


def test_empty_body_packet_is_the_minimum_length():
    wire = rcon.encode_packet(3, rcon.TYPE_SENTINEL)
    assert struct.unpack_from("<i", wire)[0] == 10
    assert rcon.decode_packets(wire)[0][0].body == b""


def test_malformed_length_is_rejected():
    with pytest.raises(rcon.RconError):
        rcon.decode_packets(struct.pack("<i", 3) + b"\x00" * 8)


def test_response_assembles_only_after_the_sentinel_and_keeps_multibyte_text_whole():
    text = ("é" * 3000).encode()
    first, second = text[:4096], text[4096:]
    parts = [rcon.Packet(5, 0, first)]
    assert rcon.assemble_response(parts, 5, 6) is None
    parts += [rcon.Packet(5, 0, second), rcon.Packet(6, 0, b"Unknown request 64")]
    assert rcon.assemble_response(parts, 5, 6) == "é" * 3000


class FakeMinecraft(threading.Thread):
    """Speaks the server side of RCON the way Minecraft does: 4096 byte reply chunks, a reply to unknown types."""

    def __init__(self, password: str, replies: dict[str, str]):
        super().__init__(daemon=True)
        self.password, self.replies = password, replies
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]

    def run(self):
        connection, _ = self.listener.accept()
        buffer = b""
        with connection:
            while data := connection.recv(8192):
                packets, buffer = rcon.decode_packets(buffer + data)
                for packet in packets:
                    self.answer(connection, packet)
        self.listener.close()

    def answer(self, connection, packet):
        if packet.type == rcon.TYPE_LOGIN:
            ok = packet.body.decode() == self.password
            connection.sendall(rcon.encode_packet(packet.id if ok else rcon.AUTH_FAILED_ID, rcon.TYPE_COMMAND))
        elif packet.type == rcon.TYPE_COMMAND:
            body = self.replies.get(packet.body.decode(), "").encode()
            for start in range(0, max(len(body), 1), 4096):
                connection.sendall(rcon.encode_packet(packet.id, rcon.TYPE_RESPONSE, body[start:start + 4096]))
        else:
            connection.sendall(rcon.encode_packet(packet.id, rcon.TYPE_RESPONSE, f"Unknown request {packet.type:x}"))


def test_client_reads_a_reply_split_over_several_packets():
    long_reply = "".join(f"line {i} of a long sable info\n" for i in range(600))
    assert len(long_reply) > 3 * 4096
    server = FakeMinecraft("secret", {"sable info @e": long_reply, "list": "There are 0 of a max of 20 players online: "})
    server.start()
    with rcon.Rcon("127.0.0.1", server.port, "secret", timeout=5) as client:
        assert client.command("sable info @e") == long_reply
        assert client.command("list").startswith("There are 0")
        assert client.command("nothing") == ""


def test_wrong_password_is_refused():
    server = FakeMinecraft("secret", {})
    server.start()
    with pytest.raises(rcon.RconError):
        rcon.Rcon("127.0.0.1", server.port, "wrong", timeout=5).connect()
