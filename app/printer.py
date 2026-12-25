"""Zebra printing backend: pure-Python ZPL ^GFA over TCP 9100 and optional CUPS support."""

from __future__ import annotations

import concurrent.futures
import ipaddress
import os
import re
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


def send_cups_pdf(
    printer_name: str,
    pdf_bytes: bytes,
    copies: int = 1,
    label_width_mm: float = 101.6,
    label_height_mm: float = 152.4,
) -> None:
    """Print a label PDF using CUPS (`lp -d <printer>`)."""
    if not printer_name.strip():
        raise PrinterConnectionError("Aucun nom d'imprimante CUPS configuré.")

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(pdf_bytes)
            tmp_path = tmp.name

        media_opt = f"media=Custom.{round(label_width_mm)}x{round(label_height_mm)}mm"
        cmd = [
            "lp",
            "-d",
            printer_name.strip(),
            "-n",
            str(max(1, copies)),
            "-o",
            media_opt,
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


def _get_local_ipv4() -> str | None:
    """Best-effort detection of the primary local IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.1.1", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return None


def _get_subnet_hosts() -> tuple[str | None, list[str]]:
    """Return (subnet_cidr, list_of_host_ips) for the local /24 network."""
    local_ip = _get_local_ipv4()
    if not local_ip:
        return None, []
    net = ipaddress.IPv4Network(f"{local_ip}/24", strict=False)
    return str(net), [str(host) for host in net.hosts()]


def _parse_zpl_hi_response(raw: bytes) -> tuple[str | None, int | None]:
    """Parse Zebra `~HI` response to extract printer model and optional DPI."""
    text = raw.decode("ascii", errors="ignore").strip("\x02\x03\r\n\x00 ")
    if not text:
        return None, None
    parts = [p.strip() for p in text.split(",") if p.strip()]
    model = parts[0] if parts else None
    dpi = None
    match = re.search(r"(200|203|300)\s*dpi", text, flags=re.IGNORECASE)
    if match:
        val = int(match.group(1))
        dpi = 203 if val in (200, 203) else 300
    return model, dpi


def _probe_zebra_9100(ip: str, port: int = 9100, timeout: float = 0.35) -> dict | None:
    """Check if TCP port 9100 is open and query Zebra `~HI` identification."""
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(0.4)
            model = None
            dpi = None
            try:
                sock.sendall(b"~HI\r\n")
                resp = sock.recv(256)
                model, dpi = _parse_zpl_hi_response(resp)
            except OSError:
                pass

            label = f"Zebra {model} ({ip}:{port})" if model else f"Imprimante réseau ({ip}:{port})"
            return {
                "type": "zpl",
                "ip": ip,
                "port": port,
                "model": model,
                "dpi": dpi,
                "label": label,
            }
    except OSError:
        return None


def _discover_cups_printers() -> tuple[bool, list[dict]]:
    """Query CUPS via `lpstat -p -d` for local/USB printers."""
    try:
        result = subprocess.run(
            ["lpstat", "-p", "-d"],
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False, []

    if result.returncode != 0 and not result.stdout:
        return False, []

    default_printer = None
    printers: list[dict] = []
    seen: set[str] = set()

    for line in result.stdout.splitlines():
        line_s = line.strip()
        if not line_s:
            continue
        def_match = re.match(
            r"^(?:system default destination|destination par défaut du système)\s*:\s*(\S+)",
            line_s,
            flags=re.IGNORECASE,
        )
        if def_match:
            default_printer = def_match.group(1)
            continue

        p_match = re.match(r"^(?:printer|imprimante)\s+(\S+)", line_s, flags=re.IGNORECASE)
        if p_match:
            name = p_match.group(1)
            if name not in seen:
                seen.add(name)
                printers.append(
                    {
                        "type": "cups",
                        "cups_printer": name,
                        "is_default": False,
                        "label": f"CUPS : {name}",
                    }
                )

    for p in printers:
        if default_printer and p["cups_printer"] == default_printer:
            p["is_default"] = True
            p["label"] = f"CUPS : {p['cups_printer']} (défaut)"

    return True, printers


def discover_printers(timeout: float = 0.35) -> dict:
    """Scan local /24 subnet on TCP 9100 (ZPL ~HI) and query local CUPS printers."""
    subnet_cidr, hosts = _get_subnet_hosts()
    found_zpl: list[dict] = []

    if hosts:
        with concurrent.futures.ThreadPoolExecutor(max_workers=64) as executor:
            futures = [executor.submit(_probe_zebra_9100, ip, 9100, timeout) for ip in hosts]
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                if res:
                    found_zpl.append(res)

    found_zpl.sort(key=lambda item: tuple(int(p) for p in item["ip"].split(".")))
    cups_available, found_cups = _discover_cups_printers()

    return {
        "printers": found_zpl + found_cups,
        "scanned_subnet": subnet_cidr,
        "cups_available": cups_available,
    }
