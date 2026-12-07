"""Tests for 40Hz Art-Net DMX engine, packet format, virtual dimmers, and dimmer-only panic."""

import socket
import struct
import time
import unittest

from core.artnet import ArtNetEngine, build_artdmx_packet, hsv_to_rgbwauv, smoothstep
from core.show_model import PatchedFixture, Show


class ArtNetTests(unittest.TestCase):
    def test_530_byte_artdmx_packet_structure(self) -> None:
        dmx = bytearray(512)
        dmx[0] = 200
        dmx[511] = 42
        pkt = build_artdmx_packet(universe=3, sequence=255, dmx_data=dmx)
        self.assertEqual(len(pkt), 530)
        self.assertEqual(pkt[0:8], b"Art-Net\x00")
        self.assertEqual(struct.unpack("<H", pkt[8:10])[0], 0x5000)
        self.assertEqual(struct.unpack(">H", pkt[10:12])[0], 14)
        self.assertEqual(pkt[12], 255)
        self.assertEqual(pkt[13], 0)
        self.assertEqual(struct.unpack("<H", pkt[14:16])[0], 3)
        self.assertEqual(struct.unpack(">H", pkt[16:18])[0], 512)
        self.assertEqual(pkt[18], 200)
        self.assertEqual(pkt[529], 42)

    def test_htp_ltp_virtual_dimmer_and_dimmer_only_panic(self) -> None:
        show = Show()
        show.patch = [
            PatchedFixture(channel_num=1, label="Dimmer", profile_id="dimmer_1ch", universe=0, dmx_address=1),
            PatchedFixture(channel_num=2, label="RGB Par", profile_id="rgb_par_3ch", universe=0, dmx_address=2),
            PatchedFixture(channel_num=3, label="Mover", profile_id="mover_8ch", universe=0, dmx_address=10),
            PatchedFixture(channel_num=4, label="Univ1 Dimmer", profile_id="dimmer_1ch", universe=1, dmx_address=1),
        ]
        engine = ArtNetEngine(enable_socket=False)
        engine.configure_from_show(show)

        # Cue A sets dimmer=200, RGB=[255, 100, 0] @ dim=128 (~50%), mover pan=45000, univ1=255
        engine.trigger_light_cue(
            "cue-a",
            {
                "1": {"dimmer": 200},
                "2": {"dimmer": 128, "rgbwauv": [255, 100, 0]},
                "3": {"dimmer": 255, "pan_16bit": 45000, "tilt_16bit": 22000},
                "4": {"dimmer": 255},
            },
            fade_time_ms=0,
            now_ns=1_000_000_000,
        )
        # Cue B sets dimmer=100 (HTP must keep 200!), RGB=[0, 0, 255] @ dim=255 (LTP color wins)
        engine.trigger_light_cue(
            "cue-b",
            {
                "1": {"dimmer": 100},
                "2": {"dimmer": 255, "rgbwauv": [0, 0, 255]},
            },
            fade_time_ms=0,
            now_ns=2_000_000_000,
        )

        engine.evaluate_frame(now_ns=2_000_000_000)
        u0 = engine.get_universe_snapshot(0)
        u1 = engine.get_universe_snapshot(1)

        self.assertEqual(u0[0], 200)  # HTP kept 200
        self.assertEqual((u0[1], u0[2], u0[3]), (0, 0, 255))  # LTP blue @ dim 255
        self.assertEqual(u1[0], 255)  # Multi-universe support

        # Mover pan/tilt before panic
        pan_before = (u0[9] << 8) | u0[10]
        tilt_before = (u0[11] << 8) | u0[12]
        self.assertEqual((pan_before, tilt_before), (45000, 22000))

        # Trigger 1000ms dimmer-only panic fade at t=3.0s, check at t=3.5s (50%) and t=4.1s (done)
        engine.panic_fade(duration_ms=1000, now_ns=3_000_000_000)
        engine.evaluate_frame(now_ns=3_500_000_000)
        mid = engine.get_universe_snapshot(0)
        self.assertEqual(mid[0], 100)  # smoothstep(0.5) == 0.5 -> 200 * 0.5
        self.assertEqual((mid[9] << 8) | mid[10], 45000)  # Pan MUST remain parked!
        self.assertEqual((mid[11] << 8) | mid[12], 22000)  # Tilt MUST remain parked!

        engine.evaluate_frame(now_ns=4_100_000_000)
        done = engine.get_universe_snapshot(0)
        self.assertEqual(done[0], 0)
        self.assertEqual((done[1], done[2], done[3]), (0, 0, 0))  # Virtual dimmer faded RGB to 0
        self.assertEqual((done[9] << 8) | done[10], 45000)  # Pan still parked!

    def test_40hz_live_udp_loopback_capture(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(0.5)
        port = rx.getsockname()[1]

        captured: list[bytes] = []
        show = Show()
        show.settings.artnet_interface_ip = "127.0.0.1"
        show.settings.artnet_targets = {"0": "127.0.0.1"}
        show.patch = [PatchedFixture(channel_num=1, label="Test", profile_id="dimmer_1ch", universe=0, dmx_address=1)]

        # Patch ARTNET_PORT locally via packet_sink -> real loopback UDP socket
        tx_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        def sink(_uni: int, pkt: bytes, target_ip: str) -> None:
            tx_sock.sendto(pkt, (target_ip, port))

        engine = ArtNetEngine(packet_sink=sink, enable_socket=False)
        engine.configure_from_show(show)
        engine.start()
        try:
            engine.trigger_light_cue("fade1", {"1": {"dimmer": 255}}, fade_time_ms=150)
            time.sleep(0.16)
        finally:
            engine.stop()
            tx_sock.close()

        while True:
            try:
                data, _ = rx.recvfrom(1024)
                captured.append(data)
            except (TimeoutError, socket.timeout):
                break
        rx.close()

        # At 40Hz over 160ms with active fade, we should capture ~5-7 530-byte ArtDmx packets
        self.assertGreaterEqual(len(captured), 4)
        self.assertTrue(all(len(p) == 530 and p[:8] == b"Art-Net\x00" for p in captured))

    def test_helpers(self) -> None:
        self.assertAlmostEqual(smoothstep(0.5), 0.5)
        rgb = hsv_to_rgbwauv(0.0, 1.0, 1.0)
        self.assertEqual(rgb[0], 255)
        self.assertEqual(rgb[1], 0)


if __name__ == "__main__":
    unittest.main()
