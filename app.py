"""
app.py - Main Desktop Application for MobMic
Studio-grade CustomTkinter workstation UI with QR pairing, device routing,
segmented dB VU meter, latency mode selector, and Virtual Cable integration.
"""

import math
import os
import subprocess
import sys
import tkinter as tk
import webbrowser
import qrcode
import customtkinter as ctk

from cert_gen import generate_certificates, get_local_ip
from audio_router import AudioRouter
from server import MobMicServer, find_available_port
import ui_icons

# Palette Constants
BG_BASE = "#0B132B"
BG_ELEVATED = "#1C2541"
BG_WELL = "#0E1733"
BG_HOVER = "#253154"
BORDER_SUBTLE = "#2B3759"
BORDER_STRONG = "#3B4C7A"

ACCENT = "#E9FFDB"
ACCENT_HOVER = "#D4F5BE"
TEAL = "#5BC0BE"

TEXT_PRIMARY = "#F4F7FB"
TEXT_SECONDARY = "#9AA8C7"
TEXT_MUTED = "#657499"

METER_WARN = "#F5B700"
DANGER = "#EF4444"
DANGER_DARK = "#3A1622"

ctk.set_appearance_mode("Dark")


class SegmentedVUMeter(ctk.CTkFrame):
    """28-segment precision audio level meter rendered on a Canvas."""

    def __init__(self, master, segments: int = 28, **kwargs):
        super().__init__(
            master,
            fg_color=BG_WELL,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=8,
            height=26,
            **kwargs,
        )
        self.segments = segments
        self.canvas = tk.Canvas(
            self,
            height=14,
            bg=BG_WELL,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="x", padx=8, pady=6)
        self.canvas.bind("<Configure>", lambda _e: self.set_level(self._last_level))
        self._last_level = 0.0

    def _segment_color(self, idx: int) -> str:
        ratio = (idx + 1) / self.segments
        if ratio > 0.88:
            return DANGER
        if ratio > 0.70:
            return METER_WARN
        if ratio > 0.35:
            return ACCENT
        return TEAL

    def set_level(self, level: float):
        self._last_level = max(0.0, min(1.0, float(level)))
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w <= 10:
            return

        self.canvas.delete("all")
        gap = 3
        seg_w = (w - gap * (self.segments - 1)) / self.segments
        active_count = int(round(self._last_level * self.segments))

        for i in range(self.segments):
            x0 = i * (seg_w + gap)
            x1 = x0 + seg_w
            fill = self._segment_color(i) if i < active_count else "#16203D"
            self.canvas.create_rectangle(x0, 1, x1, h - 1, fill=fill, width=0)


class MobMicApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("MobMic — Audio Bridge for Windows")
        self.geometry("920x660")
        self.minsize(860, 620)
        self.configure(fg_color=BG_BASE)

        # Window Icon
        try:
            ico_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs", "mobmic.ico")
            os.makedirs(os.path.dirname(ico_path), exist_ok=True)
            ui_icons.generate_app_ico(ico_path)
            self.iconbitmap(ico_path)
        except Exception:
            pass

        # Preload Vector Icons
        self._load_icons()

        # Networking & Certificates
        self.local_ip = get_local_ip()
        self.port = find_available_port(8765)
        self.url = f"https://{self.local_ip}:{self.port}"
        self.cert_file, self.key_file = generate_certificates(custom_ip=self.local_ip)

        # Audio Engine
        self.audio_router = AudioRouter()
        self.devices = []

        # Server
        self.server = MobMicServer(
            audio_router=self.audio_router,
            host="0.0.0.0",
            port=self.port,
            cert_file=self.cert_file,
            key_file=self.key_file,
            on_client_change=self.on_client_change,
        )

        # UI State
        self.client_count = 0
        self.client_device_name = "Waiting for mobile connection..."
        self._copy_reset_job = None

        self._build_ui()
        self.server.start_background()
        self._init_audio_device()
        self._update_loop()

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _load_icons(self):
        self.icon_brand = ui_icons.make_mic_icon(BG_BASE, size=20)
        self.icon_phone = ui_icons.make_phone_icon(ACCENT, size=18)
        self.icon_sliders = ui_icons.make_sliders_icon(ACCENT, size=18)
        self.icon_copy = ui_icons.make_copy_icon(TEXT_PRIMARY, size=14)
        self.icon_check = ui_icons.make_check_icon(BG_BASE, size=14)
        self.icon_check_accent = ui_icons.make_check_icon(ACCENT, size=15)
        self.icon_refresh = ui_icons.make_refresh_icon(TEXT_SECONDARY, size=16)
        self.icon_speaker = ui_icons.make_speaker_icon(TEXT_PRIMARY, muted=False, size=17)
        self.icon_speaker_muted = ui_icons.make_speaker_icon(DANGER, muted=True, size=17)
        self.icon_speaker_teal = ui_icons.make_speaker_icon(TEAL, muted=False, size=16)
        self.icon_mic_accent = ui_icons.make_mic_icon(ACCENT, size=16)
        self.icon_cable = ui_icons.make_cable_icon(TEXT_SECONDARY, size=16)

        self.dot_idle = ui_icons.make_dot_icon(TEXT_MUTED, size=9)
        self.dot_live = ui_icons.make_dot_icon(ACCENT, size=9)

    def _build_ui(self):
        # ---------------- TOP HEADER BAR ----------------
        self.header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=24, pady=(18, 10))

        brand_wrap = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        brand_wrap.pack(side="left")

        brand_badge = ctk.CTkLabel(
            brand_wrap,
            text="",
            image=self.icon_brand,
            fg_color=ACCENT,
            corner_radius=9,
            width=36,
            height=36,
        )
        brand_badge.pack(side="left", padx=(0, 12))

        title_stack = ctk.CTkFrame(brand_wrap, fg_color="transparent")
        title_stack.pack(side="left")

        ctk.CTkLabel(
            title_stack,
            text="MobMic",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_stack,
            text="WORKSTATION AUDIO BRIDGE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(anchor="w")

        # Status Pill
        self.status_pill_frame = ctk.CTkFrame(
            self.header_frame,
            fg_color=BG_ELEVATED,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=16,
        )
        self.status_pill_frame.pack(side="right")

        self.status_dot_label = ctk.CTkLabel(
            self.status_pill_frame,
            text="",
            image=self.dot_idle,
        )
        self.status_dot_label.pack(side="left", padx=(12, 6), pady=6)

        self.status_pill_text = ctk.CTkLabel(
            self.status_pill_frame,
            text="Server Ready · Standby",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_SECONDARY,
        )
        self.status_pill_text.pack(side="left", padx=(0, 14), pady=6)

        # Hairline Divider
        ctk.CTkFrame(self, height=1, fg_color=BORDER_SUBTLE).pack(fill="x", padx=24, pady=(2, 8))

        # ---------------- TWO-COLUMN MAIN WORKSPACE ----------------
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=16, pady=(4, 16))
        self.main_container.grid_columnconfigure(0, weight=1, uniform="col")
        self.main_container.grid_columnconfigure(1, weight=1, uniform="col")
        self.main_container.grid_rowconfigure(0, weight=1)

        # ---------------- LEFT CARD: PAIRING & TELEMETRY ----------------
        self.left_card = ctk.CTkFrame(
            self.main_container,
            corner_radius=14,
            fg_color=BG_ELEVATED,
            border_color=BORDER_SUBTLE,
            border_width=1,
        )
        self.left_card.grid(row=0, column=0, sticky="nsew", padx=8, pady=6)

        left_head = ctk.CTkFrame(self.left_card, fg_color="transparent")
        left_head.pack(fill="x", padx=20, pady=(18, 4))

        ctk.CTkLabel(left_head, text="", image=self.icon_phone).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            left_head,
            text="DEVICE PAIRING",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        ctk.CTkLabel(
            self.left_card,
            text="Scan with your mobile camera on the same Wi-Fi network.",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=TEXT_SECONDARY,
            justify="left",
            wraplength=360,
        ).pack(anchor="w", padx=20, pady=(0, 14))

        # QR Frame
        qr_outer = ctk.CTkFrame(
            self.left_card,
            fg_color=BG_WELL,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=12,
        )
        qr_outer.pack(pady=4)

        qr_inner = ctk.CTkFrame(qr_outer, fg_color=TEXT_PRIMARY, corner_radius=8)
        qr_inner.pack(padx=12, pady=12)

        self.qr_image_label = ctk.CTkLabel(qr_inner, text="")
        self.qr_image_label.pack(padx=6, pady=6)
        self._generate_qr_image()

        # URL Endpoint Well
        url_frame = ctk.CTkFrame(
            self.left_card,
            fg_color=BG_WELL,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=10,
        )
        url_frame.pack(fill="x", padx=20, pady=(14, 10))

        self.url_label = ctk.CTkLabel(
            url_frame,
            text=self.url,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=ACCENT,
        )
        self.url_label.pack(side="left", padx=12, pady=10)

        self.copy_btn = ctk.CTkButton(
            url_frame,
            text="Copy",
            image=self.icon_copy,
            compound="left",
            width=78,
            height=30,
            corner_radius=7,
            fg_color=BG_HOVER,
            hover_color=BORDER_STRONG,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._copy_url,
        )
        self.copy_btn.pack(side="right", padx=8, pady=7)

        # Telemetry Card
        self.device_info_frame = ctk.CTkFrame(
            self.left_card,
            fg_color=BG_WELL,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=10,
        )
        self.device_info_frame.pack(fill="x", padx=20, pady=(4, 18))

        conn_row = ctk.CTkFrame(self.device_info_frame, fg_color="transparent")
        conn_row.pack(fill="x", padx=12, pady=(10, 4))

        self.conn_dot_label = ctk.CTkLabel(conn_row, text="", image=self.dot_idle)
        self.conn_dot_label.pack(side="left", padx=(0, 8))

        self.device_status_label = ctk.CTkLabel(
            conn_row,
            text="Waiting for connection...",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=TEXT_SECONDARY,
        )
        self.device_status_label.pack(side="left")

        self.telemetry_label = ctk.CTkLabel(
            self.device_info_frame,
            text="48 kHz · 16-bit PCM · Packets: 0 · Buffer: 0.0 ms",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=TEXT_MUTED,
        )
        self.telemetry_label.pack(anchor="w", padx=12, pady=(0, 10))

        # ---------------- RIGHT CARD: OUTPUT & ROUTING ----------------
        self.right_card = ctk.CTkFrame(
            self.main_container,
            corner_radius=14,
            fg_color=BG_ELEVATED,
            border_color=BORDER_SUBTLE,
            border_width=1,
        )
        self.right_card.grid(row=0, column=1, sticky="nsew", padx=8, pady=6)

        right_head = ctk.CTkFrame(self.right_card, fg_color="transparent")
        right_head.pack(fill="x", padx=20, pady=(18, 6))

        ctk.CTkLabel(right_head, text="", image=self.icon_sliders).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            right_head,
            text="OUTPUT & ROUTING",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        # Destination Label & Selector Row
        ctk.CTkLabel(
            self.right_card,
            text="AUDIO DESTINATION",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(anchor="w", padx=20, pady=(6, 4))

        dest_row = ctk.CTkFrame(self.right_card, fg_color="transparent")
        dest_row.pack(fill="x", padx=20, pady=(0, 6))

        self.device_dropdown = ctk.CTkOptionMenu(
            dest_row,
            values=["Loading audio devices..."],
            command=self._on_device_selected,
            height=36,
            corner_radius=8,
            fg_color=BG_WELL,
            button_color=BG_HOVER,
            button_hover_color=BORDER_STRONG,
            dropdown_fg_color=BG_ELEVATED,
            dropdown_hover_color=BG_HOVER,
            dropdown_text_color=TEXT_PRIMARY,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12),
        )
        self.device_dropdown.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.refresh_btn = ctk.CTkButton(
            dest_row,
            text="",
            image=self.icon_refresh,
            width=36,
            height=36,
            corner_radius=8,
            fg_color=BG_WELL,
            hover_color=BG_HOVER,
            border_color=BORDER_SUBTLE,
            border_width=1,
            command=self._init_audio_device,
        )
        self.refresh_btn.pack(side="right")

        # Routing Status Banner
        routing_row = ctk.CTkFrame(self.right_card, fg_color="transparent")
        routing_row.pack(fill="x", padx=20, pady=(2, 12))

        self.routing_icon_label = ctk.CTkLabel(routing_row, text="", image=self.icon_speaker_teal)
        self.routing_icon_label.pack(side="left", padx=(0, 7))

        self.routing_info_label = ctk.CTkLabel(
            routing_row,
            text="Direct Playback: Laptop Speakers",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=TEAL,
            justify="left",
            wraplength=330,
        )
        self.routing_info_label.pack(side="left")

        # Segmented Studio VU Meter
        vu_head = ctk.CTkFrame(self.right_card, fg_color="transparent")
        vu_head.pack(fill="x", padx=20, pady=(2, 4))

        ctk.CTkLabel(
            vu_head,
            text="SIGNAL LEVEL",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(side="left")

        self.vu_db_label = ctk.CTkLabel(
            vu_head,
            text="-inf dB",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=ACCENT,
        )
        self.vu_db_label.pack(side="right")

        self.vu_meter = SegmentedVUMeter(self.right_card)
        self.vu_meter.pack(fill="x", padx=20, pady=(0, 12))

        # Latency Mode Segmented Selector
        lat_head = ctk.CTkFrame(self.right_card, fg_color="transparent")
        lat_head.pack(fill="x", padx=20, pady=(2, 4))

        ctk.CTkLabel(
            lat_head,
            text="BUFFER LATENCY MODE",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(side="left")

        self.latency_seg = ctk.CTkSegmentedButton(
            self.right_card,
            values=["Low", "Balanced", "Stable"],
            command=self._on_latency_changed,
            height=30,
            corner_radius=8,
            fg_color=BG_WELL,
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            unselected_color=BG_WELL,
            unselected_hover_color=BG_HOVER,
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        self.latency_seg.set("Balanced")
        self._style_segmented_text("Balanced")
        self.latency_seg.pack(fill="x", padx=20, pady=(0, 12))

        # Output Gain Slider
        vol_header = ctk.CTkFrame(self.right_card, fg_color="transparent")
        vol_header.pack(fill="x", padx=20, pady=(2, 2))

        ctk.CTkLabel(
            vol_header,
            text="OUTPUT GAIN",
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color=TEXT_MUTED,
        ).pack(side="left")

        self.vol_value_label = ctk.CTkLabel(
            vol_header,
            text="100%",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=ACCENT,
        )
        self.vol_value_label.pack(side="right")

        self.vol_slider = ctk.CTkSlider(
            self.right_card,
            from_=0.0,
            to=2.0,
            number_of_steps=40,
            fg_color=BG_WELL,
            progress_color=ACCENT,
            button_color=ACCENT,
            button_hover_color=ACCENT_HOVER,
            command=self._on_volume_changed,
        )
        self.vol_slider.set(1.0)
        self.vol_slider.pack(fill="x", padx=20, pady=(2, 12))

        # Mute Button
        self.mute_btn = ctk.CTkButton(
            self.right_card,
            text="Mute PC Output",
            image=self.icon_speaker,
            compound="left",
            height=36,
            corner_radius=8,
            fg_color=BG_WELL,
            hover_color=BG_HOVER,
            border_color=BORDER_SUBTLE,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            command=self._toggle_mute,
        )
        self.mute_btn.pack(fill="x", padx=20, pady=(2, 12))

        # Virtual Cable Utility Box
        self.vb_cable_box = ctk.CTkFrame(
            self.right_card,
            fg_color=BG_WELL,
            border_color=BORDER_SUBTLE,
            border_width=1,
            corner_radius=10,
        )
        self.vb_cable_box.pack(fill="x", padx=20, pady=(2, 18))

        vb_head = ctk.CTkFrame(self.vb_cable_box, fg_color="transparent")
        vb_head.pack(fill="x", padx=12, pady=(10, 4))

        self.vb_icon_label = ctk.CTkLabel(vb_head, text="", image=self.icon_cable)
        self.vb_icon_label.pack(side="left", padx=(0, 8))

        self.vb_cable_text = ctk.CTkLabel(
            vb_head,
            text="Virtual Mic driver required for Discord, Zoom, or Teams.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=TEXT_SECONDARY,
            justify="left",
            wraplength=310,
        )
        self.vb_cable_text.pack(side="left", fill="x")

        self.vb_cable_btn = ctk.CTkButton(
            self.vb_cable_box,
            text="Install VB-Cable Driver",
            height=30,
            corner_radius=7,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=BG_BASE,
            command=self._install_vbcable,
        )
        self.vb_cable_btn.pack(anchor="w", padx=12, pady=(4, 10))

    def _style_segmented_text(self, selected_val: str):
        """Ensure high-contrast dark text on the selected #E9FFDB pill."""
        for val, btn in self.latency_seg._buttons_dict.items():
            if val == selected_val:
                btn.configure(text_color=BG_BASE)
            else:
                btn.configure(text_color=TEXT_SECONDARY)

    def _on_latency_changed(self, value: str):
        self._style_segmented_text(value)
        mode = value.lower()
        self.audio_router.set_latency_mode(mode)

    def _generate_qr_image(self):
        """Generate crisp QR code styled with #0B132B modules."""
        qr = qrcode.QRCode(box_size=5, border=1)
        qr.add_data(self.url)
        qr.make(fit=True)
        img = qr.make_image(fill_color=BG_BASE, back_color=TEXT_PRIMARY).convert("RGB")
        ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(168, 168))
        self.qr_image_label.configure(image=ctk_img)

    def _init_audio_device(self):
        """Populate audio output destinations and start stream."""
        self.devices = self.audio_router.get_output_devices()
        options = []
        cable_found = False
        default_index = 0

        for i, dev in enumerate(self.devices):
            prefix = "[Output] "
            if dev["is_cable"]:
                prefix = "[Virtual Mic] "
                cable_found = True
            elif dev["is_default"]:
                prefix = "[Default Speakers] "
                default_index = i

            options.append(f"{prefix}{dev['raw_name']} ({dev['hostapi']})")

        if not options:
            options = ["No audio output devices found"]

        self.device_dropdown.configure(values=options)

        if cable_found:
            self.vb_icon_label.configure(image=self.icon_check_accent)
            self.vb_cable_text.configure(
                text="Virtual Audio Cable ready. Select [Virtual Mic] CABLE Input above for Discord/Zoom.",
                text_color=ACCENT,
            )
            self.vb_cable_btn.configure(
                text="Open Windows Sound Settings",
                command=self._open_sound_settings,
                fg_color=BG_HOVER,
                hover_color=BORDER_STRONG,
                text_color=TEXT_PRIMARY,
            )
        else:
            self.vb_icon_label.configure(image=self.icon_cable)
            self.vb_cable_text.configure(
                text="Need a virtual mic for Zoom, Discord, or games? Install the free VB-Audio Virtual Cable.",
                text_color=TEXT_SECONDARY,
            )
            self.vb_cable_btn.configure(
                text="Install VB-Cable Driver",
                command=self._install_vbcable,
                fg_color=ACCENT,
                hover_color=ACCENT_HOVER,
                text_color=BG_BASE,
            )

        self.device_dropdown.set(options[default_index])
        self._on_device_selected(options[default_index])

    def _on_device_selected(self, choice: str):
        matched_id = None
        is_cable = False
        for dev in self.devices:
            expected_suffix = f"{dev['raw_name']} ({dev['hostapi']})"
            if expected_suffix in choice:
                matched_id = dev["id"]
                is_cable = dev["is_cable"]
                break

        try:
            self.audio_router.set_device(matched_id)
            if not self.audio_router.is_running:
                self.audio_router.start()

            if is_cable:
                self.routing_icon_label.configure(image=self.icon_mic_accent)
                self.routing_info_label.configure(
                    text="Virtual Bus Active: Set app input to 'CABLE Output'",
                    text_color=ACCENT,
                )
            else:
                self.routing_icon_label.configure(image=self.icon_speaker_teal)
                self.routing_info_label.configure(
                    text="Direct Playback: Routing live audio to speakers",
                    text_color=TEAL,
                )
        except Exception as e:
            self.routing_info_label.configure(
                text=f"Audio stream error: {e}",
                text_color=DANGER,
            )

    def _on_volume_changed(self, value):
        val = float(value)
        self.audio_router.set_volume(val)
        self.vol_value_label.configure(text=f"{int(val * 100)}%")

    def _toggle_mute(self):
        new_state = not self.audio_router.is_muted
        self.audio_router.set_mute(new_state)
        if new_state:
            self.mute_btn.configure(
                text="Output Muted — Click to Unmute",
                image=self.icon_speaker_muted,
                fg_color=DANGER_DARK,
                hover_color="#4C1D2D",
                border_color=DANGER,
                text_color="#FCA5A5",
            )
        else:
            self.mute_btn.configure(
                text="Mute PC Output",
                image=self.icon_speaker,
                fg_color=BG_WELL,
                hover_color=BG_HOVER,
                border_color=BORDER_SUBTLE,
                text_color=TEXT_PRIMARY,
            )

    def _copy_url(self):
        self.clipboard_clear()
        self.clipboard_append(self.url)
        self.update()
        self.copy_btn.configure(
            text="Copied",
            image=self.icon_check,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=BG_BASE,
        )
        if self._copy_reset_job:
            self.after_cancel(self._copy_reset_job)
        self._copy_reset_job = self.after(1600, self._reset_copy_btn)

    def _reset_copy_btn(self):
        self.copy_btn.configure(
            text="Copy",
            image=self.icon_copy,
            fg_color=BG_HOVER,
            hover_color=BORDER_STRONG,
            text_color=TEXT_PRIMARY,
        )
        self._copy_reset_job = None

    def _install_vbcable(self):
        try:
            subprocess.Popen([sys.executable, os.path.join(os.path.dirname(__file__), "install_vbcable.py")])
        except Exception:
            webbrowser.open("https://vb-audio.com/Cable/index.htm")

    def _open_sound_settings(self):
        os.system("start ms-settings:sound")

    def on_client_change(self, count: int, info_text: str):
        self.client_count = count
        self.client_device_name = info_text

    def _update_loop(self):
        if self.client_count > 0:
            self.status_dot_label.configure(image=self.dot_live)
            self.status_pill_frame.configure(border_color=ACCENT)
            self.status_pill_text.configure(
                text=f"Live · {self.client_count} Connected",
                text_color=ACCENT,
            )
            self.conn_dot_label.configure(image=self.dot_live)
            self.device_status_label.configure(
                text=f"Connected: {self.client_device_name}",
                text_color=ACCENT,
            )
        else:
            self.status_dot_label.configure(image=self.dot_idle)
            self.status_pill_frame.configure(border_color=BORDER_SUBTLE)
            self.status_pill_text.configure(
                text="Server Ready · Standby",
                text_color=TEXT_SECONDARY,
            )
            self.conn_dot_label.configure(image=self.dot_idle)
            self.device_status_label.configure(
                text="Waiting for connection...",
                text_color=TEXT_SECONDARY,
            )

        vu_level = self.audio_router.get_vu_level()
        self.vu_meter.set_level(vu_level)

        if vu_level > 0.0001:
            db = max(-60, round(20 * math.log10(vu_level)))
            self.vu_db_label.configure(text=f"{db} dB")
        else:
            self.vu_db_label.configure(text="-inf dB")

        stats = self.audio_router.get_stats()
        self.telemetry_label.configure(
            text=(
                f"{stats['sample_rate'] // 1000} kHz · 16-bit PCM · "
                f"Pkts: {stats['packets_received']} · Buf: {stats['buffer_ms']} ms"
            )
        )

        self.after(50, self._update_loop)

    def on_close(self):
        try:
            self.audio_router.stop()
            self.server.stop()
        except Exception:
            pass
        self.destroy()
        sys.exit(0)


if __name__ == "__main__":
    app = MobMicApp()
    app.mainloop()
