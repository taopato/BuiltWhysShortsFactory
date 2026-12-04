import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "render_client.py"
SPEC = importlib.util.spec_from_file_location("studio_render_client", SOURCE)
CLIENT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLIENT)


class StudioRenderClientTests(unittest.TestCase):
    def test_refuses_to_render_without_host_bridge(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(CLIENT.socket, "socket") as sock:
            with self.assertRaisesRegex(RuntimeError, "isolated render bridge"):
                CLIENT.run_scene()
            sock.assert_not_called()

    def test_sends_only_mode_and_requires_success(self):
        with patch.dict(os.environ, {"BW_RENDER_SOCKET": "/bridge/render.sock"}):
            with patch.object(CLIENT.socket, "AF_UNIX", 1, create=True), patch.object(CLIENT.socket, "socket") as sock:
                conn = sock.return_value.__enter__.return_value
                conn.recv.return_value = b"1"
                self.assertEqual(CLIENT.run_scene(stills=True), (True, ""))
                conn.connect.assert_called_with("/bridge/render.sock")
                conn.sendall.assert_called_with(b"S")
                conn.recv.return_value = b"0"
                with self.assertRaisesRegex(RuntimeError, "isolated renderer failed"):
                    CLIENT.run_scene()
                conn.sendall.assert_called_with(b"V")
