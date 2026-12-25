"""Zebra printing backend: pure-Python ZPL ^GFA over TCP 9100 and optional CUPS support."""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
from PIL import Image


class PrinterConnectionError(Exception):
    """Raised when the printer cannot be reached or rejects the print job."""


def image_to_zpl(img: Image.Image, copies: int = 1) -> bytes:
    """Convert a Pillow image to a pure-Python ZPL ^GFA command payload.

    In ZPL ^GFA, bit 1 = black dot (burn) and bit 0 = white dot (blank).
    In Pillow mode '1', 0 = black and 255 = white, so we invert before packing.
    """
    if copies < 1:
        copies = 1

    bw = img.convert("1")
    width, height = bw.size
    bytes_per_row = (width + 7) // 8
    total_bytes = bytes_per_row * height

    # Invert: black pixels (0) -> 255 (bit 1), white pixels (255) -> 0 (bit 0)
    inverted = bw.point(lambda p: 0 if p else 255, mode="1")
    raw = bytearray(inverted.tobytes("raw", "1"))

    # Zero out unused padding bits at the end of each row if width is not divisible by 8
    rem = width % 8
    if rem != 0:
        row_mask = (0xFF << (8 - rem)) & 0xFF
        for row in range(height):
            idx = row * bytes_per_row + (bytes_per_row - 1)
            raw[idx] &= row_mask

    hex_data = raw.hex().upper()
    zpl = (
        f"^XA\n"
        f"^PW{width}\n"
        f"^LL{height}\n"
        f"^LH0,0\n"
        f"^FO0,0^GFA,{total_bytes},{total_bytes},{bytes_per_row},{hex_data}^FS\n"
        f"^PQ{copies},0,1,Y\n"
        f"^XZ\n"
    )
    return zpl.encode("ascii")


def send_zpl_tcp(ip: str, port: int, zpl_bytes: bytes, timeout: float = 5.0) -> None:
    """Send raw ZPL bytes to a network Zebra printer via TCP port 9100."""
    target = f"{ip}:{port}"
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(zpl_bytes)
    except socket.timeout as exc:
        raise PrinterConnectionError(
            f"Délai d'attente dépassé vers l'imprimante Zebra ({target}). "
            "Vérifiez qu'elle est allumée et connectée au réseau."
        ) from exc
    except ConnectionRefusedError as exc:
        raise PrinterConnectionError(
            f"Connexion refusée par {target}. "
            "Vérifiez l'adresse IP et que le port ZPL (9100) est ouvert."
        ) from exc
    except socket.gaierror as exc:
        raise PrinterConnectionError(
            f"Adresse d'imprimante invalide ou introuvable : {ip}."
        ) from exc
    except OSError as exc:
        raise PrinterConnectionError(
            f"Erreur réseau vers l'imprimante Zebra ({target}) : {exc.strerror or exc}"
        ) from exc


def test_tcp_connection(ip: str, port: int, timeout: float = 3.0) -> str:
    """Check if the TCP printer port is reachable."""
    target = f"{ip}:{port}"
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return f"Connexion réussie à l'imprimante Zebra ({target})."
    except socket.timeout as exc:
        raise PrinterConnectionError(
            f"Imprimante injoignable ({target}) : délai d'attente dépassé."
        ) from exc
    except ConnectionRefusedError as exc:
        raise PrinterConnectionError(
            f"Connexion refusée sur {target}."
        ) from exc
    except socket.gaierror as exc:
        raise PrinterConnectionError(
            f"Hôte introuvable : {ip}."
        ) from exc
    except OSError as exc:
        raise PrinterConnectionError(
            f"Erreur réseau ({target}) : {exc.strerror or exc}"
        ) from exc


def send_cups_pdf(printer_name: str, pdf_bytes: bytes, copies: int = 1) -> None:
    """Print a 10x15 cm PDF using CUPS (`lp -d <printer>`)."""
    if not printer_name.strip():
        raise PrinterConnectionError("Aucun nom d'imprimante CUPS configuré.")

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(pdf_bytes)
            tmp_path = tmp.name

        cmd = [
            "lp",
            "-d",
            printer_name.strip(),
            "-n",
            str(max(1, copies)),
            "-o",
            "media=Custom.100x150mm",
            tmp_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "Erreur CUPS inconnue").strip()
            raise PrinterConnectionError(
                f"Échec d'impression CUPS sur '{printer_name}' : {err}"
            )
    except FileNotFoundError as exc:
        raise PrinterConnectionError(
            "La commande 'lp' (cups-client) est introuvable dans le conteneur."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise PrinterConnectionError(
            f"Délai dépassé lors de l'envoi à CUPS ({printer_name})."
        ) from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def test_cups_printer(printer_name: str) -> str:
    """Verify that the configured CUPS printer exists and is reachable."""
    if not printer_name.strip():
        raise PrinterConnectionError("Aucun nom d'imprimante CUPS configuré.")
    try:
        result = subprocess.run(
            ["lpstat", "-p", printer_name.strip()],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "Imprimante introuvable").strip()
            raise PrinterConnectionError(
                f"Imprimante CUPS '{printer_name}' indisponible : {err}"
            )
        return f"Imprimante CUPS '{printer_name}' prête."
    except FileNotFoundError as exc:
        raise PrinterConnectionError(
            "La commande 'lpstat' (cups-client) est introuvable dans le conteneur."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise PrinterConnectionError(
            "Délai dépassé lors de la vérification du serveur CUPS."
        ) from exc
