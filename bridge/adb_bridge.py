#!/usr/bin/env python3
"""Relais ADB local -> GitHub Codespaces WebSocket.

Lecture seule par défaut. --allow-actions active explicitement les taps ADB.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import subprocess
import time
from typing import Sequence

import websockets
from PIL import Image


def adb(serial: str | None, *args: str) -> bytes:
    command = ["adb"]
    if serial:
        command += ["-s", serial]
    command += list(args)
    return subprocess.check_output(command, stderr=subprocess.STDOUT, timeout=15)


def capture_jpeg(serial: str | None, quality: int = 78) -> tuple[bytes, tuple[int, int]]:
    png = adb(serial, "exec-out", "screencap", "-p")
    image = Image.open(io.BytesIO(png)).convert("RGB")
    dimensions = image.size
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=quality, optimize=True)
    return output.getvalue(), dimensions


def tap(serial: str | None, x: int, y: int) -> None:
    adb(serial, "shell", "input", "tap", str(x), str(y))


async def run(args: argparse.Namespace) -> None:
    delay = 1.0 / max(0.2, args.fps)
    print(f"Connexion à {args.server}")
    print("Mode : ACTIONS ACTIVÉES" if args.allow_actions else "Mode : lecture seule (aucun tap envoyé)")
    async with websockets.connect(args.server, max_size=5_000_000, ping_interval=20) as ws:
        while True:
            started = time.monotonic()
            try:
                frame, (width, height) = capture_jpeg(args.serial, quality=args.quality)
                await ws.send(frame)
                raw = await ws.recv()
                message = json.loads(raw)
                if message.get("type") == "error":
                    print("Erreur serveur :", message.get("detail"))
                else:
                    decision = message.get("decision", {})
                    recommendation = decision.get("recommendation") or {}
                    if recommendation:
                        print(
                            f"{recommendation.get('name')} | confiance heuristique "
                            f"{recommendation.get('confidence')} | placement {recommendation.get('placement')}"
                        )
                    else:
                        print("État :", decision.get("status"), "—", decision.get("reason"))
                    action = decision.get("action")
                    if args.allow_actions and action and action.get("confidence", 0) >= args.min_confidence:
                        taps: Sequence[dict[str, float]] = action.get("taps", [])
                        if len(taps) == 2:
                            first, second = taps
                            tap(args.serial, round(first["x"] * width), round(first["y"] * height))
                            await asyncio.sleep(args.tap_delay)
                            tap(args.serial, round(second["x"] * width), round(second["y"] * height))
                            print(f"Taps envoyés : {action.get('card')} -> {second}")
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                print("ADB indisponible :", exc)
            elapsed = time.monotonic() - started
            await asyncio.sleep(max(0.0, delay - elapsed))


def main() -> None:
    parser = argparse.ArgumentParser(description="Relais écran ADB vers Clash AI")
    parser.add_argument("--server", required=True, help="wss://.../ws/bridge?token=...")
    parser.add_argument("--serial", default=None, help="Serial ADB (ex. emulator-5554 ou IP:5555)")
    parser.add_argument("--fps", type=float, default=2.0, help="Captures par seconde (défaut 2)")
    parser.add_argument("--quality", type=int, default=78, choices=range(30, 96))
    parser.add_argument("--allow-actions", action="store_true", help="Autorise les taps ADB ; lecture seule sinon")
    parser.add_argument("--min-confidence", type=float, default=0.82)
    parser.add_argument("--tap-delay", type=float, default=0.12)
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print("Arrêt du bridge.")


if __name__ == "__main__":
    main()
