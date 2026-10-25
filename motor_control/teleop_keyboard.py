#!/usr/bin/env python3
"""
====================================================================
Soccer Bot - Interactive Terminal Keyboard Teleop Controller
====================================================================
Cross-platform (Linux / Raspberry Pi / macOS / Windows) keyboard
teleop driver connecting directly to the robot motor server (port 9000).
====================================================================
"""

import os
import sys
import time
import socket
import select

def discover_pi_ip():
    if len(sys.argv) > 1 and not sys.argv[1].startswith('-'):
        return sys.argv[1]
    candidates = ["192.168.0.135", "10.127.69.146", "10.61.32.146", "10.72.30.146"]
    for ip in candidates:
        try:
            s = socket.socket()
            s.settimeout(0.25)
            if s.connect_ex((ip, 22)) == 0 or s.connect_ex((ip, 9000)) == 0:
                s.close()
                return ip
            s.close()
        except Exception:
            pass
    return "192.168.0.135"

PI_IP = discover_pi_ip()
MOTOR_PORT = 9000
ARM_PORT = 9001

# Platform-specific instant key reader
IS_WINDOWS = sys.platform.startswith('win')
if IS_WINDOWS:
    import msvcrt
    def read_key(timeout=0.08):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if msvcrt.kbhit():
                ch = msvcrt.getch()
                if ch in (b'\x00', b'\xe0'):
                    ch2 = msvcrt.getch()
                    if ch2 == b'H': return 'UP'
                    elif ch2 == b'P': return 'DOWN'
                    elif ch2 == b'M': return 'RIGHT'
                    elif ch2 == b'K': return 'LEFT'
                return ch.decode('utf-8', errors='ignore').upper()
            time.sleep(0.01)
        return None
else:
    import termios
    import tty
    def read_key(timeout=0.08):
        if not sys.stdin.isatty():
            # Non-interactive / pipe mode fallback
            rlist, _, _ = select.select([sys.stdin], [], [], timeout)
            if rlist:
                line = sys.stdin.readline()
                if line:
                    raw = line.rstrip('\r\n')
                    if raw == ' ' or raw.upper() in ('SPACE', 'STOP'):
                        return ' '
                    return raw.upper()
                return 'Q'
            return None

        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            rlist, _, _ = select.select([sys.stdin], [], [], timeout)
            if rlist:
                ch1 = sys.stdin.read(1)
                if ch1 == '\x1b':
                    r2, _, _ = select.select([sys.stdin], [], [], 0.02)
                    if r2:
                        ch2 = sys.stdin.read(1)
                        if ch2 == '[':
                            r3, _, _ = select.select([sys.stdin], [], [], 0.02)
                            if r3:
                                ch3 = sys.stdin.read(1)
                                if ch3 == 'A': return 'UP'
                                elif ch3 == 'B': return 'DOWN'
                                elif ch3 == 'C': return 'RIGHT'
                                elif ch3 == 'D': return 'LEFT'
                    return 'ESC'
                return ch1.upper()
            return None
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)


def send_arm_cmd(pi_ip, cmd_str):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect((pi_ip, ARM_PORT))
        s.sendall(cmd_str.encode('utf-8') + b'\n')
        s.close()
    except Exception:
        pass


def main():
    print("\033[2J\033[H", end="") # Clear screen
    print("=" * 64)
    print("      ⚽  SOCCER BOT - INTERACTIVE KEYBOARD TELEOP  ⚽")
    print("=" * 64)
    print(f" Connecting to Robot Motor Server at {PI_IP}:{MOTOR_PORT}...")

    sock = None
    running = True
    first_attempt = True
    while sock is None and running:
        target_ip = discover_pi_ip()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((target_ip, MOTOR_PORT))
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            print(f"\n [STATUS] \033[92m● CONNECTED TO MOTORS at {target_ip}:{MOTOR_PORT}\033[0m")
        except Exception:
            if first_attempt:
                print(f" [WAITING] Motor server not reachable yet at {target_ip}:{MOTOR_PORT}. Auto-retrying...", flush=True)
                first_attempt = False
            else:
                print(".", end="", flush=True)
            sock = None
            # Check for quit key while waiting
            key = read_key(timeout=2.0)
            if key in ('Q', 'ESC'):
                print("\n [!] Quitting teleop.")
                return

    print("-" * 64)
    print("  MOVEMENT CONTROLS:               SPEED / ARM CONTROLS:")
    print("    [ W ] or [ ↑ ] -> FORWARD        [ 1 ] -> Slow Speed")
    print("    [ S ] or [ ↓ ] -> BACKWARD       [ 2 ] -> Medium Speed")
    print("    [ A ] or [ ← ] -> TURN LEFT      [ 3 ] -> Fast Speed")
    print("    [ D ] or [ → ] -> TURN RIGHT     [ O ] -> Open Gripper")
    print("    [ SPACE / X ]  -> STOP MOTORS    [ C ] -> Close Gripper")
    print("    [ Q ] or [ESC] -> QUIT TELEOP    [ H ] -> Home Arm")
    print("-" * 64)
    print(" Ready! Press any control key (no Enter required):\n")

    last_cmd = "IDLE"
    running = True

    try:
        while running:
            key = read_key(timeout=0.06)
            if not key:
                continue

            if key in ('W', 'UP'):
                sock.sendall(b"F\n")
                last_cmd = "FORWARD (F)"
                print(f"\r >> [COMMAND] \033[92m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in ('S', 'DOWN'):
                sock.sendall(b"B\n")
                last_cmd = "BACKWARD (B)"
                print(f"\r >> [COMMAND] \033[93m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in ('A', 'LEFT'):
                sock.sendall(b"L\n")
                last_cmd = "TURN LEFT (L)"
                print(f"\r >> [COMMAND] \033[96m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in ('D', 'RIGHT'):
                sock.sendall(b"R\n")
                last_cmd = "TURN RIGHT (R)"
                print(f"\r >> [COMMAND] \033[96m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in (' ', 'X', 'STOP'):
                sock.sendall(b"S\n")
                last_cmd = "STOP (S)"
                print(f"\r >> [COMMAND] \033[91m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in ('1', '2', '3', '4', '5'):
                sock.sendall(f"{key}\n".encode('utf-8'))
                last_cmd = f"SPEED LEVEL {key}"
                print(f"\r >> [COMMAND] \033[95m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key == 'O':
                send_arm_cmd(PI_IP, "OPEN")
                last_cmd = "ARM: OPEN GRIPPER"
                print(f"\r >> [COMMAND] \033[94m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key == 'C':
                send_arm_cmd(PI_IP, "CLOSE")
                last_cmd = "ARM: CLOSE GRIPPER"
                print(f"\r >> [COMMAND] \033[94m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key == 'H':
                send_arm_cmd(PI_IP, "HOME")
                last_cmd = "ARM: HOME"
                print(f"\r >> [COMMAND] \033[94m{last_cmd:<20}\033[0m", end="", flush=True)

            elif key in ('Q', 'ESC'):
                print(f"\r >> [COMMAND] \033[91mEXITING TELEOP...\033[0m\n")
                sock.sendall(b"S\n")
                running = False
                break

    except KeyboardInterrupt:
        print("\n\n [!] Interrupted by user.")
    finally:
        if sock:
            try:
                sock.sendall(b"S\n")
                sock.close()
            except Exception:
                pass
        print(" [STATUS] Motors stopped. Teleop closed safely.\n")


if __name__ == '__main__':
    main()
