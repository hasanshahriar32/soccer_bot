#!/usr/bin/env python3
"""Reproducible original SVG hardware and mobile-manipulation illustrations.

This renderer only reads repository/proposal artifacts. It never imports or
operates the hardware stack. Physical interfaces are diagrammed separately from
native Pi compute and the unvalidated hazardous-material mission objective.
"""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import subprocess

from hazbot_icons import icon_use, svg_symbols
from export_drawio import export_drawio

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / 'figures'
INK = '#253748'; MUTED = '#627483'; BLUE = '#34799c'; TEAL = '#16858d'
GOLD = '#a87935'; RED = '#ac5c52'; GRAY = '#9aaab6'; PALE = '#dce5eb'
EPOCH = str(int(datetime(2026,10,21,tzinfo=timezone.utc).timestamp()))


class Drawing:
    def __init__(self, width=1420, height=720):
        self.width, self.height = width, height
        self.parts = []
        self.extra_symbols = []
        self.rect(0,0,width,height,'white','none')

    def text(self,x,y,label,size=20,color=INK,bold=False,anchor='start'):
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}" text-anchor="{anchor}">{escape(str(label))}</text>')

    def rect(self,x,y,width,height,fill='none',stroke=PALE,dashed=False,radius=4):
        dash = ' stroke-dasharray="7 5"' if dashed else ''
        self.parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"{dash}/>')

    def icon(self,name,x,y,size):
        self.parts.append(icon_use(name,x,y,size))

    def route(self,points,color=BLUE,dashed=False,arrow=True,width=2.8):
        dash = ' stroke-dasharray="7 5"' if dashed else ''
        marker = f' marker-end="url(#arrow{color[1:]})"' if arrow else ''
        pts = ' '.join(f'{x},{y}' for x,y in points)
        self.parts.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"{dash}{marker}/>')

    def sector(self,x,y,number,title,color):
        self.rect(x,y-22,31,31,color,'none',radius=3)
        self.text(x+15.5,y,number,20,'white',True,'middle')
        self.text(x+45,y,title,23,color,True)

    def svg(self,title,description):
        markers = ''.join(f'<marker id="arrow{c[1:]}" viewBox="0 0 12 10" refX="10" refY="5" markerWidth="8" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L10 5L1 9" fill="none" stroke="{c}" stroke-width="1.6" stroke-linecap="round"/></marker>' for c in (BLUE,TEAL,GOLD,RED,GRAY))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width/200}in" height="{self.height/200}in" viewBox="0 0 {self.width} {self.height}" role="img" aria-labelledby="title desc">'
                f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>'+svg_symbols()+(''.join(self.extra_symbols))+f'<defs>{markers}</defs><g font-family="Noto Sans,sans-serif">'+''.join(self.parts)+'</g></svg>\n')


def architecture():
    """Compact horizontal 3-column layout (7.1 x 2.80 in) freeing prose space on Page 2."""
    g = Drawing(1420,560)
    g.text(22,28,'HAZBOT / HARDWARE INTERFACES AND COMPUTE TOPOLOGY',22,bold=True)
    g.text(1398,28,'Four subsystems around Raspberry Pi 3B',18,MUTED,anchor='end')
    g.route([(22,42),(1398,42)],PALE,arrow=False,width=1.4)

    # Center compute hub (slim 3-column hub)
    g.rect(520,62,380,444,'#f5f9f6','#b8cdbf',radius=8)
    g.text(710,94,'RASPBERRY PI 3B',22,bold=True,anchor='middle')
    g.text(710,118,'Streaming + opt. onboard ML',16.5,MUTED,anchor='middle')
    g.icon('pi',650,130,120)
    g.text(710,270,'640×480 RGB / resize',18,anchor='middle')
    g.route([(710,248),(710,254)],BLUE,True,width=2.3)
    g.text(710,308,'INT8 TFLite (opt.) / laptop CV',18.5,bold=True,anchor='middle')
    g.route([(710,278),(710,290)],BLUE,True,width=2.3)
    g.text(710,348,'Bearing / range association',18.5,bold=True,anchor='middle')
    g.route([(710,317),(710,330)],BLUE,True,width=2.3)
    g.text(710,388,'ROS 2 / SLAM / motion I/O',18.5,bold=True,anchor='middle')
    g.route([(710,357),(710,370)],TEAL,True,width=2.3)
    g.text(710,432,'3 rails: 3×4 V · 2 Ah · 10 Ah',16.5,MUTED,anchor='middle')
    g.rect(544,448,332,38,'#eef5f0','#c3d6c9',radius=5)
    g.text(710,473,'Mass: 2.41 kg · Laptop ROS 2 hub',16.5,INK,bold=True,anchor='middle')

    # 01 VISION (top-left)
    g.sector(22,64,'01','VISION / LOCAL ML',BLUE)
    g.icon('camera',50,112,130)
    g.text(115,261,'Pi Camera V2',19,bold=True,anchor='middle')
    g.route([(174,174),(472,174),(472,190),(520,190)],GRAY,arrow=False,width=2.8)
    g.text(335,160,'CSI ribbon · 640×480',17.5,BLUE,anchor='middle')
    g.text(335,204,'Stream to laptop / opt. Pi ML',16.5,MUTED,anchor='middle')
    g.text(220,236,'Box / class / bearing estimates',16.5,BLUE)

    # 02 RANGING / NAVIGATION (top-right)
    g.sector(940,64,'02','RANGING / NAVIGATION',TEAL)
    g.icon('controller',984,104,88)
    g.icon('lidar',1212,102,136)
    g.route([(1220,170),(1068,170)],GRAY,arrow=True,width=2.8)
    g.text(1144,154,'Packets',17.5,TEAL,anchor='middle')
    g.text(1028,214,'CP2102 USB–UART',15.5,TEAL,anchor='middle')
    g.text(1028,236,'Ranging MCU',17.5,bold=True,anchor='middle')
    g.text(1280,256,'YDLIDAR X4',19,bold=True,anchor='middle')
    g.route([(984,170),(928,170),(928,190),(900,190)],GRAY,arrow=True,width=2.8)
    g.text(1090,268,'720-bin /map & /scan',15.5,TEAL,anchor='middle')
    g.route([(1180,278),(924,278),(924,382),(900,382)],TEAL,True,width=2.3)

    # 03 WHEEL DRIVE (bottom-left)
    g.sector(22,302,'03','WHEEL DRIVE',GOLD)
    g.icon('arduino',42,366,94)
    g.icon('driver',212,366,94)
    g.icon('drive',376,362,100)
    g.route([(520,382),(492,382),(492,344),(89,344),(89,372)],GOLD,width=2.7)
    g.text(286,334,'Signed PWM / stop · USB 9600 baud',16.5,GOLD,anchor='middle')
    g.route([(134,412),(220,412)],GOLD,width=2.7)
    g.text(177,398,'PWM/DIR',15.5,GOLD,anchor='middle')
    g.route([(302,412),(384,412)],GOLD,width=2.7)
    g.text(343,398,'Power',15.5,GOLD,anchor='middle')
    g.text(89,478,'Drive Arduino',18,bold=True,anchor='middle')
    g.text(259,478,'L293D driver',18,bold=True,anchor='middle')
    g.text(426,478,'DC wheel pair',18,bold=True,anchor='middle')
    g.text(22,504,'M:<l>,<r> · F/B/L/R/S · 0.75 s watchdog',16.5,MUTED)

    # 04 ARM / GRIPPER (bottom-right)
    g.sector(940,302,'04','ARM / GRIPPER',RED)
    g.icon('arduino',974,366,94)
    g.icon('arm',1212,328,144)
    g.route([(900,404),(932,404),(932,344),(1021,344),(1021,372)],RED,width=2.7)
    g.text(1148,334,'Joint cmds · USB 115200 baud',16.5,RED,anchor='middle')
    g.route([(1064,412),(1218,412)],RED,width=2.7)
    g.text(1141,398,'Servo pulses',16,RED,anchor='middle')
    g.text(1021,478,'Arm Arduino',18,bold=True,anchor='middle')
    g.text(1284,478,'3 axes + gripper',18,bold=True,anchor='middle')
    g.text(940,504,'B / S / A / G channels; dedicated D9–D12',16.5,MUTED)

    # Bottom legend
    g.route([(22,524),(1398,524)],PALE,arrow=False,width=1.4)
    g.route([(22,542),(68,542)],GRAY,arrow=False,width=2.8)
    g.text(80,548,'Physical interface',17,MUTED)
    g.route([(350,542),(396,542)],TEAL,True,width=2.4)
    g.text(408,548,'Software data flow',17,MUTED)
    g.route([(720,542),(766,542)],GOLD,width=2.6)
    g.text(778,548,'Pi → MCU command direction',17,MUTED)
    g.text(1398,548,'Schematic',17,MUTED,anchor='end')
    return g.svg('HazBot physical interfaces and Raspberry Pi compute topology',
        'Solid links identify physical interfaces; dashed arrows identify software measurement/data flow. '
        'Camera V2 connects directly by CSI and captures 640 by 480 frames. The Raspberry Pi 3B streams sensor data '
        'to a laptop for compute/visualization, with an optional onboard INT8 TFLite path. '
        'The scanner built-in MCU supplies packets through CP2102 USB-UART and USB; parsing and navigation '
        'run on the host/Pi stack. '
        'Separate drive and arm Arduino links use 9600 and 115200 baud respectively. The drive controls L293D '
        'PWM/direction and DC wheels; arm channels B/S/A/G drive base, shoulder, elbow and gripper. '
        'The mission reference model is shown separately.')


def arm_geometry():
    """Source URDF geometry rendered over the real 4-bar parallel-linkage wooden arm."""
    import csv
    import math
    import xml.etree.ElementTree as ET
    urdf_path = BASE.parent / 'scripts' / 'robot.urdf'
    tree = ET.parse(urdf_path)
    joints = {joint.attrib['name']:joint for joint in tree.getroot().findall('joint')}
    def origin(name):
        return [float(v) for v in joints[name].find('origin').attrib['xyz'].split()]
    limits = {name:[float(joints[name].find('limit').attrib[key]) for key in ('lower','upper')]
              for name in ('base_joint','shoulder_joint','elbow_joint')}
    shoulder_x = origin('chassis_to_arm_mount')[0]
    shoulder_z = sum(origin(name)[2] for name in ('chassis_to_arm_mount','base_joint','shoulder_joint'))
    l1 = origin('elbow_joint')[2]
    l2 = origin('wrist_joint')[0]
    assert joints['wrist_joint'].attrib['type'] == 'fixed'

    WOOD = '#dcc9ac'; WOOD_DARK = '#c8ae87'; WOOD_EDGE = '#7c613d'
    SERVO_DARK = '#363b42'; SERVO_PLUM = '#7a3f57'; SERVO_BLUE = '#2a5a96'
    SCREW = '#e8edf0'

    def poly(pts, fill=WOOD, stroke=WOOD_EDGE, sw=1.4):
        d = 'M' + 'L'.join(f'{x:.2f},{y:.2f}' for x, y in pts) + 'Z'
        return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"/>'

    def circle_path(cx, cy, r, fill, stroke, sw, n=24):
        pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        return poly(pts, fill, stroke, sw)

    def pin(cx, cy, r=3.1):
        return circle_path(cx, cy, r, SCREW, INK, 1.1)

    def spur_gear(cx, cy, r_root, r_tip, n_teeth=10, phase_deg=0.0):
        pts = []
        step = 360.0 / n_teeth
        for i in range(n_teeth):
            a0 = math.radians(phase_deg + i * step)
            a1 = math.radians(phase_deg + (i + 0.20) * step)
            a2 = math.radians(phase_deg + (i + 0.38) * step)
            a3 = math.radians(phase_deg + (i + 0.62) * step)
            a4 = math.radians(phase_deg + (i + 0.80) * step)
            pts.extend([
                (cx + r_root * math.cos(a0), cy + r_root * math.sin(a0)),
                (cx + r_root * math.cos(a1), cy + r_root * math.sin(a1)),
                (cx + r_tip * math.cos(a2), cy + r_tip * math.sin(a2)),
                (cx + r_tip * math.cos(a3), cy + r_tip * math.sin(a3)),
                (cx + r_root * math.cos(a4), cy + r_root * math.sin(a4)),
            ])
        return poly(pts, WOOD, WOOD_EDGE, 1.15)

    def badge(x, y, num):
        return (
            circle_path(x, y, 10.2, RED, 'white', 1.8)
            + f'<text x="{x:.1f}" y="{y+4.2:.1f}" font-size="12" font-weight="700" fill="white" text-anchor="middle">{num}</text>'
        )

    def callout_line(x1, y1, x2, y2):
        return (
            f'<path d="M{x1:.1f},{y1:.1f}L{x2:.1f},{y2:.1f}" stroke="white" stroke-width="3.6" stroke-linecap="round"/>'
            f'<path d="M{x1:.1f},{y1:.1f}L{x2:.1f},{y2:.1f}" stroke="{RED}" stroke-width="1.5" stroke-linecap="round"/>'
        )

    def wooden_bar(x1, y1, x2, y2, width=12, fill=WOOD):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        nx, ny = -dy / length * (width / 2), dx / length * (width / 2)
        ux, uy = dx / length * (width * 0.42), dy / length * (width * 0.42)
        pts = [
            (x1 - ux + nx, y1 - uy + ny), (x2 + ux + nx, y2 + uy + ny),
            (x2 + ux - nx, y2 + uy - ny), (x1 - ux - nx, y1 - uy - ny),
        ]
        return poly(pts, fill, WOOD_EDGE, 1.3)

    g = Drawing(690, 510)
    g.text(19, 28, 'ARM / JOINT FRAMES AND WRIST ENVELOPE', 21.5, bold=True)
    g.text(19, 53, 'Zero coordinates; sagittal projection (q1 = 0; 4-bar hardware + URDF)', 16.5, MUTED)

    sx, sy = 212, 342
    scale = 1950
    ex, ey = sx, sy - l1 * scale     # (212, 147)
    wx, wy = ex + l2 * scale, ey     # (407, 147)

    # Rear parallelogram offset (matches rear diagonal link + scalloped bell-crank).
    pdx, pdy = -42, -26
    ax, ay = sx + 44, sy - 6         # rear turret pivot anchor for diagonal link 4
    bx, by = ex - 38, ey - 28        # upper-rear apex of scalloped elbow bell-crank

    # --- 7. Swivel wooden base deck + white nylon standoffs + rotating turntable ---
    g.parts.append(poly([(124, 404), (278, 404), (288, 417), (114, 417)], WOOD, WOOD_EDGE, 1.5))
    # Subtle diamond cutout hint in base plate (matching photo).
    g.parts.append(poly([(180, 410), (201, 406), (222, 410), (201, 414)], '#eef1f3', WOOD_EDGE, 0.8))
    # White cylindrical nylon standoffs supporting rotating turntable deck.
    g.rect(149, 382, 8.5, 22, '#eef2f5', GRAY, radius=1)
    g.rect(241, 382, 8.5, 22, '#eef2f5', GRAY, radius=1)
    g.rect(141, 372, 118, 10, WOOD_DARK, WOOD_EDGE, radius=1.5)
    # Turret cheek side plates (rounded laser-cut wooden box housing both servos).
    g.parts.append(poly([(145, 372), (145, 304), (160, 290), (232, 290), (264, 326), (264, 372)], '#d7c2a3', WOOD_EDGE, 1.45))

    # --- 5. Blue upper-link servo + white plastic servo horn (inside upper turret) ---
    g.rect(152, 296, 44, 24, SERVO_BLUE, '#19375e', radius=2)
    g.rect(158, 300, 30, 12, '#3c72b8', 'none', radius=1)
    # White curved servo horn visible inside slot (matching photo).
    g.parts.append(poly([(174, 314), (200, 322), (200, 329), (174, 321)], '#f4f6f8', GRAY, 1.0))
    g.parts.append(pin(178, 318, 3.0))

    # --- 6. Lower boom servo (MG90S black body with magenta strip, front cheek) ---
    g.rect(182, 333, 62, 30, SERVO_DARK, '#1e2228', radius=2)
    g.rect(188, 337, 50, 9, SERVO_PLUM, 'none', radius=1)

    # --- 4. Rear diagonal parallel link (turret rear pivot -> elbow bell-crank apex) ---
    g.parts.append(wooden_bar(ax, ay, bx, by, width=10.5, fill=WOOD_DARK))

    # --- Main boxed wooden boom link (L1 = 100 mm, slotted sides) ---
    g.parts.append(wooden_bar(sx, sy, ex, ey, width=22, fill=WOOD))
    g.route([(sx, sy - 16), (sx, ey + 16)], '#efe4d2', arrow=False, width=5.5)
    for slot_y in (ey + 36, ey + 90, sy - 42):
        g.rect(sx - 9, slot_y, 3.5, 11, '#8c7250', 'none', radius=0.5)
        g.rect(sx + 5.5, slot_y, 3.5, 11, '#8c7250', 'none', radius=0.5)

    # --- 3. Scalloped/curved triangular elbow bell-crank & paired parallel forearm bars ---
    # Approximated with straight M/L/Z segments for draw.io compatibility.
    scallop_top = [(bx + (ex + 22 - bx) * i / 8, by + 2 + 12 * math.sin(math.pi * i / 8) - 2 * (i / 8)) for i in range(9)]
    bell_pts = [(bx - 8, by + 6)] + scallop_top + [(ex + 32, ey - 14), (ex + 10, ey + 15), (ex - 16, ey + 8), (bx - 4, by + 18)]
    g.parts.append(poly(bell_pts, WOOD_DARK, WOOD_EDGE, 1.35))
    # Paired parallel wooden forearm leveling links (keep gripper deck level).
    g.parts.append(wooden_bar(ex + 2, ey - 20, wx - 2, wy - 20, width=9.5, fill=WOOD_DARK))
    g.parts.append(wooden_bar(ex + 2, ey, ex + 2, ey - 20, width=8.5, fill=WOOD))
    # Main wooden forearm link (L2 = 100 mm).
    g.parts.append(wooden_bar(ex, ey, wx, wy, width=18, fill=WOOD))
    g.route([(ex + 16, ey), (wx - 16, wy)], '#efe4d2', arrow=False, width=4.8)

    # --- 2. Wrist deck & BLUE gripper micro-servo (matching live photo) ---
    g.rect(wx - 15, wy - 27, 33, 46, WOOD_DARK, WOOD_EDGE, radius=2)
    g.rect(wx - 7, wy - 14, 27, 27, SERVO_BLUE, '#19375e', radius=2)
    g.rect(wx - 3, wy - 9, 13, 17, '#3c72b8', 'none', radius=1)

    # --- 1. Interlocking twin spur gears + serrated wooden two-jaw gripper ---
    g1x, g1y = wx + 33, wy - 12.5
    g2x, g2y = wx + 33, wy + 12.5
    g.parts.append(spur_gear(g1x, g1y, 10.5, 14.3, n_teeth=10, phase_deg=0.0))
    g.parts.append(spur_gear(g2x, g2y, 10.5, 14.3, n_teeth=10, phase_deg=18.0))
    # Upper serrated jaw extending from upper spur gear.
    g.parts.append(poly([
        (g1x + 4, g1y - 7), (g1x + 30, g1y - 16), (g1x + 59, g1y - 9),
        (g1x + 59, g1y - 4), (g1x + 52, g1y - 7), (g1x + 47, g1y - 3),
        (g1x + 41, g1y - 7), (g1x + 35, g1y - 3), (g1x + 28, g1y - 8),
        (g1x + 12, g1y - 1),
    ], WOOD, WOOD_EDGE, 1.25))
    # Lower serrated jaw extending from lower spur gear (mirror).
    g.parts.append(poly([
        (g2x + 4, g2y + 7), (g2x + 30, g2y + 16), (g2x + 59, g2y + 9),
        (g2x + 59, g2y + 4), (g2x + 52, g2y + 7), (g2x + 47, g2y + 3),
        (g2x + 41, g2y + 7), (g2x + 35, g2y + 3), (g2x + 28, g2y + 8),
        (g2x + 12, g2y + 1),
    ], WOOD, WOOD_EDGE, 1.25))
    g.parts.append(pin(g1x, g1y, 2.8))
    g.parts.append(pin(g2x, g2y, 2.8))

    # Metal pivot screws matching laser-cut hardware.
    for px, py in ((ax, ay), (bx, by), (sx, sy), (ex, ey), (ex + 2, ey - 20), (wx - 2, wy - 20), (wx, wy)):
        g.parts.append(pin(px, py, 3.3))

    # --- URDF kinematic skeleton overlay (dashed teal centerline S -> E -> W) ---
    g.route([(sx, sy), (ex, ey), (wx, wy)], TEAL, dashed=True, arrow=False, width=2.0)

    # Local fixed wrist frame W.
    g.route([(wx, wy), (wx + 52, wy)], TEAL, width=1.8)
    g.route([(wx, wy), (wx, wy - 48)], TEAL, width=1.8)
    g.text(wx + 56, wy + 5, 'xW', 16.5, TEAL, bold=True)
    g.text(wx - 6, wy - 51, 'zW', 16.5, TEAL, bold=True, anchor='end')
    g.route([(wx - 5, wy), (wx + 5, wy)], INK, arrow=False, width=2.1)
    g.route([(wx, wy - 5), (wx, wy + 5)], INK, arrow=False, width=2.1)

    # Positive joint rotation arrows (q1 base yaw, q2 shoulder, q3 elbow).
    def arc(cx, cy, rx, ry, start, end, color=BLUE):
        angles = [math.radians(start + (end - start) * i / 20) for i in range(21)]
        g.route([(round(cx + rx * math.cos(a), 3), round(cy + ry * math.sin(a), 3)) for a in angles], color, width=1.8)
    arc(sx, sy, 36, 36, -88, -22)
    arc(ex, ey, 36, 36, 8, 74)
    arc(199, 412, 60, 12, 200, 340)

    # Hardware-correspondence red badges (1-7 match Fig. 4 Right exactly).
    callouts = [
        (485, 198, g1x + 36, g2y + 8, 1),   # 1 geared gripper
        (371, 200, wx + 4, wy + 12, 2),     # 2 gripper servo (blue)
        (258, 92, ex + 20, ey - 16, 3),     # 3 scalloped elbow bell-crank & forearm
        (282, 270, 238, 286, 4),            # 4 rear diagonal parallel link
        (124, 294, 160, 306, 5),            # 5 blue upper-link servo + white horn
        (292, 344, 240, 344, 6),            # 6 MG90S boom servo
        (298, 409, 258, 409, 7),            # 7 swivel base deck & white standoffs
    ]
    for mx, my, tx, ty, num in callouts:
        g.parts.append(callout_line(mx, my, tx, ty))
    for mx, my, _, _, num in callouts:
        g.parts.append(badge(mx, my, num))

    # Labels (concise, zero overlap).
    g.text(165, 86, 'Elbow q3', 18.5, bold=True, anchor='middle')
    g.text(306, 341, 'Shoulder q2', 18, bold=True)
    g.text(315, 411, 'Base yaw q1', 18, bold=True)
    g.text(315, 434, 'Out-of-plane yaw', 16, MUTED)
    g.text(492, 92, 'Fixed wrist W', 18, bold=True, anchor='middle')
    g.text(588, 194, 'Gripper qG', 18, bold=True, anchor='middle')
    g.route([(536, 189), (499, 189)], GRAY, arrow=False, width=1.4)

    # Dimension bars for URDF L1 = 100 mm and L2 = 100 mm.
    g.route([(94, ey), (94, sy)], MUTED, arrow=False, width=1.5)
    for y in (ey, sy):
        g.route([(85, y), (103, y)], MUTED, arrow=False, width=1.5)
    g.text(80, 238, 'L1', 18.5, bold=True, anchor='end')
    g.text(80, 260, f'{l1*1000:g} mm', 16.5, MUTED, anchor='end')
    g.route([(ex, 212), (wx, 212)], MUTED, arrow=False, width=1.5)
    for x in (ex, wx):
        g.route([(x, 203), (x, 221)], MUTED, arrow=False, width=1.5)
    g.text((ex + wx) / 2, 239, f'L2 = {l2*1000:g} mm', 18, bold=True, anchor='middle')

    # Workspace inset (exact retained hazbot_workspace.csv samples, yaw = 0).
    workspace_path = BASE / 'data' / 'hazbot_workspace.csv'
    with workspace_path.open(newline='') as stream:
        workspace_rows = [row for row in csv.DictReader(stream)
                          if abs(float(row['base_rad'])) < 1e-12]
    assert len(workspace_rows) == 1681
    plot_x, plot_y, plot_size = 468, 250, 182
    xmin, xmax, zmin, zmax = -110, 310, -55, 365
    scale_px = plot_size / (xmax - xmin)
    assert (zmax - zmin) == (xmax - xmin)
    marks = []
    below_count = 0
    for row in workspace_rows:
        x, z = 1000 * float(row['wrist_x_m']), 1000 * float(row['wrist_z_m'])
        below = int(row['below_base_ground_plane']) == 1
        assert below == (z < 0)
        below_count += int(below)
        cx, cy = (x - xmin) * scale_px, (zmax - z) * scale_px
        marks.append(f'<circle cx="{cx:.5f}" cy="{cy:.5f}" r="{1.02 if below else .72}" fill="{RED if below else TEAL}" fill-opacity="{.85 if below else .58}"/>')
    center_x = (shoulder_x * 1000 - xmin) * scale_px
    center_y = (zmax - shoulder_z * 1000) * scale_px
    radius = (l1 + l2) * 1000 * scale_px
    bound = f'<circle cx="{center_x:.5f}" cy="{center_y:.5f}" r="{radius:.5f}" fill="none" stroke="{GRAY}" stroke-width=".85" stroke-dasharray="3 2"/>'
    g.extra_symbols.append(f'<defs><symbol id="hazbot-wrist-envelope" viewBox="0 0 182 182">{bound}' + ''.join(marks) + '</symbol></defs>')
    g.parts.append(f'<use href="#hazbot-wrist-envelope" x="{plot_x}" y="{plot_y}" width="{plot_size}" height="{plot_size}"/>')
    g.text(559, 236, 'Wrist envelope / yaw 0', 17, bold=True, anchor='middle')
    ground_y = plot_y + (zmax - 0) * scale_px
    g.route([(plot_x, ground_y), (plot_x + plot_size, ground_y)], RED, True, arrow=False, width=.85)
    g.route([(plot_x, plot_y), (plot_x, plot_y + plot_size), (plot_x + plot_size, plot_y + plot_size)], GRAY, arrow=False, width=1)
    for value in (0, 200):
        tick_x = plot_x + (value - xmin) * scale_px
        tick_y = plot_y + (zmax - value) * scale_px
        g.route([(tick_x, plot_y + plot_size), (tick_x, plot_y + plot_size + 4)], GRAY, arrow=False, width=1)
        g.route([(plot_x - 4, tick_y), (plot_x, tick_y)], GRAY, arrow=False, width=1)
        g.text(tick_x, plot_y + plot_size + 19, str(value), 16.5, MUTED, anchor='middle')
        g.text(plot_x - 8, tick_y + 5.5, str(value), 16.5, MUTED, anchor='end')
    g.text(plot_x - 8, plot_y + 11, 'z (mm)', 16.0, MUTED, anchor='end')
    g.text(682, plot_y + plot_size + 19, 'x (mm)', 16.0, MUTED, anchor='end')

    # Base orientation indicator (separate from modeled origin).
    g.route([(40, 421), (86, 421)], GRAY, width=1.8)
    g.route([(40, 421), (40, 375)], GRAY, width=1.8)
    g.text(92, 426, 'xB', 17, MUTED)
    g.text(32, 370, 'zB', 17, MUTED, anchor='end')

    # Footer legend + URDF reference.
    g.route([(20, 458), (670, 458)], PALE, arrow=False, width=1.4)
    g.text(20, 481, f'Shoulder S = ({shoulder_x*1000:g}, 0, {shoulder_z*1000:g}) mm in base_link  ·  W: fixed wrist origin (URDF)', 16.2, MUTED)
    g.route([(20, 497), (50, 497)], TEAL, dashed=True, arrow=False, width=2.0)
    g.text(58, 502, 'URDF serial equivalent (L1, L2) overlaid on 4-bar wooden arm (1–7 match right)', 15.8, MUTED)

    metadata = {'source':'scripts/robot.urdf','source_sha256':sha256(urdf_path.read_bytes()).hexdigest(),
        'reference_joint_coordinates_rad':{'base_joint':0,'shoulder_joint':0,'elbow_joint':0},
        'positioning_joint_count':3,'wrist_joint_type':'fixed','gripper_channels':1,
        'segment_lengths_m':[l1,l2],'shoulder_frame_m':[shoulder_x,0,shoulder_z],
        'fixed_wrist_origin_m':[shoulder_x+l2,0,shoulder_z+l1],'joint_limits_rad':limits,
        'workspace_inset':{'input':'data/hazbot_workspace.csv','sha256':sha256(workspace_path.read_bytes()).hexdigest(),
            'pose_count':len(workspace_rows),'below_ground_count':below_count,
            'selection':'abs(base_rad) < 1e-12','endpoint':'arm_wrist_link origin',
            'frame':'base_link','bounds_mm':{'x':[xmin,xmax],'z':[zmin,zmax]},
            'equal_axis_scaling':True,'size_inches':[.91,.91],
            'pose_ids':[int(row['pose_id']) for row in workspace_rows],
            'point_geometry':'Native SVG circles; vector symbol independently movable in draw.io; labels and axes are native editable cells',
            'red_points':'below the modeled base ground plane; retained, not feasibility filtered'},
        'visual_geometry':'4-bar wooden parallel-linkage arm (1-7 matching live photo) with URDF L1, L2 kinematic overlay',
        'rotation_arcs':'Positive joint-direction symbols, not measured joint displacements',
        'reference_is_performance_result':False}
    return g.svg('HazBot arm source geometry, 4-bar linkage, joint limits and fixed wrist endpoint',
        'Zero-coordinate source geometry overlaid on the physical four-bar parallel-linkage wooden arm (callouts 1 to 7 matching Fig. 4 right). '
        'Uses a vertical 100mm shoulder-to-elbow boom and horizontal 100mm elbow-to-fixed-wrist forearm with parallel leveling links, '
        'blue upper-link servo, dark boom servo, wrist gripper servo, and interlocking twin spur-gear serrated gripper. '
        'Shoulder S is x100mm,z155mm; fixed-wrist origin W is x200mm,z255mm. '
        'An equal-scale yaw-zero inset retains all 1681 sampled wrist origins; 67 below-ground points are red.'), metadata


def mission_flow():
    """Expose exact reference transition commands and base/arm handoffs."""
    g = Drawing(1420,380)
    g.text(22,29,'REFERENCE MISSION / BASE–ARM CONTROL HANDOFF',23,bold=True)
    g.text(1398,29,'SURROGATE EVALUATION',20,MUTED,anchor='end')
    g.route([(22,48),(1398,48)],PALE,arrow=False,width=1.4)
    centers=[110,310,510,710,910,1110,1310]
    phases=[('SEARCH','rotate / hold',BLUE),('APPROACH','advance',BLUE),
            ('DOCK','verify handoff',TEAL),('GRASP','close_gripper',TEAL),
            ('CARRY','transport',GOLD),('PLACE','open_gripper',GOLD),
            ('COMPLETE','hold',TEAL)]
    # Preconditions above the inter-phase links; issued transition commands
    # below the links. In-phase actions remain below the phase names.
    guards=[('fresh + authorized','target','hold'),('at_pick_zone','','stop_base'),
            ('stopped + reachable','target','reach'),('grip_confirmed','','stow_arm'),
            ('at_drop_zone','','stop_base'),('release_confirmed','','hold')]
    for midpoint,(line1,line2,command) in zip([200,400,600,800,1000,1200],guards):
        g.text(midpoint,78,line1,19,INK,anchor='middle')
        if line2: g.text(midpoint,101,line2,19,MUTED,anchor='middle')
        g.route([(midpoint-43,155),(midpoint+43,155)],GRAY,width=2.4)
        g.text(midpoint,184,command,18.5,TEAL,anchor='middle')
    g.icon('camera',64,108,86); g.icon('object',112,150,48)
    g.icon('drive',266,110,88)
    g.icon('drive',466,113,82)
    g.route([(553,145),(553,178),(571,178)],GRAY,arrow=False,width=2.4)
    g.icon('arm',665,108,92)
    g.icon('drive',865,114,88); g.icon('object',888,110,44)
    g.icon('arm',1058,110,88); g.icon('container',1113,148,54)
    g.icon('container',1262,109,96)
    g.route([(1293,154),(1306,168),(1337,134)],TEAL,arrow=False,width=4.5)
    for x,(phase,action,color) in zip(centers,phases):
        g.text(x,237,phase,21.5,color,True,'middle')
        g.text(x,268,action,19.5,INK,anchor='middle')
    g.route([(22,290),(1398,290)],PALE,arrow=False,width=1.4)
    g.text(22,320,'Motion interlock:',19.5,INK,True)
    g.text(196,320,'base motion requires arm_stowed; arm actions require base_stopped.',19.5,MUTED)
    g.rect(22,342,67,25,'#fbf3e5','#d7c49f',radius=3)
    g.text(55.5,362,'HOLD',18.5,GOLD,True,'middle')
    g.text(105,362,'When a guard fails, the coordinator remains in the current phase and issues HOLD.',19.5,MUTED)
    return g.svg('Reference mission transition guards, actions and base-arm handoffs',
        'Abstract reference model for nonhazardous surrogate evaluation, separate from runtime integration. '
        'Above-link text shows selected transition prerequisites; below-link text shows commands. '
        'At the pick zone APPROACH issues stop_base and enters DOCK. A stopped base plus fresh authorized '
        'reachable target and usable fresh scan permit reach and GRASP. GRASP closes the gripper until '
        'grip_confirmed; transition to CARRY issues stow_arm. CARRY transport cannot begin until arm_stowed, '
        'and at the drop zone it issues stop_base. PLACE opens the gripper under its full prerequisites; '
        'release confirmation reaches absorbing COMPLETE with hold. HOLD retains the current phase when guards fail.')


def render(data=None):
    """Return renderer metadata; generate deterministic SVG/PDF/PNG/draw.io."""
    OUT.mkdir(exist_ok=True)
    env = dict(os.environ,SOURCE_DATE_EPOCH=EPOCH)
    metadata = {'renderer':'Original Python-authored SVG; librsvg vector export',
        'font':'Noto Sans', 'data_used':'Hardware source, URDF, engineering report and user architecture clarification',
        'figures':{}}
    arm_svg,arm_data = arm_geometry()
    for name, body, dimensions in [('hazbot_architecture',architecture(),[7.1,4.0]),('hazbot_arm_geometry',arm_svg,[3.45,2.55]),('hazbot_mission',mission_flow(),[7.1,1.9])]:
        source = OUT / f'{name}.svg'
        source.write_text(body)
        subprocess.run(['rsvg-convert','--format=pdf1.5','--output',str(OUT/f'{name}.pdf'),str(source)],check=True,env=env)
        subprocess.run(['rsvg-convert','--format=png','--width='+('1035' if name=='hazbot_arm_geometry' else '2130'),'--output',str(OUT/f'{name}.png'),str(source)],check=True,env=env)
        editor = export_drawio(source,OUT/f'{name}.drawio')
        # The shared exporter uses historical document titles; set a neutral
        # new project title in the generated XML without touching that module.
        import xml.etree.ElementTree as ET
        xml_path = OUT/f'{name}.drawio'
        tree = ET.parse(xml_path)
        diagram = tree.getroot().find('diagram')
        diagram.set('id',name); diagram.set('name',{'hazbot_architecture':'HazBot architecture','hazbot_arm_geometry':'HazBot arm geometry','hazbot_mission':'HazBot reference mission'}[name])
        ET.indent(tree,space='  ')
        tree.write(xml_path,encoding='utf-8',xml_declaration=True)
        editor['sha256'] = sha256(xml_path.read_bytes()).hexdigest()
        metadata['figures'][name] = {'dimensions_inches':dimensions, 'editable':editor,
            'sha256':{ext:sha256((OUT/f'{name}.{ext}').read_bytes()).hexdigest() for ext in ('svg','pdf','png','drawio')}}
    metadata['figures']['hazbot_arm_geometry']['geometry'] = arm_data
    metadata['figures']['hazbot_mission']['reference'] = {'phases':['SEARCH','APPROACH','DOCK','GRASP','CARRY','PLACE','COMPLETE'],'phase_count':7,'failed_guard_action':'HOLD in the current phase','evidence_scope':'Reference coordination model for surrogate evaluation'}
    metadata['source_sha256'] = {str(path.relative_to(BASE.parent)):sha256(path.read_bytes()).hexdigest() for path in [BASE.parent/'scripts/robot.urdf',BASE.parent/'scripts/arm_server.py',BASE.parent/'scripts/arduino_arm_controller/arduino_arm_controller.ino',BASE.parent/'motor_control/README.md',BASE.parent/'scripts/detect_live_picamera2.py',BASE.parent/'proposal_resources/Autonomous-Mobile-Manipulator-Engineering-Exam-Report.pdf',BASE.parent/'proposal_resources/HazBot_Presentation.pptx.pdf']}
    metadata['generator_sha256'] = {path.name:sha256(path.read_bytes()).hexdigest() for path in [Path(__file__),Path(__file__).with_name('hazbot_icons.py'),Path(__file__).with_name('export_drawio.py')]}
    return metadata


if __name__ == '__main__':
    print(json.dumps(render(),indent=2))
