#!/usr/bin/env python3
"""
====================================================================
  SOCCER BOT — CLOSED-LOOP AUTONOMOUS BALL APPROACH (WHEEL SUBSYSTEM)
====================================================================
Description:
    Reads live fused /ball_position from ROS 2 Jazzy.
    Steers and pulses the differential drive base forward until the
    ball is positioned within the close arm pickup range (~26 - 28 cm).
    Stops immediately without moving the robotic arm.
====================================================================
"""

import sys
import time
import math
import socket
import threading
import json
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Point

PI_IP = "192.168.0.135"
PI_MOTOR_PORT = 9000

TARGET_DIST_MIN = 0.255   # 25.5 cm
TARGET_DIST_MAX = 0.285   # 28.5 cm
TARGET_DIST_IDEAL = 0.270 # 27.0 cm ideal pickup position
LATERAL_TOLERANCE_M = 0.035 # +/- 3.5 cm center corridor

class BallApproachController(Node):
    def __init__(self):
        super().__init__('ball_approach_controller')
        self.sub_ball = self.create_subscription(
            Point, '/ball_position', self.ball_callback, 10)
        
        self.ball_x = -1.0
        self.ball_y = -1.0
        self.ball_dist = -1.0
        self.last_ball_time = 0.0
        
        # Connect to Motor Server on Pi
        self.sock = None
        self.connect_motors()

        # Resilient AI Stream fallback from Pi Port 8001
        self.ai_thread = threading.Thread(target=self.ai_stream_worker, daemon=True)
        self.ai_thread.start()

    def ai_stream_worker(self):
        while rclpy.ok():
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s.settimeout(5.0)
                s.connect((PI_IP, 8001))
                f = s.makefile('r', encoding='utf-8', errors='ignore')
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        if data.get('type') == 'ball':
                            if (time.time() - self.last_ball_time) > 0.8:
                                dist_m = float(data.get('x', 0.0))
                                bearing_deg = float(data.get('z', 0.0))
                                bearing_rad = math.radians(bearing_deg)
                                if dist_m > 0.05:
                                    self.ball_dist = dist_m
                                    self.ball_x = dist_m * math.cos(bearing_rad)
                                    self.ball_y = dist_m * math.sin(bearing_rad)
                                    self.last_ball_time = time.time()
                    except Exception:
                        pass
                s.close()
            except Exception:
                time.sleep(1.0)

    def connect_motors(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.sock.settimeout(3.0)
            self.sock.connect((PI_IP, PI_MOTOR_PORT))
            self.sock.sendall(b"3\n")
            self.get_logger().info(f"Connected to Pi Motor Server at {PI_IP}:{PI_MOTOR_PORT} (Medium Torque Set)!")
        except Exception as e:
            self.get_logger().error(f"Failed to connect to motor server: {e}")
            self.sock = None

    def ball_callback(self, msg: Point):
        if msg.z > 0.05:
            self.ball_x = msg.x
            self.ball_y = msg.y
            self.ball_dist = msg.z
            self.last_ball_time = time.time()

    def send_motor_pulse(self, cmd_char: str, duration_sec: float):
        if not self.sock:
            self.connect_motors()
            if not self.sock:
                return False
        try:
            # Send motion command
            self.sock.sendall(f"{cmd_char}\n".encode('utf-8'))
            time.sleep(duration_sec)
            # Immediate stop
            self.sock.sendall(b"S\n")
            return True
        except Exception as e:
            self.get_logger().warn(f"Motor pulse error: {e}")
            self.sock = None
            return False

    def stop_motors(self):
        if self.sock:
            try:
                self.sock.sendall(b"S\n")
            except Exception:
                pass

    def run_approach(self, max_steps: int = 25):
        print("=" * 65)
        print("   🤖 SOCCER BOT CLOSED-LOOP BALL APPROACH (WHEELS ONLY)")
        print(f"   Target Distance: {TARGET_DIST_IDEAL*100:.1f} cm ({TARGET_DIST_MIN*100:.1f} - {TARGET_DIST_MAX*100:.1f} cm)")
        print(f"   Center Tolerance: +/- {LATERAL_TOLERANCE_M*100:.1f} cm")
        print("=" * 65, flush=True)

        # 1. Wait for fresh ball position reading
        print("Waiting for ball tracking lock...", end="", flush=True)
        for _ in range(30):
            rclpy.spin_once(self, timeout_sec=0.1)
            if (time.time() - self.last_ball_time) < 1.0 and self.ball_dist > 0.05:
                break
            time.sleep(0.1)
            print(".", end="", flush=True)
        print()

        if (time.time() - self.last_ball_time) > 1.5 or self.ball_dist <= 0.05:
            self.get_logger().error("No ball detected! Aborting approach.")
            return False

        print(f"🎯 INITIAL LOCK: Dist={self.ball_dist:.3f}m | X={self.ball_x:.3f}m | Y={self.ball_y:+.3f}m\n")

        # 2. Closed-Loop Pulse Stepping Loop
        consecutive_in_zone = 0

        for step in range(1, max_steps + 1):
            # Spin ROS 2 to get latest tracking update
            for _ in range(5):
                rclpy.spin_once(self, timeout_sec=0.05)

            now = time.time()
            if (now - self.last_ball_time) > 1.5:
                print(f"[STEP {step:02d}] ⚠️ Ball lost briefly, pausing...")
                self.stop_motors()
                time.sleep(0.5)
                continue

            bx = self.ball_x
            by = self.ball_y
            bdist = self.ball_dist
            bearing_deg = math.degrees(math.atan2(by, max(0.01, bx)))
            gap_m = bx - TARGET_DIST_IDEAL

            print(f"[STEP {step:02d}] Ball: X={bx*100:.1f}cm, Y={by*100:+.1f}cm (θ={bearing_deg:+.1f}°) | Gap: {gap_m*100:+.1f}cm", flush=True)

            # Check if inside target pickup zone
            if TARGET_DIST_MIN <= bx <= TARGET_DIST_MAX and abs(by) <= LATERAL_TOLERANCE_M:
                consecutive_in_zone += 1
                if consecutive_in_zone >= 2:
                    print(f"\n🎉 SUCCESS! Ball docked in pickup pocket at X={bx*100:.1f}cm (Y={by*100:+.1f}cm).")
                    self.stop_motors()
                    return True
                else:
                    time.sleep(0.2)
                    continue
            else:
                consecutive_in_zone = 0

            # Step 1: Heading Alignment Check
            if abs(by) > LATERAL_TOLERANCE_M:
                turn_dur = 0.26 if abs(by) > 0.08 else 0.18  # Adaptive turn pulse duration
                if by > 0:
                    print(f"  ↪️ Ball is Left (+{by*100:.1f}cm) -> Nudging Left ({int(turn_dur*1000)}ms)...")
                    self.send_motor_pulse('L', turn_dur)
                else:
                    print(f"  ↩️ Ball is Right ({by*100:.1f}cm) -> Nudging Right ({int(turn_dur*1000)}ms)...")
                    self.send_motor_pulse('R', turn_dur)
                time.sleep(0.7)
                continue

            # Step 2: Distance Adjustment Check
            if bx > TARGET_DIST_MAX:
                # Forward pulse scaled to remaining gap
                if gap_m > 0.08:
                    pulse_s = 0.45 # 450ms forward pulse (~3-4 cm advance)
                elif gap_m > 0.04:
                    pulse_s = 0.32 # 320ms forward pulse (~2-3 cm advance)
                else:
                    pulse_s = 0.20 # 200ms forward creep pulse (~1-1.5 cm advance)
                
                print(f"  ⬆️ Advancing Forward ({int(pulse_s*1000)}ms pulse)...")
                self.send_motor_pulse('F', pulse_s)
                time.sleep(0.7) # Allow complete settling and fresh sensor measurement
            elif bx < TARGET_DIST_MIN:
                print(f"  ⬇️ Overshot slightly ({bx*100:.1f}cm) -> Nudging Backward (200ms)...")
                self.send_motor_pulse('B', 0.20)
                time.sleep(0.7)

        self.stop_motors()
        print(f"\n⚠️ Reached max steps ({max_steps}). Final Ball: X={self.ball_x*100:.1f}cm, Y={self.ball_y*100:+.1f}cm")
        return (TARGET_DIST_MIN <= self.ball_x <= TARGET_DIST_MAX)

def main():
    rclpy.init()
    node = BallApproachController()
    try:
        success = node.run_approach(max_steps=20)
    except KeyboardInterrupt:
        print("\n[ABORT] User interrupted approach.")
    finally:
        node.stop_motors()
        if node.sock:
            try:
                node.sock.close()
            except Exception:
                pass
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
