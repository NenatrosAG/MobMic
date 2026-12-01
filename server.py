"""
server.py - HTTPS & WebSocket Server for MobMic
Serves the mobile web app over HTTPS and handles high-speed binary audio streaming.
"""

import json
import logging
import os
import socket
import threading
from typing import Callable, Optional
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from audio_router import AudioRouter

logger = logging.getLogger("MobMic.Server")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
INDEX_PATH = os.path.join(STATIC_DIR, "index.html")


def find_available_port(preferred: int = 8765, host: str = "0.0.0.0", max_tries: int = 20) -> int:
    """Return preferred port if available, otherwise scan upwards for a free port."""
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return preferred


class MobMicServer:
    def __init__(
        self,
        audio_router: AudioRouter,
        host: str = "0.0.0.0",
        port: int = 8765,
        cert_file: Optional[str] = None,
        key_file: Optional[str] = None,
        on_client_change: Optional[Callable[[int, str], None]] = None,
    ):
        self.audio_router = audio_router
        self.host = host
        self.port = port
        self.cert_file = cert_file
        self.key_file = key_file
        self.on_client_change = on_client_change

        self.app = FastAPI(title="MobMic Backend")
        self.server = None
        self.thread = None
        self.connected_clients = set()
        self.client_info = {}

        self._setup_routes()

    def _setup_routes(self):
        # Mount static assets
        self.app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @self.app.get("/")
        async def get_index():
            return FileResponse(
                INDEX_PATH,
                headers={"Cache-Control": "no-store, must-revalidate"},
            )

        @self.app.get("/favicon.ico")
        async def get_favicon():
            svg = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
                '<rect width="32" height="32" rx="8" fill="#0B132B"/>'
                '<rect x="12" y="6" width="8" height="12" rx="4" fill="#E9FFDB"/>'
                '<path d="M9 15a7 7 0 0 0 14 0M16 22v4M12 26h8" '
                'stroke="#E9FFDB" stroke-width="2" stroke-linecap="round" fill="none"/>'
                '</svg>'
            )
            return Response(content=svg, media_type="image/svg+xml")

        @self.app.get("/api/status")
        async def get_status():
            return {
                "status": "online",
                "connected_clients": len(self.connected_clients),
                "clients": list(self.client_info.values()),
                "is_audio_running": self.audio_router.is_running,
                "current_device": self.audio_router.device_id,
                "audio": self.audio_router.get_stats(),
            }

        @self.app.websocket("/ws/mic")
        async def websocket_mic_endpoint(websocket: WebSocket):
            await websocket.accept()
            client_ip = websocket.client.host if websocket.client else "unknown"
            self.connected_clients.add(websocket)
            device_desc = f"{client_ip}"

            logger.info(f"Client connected: {client_ip}")
            if self.on_client_change:
                self.on_client_change(len(self.connected_clients), device_desc)

            try:
                while True:
                    message = await websocket.receive()

                    # Binary audio data (Int16 PCM)
                    if "bytes" in message and message["bytes"] is not None:
                        self.audio_router.push_audio_bytes(message["bytes"])

                    # Text messages (handshake / ping)
                    elif "text" in message and message["text"] is not None:
                        try:
                            data = json.loads(message["text"])
                            msg_type = data.get("type")

                            if msg_type == "handshake":
                                ua = data.get("userAgent", "")
                                # Extract friendly device name
                                if "iPhone" in ua:
                                    device_desc = f"iPhone ({client_ip})"
                                elif "Android" in ua:
                                    device_desc = f"Android ({client_ip})"
                                elif "iPad" in ua:
                                    device_desc = f"iPad ({client_ip})"
                                else:
                                    device_desc = f"Mobile ({client_ip})"
                                self.client_info[websocket] = device_desc
                                if self.on_client_change:
                                    self.on_client_change(len(self.connected_clients), device_desc)

                            elif msg_type == "ping":
                                await websocket.send_text(json.dumps({
                                    "type": "pong",
                                    "clientTime": data.get("clientTime", 0),
                                }))
                        except Exception as e:
                            logger.debug(f"JSON parse error: {e}")

            except (WebSocketDisconnect, ConnectionResetError, RuntimeError):
                logger.info(f"Client disconnected: {client_ip}")
            except Exception as e:
                logger.error(f"WebSocket error for {client_ip}: {e}")
            finally:
                self.connected_clients.discard(websocket)
                self.client_info.pop(websocket, None)
                if self.on_client_change:
                    self.on_client_change(len(self.connected_clients), "Waiting for connection...")

    def start_background(self):
        """Start the uvicorn server in a background daemon thread"""
        if self.thread is not None and self.thread.is_alive():
            return

        config = uvicorn.Config(
            app=self.app,
            host=self.host,
            port=self.port,
            log_level="warning",
            ssl_certfile=self.cert_file if self.cert_file and os.path.exists(self.cert_file) else None,
            ssl_keyfile=self.key_file if self.key_file and os.path.exists(self.key_file) else None,
        )
        self.server = uvicorn.Server(config)

        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        logger.info(f"MobMic server started on {self.host}:{self.port} (SSL={bool(self.cert_file)})")

    def stop(self):
        """Stop server"""
        if self.server:
            self.server.should_exit = True
