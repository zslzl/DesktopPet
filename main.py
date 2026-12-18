import sys
import math
import random
import queue
import ctypes
import threading
from collections import deque
from ctypes import wintypes
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QPainterPath,
    QLinearGradient, QRadialGradient, QCursor, QFont,
    QIcon, QPixmap, QPolygonF
)
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def quad_point(tl: QPointF, tr: QPointF, br: QPointF, bl: QPointF, u: float, v: float) -> QPointF:
    tx = tl.x() + (tr.x() - tl.x()) * u
    ty = tl.y() + (tr.y() - tl.y()) * u
    bx = bl.x() + (br.x() - bl.x()) * u
    by = bl.y() + (br.y() - bl.y()) * u
    return QPointF(tx + (bx - tx) * v, ty + (by - ty) * v)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
user32.CallNextHookEx.restype = ctypes.c_void_p
user32.GetMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]


class KeyboardHookThread(threading.Thread):
    def __init__(self, event_queue: queue.Queue, state: dict):
        super().__init__(daemon=True)
        self.event_queue = event_queue
        self.state = state

    def run(self):
        down_set = set()

        def hook_callback(nCode, wParam, lParam):
            if nCode >= 0:
                try:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = int(kb.vkCode)
                    if wParam in (0x0100, 0x0104):  # KEYDOWN
                        if vk not in down_set:
                            down_set.add(vk)
                            self.event_queue.put(("down", vk))
                    elif wParam in (0x0101, 0x0105):  # KEYUP
                        down_set.discard(vk)
                except Exception:
                    pass
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._cb = HOOKPROC(hook_callback)
        hmod = kernel32.GetModuleHandleW(None)
        hook = user32.SetWindowsHookExW(13, self._cb, hmod, 0)
        self.state["hook_ok"] = bool(hook)
        if not hook:
            return

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.skin = 0  # 0:橘猫 1:边牧 2:布偶 3:蓝白英短
        self.scale_factor = 1.0
        self.follow_mouse = False

        self.base_w = 480
        self.base_h = 356

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(int(self.base_w * self.scale_factor), int(self.base_h * self.scale_factor))

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 25, screen.bottom() - self.height() - 25)

        # 迷你紧凑 QWERTY 键盘
        self.kb_rows = [
            [("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1), ("7", 1), ("8", 1), ("9", 1), ("0", 1), ("-", 1), ("=", 1), ("BKSP", 1.5)],
            [("TAB", 1.35), ("Q", 1), ("W", 1), ("E", 1), ("R", 1), ("T", 1), ("Y", 1), ("U", 1), ("I", 1), ("O", 1), ("P", 1), ("[", 1), ("]", 1)],
            [("CAPS", 1.5), ("A", 1), ("S", 1), ("D", 1), ("F", 1), ("G", 1), ("H", 1), ("J", 1), ("K", 1), ("L", 1), (";", 1), ("'", 1), ("ENTER", 1.55)],
            [("SHIFT", 1.9), ("Z", 1), ("X", 1), ("C", 1), ("V", 1), ("B", 1), ("N", 1), ("M", 1), (",", 1), (".", 1), ("/", 1), ("SHIFT", 1.9)],
            [("CTRL", 1.2), ("WIN", 1.0), ("ALT", 1.0), ("SPACE", 4.6), ("ALT", 1.0), ("FN", 1.0), ("CTRL", 1.2)],
        ]

        self.vk_to_label = {
            0x1B: "ESC", 0x09: "TAB", 0x14: "CAPS", 0x10: "SHIFT", 0xA0: "SHIFT", 0xA1: "SHIFT",
            0x11: "CTRL", 0xA2: "CTRL", 0xA3: "CTRL", 0x12: "ALT", 0xA4: "ALT", 0xA5: "ALT",
            0x5B: "WIN", 0x5C: "WIN", 0x20: "SPACE", 0x08: "BKSP", 0x0D: "ENTER",
            0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/",
            0xC0: "-", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "]",
        }
        for c in range(0x30, 0x3A):
            self.vk_to_label[c] = chr(c)
        for c in range(0x41, 0x5B):
            self.vk_to_label[c] = chr(c)

        self.label_to_rc = {}
        for r_idx, row in enumerate(self.kb_rows):
            for c_idx, (lab, _) in enumerate(row):
                if lab not in self.label_to_rc:
                    self.label_to_rc[lab] = (r_idx, c_idx)

        # 键盘钩子与严格顺序队列
        self.hook_queue = queue.Queue()
        self.hook_state = {"hook_ok": False}
        self.hook_thread = KeyboardHookThread(self.hook_queue, self.hook_state)
        self.hook_thread.start()

        self.pending_keys = deque()
        self.key_anim_cooldown = 0.0
        self.current_key_rc = (1, 5)  # 默认在 Y 键
        self.key_press_anim = 0.0
        self.typing_energy = 0.0
        self.typing_history = deque(maxlen=7)
        self.pressed_glow = {}

        # 右爪目标坐标（迷你键盘）
        self.paw_kb_x = 340.0
        self.paw_kb_y = 318.0
        self.paw_kb_tx = 340.0
        self.paw_kb_ty = 318.0

        # 左爪/迷你鼠标
        self.vmouse_x = 82.0
        self.vmouse_y = 316.0
        self.mouse_energy = 0.0
        self.mouse_click_energy = 0.0
        self.l_click_down = False
        self.r_click_down = False

        # 眼神/头/尾巴/耳朵/眨眼状态
        self.t = 0.0
        self.look_x = 0.0
        self.look_y = 0.0
        self.head_tilt = 0.0
        self.ear_twitch = 0.0
        self.blink_timer = 0.0
        self.is_blinking = False
        self.last_cursor = QCursor.pos()

        self.is_dragged = False
        self.drag_offset = QPoint()

        # 托盘
        self.tray = QSystemTrayIcon(self)
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#F3C383"))
        p.setPen(QPen(QColor("#3B2B23"), 3))
        p.drawEllipse(8, 8, 48, 48)
        p.end()
        self.tray.setIcon(QIcon(pix))
        self.tray.setToolTip("精致原图风挂件 - 右键切换4只动物")
        self.tray.show()

        # 兜底轮询集合（若钩子不可用）
        self.prev_vk_down = set()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(16)

    # 迷你键盘四角（右下角）
    def keyboard_quad(self):
        return (
            QPointF(262, 286),
            QPointF(446, 298),
            QPointF(440, 344),
            QPointF(250, 330),
        )

    def get_key_center(self, r_idx: int, c_idx: int) -> QPointF:
        tl, tr, br, bl = self.keyboard_quad()
        row_v = [0.06, 0.25, 0.44, 0.63, 0.82]
        v1 = row_v[r_idx]
        v2 = v1 + 0.16
        row = self.kb_rows[r_idx]
        total_w = sum(w for _, w in row)
        start_w = sum(w for _, w in row[:c_idx])
        end_w = start_w + row[c_idx][1]
        pad = 0.03
        u1 = pad + (1.0 - 2 * pad) * (start_w / total_w)
        u2 = pad + (1.0 - 2 * pad) * (end_w / total_w)
        return quad_point(tl, tr, br, bl, (u1 + u2) * 0.5, (v1 + v2) * 0.55)

    def update_loop(self):
        dt = 0.016
        self.t += 0.06

        # 1. 处理键盘钩子事件（严格 FIFO 顺序）
        while not self.hook_queue.empty():
            ev, vk = self.hook_queue.get_nowait()
            if ev == "down":
                label = self.vk_to_label.get(vk)
                if label and label in self.label_to_rc:
                    self.pending_keys.append(label)

        # 兜底：如果钩子未启用，使用 GetAsyncKeyState 采样
        if not self.hook_state["hook_ok"]:
            cur_down = set()
            for vk in list(range(0x30, 0x5A)) + [0x20, 0x0D, 0x08, 0x09, 0xBA, 0xBC, 0xBE, 0xBF, 0xBD, 0xBB, 0xDB, 0xDD, 0xDE]:
                if user32.GetAsyncKeyState(vk) & 0x8000:
                    cur_down.add(vk)
            new_vks = cur_down - self.prev_vk_down
            self.prev_vk_down = cur_down
            for vk in sorted(new_vks):
                label = self.vk_to_label.get(vk)
                if label and label in self.label_to_rc:
                    self.pending_keys.append(label)

        # 按顺序消费按键动画（保证快打不丢、不跳序）
        self.key_anim_cooldown = max(0.0, self.key_anim_cooldown - dt)
        if self.pending_keys and self.key_anim_cooldown <= 0.0 and self.key_press_anim < 0.35:
            label = self.pending_keys.popleft()
            rc = self.label_to_rc[label]
            self.current_key_rc = rc
            self.key_press_anim = 1.0
            self.typing_energy = min(1.0, self.typing_energy + 0.35)
            self.ear_twitch = 1.0
            self.pressed_glow[rc] = 1.0
            disp = "SPC" if label == "SPACE" else label
            self.typing_history.append(disp)

            target = self.get_key_center(rc[0], rc[1])
            self.paw_kb_tx = target.x()
            self.paw_kb_ty = target.y() + 3.0
            self.key_anim_cooldown = 0.075  # 键间平滑节奏

        # 衰减
        self.key_press_anim = max(0.0, self.key_press_anim - 0.10)
        self.typing_energy = max(0.0, self.typing_energy - 0.05)
        self.ear_twitch = max(0.0, self.ear_twitch - 0.09)
        for k in list(self.pressed_glow.keys()):
            self.pressed_glow[k] -= 0.085
            if self.pressed_glow[k] <= 0:
                del self.pressed_glow[k]

        # 右爪丝滑追赶键帽
        self.paw_kb_x += (self.paw_kb_tx - self.paw_kb_x) * 0.30
        self.paw_kb_y += (self.paw_kb_ty - self.paw_kb_y) * 0.30

        # 2. 鼠标状态
        l_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        r_down = bool(user32.GetAsyncKeyState(0x02) & 0x8000)
        if (l_down and not self.l_click_down) or (r_down and not self.r_click_down):
            self.mouse_click_energy = 1.0
            self.ear_twitch = max(self.ear_twitch, 0.7)
        self.l_click_down = l_down
        self.r_click_down = r_down
        self.mouse_click_energy = max(0.0, self.mouse_click_energy - 0.085)

        cur = QCursor.pos()
        dx = cur.x() - self.last_cursor.x()
        dy = cur.y() - self.last_cursor.y()
        dist = math.hypot(dx, dy)
        if dist > 0.6:
            self.mouse_energy = min(1.0, self.mouse_energy + 0.25)
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            L = max(1.0, math.hypot(vx, vy))
            self.look_x = self.look_x * 0.72 + (vx / L) * 0.28
            self.look_y = self.look_y * 0.72 + (vy / L) * 0.28
            self.head_tilt = self.head_tilt * 0.85 + (vx / L) * 4.5 * 0.15

            # 迷你鼠标在很小鼠标垫范围内平滑移动
            self.vmouse_x = max(58.0, min(106.0, self.vmouse_x + dx * 0.16))
            self.vmouse_y = max(304.0, min(326.0, self.vmouse_y + dy * 0.10))
        else:
            self.mouse_energy = max(0.0, self.mouse_energy - 0.06)
            self.vmouse_x += (82.0 - self.vmouse_x) * 0.025
            self.vmouse_y += (316.0 - self.vmouse_y) * 0.025
            self.look_x *= 0.88
            self.look_y *= 0.88
            self.head_tilt *= 0.88
        self.last_cursor = cur

        # 自然眨眼
        self.blink_timer += dt
        if self.blink_timer > 3.2:
            self.blink_timer = 0.0
            self.is_blinking = True
        if self.is_blinking and self.blink_timer > 0.14:
            self.is_blinking = False

        if self.follow_mouse and not self.is_dragged:
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            d = math.hypot(vx, vy)
            if d > 170:
                self.move(self.x() + int(vx / d * 3.0), self.y() + int(vy / d * 3.0))

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.scale(self.width() / self.base_w, self.height() / self.base_h)

        breathe = math.sin(self.t * 2.1) * 2.0
        bounce = abs(math.sin(self.t * 17.0)) * 4.0 * self.typing_energy
        y_off = -bounce - (6 if self.is_dragged else 0)

        # 1. 先画桌面与迷你键鼠（在角色前下方）
        self.draw_mini_desk(p)

        # 2. 画角色主体 + 同画风双臂双爪 + 表情联动
        p.save()
        p.translate(0, y_off)
        if self.skin == 0:
            self.draw_orange_cat(p, breathe)
        elif self.skin == 1:
            self.draw_border_collie(p, breathe)
        elif self.skin == 2:
            self.draw_ragdoll(p, breathe)
        else:
            self.draw_blue_white(p, breathe)
        p.restore()

        # 3. 迷你键盘与虚拟小鼠标（压在爪下更真实）
        self.draw_mini_mouse_and_keyboard(p)

        # 4. 爪尖压在鼠标和键帽上的前景微调（让爪子真正按住键鼠）
        self.draw_paw_overlays(p)

        # 5. 打字顺序提示小气泡
        self.draw_typing_badge(p)

    # ================= 迷你小桌面 =================
    def draw_mini_desk(self, p: QPainter):
        desk = QPainterPath()
        desk.moveTo(-10, 288)
        desk.lineTo(495, 310)
        desk.lineTo(495, 365)
        desk.lineTo(-10, 365)
        desk.closeSubpath()
        g = QLinearGradient(0, 288, 0, 355)
        g.setColorAt(0, QColor("#FFFFFF"))
        g.setColorAt(1, QColor("#EEF0F4"))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor("#2B2D33"), 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(desk)

    def draw_mini_mouse_and_keyboard(self, p: QPainter):
        # --- 小鼠标垫（左下） ---
        pad = QPolygonF([
            QPointF(38, 302),
            QPointF(124, 308),
            QPointF(118, 342),
            QPointF(32, 334),
        ])
        pg = QLinearGradient(38, 302, 120, 340)
        pg.setColorAt(0, QColor("#C4C8D0"))
        pg.setColorAt(1, QColor("#9FA4AE"))
        p.setBrush(QBrush(pg))
        p.setPen(QPen(QColor("#4A4E57"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(pad)

        # --- 迷你鼠标 ---
        mx, my = self.vmouse_x, self.vmouse_y
        squish = self.mouse_click_energy * 1.8
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 32))
        p.drawEllipse(QRectF(mx - 15, my + 7, 33, 10))

        p.save()
        p.translate(mx, my)
        p.rotate(-8)
        mg = QRadialGradient(QPointF(-4, -5), 24)
        mg.setColorAt(0, QColor("#FFFFFF"))
        mg.setColorAt(0.75, QColor("#F0F2F6"))
        mg.setColorAt(1, QColor("#CBD0D9"))
        p.setBrush(QBrush(mg))
        p.setPen(QPen(QColor("#2B2D33"), 2.2))
        p.drawRoundedRect(QRectF(-14, -11 + squish * 0.2, 28, 22 - squish * 0.35), 10, 10)

        p.setPen(QPen(QColor("#565A64"), 1.4))
        p.drawLine(QPointF(0, -10), QPointF(0, 4))
        p.setBrush(QColor("#858B98"))
        p.setPen(QPen(QColor("#2B2D33"), 1.2))
        p.drawRoundedRect(QRectF(-2, -8.5, 4, 6.5), 2, 2)

        if self.l_click_down:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(85, 160, 255, 130))
            p.drawEllipse(QRectF(-11.5, -9, 11, 10))
        if self.r_click_down:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 135, 80, 130))
            p.drawEllipse(QRectF(0.5, -9, 11, 10))
        p.restore()

        # --- 迷你键盘（右下） ---
        tl, tr, br, bl = self.keyboard_quad()
        shadow = QPolygonF([bl, br, QPointF(br.x(), br.y() + 4.5), QPointF(bl.x(), bl.y() + 4.5)])
        p.setPen(QPen(QColor("#2B2D33"), 2.0))
        p.setBrush(QColor("#8C919B"))
        p.drawPolygon(shadow)

        kb_grad = QLinearGradient(tl, br)
        kb_grad.setColorAt(0, QColor("#E7E9EF"))
        kb_grad.setColorAt(1, QColor("#C9CDD6"))
        p.setBrush(QBrush(kb_grad))
        p.setPen(QPen(QColor("#2B2D33"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(QPolygonF([tl, tr, br, bl]))

        row_v = [0.06, 0.25, 0.44, 0.63, 0.82]
        for r_idx, row in enumerate(self.kb_rows):
            v1 = row_v[r_idx]
            v2 = v1 + 0.16
            total_w = sum(w for _, w in row)
            cur_w = 0.0
            pad_u = 0.03
            for c_idx, (label, weight) in enumerate(row):
                u1 = pad_u + (1.0 - 2 * pad_u) * (cur_w / total_w)
                cur_w += weight
                u2 = pad_u + (1.0 - 2 * pad_u) * (cur_w / total_w)
                if c_idx == 0:
                    u1 = pad_u
                if c_idx == len(row) - 1:
                    u2 = 1.0 - pad_u

                glow = self.pressed_glow.get((r_idx, c_idx), 0.0)
                is_active = (self.current_key_rc == (r_idx, c_idx) and self.key_press_anim > 0.12)
                press_y = 2.2 * max(glow, self.key_press_anim if is_active else 0.0)

                pts = QPolygonF([
                    QPointF(quad_point(tl, tr, br, bl, u1, v1).x(), quad_point(tl, tr, br, bl, u1, v1).y() + press_y),
                    QPointF(quad_point(tl, tr, br, bl, u2, v1).x(), quad_point(tl, tr, br, bl, u2, v1).y() + press_y),
                    QPointF(quad_point(tl, tr, br, bl, u2, v2).x(), quad_point(tl, tr, br, bl, u2, v2).y() + press_y),
                    QPointF(quad_point(tl, tr, br, bl, u1, v2).x(), quad_point(tl, tr, br, bl, u1, v2).y() + press_y),
                ])
                if glow > 0.1 or is_active:
                    p.setBrush(QColor("#FFD05A"))
                    p.setPen(QPen(QColor("#9A5200"), 1.3))
                else:
                    p.setBrush(QColor("#FAFBFD"))
                    p.setPen(QPen(QColor("#525761"), 1.05))
                p.drawPolygon(pts)

                center = quad_point(tl, tr, br, bl, (u1 + u2) * 0.5, (v1 + v2) * 0.52)
                if len(label) == 1:
                    p.setPen(QColor("#22252B"))
                    p.setFont(QFont("Arial", 5, QFont.Bold))
                else:
                    p.setPen(QColor("#444953"))
                    p.setFont(QFont("Arial", 3, QFont.Bold))
                p.drawText(QRectF(center.x() - 12, center.y() - 4 + press_y, 24, 8), Qt.AlignCenter, label)

    # ================= 双爪前景叠合（连着身体自然按住键鼠） =================
    def draw_paw_overlays(self, p: QPainter):
        # 各皮肤手臂/爪子配色（严格匹配原图毛色）
        palettes = [
            ("#F5B971", "#FBF0DC", "#E09345"),  # 0 橘猫
            ("#FAF9F6", "#FFFFFF", "#DAD7D2"),  # 1 边牧
            ("#9B9490", "#FCFBF9", "#7A716D"),  # 2 布偶
            ("#83868E", "#FAF9F6", "#656870"),  # 3 蓝白
        ]
        arm_col, paw_col, patch_col = palettes[self.skin % 4]

        # 左爪中心 = 迷你鼠标上方
        lx = self.vmouse_x - 2
        ly = self.vmouse_y - 6 - self.mouse_click_energy * 2.0

        # 右爪中心 = 迷你键盘当前字母键上方
        rx = self.paw_kb_x
        ry = self.paw_kb_y - 8 - self.key_press_anim * 3.5

        # 左前臂（从左肩接出到鼠标，不是悬浮管）
        left_arm = QPainterPath()
        left_arm.moveTo(178, 186)
        left_arm.cubicTo(148, 204, 112, 258, lx + 2, ly - 2)

        # 右前臂（从右肩接出到键盘）
        right_arm = QPainterPath()
        right_arm.moveTo(304, 188)
        right_arm.cubicTo(326, 212, rx - 18, ry - 34, rx, ry - 2)

        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#3B2B23") if self.skin in (0, 1) else QColor("#383434"),
                      15.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        p.setPen(QPen(QColor(arm_col), 10.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        # 左小爪按住鼠标
        p.save()
        p.translate(lx, ly)
        p.rotate(-10)
        p.setBrush(QColor(paw_col))
        p.setPen(QPen(QColor("#3B2B23"), 2.3))
        p.drawEllipse(QRectF(-11, -9, 22, 18))
        p.setPen(QPen(QColor("#3B2B23"), 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-3, -1), QPointF(-3, 7))
        p.drawLine(QPointF(3, -1), QPointF(3, 7))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFA2B2"))
        p.drawEllipse(QRectF(-2.2, 1.5, 4.4, 3.6))
        p.restore()

        # 右小爪敲击对应字母键（露粉肉垫）
        p.save()
        p.translate(rx, ry)
        p.rotate(6 + self.key_press_anim * 5.0)
        p.setBrush(QColor(paw_col))
        p.setPen(QPen(QColor("#3B2B23"), 2.3))
        p.drawEllipse(QRectF(-11, -11, 22, 22))
        # 橘猫/蓝白/布偶爪背小色块呼应原图
        if self.skin != 1:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(patch_col))
            p.drawArc(QRectF(-10, -10, 20, 20), 30 * 16, 120 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF8FA3"))
        p.drawEllipse(QRectF(-5, -1.5, 10, 8))
        p.drawEllipse(QRectF(-7.8, -7.5, 4.5, 5.2))
        p.drawEllipse(QRectF(-2.2, -9.5, 4.5, 5.2))
        p.drawEllipse(QRectF(3.3, -7.5, 4.5, 5.2))
        p.restore()

    # ================= 4只原图风格程序化高精角色 =================
    def draw_orange_cat(self, p: QPainter, breathe: float):
        cx, cy = 236, 168
        outline = QColor("#593820")
        tail_wag = math.sin(self.t * 2.8) * 12

        # 蓬松条纹尾巴
        p.save()
        p.translate(cx + 68, cy + 88)
        p.rotate(tail_wag * 0.8)
        tail = QPainterPath()
        tail.moveTo(0, 0)
        tail.cubicTo(48, -8, 72, -48, 52, -68)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(outline, 20, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        p.setPen(QPen(QColor("#E9A35A"), 15.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        # 尾巴虎斑
        p.setPen(QPen(QColor("#C6732A"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(26, -18), QPointF(34, -8))
        p.drawLine(QPointF(38, -36), QPointF(48, -28))
        p.drawLine(QPointF(45, -54), QPointF(54, -48))
        p.restore()

        # 圆胖身体 + 白肚
        body_g = QLinearGradient(cx, cy + 20, cx, cy + 150)
        body_g.setColorAt(0, QColor("#F6BE78"))
        body_g.setColorAt(1, QColor("#E49E53"))
        p.setBrush(QBrush(body_g))
        p.setPen(QPen(outline, 3.2))
        p.drawRoundedRect(QRectF(cx - 56, cy + 12 + breathe * 0.2, 112, 134), 52, 52)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FBF0DC"))
        p.drawEllipse(QRectF(cx - 34, cy + 34, 68, 96))

        # 身体虎斑
        p.setPen(QPen(QColor("#C6732A"), 5.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - 42, cy + 58), QPointF(cx - 30, cy + 62))
        p.drawLine(QPointF(cx - 44, cy + 82), QPointF(cx - 32, cy + 85))
        p.drawLine(QPointF(cx + 42, cy + 58), QPointF(cx + 30, cy + 62))
        p.drawLine(QPointF(cx + 44, cy + 82), QPointF(cx + 32, cy + 85))

        # 两只小短脚
        for foot_x in (cx - 30, cx + 30):
            p.setBrush(QColor("#F5E3C6"))
            p.setPen(QPen(outline, 2.8))
            p.drawRoundedRect(QRectF(foot_x - 22, cy + 128, 44, 26), 12, 12)

        # 头部（随鼠标微倾）
        p.save()
        p.translate(cx, cy - 28 + breathe * 0.3)
        p.rotate(self.head_tilt)

        # 耳朵 + 白耳簇
        ear_t = self.ear_twitch * 3.0
        for side in (-1, 1):
            p.setBrush(QColor("#EDA960"))
            p.setPen(QPen(outline, 3.0))
            p.drawPolygon(QPolygonF([
                QPointF(side * 44, -26),
                QPointF(side * (56 + ear_t), -76),
                QPointF(side * 16, -46)
            ]))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#F0A7A6"))
            p.drawPolygon(QPolygonF([
                QPointF(side * 40, -32),
                QPointF(side * (48 + ear_t), -66),
                QPointF(side * 23, -44)
            ]))
            # 耳内白毛
            p.setBrush(QColor("#FBF0DC"))
            p.drawEllipse(QRectF(side * 30 - 9, -46, 18, 16))

        # 大圆脸
        face_g = QRadialGradient(QPointF(-10, -14), 90)
        face_g.setColorAt(0, QColor("#F7C584"))
        face_g.setColorAt(1, QColor("#E7A255"))
        p.setBrush(QBrush(face_g))
        p.setPen(QPen(outline, 3.2))
        p.drawEllipse(QRectF(-62, -48, 124, 102))

        # 白嘴套/下巴
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FBF0DC"))
        p.drawEllipse(QRectF(-40, 2, 80, 46))
        p.drawEllipse(QRectF(-14, -12, 28, 28))

        # 额头 M 虎斑 + 脸颊条纹
        p.setPen(QPen(QColor("#C6732A"), 4.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-13, -38), QPointF(-11, -20))
        p.drawLine(QPointF(0, -42), QPointF(0, -22))
        p.drawLine(QPointF(13, -38), QPointF(11, -20))
        p.drawLine(QPointF(-56, -6), QPointF(-38, -2))
        p.drawLine(QPointF(-54, 6), QPointF(-38, 8))
        p.drawLine(QPointF(56, -6), QPointF(38, -2))
        p.drawLine(QPointF(54, 6), QPointF(38, 8))

        # 棕色大圆眼
        self.draw_glossy_eyes(p, 0, -8, -23, 23, 16.5, 17.5,
                              QColor("#603A1C"), QColor("#8C5B2B"), 4.5, 5.0)

        # 粉鼻 + w嘴 + 腮红 + 白胡须
        self.draw_cat_face_details(p, QColor("#F09A98"), QColor("#6B432B"), QColor("#FFFFFF"))
        p.restore()

    def draw_border_collie(self, p: QPainter, breathe: float):
        cx, cy = 236, 168
        outline = QColor("#1E1F24")
        tail_wag = math.sin(self.t * 3.0) * 14

        # 蓬松黑白尾
        p.save()
        p.translate(cx + 58, cy + 102)
        p.rotate(tail_wag * 0.7)
        p.setBrush(QColor("#26282E"))
        p.setPen(QPen(outline, 3.0))
        p.drawEllipse(QRectF(-8, -12, 58, 44))
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(28, -10, 28, 26))
        p.restore()

        # 身体（黑背白胸）
        p.setBrush(QColor("#282A30"))
        p.setPen(QPen(outline, 3.2))
        p.drawRoundedRect(QRectF(cx - 62, cy + 16 + breathe * 0.2, 124, 128), 48, 48)

        # 蓬松白胸毛
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F6"))
        chest = QPainterPath()
        chest.moveTo(cx - 44, cy + 26)
        chest.cubicTo(cx - 52, cy + 92, cx - 26, cy + 134, cx, cy + 146)
        chest.cubicTo(cx + 26, cy + 134, cx + 52, cy + 92, cx + 44, cy + 26)
        chest.closeSubpath()
        p.drawPath(chest)

        # 蓝色领结 + 领带（原图特征）
        p.setBrush(QColor("#2B58A8"))
        p.setPen(QPen(QColor("#1A376B"), 2.2))
        p.drawPolygon(QPolygonF([
            QPointF(cx, cy + 42), QPointF(cx - 40, cy + 32), QPointF(cx - 38, cy + 54)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(cx, cy + 42), QPointF(cx + 40, cy + 32), QPointF(cx + 38, cy + 54)
        ]))
        p.setBrush(QColor("#3263BA"))
        p.drawRoundedRect(QRectF(cx - 8, cy + 36, 16, 16), 4, 4)
        p.drawPolygon(QPolygonF([
            QPointF(cx - 10, cy + 52), QPointF(cx + 10, cy + 52),
            QPointF(cx + 15, cy + 98), QPointF(cx, cy + 108), QPointF(cx - 15, cy + 98)
        ]))

        # 白色前脚
        for fx in (cx - 32, cx + 32):
            p.setBrush(QColor("#FAF9F6"))
            p.setPen(QPen(outline, 2.8))
            p.drawRoundedRect(QRectF(fx - 23, cy + 126, 46, 27), 12, 12)

        # 头
        p.save()
        p.translate(cx, cy - 24 + breathe * 0.3)
        p.rotate(self.head_tilt)
        ear_t = self.ear_twitch * 3.0

        # 下垂蓬松黑耳
        for side in (-1, 1):
            p.setBrush(QColor("#26282E"))
            p.setPen(QPen(outline, 3.0))
            p.drawEllipse(QRectF(side * 62 - 22, -52 - ear_t, 44, 54))

        # 黑色圆头
        p.setBrush(QColor("#282A30"))
        p.setPen(QPen(outline, 3.2))
        p.drawEllipse(QRectF(-62, -50, 124, 102))

        # 白色鼻梁通白嘴套
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(-36, 0, 72, 50))
        stripe = QPainterPath()
        stripe.moveTo(-9, -50)
        stripe.lineTo(9, -50)
        stripe.lineTo(15, -2)
        stripe.lineTo(-15, -2)
        stripe.closeSubpath()
        p.drawPath(stripe)

        # 棕色大眼
        self.draw_glossy_eyes(p, 0, -8, -23, 23, 15.5, 16.5,
                              QColor("#5C3518"), QColor("#7F4C23"), 5.0, 5.2)

        # 黑鼻头 + 吐粉舌头
        p.setBrush(QColor("#1A1A1E"))
        p.setPen(QPen(outline, 2.0))
        p.drawEllipse(QRectF(-10, 6, 20, 14))

        tongue_bob = math.sin(self.t * 8.0) * 1.6 * (0.4 + self.typing_energy)
        p.setBrush(QColor("#F2848E"))
        p.setPen(QPen(outline, 2.2))
        p.drawRoundedRect(QRectF(-10, 17 + tongue_bob * 0.3, 20, 26 + tongue_bob), 10, 10)
        p.setPen(QPen(QColor("#C95B69"), 1.4))
        p.drawLine(QPointF(0, 21), QPointF(0, 34))

        # 腮红 + 白胡须
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(247, 160, 170, 75))
        p.drawEllipse(QRectF(-46, 2, 16, 10))
        p.drawEllipse(QRectF(30, 2, 16, 10))
        p.setPen(QPen(QColor("#FAF9F6"), 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-34, 18), QPointF(-58, 14))
        p.drawLine(QPointF(34, 18), QPointF(58, 14))
        p.restore()

    def draw_ragdoll(self, p: QPainter, breathe: float):
        cx, cy = 236, 168
        outline = QColor("#3E3532")
        tail_wag = math.sin(self.t * 2.4) * 11

        # 超大蓬松灰褐尾
        p.save()
        p.translate(cx + 56, cy + 98)
        p.rotate(tail_wag * 0.65)
        p.setBrush(QColor("#8A7F7B"))
        p.setPen(QPen(outline, 3.0))
        p.drawEllipse(QRectF(-12, -26, 92, 62))
        p.setBrush(QColor("#A69B96"))
        p.drawEllipse(QRectF(-4, -18, 74, 44))
        p.restore()

        # 蓬松灰褐身体
        body_g = QLinearGradient(cx, cy + 10, cx, cy + 150)
        body_g.setColorAt(0, QColor("#A89E99"))
        body_g.setColorAt(1, QColor("#8B817D"))
        p.setBrush(QBrush(body_g))
        p.setPen(QPen(outline, 3.2))
        p.drawRoundedRect(QRectF(cx - 58, cy + 14 + breathe * 0.2, 116, 132), 50, 50)

        # 大白胸毛围脖（锯齿毛簇）
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FDFCFA"))
        ruff = QPainterPath()
        ruff.moveTo(cx - 54, cy + 26)
        ruff.cubicTo(cx - 66, cy + 64, cx - 48, cy + 88, cx - 26, cy + 92)
        ruff.cubicTo(cx - 14, cy + 108, cx - 4, cy + 118, cx, cy + 124)
        ruff.cubicTo(cx + 4, cy + 118, cx + 14, cy + 108, cx + 26, cy + 92)
        ruff.cubicTo(cx + 48, cy + 88, cx + 66, cy + 64, cx + 54, cy + 26)
        ruff.closeSubpath()
        p.drawPath(ruff)

        # 白爪
        for fx in (cx - 28, cx + 28):
            p.setBrush(QColor("#FCFBF9"))
            p.setPen(QPen(outline, 2.8))
            p.drawRoundedRect(QRectF(fx - 20, cy + 128, 40, 25), 12, 12)

        # 头
        p.save()
        p.translate(cx, cy - 26 + breathe * 0.3)
        p.rotate(self.head_tilt)
        ear_t = self.ear_twitch * 2.5

        # 灰耳
        for side in (-1, 1):
            p.setBrush(QColor("#6B615E"))
            p.setPen(QPen(outline, 3.0))
            p.drawPolygon(QPolygonF([
                QPointF(side * 46, -24),
                QPointF(side * (54 + ear_t), -74),
                QPointF(side * 18, -48)
            ]))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#C9B3B4"))
            p.drawPolygon(QPolygonF([
                QPointF(side * 42, -30),
                QPointF(side * (47 + ear_t), -64),
                QPointF(side * 24, -46)
            ]))

        # 白脸底
        p.setBrush(QColor("#FDFCFA"))
        p.setPen(QPen(outline, 3.2))
        p.drawEllipse(QRectF(-62, -48, 124, 102))

        # 灰褐面罩斑块 + 白色倒V
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#8C817D"))
        p.drawEllipse(QRectF(-60, -40, 48, 42))
        p.drawEllipse(QRectF(12, -40, 48, 42))

        p.setBrush(QColor("#FDFCFA"))
        v_path = QPainterPath()
        v_path.moveTo(0, -44)
        v_path.lineTo(26, -8)
        v_path.lineTo(12, 28)
        v_path.lineTo(-12, 28)
        v_path.lineTo(-26, -8)
        v_path.closeSubpath()
        p.drawPath(v_path)

        # 宝石蓝大圆眼
        self.draw_glossy_eyes(p, 0, -8, -23, 23, 16.0, 17.0,
                              QColor("#3B76BC"), QColor("#6BA6E8"), 4.8, 5.2)

        self.draw_cat_face_details(p, QColor("#F09AA2"), QColor("#6B5B5B"), QColor("#FFFFFF"))
        p.restore()

    def draw_blue_white(self, p: QPainter, breathe: float):
        cx, cy = 236, 168
        outline = QColor("#2F3137")
        tail_wag = math.sin(self.t * 2.6) * 12

        # 灰蓝尾巴
        p.save()
        p.translate(cx + 58, cy + 112)
        p.rotate(tail_wag * 0.7)
        p.setBrush(QColor("#7E8189"))
        p.setPen(QPen(outline, 3.0))
        p.drawEllipse(QRectF(-6, -12, 52, 32))
        p.restore()

        # 圆胖蓝灰身体 + 白胸肚
        body_g = QLinearGradient(cx, cy + 14, cx, cy + 150)
        body_g.setColorAt(0, QColor("#858891"))
        body_g.setColorAt(1, QColor("#6E717A"))
        p.setBrush(QBrush(body_g))
        p.setPen(QPen(outline, 3.2))
        p.drawRoundedRect(QRectF(cx - 60, cy + 16 + breathe * 0.2, 120, 130), 50, 50)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(cx - 42, cy + 34, 84, 102))

        # 白短脚
        for fx in (cx - 28, cx + 28):
            p.setBrush(QColor("#FAF9F6"))
            p.setPen(QPen(outline, 2.8))
            p.drawRoundedRect(QRectF(fx - 20, cy + 128, 40, 25), 12, 12)

        # 针织蓝白蝴蝶结项圈 + 黄色毛球（原图招牌特征）
        # 白绳边
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#D8D7D2"), 9, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 46, cy + 22, 92, 34), 205 * 16, 130 * 16)
        # 蓝绳
        p.setPen(QPen(QColor("#7FA3BE"), 6.5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 46, cy + 22, 92, 34), 205 * 16, 130 * 16)
        # 蝴蝶结两耳
        p.setBrush(QColor("#84A8C4"))
        p.setPen(QPen(QColor("#3B5368"), 2.0))
        p.drawEllipse(QRectF(cx - 28, cy + 34, 26, 18))
        p.drawEllipse(QRectF(cx + 2, cy + 34, 26, 18))
        # 黄色针织球
        ball_g = QRadialGradient(QPointF(cx - 4, cy + 48), 18)
        ball_g.setColorAt(0, QColor("#FFE071"))
        ball_g.setColorAt(1, QColor("#F2A91E"))
        p.setBrush(QBrush(ball_g))
        p.setPen(QPen(outline, 2.4))
        p.drawEllipse(QPointF(cx, cy + 52), 16, 16)
        # 毛球针织纹
        p.setPen(QPen(QColor("#D48200"), 1.6))
        for dx, dy in [(-5, -4), (4, -3), (0, 5), (-6, 5), (6, 5)]:
            p.drawPoint(QPointF(cx + dx, cy + 52 + dy))

        # 圆脸
        p.save()
        p.translate(cx, cy - 26 + breathe * 0.3)
        p.rotate(self.head_tilt)
        ear_t = self.ear_twitch * 2.5

        for side in (-1, 1):
            p.setBrush(QColor("#7B7E86"))
            p.setPen(QPen(outline, 3.0))
            p.drawPolygon(QPolygonF([
                QPointF(side * 44, -24),
                QPointF(side * (52 + ear_t), -72),
                QPointF(side * 16, -46)
            ]))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#DFB0B4"))
            p.drawPolygon(QPolygonF([
                QPointF(side * 40, -30),
                QPointF(side * (45 + ear_t), -62),
                QPointF(side * 22, -44)
            ]))

        # 蓝灰头顶圆脸
        face_g = QRadialGradient(QPointF(-8, -18), 86)
        face_g.setColorAt(0, QColor("#9497A0"))
        face_g.setColorAt(1, QColor("#757881"))
        p.setBrush(QBrush(face_g))
        p.setPen(QPen(outline, 3.2))
        p.drawEllipse(QRectF(-64, -48, 128, 102))

        # 白色倒V鼻梁 + 宽白嘴套
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(-42, -2, 84, 52))
        v_path = QPainterPath()
        v_path.moveTo(0, -46)
        v_path.lineTo(22, -6)
        v_path.lineTo(10, 12)
        v_path.lineTo(-10, 12)
        v_path.lineTo(-22, -6)
        v_path.closeSubpath()
        p.drawPath(v_path)

        # 铜黄金色大圆眼
        self.draw_glossy_eyes(p, 0, -9, -24, 24, 17.0, 18.0,
                              QColor("#E3A21A"), QColor("#F6CB49"), 5.2, 5.8)

        # 粉鼻 + 吐小粉舌
        p.setPen(QPen(outline, 1.8))
        p.setBrush(QColor("#F09AA4"))
        p.drawPolygon(QPolygonF([
            QPointF(-6.5, 8), QPointF(6.5, 8), QPointF(0, 15)
        ]))
        p.setPen(QPen(QColor("#6B5055"), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-12, 15, 12, 8), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0, 15, 12, 8), 180 * 16, 180 * 16)
        # 小粉舌头
        tongue_bob = math.sin(self.t * 7.0) * 1.2 * self.typing_energy
        p.setBrush(QColor("#F39AA6"))
        p.setPen(QPen(outline, 1.6))
        p.drawRoundedRect(QRectF(-5.5, 19 + tongue_bob * 0.3, 11, 10), 5, 5)

        # 腮红 + 胡须
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(247, 165, 175, 85))
        p.drawEllipse(QRectF(-48, 2, 16, 10))
        p.drawEllipse(QRectF(32, 2, 16, 10))
        p.setPen(QPen(QColor("#FAF9F6"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-38, 12), QPointF(-68, 8))
        p.drawLine(QPointF(-38, 18), QPointF(-68, 20))
        p.drawLine(QPointF(38, 12), QPointF(68, 8))
        p.drawLine(QPointF(38, 18), QPointF(68, 20))
        p.restore()

    # ================= 通用五官细节 =================
    def draw_glossy_eyes(self, p: QPainter, cx: float, cy: float,
                         ex1: float, ex2: float, rx: float, ry: float,
                         iris_col: QColor, iris_hi: QColor, prx: float, pry: float):
        for ex in (cx + ex1, cx + ex2):
            if self.is_blinking:
                p.setPen(QPen(QColor("#3B2B23"), 3.0, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(ex - rx * 0.8, cy - 4, rx * 1.6, 10), 200 * 16, 140 * 16)
                continue

            # 外眼眶
            p.setPen(QPen(QColor("#3B2B23"), 2.8))
            p.setBrush(QColor("#FAF8F4"))
            p.drawEllipse(QPointF(ex, cy), rx + 1.2, ry + 1.2)

            # 虹膜渐变
            ig = QRadialGradient(QPointF(ex - 3, cy - 3), rx * 1.1)
            ig.setColorAt(0.0, iris_hi)
            ig.setColorAt(0.68, iris_col)
            ig.setColorAt(1.0, QColor("#2B190A"))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(ig))
            p.drawEllipse(QPointF(ex, cy), rx, ry)

            # 瞳孔跟随真实鼠标
            look_dist = min(1.0, math.hypot(self.look_x, self.look_y))
            px = ex + self.look_x * 4.6
            py = cy + self.look_y * 4.6 + (self.typing_energy * 1.8)
            p.setBrush(QColor("#1B120B"))
            p.drawEllipse(QPointF(px, py), prx * (1.0 - 0.08 * look_dist), pry * (1.0 - 0.08 * look_dist))

            # 双高光
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(px - 4.5, py - 5.0), 4.2, 4.2)
            p.drawEllipse(QPointF(px + 4.0, py + 3.8), 1.8, 1.8)

    def draw_cat_face_details(self, p: QPainter, nose_col: QColor,
                              mouth_col: QColor, whisker_col: QColor):
        # 腮红
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(247, 162, 172, 82))
        p.drawEllipse(QRectF(-48, 2, 17, 11))
        p.drawEllipse(QRectF(31, 2, 17, 11))

        # 粉鼻
        p.setPen(QPen(QColor("#593820"), 1.8))
        p.setBrush(nose_col)
        p.drawPolygon(QPolygonF([
            QPointF(-6.5, 8), QPointF(6.5, 8), QPointF(0, 15)
        ]))

        # w 微笑嘴
        p.setPen(QPen(mouth_col, 2.3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, 15), QPointF(0, 20))
        p.drawArc(QRectF(-11, 16, 11, 9), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0, 16, 11, 9), 180 * 16, 180 * 16)

        # 细胡须
        p.setPen(QPen(QColor(255, 255, 255, 220), 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-38, 11), QPointF(-66, 7))
        p.drawLine(QPointF(-38, 17), QPointF(-66, 20))
        p.drawLine(QPointF(38, 11), QPointF(66, 7))
        p.drawLine(QPointF(38, 17), QPointF(66, 20))

    def draw_typing_badge(self, p: QPainter):
        if not self.typing_history:
            return
        text = " → ".join(list(self.typing_history)[-6:])
        rect = QRectF(295, 12, 172, 26)
        p.setPen(QPen(QColor("#3B2B23"), 2.0))
        p.setBrush(QColor(255, 255, 255, 232))
        p.drawRoundedRect(rect, 11, 11)
        p.setPen(QColor("#2B2E34"))
        p.setFont(QFont("Microsoft YaHei", 7, QFont.Bold))
        p.drawText(rect, Qt.AlignCenter, f"按键: {text}")

    # ================= 鼠标拖拽 & 右键换肤 =================
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragged = True
            self.drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        elif event.button() == Qt.RightButton:
            self.show_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self.is_dragged and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self.drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.is_dragged = False
            event.accept()

    def show_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu { background: #FFFDF9; border: 1px solid #D8D2C7; border-radius: 8px; padding: 6px; color: #2B2B2B; }
            QMenu::item { padding: 6px 18px; border-radius: 5px; }
            QMenu::item:selected { background: #FFE29A; }
        """)

        skin_menu = menu.addMenu("🎨 切换动物皮肤")
        skin_menu.addAction("1. 橘猫（原图1）").triggered.connect(lambda: self.set_skin(0))
        skin_menu.addAction("2. 边牧（原图2）").triggered.connect(lambda: self.set_skin(1))
        skin_menu.addAction("3. 布偶（原图3）").triggered.connect(lambda: self.set_skin(2))
        skin_menu.addAction("4. 蓝白英短（原图4）").triggered.connect(lambda: self.set_skin(3))

        menu.addSeparator()
        follow_act = menu.addAction("🧲 跟随鼠标移动（开关）")
        follow_act.setCheckable(True)
        follow_act.setChecked(self.follow_mouse)
        follow_act.triggered.connect(lambda: setattr(self, "follow_mouse", not self.follow_mouse))

        size_menu = menu.addMenu("📏 挂件大小")
        size_menu.addAction("小号").triggered.connect(lambda: self.set_size(0.8))
        size_menu.addAction("中号（默认）").triggered.connect(lambda: self.set_size(1.0))
        size_menu.addAction("大号").triggered.connect(lambda: self.set_size(1.3))

        menu.addSeparator()
        menu.addAction("❌ 退出挂件").triggered.connect(QApplication.quit)
        menu.exec(pos)

    def set_skin(self, idx: int):
        self.skin = idx % 4
        self.update()

    def set_size(self, factor: float):
        self.scale_factor = factor
        self.resize(int(self.base_w * factor), int(self.base_h * factor))
        self.update()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = DesktopPet()
    pet.show()
    sys.exit(app.exec())
