# -*- coding: utf-8 -*-
"""
DualSense Windows Audio & Mic Mute Sync PS5 y PS4 (v36)
=======================================================
Correcciones de la v36:
1. Solución Definitiva al Conflicto de Vibración, Háptica HD y Gatillos Adaptativos (PS5):
   - En la v35, los encabezados HID de salida enviaban valid_flag0 = 0xFF y valid_flag1 = 0xD7,
     lo que activaba los bits de control de motores (0x01, 0x02), gatillos (0x04, 0x08) y
     limitador de potencia de vibración (0x40), sobrescribiendo a 0 la vibración y la háptica
     HD de los juegos.
   - En la v36 se restringen las banderas exclusivamente a los canales de audio y LED de mute:
       * valid_flag0 = 0xF0 (0x10 Headphone Vol | 0x20 Speaker Vol | 0x40 Mic Vol | 0x80 Audio Routing)
       * valid_flag1 = 0x81 (0x01 Mic Mute LED | 0x80 Audio Preamp Boost)
   - De este modo, el firmware del DualSense ignora los bytes de motores/gatillos de nuestra app
     y deja el 100% de la vibración, háptica HD, gatillos adaptativos y barra de luz bajo el
     control exclusivo del juego.
2. Optimización del Bus HID (USB y Bluetooth):
   - Envío instantáneo cuando cambia el estado de Mute, el volumen de Windows o el modo de audio,
     y refresco ligero de mantenimiento para no saturar la cola de paquetes hápticos del juego.
3. Mantiene todas las funciones previas:
   - Soporte USB y Bluetooth (reportes 0x02 / 0x31 para PS5 y 0x05 / 0x11 para PS4 con CRC-32).
   - Lectura diferenciada de reporte 0x01 (Byte 10) y 0x31 (Byte 11) sin falsos disparos con Flecha Abajo.
   - Detector de Steam en segundo plano y selector de idioma persistente (ES / EN) en 'config.json'.
"""

import sys
import os
import time
import zlib
import ctypes
import subprocess
import threading
import math
import struct
import wave
import io
import json
import tkinter as tk
from tkinter import ttk, messagebox

SONY_VID = 0x054C
DUALSENSE_PID = 0x0CE6  # PS5 DualSense
DS4_V1_PID = 0x05C4     # PS4 DualShock 4 v1
DS4_V2_PID = 0x09CC     # PS4 DualShock 4 v2

LANG_DATA = {
    "ES": {
        "title": "DualSense Windows Audio & Mic Mute Sync PS5 y PS4",
        "header": "DualSense Windows Audio & Mic Mute Sync PS5 y PS4",
        "mando_label": "Mando Conectado:",
        "lang_label": "Idioma / Language:",
        "status_disconnected": "HID: Desconectado | Selecciona tu mando y activa",
        "status_connected": "{conn_type} HID: Conectado a {mando} | Servicio Activo",
        "steam_warn": "⚠️ Steam abierto en segundo plano: puede apagar el LED naranja del mando",
        "steam_ok": "✅ Sin conflictos de Steam en segundo plano",
        "mic_active": "Micrófono Windows: ACTIVO ⚪ (Luz Apagada / Azul PS4)",
        "mic_muted": "Micrófono Windows: SILENCIADO 🟠 (Luz Naranja / Ganancia 0%)",
        "spk_headset": "Altavoz + Headset",
        "spk_only": "Solo Altavoz",
        "boost_text": "⚡ Potencia Amplificada 100% (Salida Máxima)",
        "vol_text": "Volumen Windows: {vol}%",
        "vol_text_placeholder": "Volumen Windows: --%",
        "btn_toggle_mute": "🔘 Alternar Mute de Micrófonos (PS5 / PS4)",
        "btn_start": "▶ Activar Servicio",
        "btn_test": "🔊 Probar Tono",
        "btn_hide": "🗕 Segundo Plano",
        "btn_stop": "⏸ Detener",
        "btn_exit": "✖ Salir del Programa",
        "msg_hid_missing": "Librería 'hid' no instalada.",
        "msg_no_dev": "No se encontró el mando {mando} conectado por USB o Bluetooth.",
        "msg_conn_success": "Conectado con éxito a {mode} ({conn_type}).",
        "msg_usb_warn_title": "Conexión del Mando"
    },
    "EN": {
        "title": "DualSense Windows Audio & Mic Mute Sync PS5 & PS4",
        "header": "DualSense Windows Audio & Mic Mute Sync PS5 & PS4",
        "mando_label": "Connected Controller:",
        "lang_label": "Idioma / Language:",
        "status_disconnected": "HID: Disconnected | Select controller and activate",
        "status_connected": "{conn_type} HID: Connected to {mando} | Service Active",
        "steam_warn": "⚠️ Steam running in background: may turn off controller orange LED",
        "steam_ok": "✅ No background Steam conflicts detected",
        "mic_active": "Windows Microphone: ACTIVE ⚪ (Light Off / PS4 Blue)",
        "mic_muted": "Windows Microphone: MUTED 🟠 (Orange Light / 0% Gain)",
        "spk_headset": "Speaker + Headset",
        "spk_only": "Speaker Only",
        "boost_text": "⚡ 100% Amplified Power (Maximum Output)",
        "vol_text": "Windows Volume: {vol}%",
        "vol_text_placeholder": "Windows Volume: --%",
        "btn_toggle_mute": "🔘 Toggle Microphone Mute (PS5 / PS4)",
        "btn_start": "▶ Start Service",
        "btn_test": "🔊 Test Tone",
        "btn_hide": "🗕 Background Mode",
        "btn_stop": "⏸ Stop",
        "btn_exit": "✖ Exit Application",
        "msg_hid_missing": "'hid' library is not installed.",
        "msg_no_dev": "{mando} controller connected via USB or Bluetooth was not found.",
        "msg_conn_success": "Successfully connected to {mode} ({conn_type}).",
        "msg_usb_warn_title": "Controller Connection"
    }
}

def is_steam_running():
    """Verifica si steam.exe está ejecutándose en segundo plano en Windows."""
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        output = subprocess.check_output(
            ['tasklist', '/FI', 'IMAGENAME eq steam.exe', '/NH'],
            startupinfo=startupinfo,
            stderr=subprocess.DEVNULL,
            text=True
        )
        return "steam.exe" in output.lower()
    except Exception:
        return False

def get_config_path():
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "config.json")

def load_saved_language():
    try:
        path = get_config_path()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                lang = data.get("language", "ES")
                if lang in LANG_DATA:
                    return lang
    except Exception:
        pass
    return "ES"

def save_language(lang):
    try:
        path = get_config_path()
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"language": lang}, f, indent=2)
    except Exception:
        pass


class DualControllerHID:
    def __init__(self):
        self.device_handle = None
        self.hid = None
        self.last_button_state = False
        self.current_mode = "PS5"
        self.is_bluetooth = False
        self.bt_seq = 0
        self.write_lock = threading.Lock()
        self._init_hid()

    def _init_hid(self):
        try:
            import hid
            self.hid = hid
        except ImportError:
            self.hid = None

    def _detect_bluetooth(self, dev_info):
        """Detecta si el dispositivo HID está conectado por Bluetooth o por USB."""
        if dev_info.get('bus_type', 0) == 2:
            return True
        raw_path = dev_info.get('path', b'')
        if isinstance(raw_path, bytes):
            path_str = raw_path.decode('utf-8', errors='ignore').lower()
        else:
            path_str = str(raw_path).lower()
        if 'bth' in path_str or '00001124-0000-1000-8000-00805f9b34fb' in path_str:
            return True
        if dev_info.get('interface_number', -1) == -1 and 'usb' not in path_str:
            return True
        return False

    def connect(self, mode="PS5", current_lang="ES"):
        self.current_mode = mode
        self.last_button_state = False
        self.is_bluetooth = False
        self.bt_seq = 0
        texts = LANG_DATA[current_lang]
        if not self.hid:
            return False, texts["msg_hid_missing"], "USB"

        try:
            target_pids = [DUALSENSE_PID] if mode == "PS5" else [DS4_V1_PID, DS4_V2_PID]
            found_dev = None

            for pid in target_pids:
                devices = self.hid.enumerate(SONY_VID, pid)
                if devices:
                    # 1. Prioridad máxima: Interfaz estándar Gamepad HID (Usage Page 1, Usage 5)
                    for d in devices:
                        if d.get('usage_page', 0) == 1 and d.get('usage', 0) == 5:
                            found_dev = d
                            break
                    # 2. Segunda prioridad: Interfaz Vendor Sony (Usage Page 65280)
                    if not found_dev:
                        for d in devices:
                            if d.get('usage_page', 0) == 65280:
                                found_dev = d
                                break
                    # 3. Fallback: Interfaz 0
                    if not found_dev:
                        for d in devices:
                            if d.get('interface_number', -1) == 0:
                                found_dev = d
                                break
                    if not found_dev and len(devices) > 0:
                        found_dev = devices[0]
                if found_dev:
                    break

            if not found_dev:
                m_str = "DualSense (PS5)" if mode == "PS5" else "DualShock 4 (PS4)"
                return False, texts["msg_no_dev"].format(mando=m_str), "USB"

            self.is_bluetooth = self._detect_bluetooth(found_dev)
            conn_type = "Bluetooth" if self.is_bluetooth else "USB"

            self.device_handle = self.hid.device()
            self.device_handle.open_path(found_dev['path'])
            self.device_handle.set_nonblocking(True)
            return True, texts["msg_conn_success"].format(mode=mode, conn_type=conn_type), conn_type
        except Exception as e:
            return False, str(e), "USB"

    def read_mic_button_press_realtime(self):
        if not self.device_handle or self.current_mode != "PS5":
            return False

        latest_data = None
        try:
            while True:
                data = self.device_handle.read(128)
                if not data:
                    break
                latest_data = data
        except Exception:
            pass

        if not latest_data or len(latest_data) < 10:
            return False

        report_id = latest_data[0]
        button_pressed = False

        if report_id == 0x01 and len(latest_data) >= 11:
            # Reporte USB nativo (64 bytes): Byte 10 bit 0x04 = Mute
            button_pressed = bool(latest_data[10] & 0x04)
        elif report_id == 0x31 and len(latest_data) >= 12:
            # Reporte extendido Bluetooth / Steam Input (78 bytes): Byte 11 bit 0x04 = Mute
            button_pressed = bool(latest_data[11] & 0x04)
        elif len(latest_data) == 63:
            button_pressed = bool(latest_data[9] & 0x04)
        else:
            return False

        triggered = False
        if button_pressed and not self.last_button_state:
            triggered = True
            self.last_button_state = True
        elif not button_pressed:
            self.last_button_state = False

        return triggered

    def _append_bt_crc32(self, report_78):
        """Calcula y escribe la firma CRC-32 Bluetooth HID (semilla 0xA2) en bytes 74..77."""
        crc = zlib.crc32(bytes([0xA2]) + bytes(report_78[:74])) & 0xFFFFFFFF
        report_78[74:78] = list(struct.pack('<I', crc))
        return report_78

    def send_audio_activation_report(self, speaker_vol=100, headset_vol=100, mode="both", boost_mode=True, mic_muted=False):
        if not self.device_handle:
            return False

        with self.write_lock:
            try:
                if self.current_mode == "PS5":
                    if speaker_vol <= 0:
                        spk_byte = 0x00
                    else:
                        max_hex = 0x8E if boost_mode else 0x66
                        min_hex = 0x3C
                        spk_byte = min_hex + int((speaker_vol / 100.0) * (max_hex - min_hex))

                    if headset_vol <= 0:
                        headset_byte = 0x00
                    else:
                        headset_byte = 0x1E + int((headset_vol / 100.0) * (0x9D - 0x1E))

                    mic_byte = 0x00 if mic_muted else 0x40
                    led_byte = 0x01 if mic_muted else 0x00
                    mode_byte = 0x7C if mode == "speaker" else (0x4C if mode == "headset" else 0x6C)

                    # BANDERAS SEGURAS DE AUDIO Y LED DE MUTE (SIN TOCAR VIBRACIÓN NI GATILLOS):
                    # valid_flag0 = 0xF0 -> 0x10 (Headset Vol) | 0x20 (Speaker Vol) | 0x40 (Mic Vol) | 0x80 (Audio Control)
                    #   * Bits 0x01 (Rumble), 0x02 (HD Haptics), 0x04 (R2 Trigger), 0x08 (L2 Trigger) quedan en 0
                    #     para no interferir jamás con la vibración ni háptica del juego.
                    # valid_flag1 = 0x81 -> 0x01 (Mic Mute LED) | 0x80 (Audio Control 2 / Preamp)
                    #   * Bits 0x40 (Motor Power Limit), 0x04 (Lightbar) y 0x10 (Player LEDs) quedan en 0
                    #     para no limitar la potencia de vibración ni apagar las luces del juego.
                    SAFE_FLAG_0 = 0xF0
                    SAFE_FLAG_1 = 0x81

                    if self.is_bluetooth:
                        # Reporte Bluetooth DualSense 0x31 (78 bytes con CRC-32)
                        report = [0] * 78
                        report[0] = 0x31
                        report[1] = ((self.bt_seq & 0x0F) << 4) | 0x02
                        self.bt_seq = (self.bt_seq + 1) & 0x0F

                        report[2] = SAFE_FLAG_0
                        report[3] = SAFE_FLAG_1
                        report[6] = headset_byte
                        report[7] = spk_byte
                        report[8] = mic_byte
                        report[9] = mode_byte
                        report[10] = led_byte

                        report[39] = 0x05

                        self._append_bt_crc32(report)
                        res = self.device_handle.write(bytes(report))
                        return res > 0
                    else:
                        # Reporte USB DualSense 0x02 (48 bytes)
                        report = [0] * 48
                        report[0] = 0x02
                        report[1] = SAFE_FLAG_0
                        report[2] = SAFE_FLAG_1
                        report[5] = headset_byte
                        report[6] = spk_byte
                        report[7] = mic_byte
                        report[8] = mode_byte
                        report[9] = led_byte

                        report[38] = 0x05

                        res = self.device_handle.write(bytes(report))
                        return res > 0

                else:
                    r_val = 0xFF if mic_muted else 0x00
                    g_val = 0x33 if mic_muted else 0x80
                    b_val = 0x00 if mic_muted else 0xFF

                    if self.is_bluetooth:
                        # Reporte Bluetooth DualShock 4 0x11 (78 bytes con CRC-32)
                        report = [0] * 78
                        report[0] = 0x11
                        report[1] = 0xC0
                        report[2] = 0x20
                        report[3] = 0x04  # Máscara 0x04: Exclusivamente LED RGB (sin vibración)
                        report[4] = 0x00
                        report[5] = 0x00
                        report[6] = r_val
                        report[7] = g_val
                        report[8] = b_val
                        self._append_bt_crc32(report)
                        res = self.device_handle.write(bytes(report))
                        return res > 0
                    else:
                        # Reporte USB DualShock 4 0x05 (32 bytes)
                        report = [0] * 32
                        report[0] = 0x05
                        report[1] = 0x04  # Máscara 0x04: Exclusivamente LED RGB (sin vibración)
                        report[2] = 0x00
                        report[3] = 0x00
                        report[4] = r_val
                        report[5] = g_val
                        report[6] = b_val
                        res = self.device_handle.write(bytes(report))
                        return res > 0
            except Exception:
                return False

    def close(self):
        with self.write_lock:
            if self.device_handle:
                try:
                    self.device_handle.close()
                except Exception:
                    pass
                self.device_handle = None


class DualSenseApp:
    def __init__(self, root):
        self.root = root
        self.current_lang = load_saved_language()

        self.root.title(LANG_DATA[self.current_lang]["title"])
        self.root.geometry("650x575")
        self.root.resizable(False, False)

        self.is_running = False
        self.thread = None
        self.hid_ctrl = DualControllerHID()
        self.volume_obj = None
        self.mic_muted = False
        self.last_vol_pct = 100
        self.steam_detected = False
        self.conn_type_str = "USB"
        self.force_report_refresh = True

        self.root.configure(bg="#1e1e2e")

        # Título Principal
        self.lbl_title = tk.Label(
            root, text=LANG_DATA[self.current_lang]["header"], font=("Segoe UI", 12, "bold"),
            fg="#cdd6f4", bg="#1e1e2e"
        )
        self.lbl_title.pack(pady=(10, 2))

        # Fila de Selector de Idioma y Selector de Mando
        frame_top_settings = tk.Frame(root, bg="#1e1e2e")
        frame_top_settings.pack(pady=4)

        # Idioma
        self.lbl_lang = tk.Label(frame_top_settings, text=LANG_DATA[self.current_lang]["lang_label"], font=("Segoe UI", 9, "bold"), fg="#cba6f7", bg="#1e1e2e")
        self.lbl_lang.pack(side="left", padx=(0, 4))

        self.combo_lang = ttk.Combobox(
            frame_top_settings, values=["Español", "English"],
            state="readonly", width=9, font=("Segoe UI", 9, "bold")
        )
        self.combo_lang.current(0 if self.current_lang == "ES" else 1)
        self.combo_lang.pack(side="left", padx=(0, 15))
        self.combo_lang.bind("<<ComboboxSelected>>", self.on_language_change)

        # Mando
        self.lbl_mando = tk.Label(frame_top_settings, text=LANG_DATA[self.current_lang]["mando_label"], font=("Segoe UI", 9, "bold"), fg="#f9e2af", bg="#1e1e2e")
        self.lbl_mando.pack(side="left", padx=(0, 4))

        self.combo_mando = ttk.Combobox(
            frame_top_settings, values=["DualSense (PS5)", "DualShock 4 (PS4)"],
            state="readonly", width=18, font=("Segoe UI", 9, "bold")
        )
        self.combo_mando.current(0)
        self.combo_mando.pack(side="left")

        # Estado HID
        self.lbl_dev = tk.Label(
            root, text=LANG_DATA[self.current_lang]["status_disconnected"], font=("Segoe UI", 9, "bold"),
            fg="#89b4fa", bg="#1e1e2e"
        )
        self.lbl_dev.pack(pady=2)

        # Estado de Conflicto Steam
        self.lbl_steam = tk.Label(
            root, text="", font=("Segoe UI", 8, "bold"),
            fg="#f9e2af", bg="#1e1e2e"
        )
        self.lbl_steam.pack(pady=1)

        # Estado del Micrófono
        self.lbl_mic_status = tk.Label(
            root, text=LANG_DATA[self.current_lang]["mic_active"], font=("Segoe UI", 10, "bold"),
            fg="#a6e3a1", bg="#1e1e2e"
        )
        self.lbl_mic_status.pack(pady=4)

        # Opciones de audio (Radiobuttons)
        frame_opts = tk.Frame(root, bg="#1e1e2e")
        frame_opts.pack(pady=4)
        
        self.mode_var = tk.StringVar(value="both")
        self.rb1 = tk.Radiobutton(frame_opts, text=LANG_DATA[self.current_lang]["spk_headset"], variable=self.mode_var, value="both", bg="#1e1e2e", fg="#a6e3a1", selectcolor="#181825", activebackground="#1e1e2e", command=self._mark_dirty)
        self.rb2 = tk.Radiobutton(frame_opts, text=LANG_DATA[self.current_lang]["spk_only"], variable=self.mode_var, value="speaker", bg="#1e1e2e", fg="#89b4fa", selectcolor="#181825", activebackground="#1e1e2e", command=self._mark_dirty)
        self.rb1.pack(side="left", padx=5)
        self.rb2.pack(side="left", padx=5)

        # Potencia Amplificada
        frame_boost = tk.Frame(root, bg="#1e1e2e")
        frame_boost.pack(pady=4)
        self.boost_var = tk.BooleanVar(value=True)
        self.cb_boost = tk.Checkbutton(
            frame_boost, text=LANG_DATA[self.current_lang]["boost_text"],
            variable=self.boost_var, bg="#1e1e2e", fg="#f9e2af", selectcolor="#181825", activebackground="#1e1e2e",
            font=("Segoe UI", 9, "bold"), command=self._mark_dirty
        )
        self.cb_boost.pack()

        # Volumen
        self.lbl_vol = tk.Label(
            root, text=LANG_DATA[self.current_lang]["vol_text_placeholder"], font=("Segoe UI", 12, "bold"),
            fg="#a6e3a1", bg="#1e1e2e"
        )
        self.lbl_vol.pack(pady=2)

        # Botón Alternar Mute
        frame_toggle = tk.Frame(root, bg="#1e1e2e")
        frame_toggle.pack(pady=6)
        self.btn_toggle_mute = tk.Button(
            frame_toggle, text=LANG_DATA[self.current_lang]["btn_toggle_mute"], font=("Segoe UI", 9, "bold"),
            bg="#fab387", fg="#11111b", activebackground="#f9e2af",
            width=38, height=1, relief="flat", command=self.toggle_mic_mute
        )
        self.btn_toggle_mute.pack()

        # Botones Principales
        frame_buttons = tk.Frame(root, bg="#1e1e2e")
        frame_buttons.pack(pady=8)

        self.btn_start = tk.Button(
            frame_buttons, text=LANG_DATA[self.current_lang]["btn_start"], font=("Segoe UI", 10, "bold"),
            bg="#a6e3a1", fg="#11111b", activebackground="#94e2d5",
            width=15, height=1, relief="flat", command=self.start_sync
        )
        self.btn_start.pack(side="left", padx=4)

        self.btn_test = tk.Button(
            frame_buttons, text=LANG_DATA[self.current_lang]["btn_test"], font=("Segoe UI", 10, "bold"),
            bg="#89b4fa", fg="#11111b", activebackground="#b4befe",
            width=13, height=1, relief="flat", command=self.play_test_tone
        )
        self.btn_test.pack(side="left", padx=4)

        self.btn_hide = tk.Button(
            frame_buttons, text=LANG_DATA[self.current_lang]["btn_hide"], font=("Segoe UI", 10, "bold"),
            bg="#b4befe", fg="#11111b", activebackground="#cba6f7",
            width=15, height=1, relief="flat", command=self.hide_to_background
        )
        self.btn_hide.pack(side="left", padx=4)

        self.btn_stop = tk.Button(
            frame_buttons, text=LANG_DATA[self.current_lang]["btn_stop"], font=("Segoe UI", 10, "bold"),
            bg="#fab387", fg="#11111b", activebackground="#f9e2af",
            width=10, height=1, relief="flat", state="disabled", command=self.stop_sync
        )
        self.btn_stop.pack(side="left", padx=4)

        frame_exit = tk.Frame(root, bg="#1e1e2e")
        frame_exit.pack(pady=4)
        
        self.btn_exit = tk.Button(
            frame_exit, text=LANG_DATA[self.current_lang]["btn_exit"], font=("Segoe UI", 10, "bold"),
            bg="#f38ba8", fg="#11111b", activebackground="#eba0ac",
            width=18, height=1, relief="flat", command=self.exit_app
        )
        self.btn_exit.pack()

        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_background)
        self.check_steam_background()

        if "--minimized" in sys.argv or "--autostart" in sys.argv:
            self.root.after(500, self.auto_start_minimized)

    def _mark_dirty(self):
        self.force_report_refresh = True

    def check_steam_background(self):
        def _worker():
            running = is_steam_running()
            self.steam_detected = running
            texts = LANG_DATA[self.current_lang]
            if running:
                self.root.after(0, lambda: self.lbl_steam.config(text=texts["steam_warn"], fg="#f9e2af"))
            else:
                self.root.after(0, lambda: self.lbl_steam.config(text=texts["steam_ok"], fg="#94e2d5"))
        threading.Thread(target=_worker, daemon=True).start()

    def on_language_change(self, event=None):
        selected = self.combo_lang.get()
        new_lang = "ES" if "Español" in selected or "Spanish" in selected else "EN"
        
        if new_lang != self.current_lang:
            self.current_lang = new_lang
            save_language(new_lang)
            self.refresh_ui_texts()

    def refresh_ui_texts(self):
        texts = LANG_DATA[self.current_lang]
        self.root.title(texts["title"])
        self.lbl_title.config(text=texts["header"])
        self.lbl_lang.config(text=texts["lang_label"])
        self.lbl_mando.config(text=texts["mando_label"])
        
        if not self.is_running:
            self.lbl_dev.config(text=texts["status_disconnected"])
        else:
            mando_sel = self.combo_mando.get()
            self.lbl_dev.config(text=texts["status_connected"].format(conn_type=self.conn_type_str, mando=mando_sel))

        if self.steam_detected:
            self.lbl_steam.config(text=texts["steam_warn"], fg="#f9e2af")
        else:
            self.lbl_steam.config(text=texts["steam_ok"], fg="#94e2d5")

        if self.mic_muted:
            self.lbl_mic_status.config(text=texts["mic_muted"])
        else:
            self.lbl_mic_status.config(text=texts["mic_active"])

        self.rb1.config(text=texts["spk_headset"])
        self.rb2.config(text=texts["spk_only"])
        self.cb_boost.config(text=texts["boost_text"])

        if self.last_vol_pct is not None:
            self.lbl_vol.config(text=texts["vol_text"].format(vol=self.last_vol_pct))
        else:
            self.lbl_vol.config(text=texts["vol_text_placeholder"])

        self.btn_toggle_mute.config(text=texts["btn_toggle_mute"])
        self.btn_start.config(text=texts["btn_start"])
        self.btn_test.config(text=texts["btn_test"])
        self.btn_hide.config(text=texts["btn_hide"])
        self.btn_stop.config(text=texts["btn_stop"])
        self.btn_exit.config(text=texts["btn_exit"])

    def auto_start_minimized(self):
        self.start_sync()
        self.hide_to_background()

    def hide_to_background(self):
        if not self.is_running:
            self.start_sync()
        self.root.withdraw()

    def play_test_tone(self):
        threading.Thread(target=self._generate_and_play_tone, daemon=True).start()

    def _generate_and_play_tone(self):
        try:
            import winsound
            sample_rate = 44100
            duration_sec = 0.6
            freq = 880.0
            num_samples = int(sample_rate * duration_sec)

            buf = io.BytesIO()
            with wave.open(buf, 'wb') as wav_file:
                wav_file.setnchannels(2)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)

                samples = []
                for i in range(num_samples):
                    t = float(i) / sample_rate
                    val = int(16000.0 * math.sin(2.0 * math.pi * freq * t))
                    samples.append(struct.pack('<hh', val, val))

                wav_file.writeframes(b''.join(samples))

            buf.seek(0)
            winsound.PlaySound(buf.read(), winsound.SND_MEMORY | winsound.SND_ASYNC)
        except Exception:
            try:
                import winsound
                winsound.Beep(880, 500)
            except Exception:
                pass

    def start_sync(self):
        if not self.is_running:
            self.check_steam_background()
            mando_sel = self.combo_mando.get()
            mode_code = "PS5" if "PS5" in mando_sel else "PS4"

            ok, msg, conn_type = self.hid_ctrl.connect(mode=mode_code, current_lang=self.current_lang)
            if not ok:
                messagebox.showwarning(LANG_DATA[self.current_lang]["msg_usb_warn_title"], msg)
                return

            self.conn_type_str = conn_type
            self.is_running = True
            self.force_report_refresh = True
            self.combo_mando.config(state="disabled")
            self.btn_start.config(state="disabled", bg="#6c7086")
            self.btn_stop.config(state="normal", bg="#fab387")
            self.lbl_dev.config(
                text=LANG_DATA[self.current_lang]["status_connected"].format(conn_type=conn_type, mando=mando_sel),
                fg="#a6e3a1"
            )

            self.thread = threading.Thread(target=self.audio_loop, daemon=True)
            self.thread.start()

    def stop_sync(self):
        if self.is_running:
            self.is_running = False
            self.hid_ctrl.close()
            self.combo_mando.config(state="readonly")
            self.btn_start.config(state="normal", bg="#a6e3a1")
            self.btn_stop.config(state="disabled", bg="#6c7086")
            self.lbl_dev.config(
                text=LANG_DATA[self.current_lang]["status_disconnected"],
                fg="#89b4fa"
            )

    def _apply_windows_mic_mute_real_async(self, mute_state):
        try:
            import comtypes
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            comtypes.CoInitialize()

            device_enumerator = AudioUtilities.GetDeviceEnumerator()
            if device_enumerator:
                collection = device_enumerator.EnumAudioEndpoints(1, 1)
                count = collection.GetCount()

                for i in range(count):
                    try:
                        imm_device = collection.Item(i)
                        interface = imm_device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
                        vol_obj = interface.QueryInterface(IAudioEndpointVolume)

                        if vol_obj:
                            vol_obj.SetMute(1 if mute_state else 0, None)
                            ch_count = vol_obj.GetChannelCount()
                            for c in range(ch_count):
                                try:
                                    vol_obj.SetChannelVolumeLevelScalar(c, 0.0 if mute_state else 1.0, None)
                                except Exception:
                                    pass
                            try:
                                vol_obj.SetMasterVolumeLevelScalar(0.0 if mute_state else 1.0, None)
                            except Exception:
                                pass
                    except Exception:
                        pass

            comtypes.CoUninitialize()
        except Exception:
            pass

    def toggle_mic_mute(self):
        self.mic_muted = not self.mic_muted
        self.force_report_refresh = True
        texts = LANG_DATA[self.current_lang]

        if self.mic_muted:
            self.update_mic_label(texts["mic_muted"], "#fab387")
        else:
            self.update_mic_label(texts["mic_active"], "#a6e3a1")

        # Envío inmediato del reporte HID (USB o Bluetooth) para encender/apagar el LED naranja al instante
        if self.is_running:
            self.hid_ctrl.send_audio_activation_report(
                speaker_vol=self.last_vol_pct or 100,
                headset_vol=self.last_vol_pct or 100,
                mode=self.mode_var.get(),
                boost_mode=self.boost_var.get(),
                mic_muted=self.mic_muted
            )

        threading.Thread(target=self._apply_windows_mic_mute_real_async, args=(self.mic_muted,), daemon=True).start()

    def audio_loop(self):
        import comtypes
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        comtypes.CoInitialize()

        try:
            speakers = AudioUtilities.GetSpeakers()
            if hasattr(speakers, 'EndpointVolume'):
                self.volume_obj = speakers.EndpointVolume
            elif hasattr(speakers, 'interface') and hasattr(speakers.interface, 'Activate'):
                interface = speakers.interface.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None)
                self.volume_obj = interface.QueryInterface(IAudioEndpointVolume)
        except Exception:
            pass

        steam_check_counter = 0
        keepalive_counter = 0
        last_sent_state = None

        while self.is_running:
            try:
                if self.hid_ctrl.read_mic_button_press_realtime():
                    self.toggle_mic_mute()

                win_vol_pct = 100
                if self.volume_obj:
                    if self.volume_obj.GetMute():
                        self.volume_obj.SetMute(0, None)
                    vol_scalar = self.volume_obj.GetMasterVolumeLevelScalar()
                    win_vol_pct = int(vol_scalar * 100)
                    self.update_vol_label(win_vol_pct)

                mode = self.mode_var.get()
                boost = self.boost_var.get()
                current_state = (win_vol_pct, mode, boost, self.mic_muted)

                # Intervalo adaptativo: envía al instante si hubo cambios;
                # en reposo mantiene un pulso ligero (cada 150 ms) para no saturar
                # la cola de vibración y háptica HD de los juegos.
                keepalive_counter += 1
                keepalive_limit = 5 if self.steam_detected else 15

                if self.force_report_refresh or current_state != last_sent_state or keepalive_counter >= keepalive_limit:
                    self.hid_ctrl.send_audio_activation_report(
                        speaker_vol=win_vol_pct,
                        headset_vol=win_vol_pct,
                        mode=mode,
                        boost_mode=boost,
                        mic_muted=self.mic_muted
                    )
                    last_sent_state = current_state
                    self.force_report_refresh = False
                    keepalive_counter = 0

                steam_check_counter += 1
                if steam_check_counter >= 300:
                    steam_check_counter = 0
                    self.check_steam_background()

            except Exception:
                pass

            time.sleep(0.01)

        comtypes.CoUninitialize()

    def update_vol_label(self, vol_pct):
        self.last_vol_pct = vol_pct
        texts = LANG_DATA[self.current_lang]
        self.root.after(0, lambda: self.lbl_vol.config(text=texts["vol_text"].format(vol=vol_pct)))

    def update_mic_label(self, text, color):
        self.root.after(0, lambda: self.lbl_mic_status.config(text=text, fg=color))

    def exit_app(self):
        self.is_running = False
        self.hid_ctrl.close()
        self.root.after(200, self.root.destroy)

if __name__ == "__main__":
    root = tk.Tk()
    app = DualSenseApp(root)
    root.mainloop()
