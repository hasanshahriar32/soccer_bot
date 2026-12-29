#!/usr/bin/env python3
"""
====================================================================
      SOCCER BOT - ROBUST ARDUINO MOTOR TCP CONTROLLER (PORT 9000)
====================================================================
Features:
  1. Auto-detection & auto-reconnect for Arduino UNO (/dev/ttyACM0)
  2. Background serial drain thread: prevents Arduino TX buffer lockup!
  3. Backward-compatible single-byte direction commands ('F', 'B', 'L', 'R', 'S',
     speed presets '1'-'5') AND independent signed wheel PWM frames ('M:<l>,<r>')
  4. Exact magnitude-preserving translation of SET:l,r and L:l R:r (including
     mixed-zero single-wheel stops) clamped to [-255, 255]
  5. Automatic failsafe stop on client disconnect OR command-age watchdog timeout
====================================================================
"""

import os
import glob
import socket
import serial
import threading
import time
import sys

ser = None
lock = threading.Lock()
last_cmd_sent = None
last_motion_time = 0.0
active_motion = False
WATCHDOG_TIMEOUT_SEC = float(os.environ.get("MOTOR_WATCHDOG_SEC", "0.75"))

def get_arduino_port():
    # Prefer explicit Arduino by-id symlinks
    for p in sorted(glob.glob("/dev/serial/by-id/*")):
        name = os.path.basename(p).lower()
        if "cp210" in name or "silicon_labs" in name:
            continue # Skip LiDAR
        if "arduino" in name or "uno" in name or "cdc" in name or "ch340" in name:
            return os.path.realpath(p)
    
    # Fallback to /dev/ttyACM*
    acm_ports = sorted(glob.glob("/dev/ttyACM*"))
    if acm_ports:
        return acm_ports[0]
    return None

def serial_manager():
    """Manages Arduino connection and automatically reconnects on cable pulls/resets."""
    global ser, last_cmd_sent, active_motion
    while True:
        with lock:
            s = ser
        
        need_connect = False
        if s is None or not s.is_open:
            need_connect = True
        else:
            try:
                # Active probe to verify file descriptor is alive
                _ = s.in_waiting
            except Exception:
                need_connect = True
                with lock:
                    try:
                        s.close()
                    except Exception:
                        pass
                    ser = None
                    last_cmd_sent = None
                    active_motion = False

        if need_connect:
            port = get_arduino_port()
            if port:
                try:
                    s_new = serial.Serial(port, 9600, timeout=1.0)
                    time.sleep(2.0) # Wait for Arduino bootloader to complete
                    s_new.reset_input_buffer()
                    s_new.reset_output_buffer()
                    with lock:
                        ser = s_new
                        last_cmd_sent = None
                        active_motion = False
                    print(f"[OK] Arduino connected successfully on {port} @ 9600 Baud!", flush=True)
                except Exception as e:
                    print(f"[WARN] Failed to connect Arduino on {port}: {e}", flush=True)
            time.sleep(1.5)
        else:
            time.sleep(1.0)

threading.Thread(target=serial_manager, daemon=True).start()

def serial_drain_thread():
    """Continuously drains Arduino serial output to prevent TX buffer deadlock."""
    global ser
    while True:
        with lock:
            s = ser
        if s and s.is_open:
            try:
                line = s.readline()
                if line:
                    text = line.decode('utf-8', errors='ignore').strip()
                    if text:
                        print(f"[ARDUINO] {text}", flush=True)
            except Exception:
                time.sleep(0.1)
        else:
            time.sleep(0.5)

threading.Thread(target=serial_drain_thread, daemon=True).start()

def translate_wheel_command(line):
    """Pure command translator preserving independent signed wheel PWM.

    Accepts:
      - Single-character legacy motion commands: F, B, L, R, S
      - Speed presets: '1' .. '5'
      - Differential PWM pairs: 'SET:<l>,<r>' or 'L:<l> R:<r>'

    Returns:
      - Single-character command string, 'M:<l>,<r>' (clamped to [-255, 255]),
        or None if malformed/unsupported. Mixed-zero pairs (e.g., SET:0,150)
        explicitly emit 'M:0,150' instead of being dropped.
    """
    text = line.strip()
    if not text:
        return None
    if text in ('F', 'B', 'L', 'R', 'S', '1', '2', '3', '4', '5'):
        return text
    if text.startswith('SET:'):
        vals = text[4:].split(',')
        if len(vals) != 2:
            return None
        try:
            left = max(-255, min(255, int(vals[0].strip())))
            right = max(-255, min(255, int(vals[1].strip())))
        except ValueError:
            return None
        return 'S' if (left == 0 and right == 0) else f'M:{left},{right}'
    if text.startswith('L:') or text.startswith('l:'):
        parts = text.split()
        if len(parts) != 2 or ':' not in parts[0] or ':' not in parts[1]:
            return None
        if parts[1][0] not in ('R', 'r'):
            return None
        try:
            left = max(-255, min(255, int(parts[0].split(':', 1)[1].strip())))
            right = max(-255, min(255, int(parts[1].split(':', 1)[1].strip())))
        except ValueError:
            return None
        return 'S' if (left == 0 and right == 0) else f'M:{left},{right}'
    return None


def is_stop_command(cmd):
    return cmd in ('S', 'M:0,0')


def send_to_arduino(char_cmd):
    """Sends a validated command ('F','B','L','R','S','1'-'5', or 'M:<l>,<r>') to Arduino."""
    global last_cmd_sent, last_motion_time, active_motion, ser
    if char_cmd is None:
        return
    is_preset = char_cmd in ('1', '2', '3', '4', '5')
    is_legacy = char_cmd in ('F', 'B', 'L', 'R', 'S')
    is_pwm = char_cmd.startswith('M:')
    if not (is_preset or is_legacy or is_pwm):
        return

    stop_cmd = is_stop_command(char_cmd)
    if not stop_cmd and not is_preset:
        last_motion_time = time.time()
        active_motion = True

    # Deduplicate repeated identical motion commands, but ALWAYS allow stop commands
    # so watchdog/emergency stops are never suppressed.
    if char_cmd == last_cmd_sent and not stop_cmd:
        return

    with lock:
        s = ser
        if s and s.is_open:
            try:
                wire = f"{char_cmd}\n" if is_pwm else char_cmd
                s.write(wire.encode('utf-8'))
                s.flush()
                last_cmd_sent = char_cmd
                if stop_cmd:
                    active_motion = False
                print(f"[MOTOR] Sent '{char_cmd}' to Arduino", flush=True)
            except Exception as e:
                print(f"[SERIAL ERR] Failed to write '{char_cmd}': {e}", flush=True)
                try:
                    s.close()
                except Exception:
                    pass
                ser = None
                last_cmd_sent = None
                active_motion = False
        else:
            print(f"[WARN] Cannot send '{char_cmd}': Arduino not connected!", flush=True)


def watchdog_thread():
    """Stops wheels if an active motion command is not refreshed within WATCHDOG_TIMEOUT_SEC."""
    while True:
        time.sleep(0.05)
        if active_motion and (time.time() - last_motion_time) > WATCHDOG_TIMEOUT_SEC:
            print(f"[WATCHDOG] No motion refresh for {WATCHDOG_TIMEOUT_SEC:.2f}s -> sending 'S'", flush=True)
            send_to_arduino('S')


threading.Thread(target=watchdog_thread, daemon=True).start()


def handle_client(conn, addr):
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print(f"[CLIENT CONNECTED] {addr}", flush=True)
    try:
        buf = ""
        while True:
            data = conn.recv(128)
            if not data:
                break
            buf += data.decode('utf-8', errors='ignore')
            while '\n' in buf:
                line, buf = buf.split('\n', 1)
                cmd = translate_wheel_command(line)
                if cmd is not None:
                    send_to_arduino(cmd)
                elif line.strip():
                    print(f"[PARSE ERR] Rejected command: {line.strip()!r}", flush=True)
            # Support single-byte legacy clients that omit trailing newline
            if buf and buf.strip() in ('F', 'B', 'L', 'R', 'S', '1', '2', '3', '4', '5'):
                send_to_arduino(buf.strip())
                buf = ""
    except Exception as e:
        print(f"[CLIENT ERR] {e}", flush=True)
    finally:
        send_to_arduino('S')
        try:
            conn.close()
        except Exception:
            pass
        print(f"[CLIENT DISCONNECTED] {addr}", flush=True)

def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    server.bind(('0.0.0.0', 9000))
    server.listen(10)
    print("🚀 Soccer Bot Robust Motor Server listening on 0.0.0.0:9000", flush=True)

    while True:
        try:
            conn, addr = server.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
        except Exception as e:
            time.sleep(0.5)

if __name__ == '__main__':
    main()
