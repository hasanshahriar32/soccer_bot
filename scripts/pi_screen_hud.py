#!/usr/bin/env python3
"""
====================================================================
Soccer Bot Raspberry Pi Built-in Screen Navigation HUD & Radar
====================================================================
Renders real-time SLAM 2D Occupancy Grid map, 360° LiDAR scan points,
detected ball target, robot heading needle, and spatial telemetry
directly onto the Raspberry Pi 480x320 LCD screen using Pygame.
====================================================================
"""

import base64
import json
import math
import socket
import struct
import os
import sys
import threading
import time
import zlib
import numpy as np

os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["SDL_VIDEO_CENTERED"] = "1"
os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
import pygame


def discover_laptop_ip():
    if len(sys.argv) > 1 and not sys.argv[1].startswith('-'):
        return sys.argv[1]
    candidates = ["192.168.0.122", "10.127.69.5", "10.61.32.122"]
    for ip in candidates:
        try:
            s = socket.socket()
            s.settimeout(0.2)
            if s.connect_ex((ip, 8765)) == 0 or s.connect_ex((ip, 5050)) == 0:
                s.close()
                return ip
            s.close()
        except Exception:
            pass
    return "192.168.0.122"


# Configuration
DEFAULT_LAPTOP_IP = discover_laptop_ip()
LAPTOP_PORT = 8765
SCREEN_W = 480
SCREEN_H = 320
MAP_VIEW_W = 310
PANEL_W = 170

# Colors (Hex Theme)
BG_COLOR = (10, 14, 23)           # #0a0e17
PANEL_BG = (16, 23, 38)           # #101726
BORDER_COLOR = (35, 48, 74)       # #23304a
TEXT_CYAN = (0, 229, 255)         # #00e5ff
TEXT_WHITE = (240, 246, 252)      # #f0f6fc
TEXT_MUTED = (139, 148, 158)      # #8b949e
COLOR_FREE = (22, 32, 52)         # #162034
COLOR_WALL = (0, 240, 255)        # #00f0ff
COLOR_UNKNOWN = (8, 11, 18)       # #080b12
COLOR_ROBOT = (255, 68, 68)       # #ff4444
COLOR_ROBOT_ACC = (255, 215, 0)   # #ffd700
COLOR_PATH = (57, 255, 20)        # #39ff14
COLOR_CONNECTED = (46, 160, 67)   # Green
COLOR_DISCONNECTED = (248, 81, 73)# Red
COLOR_BALL = (255, 170, 0)        # Gold/Orange


class PiScreenHUD:
    def __init__(self, host=DEFAULT_LAPTOP_IP, port=LAPTOP_PORT):
        self.host = host
        self.port = port
        self.running = True
        self.connected = False

        # Telemetry State
        self.lock = threading.Lock()
        self.robot_x = 0.0
        self.robot_y = 0.0
        self.robot_yaw = 0.0
        self.phone_yaw = 0.0
        self.path_points = []
        self.scan_points = []
        self.scan_count = 0
        self.soccer_stage = "IDLE"
        self.ball_data = {'detected': False, 'x': 0.0, 'y': 0.0, 'dist': 0.0}
        self.last_packet_time = 0.0

        self.map_info = None
        self.map_surface = None
        self.map_w = 0
        self.map_h = 0
        self.map_res = 0.05
        self.map_ox = 0.0
        self.map_oy = 0.0
        self.zoom = 28.0  # Pixels per meter

        # Start network listener and client threads
        threading.Thread(target=self.server_loop, daemon=True).start()
        threading.Thread(target=self.client_loop, daemon=True).start()

    def server_loop(self):
        """Allows laptop (pi_screen_streamer) to connect directly to the Pi."""
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(('0.0.0.0', self.port))
            srv.listen(2)
            while self.running:
                try:
                    conn, addr = srv.accept()
                    self.connected = True
                    while self.running:
                        raw_len = self.recv_all(conn, 4)
                        if not raw_len:
                            break
                        msg_len = struct.unpack('!I', raw_len)[0]
                        raw_data = self.recv_all(conn, msg_len)
                        if not raw_data:
                            break
                        packet = json.loads(raw_data.decode('utf-8'))
                        self.process_packet(packet)
                except Exception:
                    pass
                finally:
                    self.connected = False
                    try:
                        conn.close()
                    except Exception:
                        pass
        except Exception:
            pass

    def client_loop(self):
        """Allows connecting outbound to laptop."""
        while self.running:
            if self.connected:
                time.sleep(1.0)
                continue
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(2.5)
                s.connect((self.host, self.port))
                s.settimeout(None)
                self.connected = True

                while self.running:
                    raw_len = self.recv_all(s, 4)
                    if not raw_len:
                        break
                    msg_len = struct.unpack('!I', raw_len)[0]
                    raw_data = self.recv_all(s, msg_len)
                    if not raw_data:
                        break

                    packet = json.loads(raw_data.decode('utf-8'))
                    self.process_packet(packet)
            except Exception:
                pass
            finally:
                self.connected = False
                try:
                    s.close()
                except Exception:
                    pass
                time.sleep(2.0)

    def recv_all(self, sock, n):
        data = bytearray()
        while len(data) < n:
            packet = sock.recv(n - len(data))
            if not packet:
                return None
            data.extend(packet)
        return data

    def process_packet(self, packet):
        p_type = packet.get('type')
        if p_type == 'telemetry':
            pose = packet.get('pose', {})
            with self.lock:
                self.last_packet_time = time.time()
                self.robot_x = float(pose.get('x', 0.0))
                self.robot_y = float(pose.get('y', 0.0))
                self.robot_yaw = float(pose.get('yaw_deg', 0.0))
                self.phone_yaw = float(packet.get('phone_yaw', 0.0))
                self.path_points = packet.get('path', [])
                self.scan_points = packet.get('scan', [])
                self.scan_count = packet.get('scan_count', len(self.scan_points))
                self.soccer_stage = str(packet.get('stage', 'IDLE'))
                self.ball_data = packet.get('ball', {'detected': False})
        elif p_type == 'map':
            try:
                w = packet['width']
                h = packet['height']
                res = packet['resolution']
                ox = packet['origin_x']
                oy = packet['origin_y']
                raw_b64 = packet['data']
                decompressed = zlib.decompress(base64.b64decode(raw_b64))

                # Fast vectorized unpack using numpy
                grid = np.frombuffer(decompressed, dtype=np.int8).reshape((h, w))
                grid = np.flipud(grid).T
                rgb = np.full((w, h, 3), COLOR_UNKNOWN, dtype=np.uint8)
                rgb[grid == 0] = COLOR_FREE
                rgb[grid > 50] = COLOR_WALL

                surf = pygame.Surface((w, h))
                pygame.surfarray.blit_array(surf, rgb)

                with self.lock:
                    self.map_surface = surf
                    self.map_w = w
                    self.map_h = h
                    self.map_res = res
                    self.map_ox = ox
                    self.map_oy = oy
            except Exception as e:
                print(f"[HUD ERR] Failed unpacking map: {e}", flush=True)

    def run_gui(self):
        pygame.init()
        pygame.font.init()

        # Borderless window for 480x320 LCD screen
        screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), pygame.NOFRAME)
        pygame.display.set_caption("SOCCER BOT NAV HUD")
        clock = pygame.time.Clock()

        # Fonts
        font_title = pygame.font.SysFont("DejaVu Sans,Ubuntu,Arial", 14, bold=True)
        font_main = pygame.font.SysFont("DejaVu Sans,Ubuntu,Arial", 11, bold=True)
        font_small = pygame.font.SysFont("DejaVu Sans,Ubuntu,Arial", 9)
        font_mono = pygame.font.SysFont("monospace,DejaVu Sans Mono", 11, bold=True)

        center_x = MAP_VIEW_W // 2
        center_y = SCREEN_H // 2

        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_q or event.key == pygame.K_ESCAPE:
                        self.running = False
                    elif event.key == pygame.K_PLUS or event.key == pygame.K_EQUALS:
                        self.zoom = min(60.0, self.zoom + 4.0)
                    elif event.key == pygame.K_MINUS:
                        self.zoom = max(10.0, self.zoom - 4.0)

            # Snap state under lock
            with self.lock:
                rx, ry, ryaw = self.robot_x, self.robot_y, self.robot_yaw
                pyaw = self.phone_yaw
                stage = getattr(self, 'soccer_stage', 'IDLE')
                path = list(self.path_points)
                scans = list(self.scan_points)
                scan_cnt = self.scan_count
                ball = dict(self.ball_data)
                map_surf = self.map_surface
                map_w, map_h, map_res = self.map_w, self.map_h, self.map_res
                map_ox, map_oy = self.map_ox, self.map_oy
                pkt_time = self.last_packet_time

            is_fresh = (time.time() - pkt_time) < 2.0 if pkt_time > 0 else False

            # -------------------------------------------------------------
            # 1. Render Map & Radar Viewport (Left 310 x 320)
            # -------------------------------------------------------------
            map_rect = pygame.Rect(0, 0, MAP_VIEW_W, SCREEN_H)
            screen.fill(BG_COLOR, map_rect)

            # Draw SLAM Occupancy Grid Map if available
            if map_surf:
                scale = (self.zoom * map_res)
                scaled_w = max(1, int(map_w * scale))
                scaled_h = max(1, int(map_h * scale))
                scaled_map = pygame.transform.scale(map_surf, (scaled_w, scaled_h))

                # Centered on Robot world coordinate
                screen_map_x = center_x - int((rx - map_ox) * self.zoom)
                screen_map_y = center_y + int((ry - map_oy) * self.zoom) - scaled_h
                screen.blit(scaled_map, (screen_map_x, screen_map_y))

            # Concentric Radar Range Rings (0.5m, 1.0m, 1.5m, 2.0m, 2.5m, 3.0m)
            for r_m in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]:
                r_px = int(r_m * self.zoom)
                if r_px < MAP_VIEW_W:
                    pygame.draw.circle(screen, (22, 34, 52), (center_x, center_y), r_px, 1)
                    if r_m in [1.0, 2.0, 3.0]:
                        lbl_ring = font_small.render(f"{r_m:.0f}m", True, (65, 88, 120))
                        screen.blit(lbl_ring, (center_x + r_px + 2, center_y - 6))

            # Subtle Axis Crosshairs through Center
            pygame.draw.line(screen, (22, 34, 52), (0, center_y), (MAP_VIEW_W, center_y), 1)
            pygame.draw.line(screen, (22, 34, 52), (center_x, 0), (center_x, SCREEN_H), 1)

            # Draw Path Trajectory
            if len(path) > 1:
                screen_pts = []
                for pt in path:
                    sx = center_x + int((pt[0] - rx) * self.zoom)
                    sy = center_y - int((pt[1] - ry) * self.zoom)
                    if 0 <= sx < MAP_VIEW_W and 0 <= sy < SCREEN_H:
                        screen_pts.append((sx, sy))
                if len(screen_pts) > 1:
                    pygame.draw.lines(screen, COLOR_PATH, False, screen_pts, 2)

            # Draw Real-Time LiDAR Laser Scan Points
            rad = math.radians(ryaw)
            cos_yaw = math.cos(rad)
            sin_yaw = math.sin(rad)

            for lx, ly in scans:
                wx = lx * cos_yaw - ly * sin_yaw
                wy = lx * sin_yaw + ly * cos_yaw
                sx = center_x + int(wx * self.zoom)
                sy = center_y - int(wy * self.zoom)

                if 0 <= sx < MAP_VIEW_W and 0 <= sy < SCREEN_H:
                    dist = math.hypot(lx, ly)
                    if dist < 0.35:
                        p_col = (255, 60, 60)   # Close obstacle / red alert
                        p_rad = 3
                    elif dist < 0.85:
                        p_col = (255, 215, 0)  # Caution / gold
                        p_rad = 2
                    else:
                        p_col = (0, 240, 255)   # Obstacle echo / cyan
                        p_rad = 2
                    pygame.draw.circle(screen, p_col, (sx, sy), p_rad)

            # Draw Detected Ball (if detected)
            if ball.get('detected', False):
                bx = float(ball.get('x', 0.0))
                by = float(ball.get('y', 0.0))
                bdist = float(ball.get('dist', 0.0))
                bwx = bx * cos_yaw - by * sin_yaw
                bwy = bx * sin_yaw + by * cos_yaw
                bsx = center_x + int(bwx * self.zoom)
                bsy = center_y - int(bwy * self.zoom)

                if 0 <= bsx < MAP_VIEW_W and 0 <= bsy < SCREEN_H:
                    pygame.draw.line(screen, (255, 180, 0), (center_x, center_y), (bsx, bsy), 1)
                    pr = 6 + int(2 * math.sin(time.time() * 6))
                    pygame.draw.circle(screen, COLOR_BALL, (bsx, bsy), pr, 2)
                    pygame.draw.circle(screen, (255, 230, 50), (bsx, bsy), 4)
                    b_txt = font_small.render(f"BALL {bdist:.2f}m", True, (255, 220, 0))
                    screen.blit(b_txt, (bsx + 8, bsy - 6))

            # Draw Robot Center Marker
            robot_rad = 11
            pygame.draw.circle(screen, COLOR_ROBOT_ACC, (center_x, center_y), robot_rad, 2)
            pygame.draw.circle(screen, COLOR_ROBOT, (center_x, center_y), 5)

            # Heading Pointer Arrow
            arrow_len = 22
            tip_x = center_x + int(arrow_len * cos_yaw)
            tip_y = center_y - int(arrow_len * sin_yaw)
            pygame.draw.line(screen, COLOR_ROBOT_ACC, (center_x, center_y), (tip_x, tip_y), 3)

            # Mini Map Overlay Info (Top Left)
            if map_surf:
                map_str = f"SLAM: {map_w * map_res:.1f}m x {map_h * map_res:.1f}m"
                lbl_dim = font_small.render(map_str, True, TEXT_CYAN)
            else:
                lbl_dim = font_small.render("LIDAR RADAR ACTIVE", True, (0, 255, 180))
            screen.blit(lbl_dim, (8, 6))

            scan_info_str = f"SCAN: {len(scans)} pts" if len(scans) > 0 else "SCAN: WAITING..."
            lbl_scan_info = font_small.render(scan_info_str, True, (0, 229, 255) if len(scans) > 0 else TEXT_MUTED)
            screen.blit(lbl_scan_info, (8, 20))

            # -------------------------------------------------------------
            # 2. Render Telemetry Panel (Right 170 x 320)
            # -------------------------------------------------------------
            panel_rect = pygame.Rect(MAP_VIEW_W, 0, PANEL_W, SCREEN_H)
            screen.fill(PANEL_BG, panel_rect)
            pygame.draw.line(screen, BORDER_COLOR, (MAP_VIEW_W, 0), (MAP_VIEW_W, SCREEN_H), 2)

            # Title
            t1 = font_title.render("SOCCER BOT", True, TEXT_CYAN)
            t2 = font_small.render("SLAM RADAR HUD", True, TEXT_MUTED)
            screen.blit(t1, (MAP_VIEW_W + 10, 6))
            screen.blit(t2, (MAP_VIEW_W + 10, 22))

            pygame.draw.line(screen, BORDER_COLOR, (MAP_VIEW_W + 6, 36), (SCREEN_W - 6, 36), 1)

            # Coordinates
            y_off = 42
            screen.blit(font_small.render("POSITION (MAP)", True, TEXT_MUTED), (MAP_VIEW_W + 10, y_off))
            y_off += 13
            screen.blit(font_mono.render(f"X: {rx:+.2f} m", True, TEXT_WHITE), (MAP_VIEW_W + 10, y_off))
            y_off += 16
            screen.blit(font_mono.render(f"Y: {ry:+.2f} m", True, TEXT_WHITE), (MAP_VIEW_W + 10, y_off))

            # Heading & Rotating Compass Needle
            y_off += 22
            screen.blit(font_small.render("HEADING", True, TEXT_MUTED), (MAP_VIEW_W + 10, y_off))
            y_off += 13
            screen.blit(font_mono.render(f"θ: {ryaw:+.1f}°", True, TEXT_CYAN), (MAP_VIEW_W + 10, y_off))

            # Mini Compass Dial
            compass_cx = MAP_VIEW_W + 124
            compass_cy = y_off - 3
            compass_r = 18
            pygame.draw.circle(screen, BORDER_COLOR, (compass_cx, compass_cy), compass_r, 1)
            c_rad = math.radians(ryaw)
            nx = compass_cx + int((compass_r - 3) * math.cos(c_rad))
            ny = compass_cy - int((compass_r - 3) * math.sin(c_rad))
            pygame.draw.line(screen, COLOR_ROBOT, (compass_cx, compass_cy), (nx, ny), 2)

            # Subsystem Status
            y_off += 24
            pygame.draw.line(screen, BORDER_COLOR, (MAP_VIEW_W + 6, y_off), (SCREEN_W - 6, y_off), 1)
            y_off += 6
            screen.blit(font_small.render("SYSTEM STATUS", True, TEXT_MUTED), (MAP_VIEW_W + 10, y_off))
            y_off += 14

            # SLAM status
            slam_col = COLOR_CONNECTED if map_surf else (255, 170, 0)
            slam_txt = "● SLAM: ACTIVE" if map_surf else "● SLAM: MAPPING..."
            screen.blit(font_main.render(slam_txt, True, slam_col), (MAP_VIEW_W + 10, y_off))
            y_off += 16

            # LiDAR scan status
            lidar_col = COLOR_CONNECTED if len(scans) > 0 else (248, 81, 73)
            lidar_txt = f"● SCAN: {len(scans)} PTS" if len(scans) > 0 else "● SCAN: OFF"
            screen.blit(font_main.render(lidar_txt, True, lidar_col), (MAP_VIEW_W + 10, y_off))
            y_off += 16

            # Ball status
            if ball.get('detected', False):
                b_status = f"● BALL: {ball.get('dist', 0.0):.2f}m"
                b_color = COLOR_BALL
            else:
                b_status = "○ BALL: SEARCHING"
                b_color = TEXT_MUTED
            screen.blit(font_main.render(b_status, True, b_color), (MAP_VIEW_W + 10, y_off))
            y_off += 16

            # Gyro status
            gyro_txt = f"● GYRO: {pyaw:+.1f}°"
            screen.blit(font_main.render(gyro_txt, True, COLOR_CONNECTED), (MAP_VIEW_W + 10, y_off))
            y_off += 16

            # Motors status
            screen.blit(font_main.render("● MOTORS: READY", True, COLOR_CONNECTED), (MAP_VIEW_W + 10, y_off))
            y_off += 16

            # Match & Autopilot Stage
            if stage == "VICTORY":
                stg_col = (255, 215, 0)
            elif stage in ["AUTO_PICKUP", "ATTACK_GOAL", "STRIKE_GOAL"]:
                stg_col = (0, 229, 255)
            elif stage in ["CHASING", "ALIGNING", "LOCKED_IN_RANGE"]:
                stg_col = COLOR_CONNECTED
            elif stage == "SEARCHING":
                stg_col = (255, 214, 0)
            else:
                stg_col = TEXT_MUTED
            screen.blit(font_main.render(f"● STAGE: {stage[:11]}", True, stg_col), (MAP_VIEW_W + 10, y_off))

            # Bottom Status Bar (Connection & Network)
            y_off = SCREEN_H - 32
            pygame.draw.line(screen, BORDER_COLOR, (MAP_VIEW_W + 6, y_off), (SCREEN_W - 6, y_off), 1)
            y_off += 4
            if self.connected and is_fresh:
                conn_lbl = font_small.render("● LINK: ONLINE", True, COLOR_CONNECTED)
            elif self.connected:
                conn_lbl = font_small.render("● LINK: IDLE", True, (255, 180, 0))
            else:
                conn_lbl = font_small.render("○ LINK: CONNECTING...", True, COLOR_DISCONNECTED)
            screen.blit(conn_lbl, (MAP_VIEW_W + 10, y_off))
            y_off += 12
            screen.blit(font_small.render(f"PI: 192.168.0.135", True, TEXT_MUTED), (MAP_VIEW_W + 10, y_off))

            pygame.display.flip()
            clock.tick(30)

        pygame.quit()


if __name__ == '__main__':
    host = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else DEFAULT_LAPTOP_IP
    hud = PiScreenHUD(host=host)
    hud.run_gui()
