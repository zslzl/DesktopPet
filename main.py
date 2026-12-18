import sys
import math
import random
import ctypes
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QPainterPath,
    QLinearGradient, QRadialGradient, QCursor, QFont,
    QIcon, QPixmap, QPolygonF
)
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon

user32 = ctypes.windll.user32
VK_CODES = (
    list(range(0x30, 0x5A)) +
    [0x20, 0x0D, 0x08, 0x09, 0xBA, 0xBC, 0xBE, 0xBF, 0x10, 0x11, 0x12]
)

OUTLINE = QColor("#222327")


def quad_point(tl: QPointF, tr: QPointF, br: QPointF, bl: QPointF, u: float, v: float) -> QPointF:
    tx = tl.x() + (tr.x() - tl.x()) * u
    ty = tl.y() + (tr.y() - tl.y()) * u
    bx = bl.x() + (br.x() - bl.x()) * u
    by = bl.y() + (br.y() - bl.y()) * u
    return QPointF(tx + (bx - tx) * v, ty + (by - ty) * v)


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.skin = 0  # 0:英短 1:橘虎斑 2:边牧 3:布偶
        self.scale_factor = 1.0
        self.follow_mouse = False

        self.base_w = 420
        self.base_h = 300

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(int(self.base_w * self.scale_factor), int(self.base_h * self.scale_factor))

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 30, screen.bottom() - self.height() - 30)

        self.t = 0.0
        self.typing_energy = 0.0
        self.mouse_energy = 0.0
        self.mouse_click_energy = 0.0
        self.is_dragged = False
        self.drag_offset = QPoint()
        self.last_cursor = QCursor.pos()
        self.look_dir = QPointF(0.0, 0.0)
        self.mouse_pad_offset = QPointF(0.0, 0.0)

        # 键盘按键状态
        self.rows = [
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "="],
            ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]"],
            ["A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'"],
            ["Z", "X", "C", "V", "B", "N", "M", ",", ".", "/"],
            ["Ctrl", "Alt", "SPACE", "Alt", "Fn"]
        ]
        self.active_key = (1, 4)
        self.prev_any_key = False
        self.key_press_anim = 0.0

        # 托盘
        self.tray = QSystemTrayIcon(self)
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#80848B"))
        p.setPen(QPen(OUTLINE, 3))
        p.drawEllipse(8, 8, 48, 48)
        p.end()
        self.tray.setIcon(QIcon(pix))
        self.tray.setToolTip("桌面萌宠挂件 - 右键切换4套皮肤")
        self.tray.show()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(16)

    def update_loop(self):
        self.t += 0.06

        # 1. 检测键盘输入
        any_key = False
        for vk in VK_CODES:
            if user32.GetAsyncKeyState(vk) & 0x8000:
                any_key = True
                break
        if any_key:
            self.typing_energy = min(1.0, self.typing_energy + 0.25)
            if not self.prev_any_key or random.random() < 0.22:
                r = random.randint(0, 3)
                c = random.randint(0, len(self.rows[r]) - 1)
                self.active_key = (r, c)
                self.key_press_anim = 1.0
        else:
            self.typing_energy = max(0.0, self.typing_energy - 0.07)
        self.prev_any_key = any_key
        self.key_press_anim = max(0.0, self.key_press_anim - 0.14)

        # 2. 检测鼠标左/右键点击
        l_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        r_down = bool(user32.GetAsyncKeyState(0x02) & 0x8000)
        if l_down or r_down:
            self.mouse_click_energy = min(1.0, self.mouse_click_energy + 0.35)
        else:
            self.mouse_click_energy = max(0.0, self.mouse_click_energy - 0.12)

        # 3. 检测鼠标移动与眼神跟随
        cur = QCursor.pos()
        dx = cur.x() - self.last_cursor.x()
        dy = cur.y() - self.last_cursor.y()
        dist = math.hypot(dx, dy)
        if dist > 1.2:
            self.mouse_energy = min(1.0, self.mouse_energy + 0.22)
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            L = max(1.0, math.hypot(vx, vy))
            self.look_dir = QPointF(vx / L, vy / L)

            # 鼠标在垫子上滑动偏移
            target_x = max(-26.0, min(26.0, dx * 1.8))
            target_y = max(-9.0, min(9.0, dy * 1.4))
            self.mouse_pad_offset.setX(self.mouse_pad_offset.x() * 0.75 + target_x * 0.25)
            self.mouse_pad_offset.setY(self.mouse_pad_offset.y() * 0.75 + target_y * 0.25)
        else:
            self.mouse_energy = max(0.0, self.mouse_energy - 0.05)
            self.look_dir.setX(self.look_dir.x() * 0.9)
            self.look_dir.setY(self.look_dir.y() * 0.9)
            self.mouse_pad_offset.setX(self.mouse_pad_offset.x() * 0.88)
            self.mouse_pad_offset.setY(self.mouse_pad_offset.y() * 0.88)
        self.last_cursor = cur

        if self.follow_mouse and not self.is_dragged:
            center = self.frameGeometry().center()
            vx = cur.x() - center.x()
            vy = cur.y() - center.y()
            d = math.hypot(vx, vy)
            if d > 160:
                self.move(self.x() + int(vx / d * 3.0), self.y() + int(vy / d * 3.0))

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.scale(self.width() / self.base_w, self.height() / self.base_h)

        breathe = math.sin(self.t * 2.0) * 2.0
        bounce = math.sin(self.t * 18.0) * 4.5 * self.typing_energy
        y_off = -abs(bounce)
        if self.is_dragged:
            y_off -= 7

        # ============ 第1层：桌后宠物身体/尾巴/背部 ============
        p.save()
        p.translate(0, y_off)
        self.draw_pet_back(p, breathe)
        p.restore()

        # ============ 第2层：白色桌面 + 黑色桌沿线 ============
        self.draw_desk(p)

        # ============ 第3层：鼠标垫 + 鼠标 + 透视键盘 ============
        self.draw_mousepad_and_mouse(p)
        self.draw_keyboard(p)

        # ============ 第4层：宠物头部/项圈 + 两只伸到桌面的爪子 ============
        p.save()
        p.translate(0, y_off)
        self.draw_pet_front(p, breathe)
        p.restore()

        # 打字时的小动效线条
        if self.typing_energy > 0.35:
            p.setPen(QPen(QColor("#FF9F1C"), 2.5, Qt.SolidLine, Qt.RoundCap))
            kx, ky = 325, 212
            for ang in (-2.4, -1.9, -1.4):
                r1 = 10 + self.typing_energy * 4
                r2 = r1 + 6
                p.drawLine(
                    QPointF(kx + math.cos(ang) * r1, ky + math.sin(ang) * r1),
                    QPointF(kx + math.cos(ang) * r2, ky + math.sin(ang) * r2)
                )

    # ============================================================
    # 桌面、鼠标垫、鼠标、键盘绘制
    # ============================================================
    def draw_desk(self, p: QPainter):
        # 桌面白色主体
        desk_path = QPainterPath()
        desk_path.moveTo(-10, 182)
        desk_path.lineTo(430, 205)
        desk_path.lineTo(430, 310)
        desk_path.lineTo(-10, 310)
        desk_path.closeSubpath()

        grad = QLinearGradient(0, 180, 0, 300)
        grad.setColorAt(0.0, QColor("#FFFFFF"))
        grad.setColorAt(1.0, QColor("#F1F2F5"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(OUTLINE, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(desk_path)

    def draw_mousepad_and_mouse(self, p: QPainter):
        # 鼠标垫（倾斜圆角四边形）
        pad = QPolygonF([
            QPointF(18, 212),
            QPointF(155, 222),
            QPointF(148, 282),
            QPointF(8, 268),
        ])
        p.setPen(QPen(QColor("#484B52"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        pad_grad = QLinearGradient(15, 210, 150, 280)
        pad_grad.setColorAt(0, QColor("#B8BCC3"))
        pad_grad.setColorAt(1, QColor("#969AA2"))
        p.setBrush(QBrush(pad_grad))
        p.drawPolygon(pad)

        # 鼠标位置随鼠标移动偏移
        mx = 80 + self.mouse_pad_offset.x()
        my = 245 + self.mouse_pad_offset.y()
        click_squish = self.mouse_click_energy * 2.5

        # 鼠标阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 38))
        p.drawEllipse(QRectF(mx - 24, my + 10, 52, 16))

        # 鼠标本体
        p.save()
        p.translate(mx, my)
        p.rotate(-10)
        m_grad = QRadialGradient(QPointF(-6, -8), 36)
        m_grad.setColorAt(0, QColor("#FFFFFF"))
        m_grad.setColorAt(0.7, QColor("#F0F2F6"))
        m_grad.setColorAt(1, QColor("#D1D5DD"))
        p.setBrush(QBrush(m_grad))
        p.setPen(QPen(OUTLINE, 2.8))
        p.drawRoundedRect(QRectF(-24, -17 + click_squish * 0.3, 48, 34 - click_squish * 0.5), 17, 17)

        # 鼠标中缝与滚轮
        p.setPen(QPen(QColor("#555963"), 1.8))
        p.drawLine(QPointF(0, -15), QPointF(0, 6))
        p.setBrush(QColor("#7E8490"))
        p.setPen(QPen(OUTLINE, 1.5))
        p.drawRoundedRect(QRectF(-3, -13, 6, 10), 3, 3)

        # 左右键点击反馈高亮
        if self.mouse_click_energy > 0.1:
            p.setBrush(QColor(90, 160, 255, int(90 * self.mouse_click_energy)))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QRectF(-19, -14, 17, 16))
        p.restore()

    def draw_keyboard(self, p: QPainter):
        # 键盘透视四角
        tl = QPointF(168, 218)
        tr = QPointF(406, 234)
        br = QPointF(402, 288)
        bl = QPointF(152, 268)

        # 键盘底部3D厚度
        base_shadow = QPolygonF([bl, br, QPointF(br.x(), br.y() + 6), QPointF(bl.x(), bl.y() + 6)])
        p.setPen(QPen(OUTLINE, 2.2))
        p.setBrush(QColor("#8D929B"))
        p.drawPolygon(base_shadow)

        # 键盘外框
        kb_poly = QPolygonF([tl, tr, br, bl])
        kb_grad = QLinearGradient(tl, br)
        kb_grad.setColorAt(0, QColor("#E4E6EB"))
        kb_grad.setColorAt(1, QColor("#C7CBD3"))
        p.setBrush(QBrush(kb_grad))
        p.setPen(QPen(OUTLINE, 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(kb_poly)

        # 绘制每排键帽
        font = QFont("Arial", 5, QFont.Bold)
        p.setFont(font)

        row_v = [0.08, 0.27, 0.46, 0.65, 0.84]
        for r_idx, row in enumerate(self.rows):
            v1 = row_v[r_idx]
            v2 = v1 + 0.15
            n = len(row)
            margin_u = 0.05 if r_idx < 4 else 0.08
            total_u = 1.0 - margin_u * 2
            gap_u = 0.008

            for c_idx, label in enumerate(row):
                if r_idx == 4 and c_idx == 2:
                    # 空格键加宽
                    u1 = 0.26
                    u2 = 0.74
                else:
                    step = total_u / n
                    u1 = margin_u + c_idx * step + gap_u * 0.5
                    u2 = margin_u + (c_idx + 1) * step - gap_u * 0.5

                pressed = (self.active_key == (r_idx, c_idx) and self.key_press_anim > 0.1)
                press_y = 2.6 if pressed else 0.0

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

                if pressed:
                    p.setBrush(QColor("#FFD166"))
                    p.setPen(QPen(QColor("#9A5B00"), 1.4))
                else:
                    p.setBrush(QColor("#FAFBFD"))
                    p.setPen(QPen(QColor("#4D5159"), 1.3))

                p.drawPolygon(pts)

                # 键帽字母
                if len(label) <= 3:
                    center = quad_point(tl, tr, br, bl, (u1 + u2) * 0.5, (v1 + v2) * 0.52)
                    p.setPen(QColor("#2B2E34"))
                    f_size = 6 if len(label) == 1 else 4
                    p.setFont(QFont("Arial", f_size, QFont.Bold))
                    rect = QRectF(center.x() - 10, center.y() - 5 + press_y, 20, 10)
                    p.drawText(rect, Qt.AlignCenter, label)

    # ============================================================
    # 4套皮肤：桌后身体/尾巴/背部
    # ============================================================
    def draw_pet_back(self, p: QPainter, breathe: float):
        cx, cy = 258, 128
        tail_wag = math.sin(self.t * 2.6) * 14

        if self.skin == 0:
            # 英短：圆胖灰白身体 + 灰尾白尖
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 28))
            p.drawEllipse(QRectF(cx - 68, cy - 25, 150, 115))
            # 尾巴
            p.save()
            p.translate(345, 155)
            p.rotate(tail_wag)
            p.setPen(QPen(OUTLINE, 13, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 32, -12)
            p.setPen(QPen(QColor("#7F838A"), 8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 30, -11)
            p.setPen(QPen(QColor("#FAF9F6"), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(24, -9, 31, -12)
            p.restore()

            # 圆润身体
            body = QLinearGradient(cx, cy - 30, cx, cy + 80)
            body.setColorAt(0, QColor("#8A8E95"))
            body.setColorAt(1, QColor("#767A82"))
            p.setBrush(QBrush(body))
            p.setPen(QPen(OUTLINE, 3.2))
            p.drawEllipse(QRectF(cx - 58, cy - 28 + breathe * 0.25, 132, 112))
            # 白肚皮侧
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FAF9F6"))
            p.drawEllipse(QRectF(cx - 30, cy + 12, 96, 76))

        elif self.skin == 1:
            # 橘虎斑身体 + 条纹尾巴
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 24))
            p.drawEllipse(QRectF(cx - 60, cy - 22, 140, 108))

            p.save()
            p.translate(338, 158)
            p.rotate(tail_wag)
            p.setPen(QPen(OUTLINE, 12, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 36, -14)
            p.setPen(QPen(QColor("#E2AE70"), 7.5, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 34, -13)
            p.setPen(QPen(QColor("#C68642"), 3, Qt.SolidLine, Qt.RoundCap))
            for pos in (10, 20, 28):
                p.drawLine(pos, -pos * 0.38, pos + 2, -pos * 0.38 + 6)
            p.restore()

            body = QLinearGradient(cx, cy - 30, cx, cy + 80)
            body.setColorAt(0, QColor("#F0C994"))
            body.setColorAt(1, QColor("#DDA96A"))
            p.setBrush(QBrush(body))
            p.setPen(QPen(OUTLINE, 3.2))
            p.drawEllipse(QRectF(cx - 54, cy - 24 + breathe * 0.25, 126, 108))
            # 背部虎斑
            p.setPen(QPen(QColor("#C68642"), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(cx + 6, cy - 8, 58, 36), 20 * 16, 110 * 16)
            p.drawArc(QRectF(cx + 10, cy + 14, 54, 34), 20 * 16, 110 * 16)

        elif self.skin == 2:
            # 边牧：黑背白胸蓬松毛 + 蓝围兜
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 24))
            p.drawEllipse(QRectF(cx - 60, cy - 22, 145, 110))

            # 黑白蓬松尾巴
            p.save()
            p.translate(340, 158)
            p.rotate(tail_wag * 0.8)
            p.setPen(QPen(OUTLINE, 14, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 30, -8)
            p.setPen(QPen(QColor("#25272C"), 9, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(0, 0, 28, -8)
            p.setPen(QPen(QColor("#FAF9F7"), 8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(23, -6, 29, -8)
            p.restore()

            p.setBrush(QColor("#27292E"))
            p.setPen(QPen(OUTLINE, 3.2))
            p.drawEllipse(QRectF(cx - 54, cy - 24 + breathe * 0.25, 128, 108))
            # 白胸毛
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FAF9F7"))
            p.drawEllipse(QRectF(cx - 42, cy + 6, 98, 82))
            # 蓝围兜
            bib = QPainterPath()
            bib.moveTo(cx - 24, cy + 28)
            bib.lineTo(cx + 36, cy + 28)
            bib.lineTo(cx + 20, cy + 82)
            bib.lineTo(cx - 8, cy + 82)
            bib.closeSubpath()
            p.setBrush(QColor("#2A55B5"))
            p.setPen(QPen(OUTLINE, 2.5))
            p.drawPath(bib)

        else:
            # 布偶：超大蓬松分层灰白尾巴 + 毛绒身体
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 22))
            p.drawEllipse(QRectF(cx - 62, cy - 24, 150, 112))

            # 巨大羽毛尾
            p.save()
            p.translate(330, 145)
            p.rotate(tail_wag * 0.9)
            for rx, ry, col in [
                (42, 28, "#858891"),
                (36, 22, "#A8ACB4"),
                (28, 16, "#CFD2D8"),
            ]:
                p.setBrush(QColor(col))
                p.setPen(QPen(OUTLINE, 2.4))
                p.drawEllipse(QRectF(-10, -10, rx, ry))
            p.restore()

            body = QLinearGradient(cx, cy - 30, cx, cy + 80)
            body.setColorAt(0, QColor("#9EA1A9"))
            body.setColorAt(1, QColor("#888C95"))
            p.setBrush(QBrush(body))
            p.setPen(QPen(OUTLINE, 3.2))
            p.drawEllipse(QRectF(cx - 56, cy - 26 + breathe * 0.25, 130, 112))
            # 蓬松大白胸毛
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FCFBF9"))
            p.drawEllipse(QRectF(cx - 42, cy - 4, 104, 86))

    # ============================================================
    # 4套皮肤：头部 + 五官 + 项圈 + 搭在鼠标/键盘上的双爪
    # ============================================================
    def draw_pet_front(self, p: QPainter, breathe: float):
        # 桌面上的双爪坐标
        mouse_x = 80 + self.mouse_pad_offset.x()
        mouse_y = 243 + self.mouse_pad_offset.y()

        tap_phase = math.sin(self.t * 20.0)
        right_paw_y = 226 - max(0.0, tap_phase) * 11.0 * self.typing_energy
        right_paw_rot = math.sin(self.t * 10.0) * 8.0 * self.typing_energy

        # 左臂（搭在鼠标上）
        left_arm = QPainterPath()
        left_arm.moveTo(175, 168 + breathe * 0.3)
        left_arm.cubicTo(145, 185, 118, 212, mouse_x - 4, mouse_y - 4)

        # 右臂（伸向键盘）
        right_arm = QPainterPath()
        right_arm.moveTo(292, 168 + breathe * 0.3)
        right_arm.cubicTo(315, 188, 326, 208, 328, right_paw_y + 6)

        if self.skin == 0:
            arm_col = QColor("#FAF9F6")
            arm_outline = 15.0
        elif self.skin == 1:
            arm_col = QColor("#F5DFC1")
            arm_outline = 15.0
        elif self.skin == 2:
            arm_col = QColor("#FAF9F7")
            arm_outline = 15.5
        else:
            arm_col = QColor("#FCFBF9")
            arm_outline = 16.0

        # 画左右手臂粗描边+肉色
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(OUTLINE, arm_outline + 5.2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        p.setPen(QPen(arm_col, arm_outline, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(left_arm)
        p.drawPath(right_arm)

        # 左手爪（搭在鼠标上）
        p.save()
        p.translate(mouse_x - 2, mouse_y - 2)
        p.rotate(-12)
        p.setBrush(arm_col)
        p.setPen(QPen(OUTLINE, 3.0))
        p.drawEllipse(QRectF(-15, -12, 32, 25))
        # 爪缝
        p.setPen(QPen(OUTLINE, 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-4, -2), QPointF(-4, 10))
        p.drawLine(QPointF(4, -2), QPointF(4, 10))
        # 小肉垫
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFA5B4"))
        p.drawEllipse(QRectF(-2, 2, 6, 5))
        p.restore()

        # 右手爪（敲键盘，抬起露粉色肉垫）
        p.save()
        p.translate(328, right_paw_y + 12)
        p.rotate(right_paw_rot)

        p.setBrush(arm_col)
        p.setPen(QPen(OUTLINE, 3.0))
        p.drawEllipse(QRectF(-17, -18, 34, 36))

        # 粉色大肉垫 + 3个小趾垫
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF8FA3"))
        p.drawEllipse(QRectF(-8, -3, 16, 13))
        p.drawEllipse(QRectF(-12, -13, 7, 8))
        p.drawEllipse(QRectF(-3.5, -16, 7, 8))
        p.drawEllipse(QRectF(5, -13, 7, 8))
        p.restore()

        # ============ 宠物头部 ============
        hx = 232
        hy = 128 + breathe * 0.35 - abs(math.sin(self.t * 18.0)) * 2.5 * self.typing_energy

        if self.skin == 0:
            self.draw_head_british(p, hx, hy)
        elif self.skin == 1:
            self.draw_head_orange(p, hx, hy)
        elif self.skin == 2:
            self.draw_head_collie(p, hx, hy)
        else:
            self.draw_head_ragdoll(p, hx, hy)

    # ---------------- 头部 0：灰白英短 ----------------
    def draw_head_british(self, p: QPainter, hx: float, hy: float):
        # 耳朵（立耳）
        p.setBrush(QColor("#80848B"))
        p.setPen(QPen(OUTLINE, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 46, hy - 26), QPointF(hx - 58, hy - 64), QPointF(hx - 20, hy - 44)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 46, hy - 26), QPointF(hx + 58, hy - 64), QPointF(hx + 20, hy - 44)
        ]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E2AEB4"))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 44, hy - 31), QPointF(hx - 51, hy - 54), QPointF(hx - 27, hy - 40)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 44, hy - 31), QPointF(hx + 51, hy - 54), QPointF(hx + 27, hy - 40)
        ]))

        # 圆脸灰底
        grad = QRadialGradient(QPointF(hx - 12, hy - 18), 85)
        grad.setColorAt(0, QColor("#999DA4"))
        grad.setColorAt(1, QColor("#7B7F87"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(OUTLINE, 3.4))
        p.drawEllipse(QRectF(hx - 58, hy - 46, 116, 96))

        # 白色嘴套/脸颊/鼻梁
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(hx - 38, hy - 2, 76, 46))
        p.drawEllipse(QRectF(hx - 13, hy - 10, 26, 28))

        # 项圈 + 黄色针织绒球
        p.setPen(QPen(OUTLINE, 6.5))
        p.drawArc(QRectF(hx - 38, hy + 32, 76, 30), 205 * 16, 130 * 16)
        p.setPen(QPen(QColor("#A2B5C4"), 3.5))
        p.drawArc(QRectF(hx - 38, hy + 32, 76, 30), 205 * 16, 130 * 16)

        # 黄色绒球（带纹理）
        p.setPen(QPen(OUTLINE, 2.8))
        ball_g = QRadialGradient(QPointF(hx - 3, hy + 51), 15)
        ball_g.setColorAt(0, QColor("#FFE57A"))
        ball_g.setColorAt(1, QColor("#F5A623"))
        p.setBrush(QBrush(ball_g))
        p.drawEllipse(QPointF(hx, hy + 53), 14, 14)
        p.setPen(QPen(QColor("#D98200"), 1.5))
        for dx, dy in [(-4, -3), (4, -2), (0, 4), (-5, 4), (5, 4)]:
            p.drawPoint(QPointF(hx + dx, hy + 53 + dy))

        # 铜黄大圆眼
        self.draw_eyes(p, hx, hy - 8, -21, 21, 14.5, 15.5, QColor("#F5C12F"), QColor("#1D1D1F"))

        # 粉鼻子 + w嘴 + 腮红
        self.draw_cheeks_and_mouth(p, hx, hy, QColor("#E08A95"), QColor("#6B4F54"))

    # ---------------- 头部 1：橘色虎斑 ----------------
    def draw_head_orange(self, p: QPainter, hx: float, hy: float):
        # 耳朵
        p.setBrush(QColor("#E5B374"))
        p.setPen(QPen(OUTLINE, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 44, hy - 24), QPointF(hx - 54, hy - 60), QPointF(hx - 18, hy - 42)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 44, hy - 24), QPointF(hx + 54, hy - 60), QPointF(hx + 18, hy - 42)
        ]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F1B6B8"))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 42, hy - 29), QPointF(hx - 47, hy - 50), QPointF(hx - 25, hy - 38)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 42, hy - 29), QPointF(hx + 47, hy - 50), QPointF(hx + 25, hy - 38)
        ]))

        # 脸
        grad = QRadialGradient(QPointF(hx, hy - 15), 80)
        grad.setColorAt(0, QColor("#F2CE9B"))
        grad.setColorAt(1, QColor("#E2AE6E"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(OUTLINE, 3.4))
        p.drawEllipse(QRectF(hx - 54, hy - 44, 108, 92))

        # 白嘴套
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FBF3E6"))
        p.drawEllipse(QRectF(hx - 32, hy + 2, 64, 40))

        # 虎斑额纹 M + 脸颊纹
        p.setPen(QPen(QColor("#C88542"), 4.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(hx - 12, hy - 36), QPointF(hx - 12, hy - 22))
        p.drawLine(QPointF(hx, hy - 38), QPointF(hx, hy - 23))
        p.drawLine(QPointF(hx + 12, hy - 36), QPointF(hx + 12, hy - 22))
        p.drawLine(QPointF(hx - 48, hy - 4), QPointF(hx - 34, hy - 1))
        p.drawLine(QPointF(hx + 48, hy - 4), QPointF(hx + 34, hy - 1))

        # 金棕眼
        self.draw_eyes(p, hx, hy - 7, -20, 20, 13.5, 14.5, QColor("#D6A54F"), QColor("#1B1815"))
        self.draw_cheeks_and_mouth(p, hx, hy, QColor("#E6989E"), QColor("#735444"))

    # ---------------- 头部 2：黑白边牧 ----------------
    def draw_head_collie(self, p: QPainter, hx: float, hy: float):
        # 半垂黑耳+棕斑
        p.setBrush(QColor("#25262B"))
        p.setPen(QPen(OUTLINE, 3.2))
        p.drawEllipse(QRectF(hx - 68, hy - 44, 32, 42))
        p.drawEllipse(QRectF(hx + 36, hy - 44, 32, 42))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#6B412A"))
        p.drawEllipse(QRectF(hx - 62, hy - 26, 18, 22))
        p.drawEllipse(QRectF(hx + 44, hy - 26, 18, 22))

        # 黑头底
        p.setBrush(QColor("#25262B"))
        p.setPen(QPen(OUTLINE, 3.4))
        p.drawEllipse(QRectF(hx - 54, hy - 44, 108, 92))

        # 白嘴套 + 白鼻梁条
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FAF9F7"))
        p.drawEllipse(QRectF(hx - 30, hy + 1, 60, 42))
        stripe = QPainterPath()
        stripe.moveTo(hx - 7, hy - 43)
        stripe.lineTo(hx + 7, hy - 43)
        stripe.lineTo(hx + 5, hy + 4)
        stripe.lineTo(hx - 5, hy + 4)
        stripe.closeSubpath()
        p.drawPath(stripe)

        # 蓝围兜前领口
        p.setBrush(QColor("#2B56B5"))
        p.setPen(QPen(OUTLINE, 2.6))
        p.drawRoundedRect(QRectF(hx - 24, hy + 36, 48, 20), 8, 8)

        # 琥珀棕眼
        self.draw_eyes(p, hx, hy - 8, -20, 20, 11.5, 12.5, QColor("#7A4824"), QColor("#160E08"), vertical=False)

        # 黑鼻头
        p.setPen(QPen(OUTLINE, 2.4))
        p.setBrush(QColor("#1B1B1E"))
        p.drawEllipse(QRectF(hx - 8.5, hy + 8, 17, 13))

        # 开心吐粉舌头
        tongue_bob = math.sin(self.t * 6.0) * 1.5
        p.setBrush(QColor("#EE8594"))
        p.setPen(QPen(OUTLINE, 2.4))
        p.drawRoundedRect(QRectF(hx - 8.5, hy + 17 + tongue_bob * 0.3, 17, 24 + tongue_bob), 8.5, 8.5)
        p.setPen(QPen(QColor("#C45B6C"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(hx, hy + 21), QPointF(hx, hy + 34))

    # ---------------- 头部 3：灰白长毛布偶 ----------------
    def draw_head_ragdoll(self, p: QPainter, hx: float, hy: float):
        # 耳朵（灰褐）
        p.setBrush(QColor("#7C7F88"))
        p.setPen(QPen(OUTLINE, 3.2))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 42, hy - 24), QPointF(hx - 50, hy - 58), QPointF(hx - 18, hy - 40)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 42, hy - 24), QPointF(hx + 50, hy - 58), QPointF(hx + 18, hy - 40)
        ]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E0B6BC"))
        p.drawPolygon(QPolygonF([
            QPointF(hx - 40, hy - 28), QPointF(hx - 45, hy - 50), QPointF(hx - 24, hy - 37)
        ]))
        p.drawPolygon(QPolygonF([
            QPointF(hx + 40, hy - 28), QPointF(hx + 45, hy - 50), QPointF(hx + 24, hy - 37)
        ]))

        # 白脸底
        p.setBrush(QColor("#FCFBF9"))
        p.setPen(QPen(OUTLINE, 3.4))
        p.drawEllipse(QRectF(hx - 54, hy - 44, 108, 92))

        # 灰面罩
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#898D96"))
        p.drawEllipse(QRectF(hx - 50, hy - 36, 42, 38))
        p.drawEllipse(QRectF(hx + 8, hy - 36, 42, 38))

        # 白色倒V鼻梁
        p.setBrush(QColor("#FCFBF9"))
        v_path = QPainterPath()
        v_path.moveTo(hx, hy - 38)
        v_path.lineTo(hx + 23, hy - 8)
        v_path.lineTo(hx + 10, hy + 26)
        v_path.lineTo(hx - 10, hy + 26)
        v_path.lineTo(hx - 23, hy - 8)
        v_path.closeSubpath()
        p.drawPath(v_path)

        # 宝石蓝眼
        self.draw_eyes(p, hx, hy - 8, -20, 20, 12.5, 13.5, QColor("#558ED9"), QColor("#152238"))
        self.draw_cheeks_and_mouth(p, hx, hy, QColor("#E5A1AA"), QColor("#7C686B"))

    # ============================================================
    # 通用五官辅助
    # ============================================================
    def draw_eyes(self, p: QPainter, hx: float, hy: float, ex1: float, ex2: float,
                  rx: float, ry: float, iris_col: QColor, pupil_col: QColor, vertical=True):
        blink = (math.sin(self.t * 1.45) > 0.975)
        for ex in (hx + ex1, hx + ex2):
            if blink:
                p.setPen(QPen(OUTLINE, 3.2, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(ex - rx * 0.8, hy - 4, rx * 1.6, 10), 200 * 16, 140 * 16)
            else:
                # 眼白微底
                p.setPen(QPen(OUTLINE, 2.6))
                p.setBrush(QBrush(iris_col))
                p.drawEllipse(QPointF(ex, hy), rx, ry)
                # 瞳孔看向鼠标
                px = ex + self.look_dir.x() * 4.2
                py = hy + self.look_dir.y() * 4.2
                p.setPen(Qt.NoPen)
                p.setBrush(pupil_col)
                if vertical:
                    p.drawEllipse(QPointF(px, py), rx * 0.48, ry * 0.62)
                else:
                    p.drawEllipse(QPointF(px, py), rx * 0.55, ry * 0.55)
                # 高光
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(px - rx * 0.26, py - ry * 0.28), 3.0, 3.0)
                p.drawEllipse(QPointF(px + rx * 0.22, py + ry * 0.18), 1.5, 1.5)

    def draw_cheeks_and_mouth(self, p: QPainter, hx: float, hy: float,
                              nose_col: QColor, mouth_col: QColor):
        # 腮红
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(247, 165, 175, 85))
        p.drawEllipse(QRectF(hx - 42, hy + 2, 16, 10))
        p.drawEllipse(QRectF(hx + 26, hy + 2, 16, 10))

        # 粉鼻头
        p.setPen(QPen(OUTLINE, 2.0))
        p.setBrush(nose_col)
        p.drawPolygon(QPolygonF([
            QPointF(hx - 6, hy + 10), QPointF(hx + 6, hy + 10), QPointF(hx, hy + 17)
        ]))

        # w猫嘴
        p.setPen(QPen(mouth_col, 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(hx, hy + 17), QPointF(hx, hy + 22))
        p.drawArc(QRectF(hx - 11, hy + 18, 11, 9), 180 * 16, 180 * 16)
        p.drawArc(QRectF(hx, hy + 18, 11, 9), 180 * 16, 180 * 16)

        # 胡须
        p.setPen(QPen(OUTLINE, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(hx - 34, hy + 12), QPointF(hx - 58, hy + 8))
        p.drawLine(QPointF(hx - 34, hy + 18), QPointF(hx - 58, hy + 20))
        p.drawLine(QPointF(hx + 34, hy + 12), QPointF(hx + 58, hy + 8))
        p.drawLine(QPointF(hx + 34, hy + 18), QPointF(hx + 58, hy + 20))

    # ============================================================
    # 拖拽与右键菜单
    # ============================================================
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
        skin_menu.addAction("1. 灰白英短（黄绒球项圈）").triggered.connect(lambda: self.set_skin(0))
        skin_menu.addAction("2. 橘色虎斑猫").triggered.connect(lambda: self.set_skin(1))
        skin_menu.addAction("3. 黑白边牧（蓝围兜吐舌）").triggered.connect(lambda: self.set_skin(2))
        skin_menu.addAction("4. 灰白长毛布偶猫").triggered.connect(lambda: self.set_skin(3))

        menu.addSeparator()
        follow_act = menu.addAction("🧲 跟随鼠标移动（开关）")
        follow_act.setCheckable(True)
        follow_act.setChecked(self.follow_mouse)
        follow_act.triggered.connect(lambda: setattr(self, "follow_mouse", not self.follow_mouse))

        size_menu = menu.addMenu("📏 挂件大小")
        size_menu.addAction("小号").triggered.connect(lambda: self.set_size(0.75))
        size_menu.addAction("中号（默认）").triggered.connect(lambda: self.set_size(1.0))
        size_menu.addAction("大号").triggered.connect(lambda: self.set_size(1.35))

        menu.addSeparator()
        menu.addAction("❌ 退出挂件").triggered.connect(QApplication.quit)
        menu.exec(pos)

    def set_skin(self, idx: int):
        self.skin = idx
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
