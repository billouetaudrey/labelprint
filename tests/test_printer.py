"""Tests for ZPL ^GFA generation, TCP 9100 error handling, and CUPS printing."""

from __future__ import annotations

import socket
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from app.printer import (
    PrinterConnectionError,
    image_to_zpl,
    send_cups_pdf,
    send_zpl_tcp,
)


def test_image_to_zpl_polarity_and_padding():
    # 10x2 image -> bytes_per_row = 2 (16 bits, last 6 bits must be 0)
    img = Image.new("1", (10, 2), color=255)  # all white
    # Set top-left pixel (0,0) to black (0)
    img.putpixel((0, 0), 0)

    zpl_bytes = image_to_zpl(img, copies=3)
    zpl = zpl_bytes.decode("ascii")

    assert "^XA" in zpl
    assert "^PW10" in zpl
    assert "^LL2" in zpl
    assert "^PQ3,0,1,Y" in zpl
    assert "^XZ" in zpl
    # Row 0: pixel 0 is black -> MSB bit 1 => 0x80, second byte 0x00
    # Row 1: all white => 0x00, 0x00
    assert "^FO0,0^GFA,4,4,2,80000000^FS" in zpl


def test_send_zpl_tcp_success():
    mock_sock = MagicMock()
    with patch("socket.create_connection", return_value=mock_sock) as conn:
        mock_sock.__enter__.return_value = mock_sock
        send_zpl_tcp("192.168.1.50", 9100, b"^XA^XZ")
        conn.assert_called_once_with(("192.168.1.50", 9100), timeout=5.0)
        mock_sock.sendall.assert_called_once_with(b"^XA^XZ")


def test_send_zpl_tcp_timeout_raises_friendly_error():
    with patch("socket.create_connection", side_effect=socket.timeout("timed out")):
        with pytest.raises(PrinterConnectionError, match="Délai d'attente dépassé"):
            send_zpl_tcp("192.168.1.50", 9100, b"^XA^XZ")


def test_send_zpl_tcp_refused_raises_friendly_error():
    with patch("socket.create_connection", side_effect=ConnectionRefusedError()):
        with pytest.raises(PrinterConnectionError, match="Connexion refusée"):
            send_zpl_tcp("192.168.1.50", 9100, b"^XA^XZ")


def test_send_cups_pdf_success_and_failure():
    ok_res = subprocess.CompletedProcess(args=["lp"], returncode=0, stdout="", stderr="")
    with patch("subprocess.run", return_value=ok_res) as run_mock:
        send_cups_pdf("Zebra_USB", b"%PDF-1.4...", copies=2)
        args = run_mock.call_args[0][0]
        assert args[:5] == ["lp", "-d", "Zebra_USB", "-n", "2"]

    err_res = subprocess.CompletedProcess(args=["lp"], returncode=1, stdout="", stderr="Printer not found")
    with patch("subprocess.run", return_value=err_res):
        with pytest.raises(PrinterConnectionError, match="Printer not found"):
            send_cups_pdf("Zebra_USB", b"%PDF-1.4...", copies=1)
