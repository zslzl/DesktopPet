import os
import sys
import math
import queue
import ctypes
import threading
from collections import deque
from ctypes import wintypes
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QPainterPath,
    QLinearGradient, QRadialGradient, QCursor, QFont,
    QIcon, QPixmap, QPolygonF, QImage
)
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon

OUTLINE = QColor("#24252A")
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


def resource_path(filename: str) -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


def quad_point(tl: QPointF, tr: QPointF, br: QPointF, bl: QPointF, u: float, v: float) -> QPointF:
    tx = tl.x() + (tr.x() - tl.x()) * u
    ty = tl.y() + (tr.y() - tl.y()) * u
    bx = bl.x() + (br.x() - bl.x()) * u
    by = bl.y() + (br.y() - bl.y()) * u
    return QPointF(tx + (bx - tx) * v, ty + (by - ty) * v)


def remove_white_bg(path: str, size: int = 320) -> QPixmap:
    """自动把白底卡通图抠成透明底，保留角色内部白毛"""
    img = QImage(path)
    if img.isNull():
        return QPixmap()
    img = img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    img = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = img.width(), img.height()
    buf = img.bits()
    total = w * h

    visited = bytearray(total)
    q = deque()

    def is_bg_pixel(idx: int) -> bool:
        p = idx * 4
        r, g, b = buf[p], buf[p + 1], buf[p + 2]
        # 纯白/近白背景
        if r >= 242 and g >= 242 and b >= 242:
            return True
        # 底部浅灰紫地面阴影
        if r >= 195 and g >= 195 and b >= 200 and max(r, g, b) - min(r, g, b) <= 24:
            return True
        return False

    # 四边种子入队
    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not visited[idx] and is_bg_pixel(idx):
                visited[idx] = 1
                q.append(idx)
    for y in range(h):
        for x in (0, w - 1):
            idx = y * w + x
            if not visited[idx] and is_bg_pixel(idx):
                visited[idx] = 1
                q.append(idx)

    while q:
        cur = q.popleft()
        cy, cx = divmod(cur, w)
        buf[cur * 4 + 3] = 0  # alpha = 0

        if cx > 0:
            ni = cur - 1
            if not visited[ni] and is_bg_pixel(ni):
                visited[ni] = 1
                q.append(ni)
        if cx + 1 < w:
            ni = cur + 1
            if not visited[ni] and is_bg_pixel(ni):
                visited[ni] = 1
                q.append(ni)
        if cy > 0:
            ni = cur - w
            if not visited[ni] and is_bg_pixel(ni):
                visited[ni] = 1
                q.append(ni)
        if cy + 1 < h:
            ni = cur + w
            if not visited[ni] and is_bg_pixel(ni):
                visited[ni] = 1
                q.append(ni)

    # 边缘半透明羽化，去掉白边毛刺
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            idx = y * w + x
            if visited[idx]:
                continue
            adj_trans = (
                visited[idx - 1] or visited[idx + 1] or
                visited[idx - w] or visited[idx + w]
            )
            if adj_trans:
                p = idx * 4
                r, g, b = buf[p], buf[p + 1], buf[p + 2]
                lum = (r + g + b) / 3.0
                if lum > 215:
                    buf[p + 3] = int(max(0, (245 - lum) * 6))

    img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    return QPixmap.fromImage(img)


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
    def __init__(self, event_queue: queue.Queue):
        super().__init__(daemon=True)
        self.event_queue = event_queue
        self.hook = None

    def run(self):
        def hook_callback(nCode, wParam, lParam):
            if nCode >= 0 and wParam in (0x0100, 0x0104):  # WM_KEYDOWN / WM_SYSKEYDOWN
                try:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    self.event_queue.put((kb.vkCode, True))
                except Exception:
                    pass
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._cb = HOOKPROC(hook_callback)
        hmod = kernel32.GetModuleHandleW(None)
        self.hook = user32.SetWindowsHookExW(13, self._cb, hmod, 0)

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.skin = 0  # 0:橘猫 1:边牧 2:布偶 3:蓝白
        self.scale_factor = 1.0
        self.follow_mouse = False

        self.base_w = 540
        self.base_h = 340

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(int(self.base_w * self.scale_factor), int(self.base_h * self.scale_factor))

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 25, screen.bottom() - self.height() - 25)

        # 加载4张原图皮肤
        self.skin_names = ["橘猫", "边牧", "布偶", "蓝白"]
        self.skins = []
        fallback_files = ["skin1.png", "skin2.png", "skin3.png", "skin4.png"]
        for idx, fn in enumerate(fallback_files, 1):
            p = resource_path(fn)
            if os.path.exists(p):
                self.skins.append(remove_white_bg(p, 320))
            else:
                # 兼容任意命名png
                self.skins.append(QPixmap())

        # 如果 skin1..4 没找到，自动扫描目录里的 png
        if all(pm.isNull() for pm in self.skins):
            imgs = sorted(
                [f for f in os.listdir(resource_path(".")) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
            )
            for i in range(4):
                if i < len(imgs):
                    self.skins[i] = remove_white_bg(resource_path(imgs[i]), 320)

        # ============ 完整加权 QWERTY 键盘布局 ============
        self.kb_rows = [
            [("ESC", 1.15), ("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1), ("6", 1), ("7", 1), ("8", 1), ("9", 1), ("0", 1), ("-", 1), ("=", 1), ("BKSP", 1.65)],
            [("TAB", 1.45), ("Q", 1), ("W", 1), ("E", 1), ("R", 1), ("T", 1), ("Y", 1), ("U", 1), ("I", 1), ("O", 1), ("P", 1), ("[", 1), ("]", 1), ("\\", 1)],
            [("CAPS", 1.65), ("A", 1), ("S", 1), ("D", 1), ("F", 1), ("G", 1), ("H", 1), ("J", 1), ("K", 1), ("L", 1), (";", 1), ("'", 1), ("ENTER", 1.75)],
            [("SHIFT", 2.1), ("Z", 1), ("X", 1), ("C", 1), ("V", 1), ("B", 1), ("N", 1), ("M", 1), (",", 1), (".", 1), ("/", 1), ("SHIFT", 2.1)],
            [("CTRL", 1.3), ("WIN", 1.05), ("ALT", 1.05), ("SPACE", 4.9), ("ALT", 1.05), ("FN", 1.05), ("CTRL", 1.3)],
        ]

        # VK -> 键名 映射
        self.vk_to_label = {
            0x1B: "ESC", 0x09: "TAB", 0x14: "CAPS", 0x10: "SHIFT", 0xA0: "SHIFT", 0xA1: "SHIFT",
            0x11: "CTRL", 0xA2: "CTRL", 0xA3: "CTRL", 0x12: "ALT", 0xA4: "ALT", 0xA5: "ALT",
            0x5B: "WIN", 0x5C: "WIN", 0x20: "SPACE", 0x08: "BKSP", 0x0D: "ENTER",
            0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/",
            0xC0: "`", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "\\",
        }
        for c in range(0x30, 0x3A):
            self.vk_to_label[c] = chr(c)
        for c in range(0x41, 0x5B):
            self.vk_to_label[c] = chr(c)
        for i, c in enumerate(range(0x60, 0x6A)):
            self.vk_to_label[c] = str(i)

        self.label_to_xy = {}
        for r_idx, row in enumerate(self.kb_rows):
            for c_idx, (lab, _) in enumerate(row):
                if lab not in self.label_to_xy:
                    self.label_to_xy[lab] = (r_idx, c_idx)

        # 按键队列与状态
        self.hook_queue = queue.Queue()
        self.key_queue = deque(maxlen=16)
        self.hook_thread = KeyboardHookThread(self.hook_queue)
        self.hook_thread.start()

        self.pressed_keys = {}
        self.key_order_counter = 0
        self.typing_history = []
        self.active_key = (1, 4)  # 默认在T键附近
        self.key_press_anim = 0.0
        self.typing_energy = 0.0

        # 右爪当前位置（丝滑插值）
        self.paw_kb_x = 355.0
        self.paw_kb_y = 238.0
        self.paw_kb_target_x = 355.0
        self.paw_kb_target_y = 238.0

        # 鼠标与左爪状态
        self.mouse_energy = 0.0
        self.mouse_click_energy = 0.0
        self.is_dragged = False
        self.drag_offset = QPoint()
        self.last_cursor = QCursor.pos()
        self.look_dir = QPointF(0.0, 0.0)

        # 虚拟鼠标在垫子上的位置
        self.vmouse_x = 88.0
        self.vmouse_y = 255.0

        # 托盘
        self.tray = QSystemTrayIcon(self)
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#F3C58B"))
        p.setPen(QPen(OUTLINE, 3))
        p.drawEllipse(8, 8, 48, 48)
        p.end()
        self.tray.setIcon(QIcon(pix))
        self.tray.setToolTip("原图桌面挂件 - 右键切换橘猫/边牧/布偶/蓝白")
        self.tray.show()

        self.t = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(16)

    def keyboard_quad(self):
        return (
            QPointF(182, 224),
            QPointF(532, 244),
            QPointF(525, 304),
            QPointF(164, 282),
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
        self.t += 0.06

        # 1. 处理真实底层键盘事件（严格按顺序）
        while not self.hook_queue.empty():
            vk, is_down = self.hook_queue.get_nowait()
            label = self.vk_to_label.get(vk)
            if label and label in self.label_to_xy:
                rc = self.label_to_xy[label]
                self.active_key = rc
                self.key_press_anim = 1.0
                self.typing_energy = min(1.0, self.typing_energy + 0.35)
                self.key_queue.append((rc, label))
                self.key_order_counter += 1
                self.pressed_keys[rc] = (self.key_order_counter, 1.0)
                # 更新按键顺序历史
                disp = "SPC" if label == "SPACE" else label
                self.typing_history.append(disp)
                if len(self.typing_history) > 8:
                    self.typing_history.pop(0)
                # 右爪目标移到该键帽中心
                c = self.get_key_center(rc[0], rc[1])
                self.paw_kb_target_x = c.x()
                self.paw_kb_target_y = c.y() + 4

        # 衰减按键下压
        self.key_press_anim = max(0.0, self.key_press_anim - 0.11)
        self.typing_energy = max(0.0, self.typing_energy - 0.055)
        for rc in list(self.pressed_keys.keys()):
            order, val = self.pressed_keys[rc]
            val -= 0.085
            if val <= 0:
                del self.pressed_keys[rc]
            else:
                self.pressed_keys[rc] = (order, val)

        # 右爪丝滑追赶目标键帽
        self.paw_kb_x += (self.paw_kb_target_x - self.paw_kb_x) * 0.32
        self.paw_kb_y += (self.paw_kb_target_y - self.paw_kb_y) * 0.32

        # 2. 鼠标移动与点击检测
        l_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        r_down = bool(user32.GetAsyncKeyState(0x02) & 0x8000)
        m_down = bool(user32.GetAsyncKeyState(0x04) & 0x8000)
        if l_down or r_down or m_down:
            self.mouse_click_energy = min(1.0, self.mouse_click_energy + 0.42)
        else:
            self.mouse_click_energy = max(0.0, self.mouse_click_energy - 0.12)

        cur = QCursor.pos()
        dx = cur.x() - self.last_cursor.x()
        dy = cur.y() - self.last_cursor.y()
        dist = math.hypot(dx, dy)
        if dist > 0.8:
            self.mouse_energy = min(1.0, self.mouse_energy + 0.25)
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            L = max(1.0, math.hypot(vx, vy))
            self.look_dir = QPointF(vx / L, vy / L)

            # 虚拟鼠标在垫子内平滑滑动并软回弹
            self.vmouse_x = max(38.0, min(142.0, self.vmouse_x + dx * 0.24))
            self.vmouse_y = max(238.0, min(278.0, self.vmouse_y + dy * 0.18))
        else:
            self.mouse_energy = max(0.0, self.mouse_energy - 0.06)
            # 轻微回中
            self.vmouse_x += (88.0 - self.vmouse_x) * 0.025
            self.vmouse_y += (255.0 - self.vmouse_y) * 0.025
            self.look_dir.setX(self.look_dir.x() * 0.9)
            self.look_dir.setY(self.look_dir.y() * 0.9)
        self.last_cursor = cur

        if self.follow_mouse and not self.is_dragged:
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            d = math.hypot(vx, vy)
            if d > 180:
                self.move(self.x() + int(vx / d * 3.0), self.y() + int(vy / d * 3.0))

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.scale(self.width() / self.base_w, self.height() / self.base_h)

        breathe = math.sin(self.t * 2.2) * 2.2
        bounce = abs(math.sin(self.t * 16.0)) * 5.0 * self.typing_energy
        y_off = -bounce - (6 if self.is_dragged else 0)

        # 1. 桌后原图角色（原封不动使用抠图后的原图）
        self.draw_pet_image(p, breathe, y_off)

        # 2. 白色桌面 + 黑桌沿线
        self.draw_desk(p)

        # 3. 鼠标垫 + 虚拟鼠标 + 完整加权键盘
        self.draw_mousepad_and_mouse(p)
        self.draw_keyboard(p)

        # 4. 两只前爪（左爪控鼠标，右爪按顺序敲键盘）+ 顺序显示条
        self.draw_animated_paws(p, breathe, y_off)
        self.draw_typing_order_badge(p)

    def draw_pet_image(self, p: QPainter, breathe: float, y_off: float):
        pm = self.skins[self.skin] if self.skin < len(self.skins) else None
        if pm and not pm.isNull():
            # 放在桌沿后方居中，头部与项圈/围兜完整展示
            target_w = 248
            target_h = 248 * pm.height() / max(1, pm.width())
            x = 268 - target_w / 2
            y = 20 - target_h + 212 + y_off + breathe * 0.4
            p.drawPixmap(QRectF(x, y, target_w, target_h), pm, QRectF(pm.rect()))
        else:
            # 兜底矢量圆脸
            p.setBrush(QColor("#E8B87D"))
            p.setPen(QPen(OUTLINE, 3))
            p.drawEllipse(QRectF(188, 52 + y_off, 160, 146))

    def draw_desk(self, p: QPainter):
        desk = QPainterPath()
        desk.moveTo(-10, 186)
        desk.lineTo(555, 210)
        desk.lineTo(555, 350)
        desk.lineTo(-10, 350)
        desk.closeSubpath()
        grad = QLinearGradient(0, 185, 0, 330)
        grad.setColorAt(0, QColor("#FFFFFF"))
        grad.setColorAt(1, QColor("#F1F3F6"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(OUTLINE, 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(desk)

    def draw_mousepad_and_mouse(self, p: QPainter):
        # 鼠标垫
        pad = QPolygonF([
            QPointF(14, 224),
            QPointF(166, 236),
            QPointF(158, 298),
            QPointF(6, 282),
        ])
        p.setPen(QPen(QColor("#454850"), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        pad_grad = QLinearGradient(15, 224, 160, 295)
        pad_grad.setColorAt(0, QColor("#C2C6CE"))
        pad_grad.setColorAt(1, QColor("#9CA0A8"))
        p.setBrush(QBrush(pad_grad))
        p.drawPolygon(pad)

        mx, my = self.vmouse_x, self.vmouse_y
        squish = self.mouse_click_energy * 2.6

        # 鼠标阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 36))
        p.drawEllipse(QRectF(mx - 24, my + 10, 52, 16))

        # 鼠标主体
        p.save()
        p.translate(mx, my)
        p.rotate(-10)
        m_grad = QRadialGradient(QPointF(-6, -8), 36)
        m_grad.setColorAt(0, QColor("#FFFFFF"))
        m_grad.setColorAt(0.75, QColor("#F0F2F6"))
        m_grad.setColorAt(1, QColor("#D0D4DC"))
        p.setBrush(QBrush(m_grad))
        p.setPen(QPen(OUTLINE, 2.8))
        p.drawRoundedRect(QRectF(-23, -16 + squish * 0.25, 46, 32 - squish * 0.4), 16, 16)

        # 中缝与滚轮
        p.setPen(QPen(QColor("#555963"), 1.8))
        p.drawLine(QPointF(0, -14), QPointF(0, 6))
        p.setBrush(QColor("#7E8490"))
        p.setPen(QPen(OUTLINE, 1.5))
        p.drawRoundedRect(QRectF(-3, -12, 6, 9), 3, 3)

        # 左右键高亮反馈
        l_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        r_down = bool(user32.GetAsyncKeyState(0x02) & 0x8000)
        if l_down:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(80, 160, 255, 120))
            p.drawEllipse(QRectF(-19, -13, 17, 15))
        if r_down:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 140, 80, 120))
            p.drawEllipse(QRectF(2, -13, 17, 15))
        p.restore()

    def draw_keyboard(self, p: QPainter):
        tl, tr, br, bl = self.keyboard_quad()

        # 键盘3D厚度底边
        base_shadow = QPolygonF([bl, br, QPointF(br.x(), br.y() + 6), QPointF(bl.x(), bl.y() + 6)])
        p.setPen(QPen(OUTLINE, 2.4))
        p.setBrush(QColor("#8A8F98"))
        p.drawPolygon(base_shadow)

        # 键盘底盘
        kb_poly = QPolygonF([tl, tr, br, bl])
        kb_grad = QLinearGradient(tl, br)
        kb_grad.setColorAt(0, QColor("#E7E9EE"))
        kb_grad.setColorAt(1, QColor("#C8CCD4"))
        p.setBrush(QBrush(kb_grad))
        p.setPen(QPen(OUTLINE, 3.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(kb_poly)

        row_v = [0.06, 0.25, 0.44, 0.63, 0.82]
        for r_idx, row in enumerate(self.kb_rows):
            v1 = row_v[r_idx]
            v2 = v1 + 0.16
            total_w = sum(w for _, w in row)
            cur_w = 0.0
            pad = 0.03

            for c_idx, (label, weight) in enumerate(row):
                u1 = pad + (1.0 - 2 * pad) * (cur_w / total_w)
                cur_w += weight
                u2 = pad + (1.0 - 2 * pad) * (cur_w / total_w)
                if c_idx == 0:
                    u1 = pad
                if c_idx == len(row) - 1:
                    u2 = 1.0 - pad

                state = self.pressed_keys.get((r_idx, c_idx))
                is_pressed = state is not None and state[1] > 0.15
                press_y = 3.0 * (state[1] if state else 0.0)

                c_tl = quad_point(tl, tr, br, bl, u1, v1)
                c_tr = quad_point(tl, tr, br, bl, u2, v1)
                c_br = quad_point(tl, tr, br, bl, u2, v2)
                c_bl = quad_point(tl, tr, br, bl, u1, v2)

                pts = QPolygonF([
                    QPointF(c_tl.x(), c_tl.y() + press_y),
                    QPointF(c_tr.x(), c_tr.y() + press_y),
                    QPointF(c_br.x(), c_br.y() + press_y),
                    QPointF(c_bl.x(), c_bl.y() + press_y),
                ])

                if is_pressed:
                    p.setBrush(QColor("#FFD166"))
                    p.setPen(QPen(QColor("#9A5200"), 1.6))
                else:
                    p.setBrush(QColor("#FAFBFD"))
                    p.setPen(QPen(QColor("#4D5159"), 1.25))
                p.drawPolygon(pts)

                # 键帽文字
                center = quad_point(tl, tr, br, bl, (u1 + u2) * 0.5, (v1 + v2) * 0.52)
                if len(label) == 1:
                    p.setPen(QColor("#22252A"))
                    p.setFont(QFont("Arial", 7, QFont.Bold))
                else:
                    p.setPen(QColor("#3C4048"))
                    p.setFont(QFont("Arial", 4, QFont.Bold))
                rect = QRectF(center.x() - 16, center.y() - 6 + press_y, 32, 12)
                p.drawText(rect, Qt.AlignCenter, label)

    def draw_animated_paws(self, p: QPainter, breathe: float, y_off: float):
        # 各皮肤手臂毛色与爪尖配色
        palettes = [
            (QColor("#F3C383"), QColor("#FBF0DD")),  # 0 橘猫
            (QColor("#FAF8F4"), QColor("#FAF8F4")),  # 1 边牧
            (QColor("#928B8D"), QColor("#FCFBF9")),  # 2 布偶
            (QColor("#7F828A"), QColor("#FAF9F6")),  # 3 蓝白
        ]
        arm_col, paw_col = palettes[self.skin % len(palettes)]

        # 左爪跟随虚拟鼠标
        mx = self.vmouse_x
        my = self.vmouse_y - 6 - self.mouse_click_energy * 2.5

        # 右爪跟随键盘当前键帽并随按键下压
        rx = self.paw_kb_x
        ry = self.paw_kb_y - 10 - self.key_press_anim * 4.0

        # 左臂路径（从角色左肩到鼠标）
        left_arm = QPainterPath()
        left_arm.moveTo(172, 178 + breathe * 0.3 + y_off)
        left_arm.cubicTo(138, 192 + y_off, 108, 220, mx - 2, my - 2)

        # 右臂路径（从角色右肩到键盘目标键）
        right_arm = QPainterPath()
        right_arm.moveTo(346, 180 + breathe * 0.3 + y_off)
        right_arm.cubicTo(372, 196 + y_off, rx - 10, ry - 28, rx, ry - 4)

        # 粗描边 + 毛色填充
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(OUTLINE, 21.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        p.setPen(QPen(arm_col, 15.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        # 左爪（按在鼠标上）
        p.save()
        p.translate(mx, my)
        p.rotate(-10)
        p.setBrush(paw_col)
        p.setPen(QPen(OUTLINE, 3.0))
        p.drawEllipse(QRectF(-15, -12, 31, 24))
        p.setPen(QPen(OUTLINE, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-4, -2), QPointF(-4, 9))
        p.drawLine(QPointF(4, -2), QPointF(4, 9))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFA2B2"))
        p.drawEllipse(QRectF(-2.5, 1.5, 5.5, 4.5))
        p.restore()

        # 右爪（悬在对应字母键上敲击，露出粉色肉垫）
        p.save()
        p.translate(rx, ry)
        p.rotate(8 + self.key_press_anim * 6.0)
        p.setBrush(paw_col)
        p.setPen(QPen(OUTLINE, 3.0))
        p.drawEllipse(QRectF(-15, -15, 30, 30))
        # 粉色肉垫
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF8FA3"))
        p.drawEllipse(QRectF(-7, -2, 14, 11))
        p.drawEllipse(QRectF(-10.5, -10.5, 6, 7))
        p.drawEllipse(QRectF(-3, -13, 6, 7))
        p.drawEllipse(QRectF(4.5, -10.5, 6, 7))
        p.restore()

    def draw_typing_order_badge(self, p: QPainter):
        if not self.typing_history:
            return
        text = " → ".join(self.typing_history[-6:])
        rect = QRectF(315, 16, 205, 28)
        p.setPen(QPen(OUTLINE, 2.2))
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawRoundedRect(rect, 12, 12)
        p.setPen(QColor("#2B2E34"))
        p.setFont(QFont("Microsoft YaHei", 8, QFont.Bold))
        p.drawText(rect, Qt.AlignCenter, f"顺序: {text}")

    # ============ 鼠标拖拽 & 右键切换皮肤 ============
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

        skin_menu = menu.addMenu("🎨 切换原图皮肤")
        skin_menu.addAction("1. 橘猫（图1）").triggered.connect(lambda: self.set_skin(0))
        skin_menu.addAction("2. 边牧（图2）").triggered.connect(lambda: self.set_skin(1))
        skin_menu.addAction("3. 布偶（图3）").triggered.connect(lambda: self.set_skin(2))
        skin_menu.addAction("4. 蓝白（图4）").triggered.connect(lambda: self.set_skin(3))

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
