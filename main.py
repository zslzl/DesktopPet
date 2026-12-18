import sys
import math
import ctypes
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QPainterPath,
    QLinearGradient, QRadialGradient, QCursor, QFont, QIcon, QPixmap
)
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon

# Windows 全局按键状态检测（无需额外依赖）
user32 = ctypes.windll.user32
VK_CODES = list(range(0x30, 0x5A)) + [0x20, 0x0D, 0x08, 0x09, 0xBA, 0xBC, 0xBE, 0xBF]

class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()
        self.skin = 0  # 0:灰白英短 1:橘虎斑 2:黑白边牧 3:灰白布偶
        self.scale_factor = 1.0
        self.follow_mouse = False

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self.base_size = 260
        self.resize(int(self.base_size * self.scale_factor), int(self.base_size * self.scale_factor))
        self.move(200, 200)

        self.t = 0.0
        self.typing_energy = 0.0
        self.mouse_energy = 0.0
        self.is_dragged = False
        self.drag_offset = QPoint()
        self.last_mouse_pos = QCursor.pos()
        self.look_dir = QPointF(0, 0)
        self.walk_offset = 0.0

        # 系统托盘
        self.tray = QSystemTrayIcon(self)
        pix = QPixmap(64, 64)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#8A8D93"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(8, 8, 48, 48)
        p.end()
        self.tray.setIcon(QIcon(pix))
        self.tray.setToolTip("萌宠桌面挂件 - 右键切换皮肤")
        self.tray.show()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(30)  # ~33 FPS

    def update_loop(self):
        self.t += 0.08

        # 检测键盘打字
        typing = False
        for vk in VK_CODES:
            if user32.GetAsyncKeyState(vk) & 0x8000:
                typing = True
                break
        if typing:
            self.typing_energy = min(1.0, self.typing_energy + 0.35)
        else:
            self.typing_energy = max(0.0, self.typing_energy - 0.08)

        # 检测鼠标移动与方向
        cur_pos = QCursor.pos()
        dx = cur_pos.x() - self.last_mouse_pos.x()
        dy = cur_pos.y() - self.last_mouse_pos.y()
        dist = math.hypot(dx, dy)
        if dist > 1.5:
            self.mouse_energy = min(1.0, self.mouse_energy + 0.25)
            # 相对窗口中心计算眼神方向
            center = self.frameGeometry().center()
            vx = cur_pos.x() - center.x()
            vy = cur_pos.y() - center.y()
            length = max(1.0, math.hypot(vx, vy))
            self.look_dir = QPointF(vx / length, vy / length)
        else:
            self.mouse_energy = max(0.0, self.mouse_energy - 0.05)
            self.look_dir = QPointF(
                self.look_dir.x() * 0.9,
                self.look_dir.y() * 0.9
            )
        self.last_mouse_pos = cur_pos

        # 可选跟随鼠标模式
        if self.follow_mouse and not self.is_dragged:
            center = self.frameGeometry().center()
            vx = cur_pos.x() - center.x()
            vy = cur_pos.y() - center.y()
            d = math.hypot(vx, vy)
            if d > 140:
                self.move(
                    self.x() + int(vx / d * 3.2),
                    self.y() + int(vy / d * 3.2)
                )

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        painter.scale(w / 260.0, h / 260.0)

        if self.skin == 0:
            self.draw_british_shorthair(painter)
        elif self.skin == 1:
            self.draw_orange_tabby(painter)
        elif self.skin == 2:
            self.draw_border_collie(painter)
        else:
            self.draw_ragdoll(painter)

    # ================= 1. 灰白英短（黄色绒球项圈） =================
    def draw_british_shorthair(self, p: QPainter):
        breathe = math.sin(self.t * 2.2) * 2.0
        bounce = math.sin(self.t * 18.0) * 5.0 * self.typing_energy
        y_off = -abs(bounce)
        if self.is_dragged:
            y_off -= 8

        p.save()
        p.translate(130, 150 + y_off)

        # 尾巴
        tail_wag = math.sin(self.t * 3.0 + self.typing_energy * 5) * 12
        p.save()
        p.translate(55, 25)
        p.rotate(tail_wag)
        tail_path = QPainterPath()
        tail_path.moveTo(0, 0)
        tail_path.cubicTo(35, -5, 45, 25, 20, 35)
        p.setPen(QPen(QColor("#7D8086"), 16, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail_path)
        p.setPen(QPen(QColor("#9A9DA3"), 10, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail_path)
        p.restore()

        # 身体（灰背白肚圆胖梨形）
        body_rect = QRectF(-62, -25 + breathe * 0.3, 124, 105 - breathe * 0.3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#85888F"))
        p.drawEllipse(body_rect)
        # 白胸白肚
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(-44, -12, 88, 88))

        # 前爪（打字时交替敲击）
        left_paw = math.sin(self.t * 22.0) * 6.0 * self.typing_energy
        right_paw = -math.sin(self.t * 22.0) * 6.0 * self.typing_energy
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(-42, 54 + left_paw, 34, 24))
        p.drawEllipse(QRectF(8, 54 + right_paw, 34, 24))
        # 爪子灰斑
        p.setBrush(QColor("#85888F"))
        p.drawEllipse(QRectF(-40, 60 + left_paw, 16, 12))

        # 项圈 + 黄色绒球
        p.setPen(QPen(QColor("#9EB2C0"), 6))
        p.drawArc(QRectF(-38, -18, 76, 32), 200 * 16, 140 * 16)
        # 黄色绒球
        ball_grad = QRadialGradient(QPointF(-2, 14), 16)
        ball_grad.setColorAt(0, QColor("#FFE066"))
        ball_grad.setColorAt(1, QColor("#F5A623"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(ball_grad))
        p.drawEllipse(QPointF(0, 16), 15, 15)
        p.setBrush(QColor("#FFF2A6"))
        p.drawEllipse(QPointF(-4, 12), 4, 4)

        # 头部
        head_y = -58 + breathe * 0.5
        p.setBrush(QColor("#85888F"))
        p.drawEllipse(QRectF(-56, head_y - 42, 112, 92))
        # 白色八字嘴套/下巴
        p.setBrush(QColor("#FAF9F6"))
        p.drawEllipse(QRectF(-36, head_y + 2, 72, 42))
        # 鼻梁白块
        p.drawEllipse(QRectF(-14, head_y - 4, 28, 26))

        # 耳朵
        p.setBrush(QColor("#7D8086"))
        p.drawPolygon([
            QPointF(-46, head_y - 24), QPointF(-58, head_y - 58), QPointF(-24, head_y - 38)
        ])
        p.drawPolygon([
            QPointF(46, head_y - 24), QPointF(58, head_y - 58), QPointF(24, head_y - 38)
        ])
        # 内耳粉
        p.setBrush(QColor("#D8A5A8"))
        p.drawPolygon([
            QPointF(-45, head_y - 28), QPointF(-52, head_y - 50), QPointF(-30, head_y - 36)
        ])
        p.drawPolygon([
            QPointF(45, head_y - 28), QPointF(52, head_y - 50), QPointF(30, head_y - 36)
        ])

        # 大铜黄眼睛
        blink = (math.sin(self.t * 1.7) > 0.96)
        eye_y = head_y - 8
        for ex in (-22, 22):
            if blink:
                p.setPen(QPen(QColor("#3A3A3A"), 3))
                p.drawLine(QPointF(ex - 12, eye_y), QPointF(ex + 12, eye_y))
            else:
                p.setPen(QPen(QColor("#4A4A4A"), 3))
                p.setBrush(QColor("#F2C138"))
                p.drawEllipse(QPointF(ex, eye_y), 14, 15)
                # 瞳孔随鼠标看
                px = ex + self.look_dir.x() * 4
                py = eye_y + self.look_dir.y() * 4
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#1E1E1E"))
                p.drawEllipse(QPointF(px, py), 7.5, 8.5)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(px - 3, py - 3), 2.5, 2.5)

        # 粉鼻子 & 嘴
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#D98A94"))
        p.drawPolygon([
            QPointF(-6, head_y + 12), QPointF(6, head_y + 12), QPointF(0, head_y + 19)
        ])
        p.setPen(QPen(QColor("#6E5257"), 2))
        p.drawLine(QPointF(0, head_y + 19), QPointF(0, head_y + 25))
        p.drawArc(QRectF(-10, head_y + 21, 10, 8), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0, head_y + 21, 10, 8), 180 * 16, 180 * 16)

        p.restore()

    # ================= 2. 橘色虎斑猫 =================
    def draw_orange_tabby(self, p: QPainter):
        breathe = math.sin(self.t * 2.0) * 2.0
        bounce = math.sin(self.t * 18.0) * 4.5 * self.typing_energy
        y_off = -abs(bounce)

        p.save()
        p.translate(130, 150 + y_off)

        # 尾巴（橘白条纹）
        tail_sway = math.sin(self.t * 2.8) * 15
        p.save()
        p.translate(-50, 25)
        p.rotate(-tail_sway)
        p.setPen(QPen(QColor("#E2AE72"), 15, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(0, 0, -35, 20)
        p.setPen(QPen(QColor("#C98B4B"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(-10, 5, -8, 16)
        p.drawLine(-22, 12, -20, 22)
        p.restore()

        # 身体（浅奶油橘）
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ECC38B"))
        p.drawEllipse(QRectF(-58, -22 + breathe * 0.3, 116, 98))
        # 肚皮浅白
        p.setBrush(QColor("#F7E6CC"))
        p.drawEllipse(QRectF(-38, -4, 76, 74))

        # 虎斑条纹
        p.setPen(QPen(QColor("#CC8E4E"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(-48, -12, 40, 28), 90 * 16, 90 * 16)
        p.drawArc(QRectF(8, -12, 40, 28), 90 * 16, 90 * 16)

        # 前爪
        left_paw = math.sin(self.t * 22.0) * 5.5 * self.typing_energy
        right_paw = -math.sin(self.t * 22.0) * 5.5 * self.typing_energy
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#F5DEC0"))
        p.drawEllipse(QRectF(-38, 52 + left_paw, 30, 22))
        p.drawEllipse(QRectF(8, 52 + right_paw, 30, 22))

        # 头
        head_y = -55 + breathe * 0.5
        p.setBrush(QColor("#ECC38B"))
        p.drawEllipse(QRectF(-52, head_y - 40, 104, 86))
        # 嘴周白毛
        p.setBrush(QColor("#FAF2E4"))
        p.drawEllipse(QRectF(-30, head_y + 4, 60, 36))

        # 耳朵
        p.setBrush(QColor("#E2AE72"))
        p.drawPolygon([QPointF(-42, head_y - 22), QPointF(-52, head_y - 54), QPointF(-20, head_y - 34)])
        p.drawPolygon([QPointF(42, head_y - 22), QPointF(52, head_y - 54), QPointF(20, head_y - 34)])
        p.setBrush(QColor("#F0B6B8"))
        p.drawPolygon([QPointF(-40, head_y - 26), QPointF(-46, head_y - 46), QPointF(-26, head_y - 34)])
        p.drawPolygon([QPointF(40, head_y - 26), QPointF(46, head_y - 46), QPointF(26, head_y - 34)])

        # 额头M纹虎斑
        p.setPen(QPen(QColor("#C98846"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-12, head_y - 30), QPointF(-12, head_y - 16))
        p.drawLine(QPointF(0, head_y - 32), QPointF(0, head_y - 18))
        p.drawLine(QPointF(12, head_y - 30), QPointF(12, head_y - 16))

        # 眼睛
        eye_y = head_y - 6
        blink = (math.sin(self.t * 1.9 + 1.0) > 0.96)
        for ex in (-20, 20):
            if blink:
                p.setPen(QPen(QColor("#4B3520"), 3))
                p.drawLine(QPointF(ex - 11, eye_y), QPointF(ex + 11, eye_y))
            else:
                p.setPen(QPen(QColor("#5C4228"), 2.5))
                p.setBrush(QColor("#D9B36C"))
                p.drawEllipse(QPointF(ex, eye_y), 12, 13)
                px = ex + self.look_dir.x() * 3.5
                py = eye_y + self.look_dir.y() * 3.5
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#1C1A17"))
                p.drawEllipse(QPointF(px, py), 7, 8)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(px - 2.5, py - 2.5), 2.2, 2.2)

        # 鼻子
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E5969B"))
        p.drawPolygon([QPointF(-5, head_y + 13), QPointF(5, head_y + 13), QPointF(0, head_y + 19)])
        p.setPen(QPen(QColor("#7A5B4B"), 2))
        p.drawArc(QRectF(-9, head_y + 20, 9, 7), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0, head_y + 20, 9, 7), 180 * 16, 180 * 16)

        p.restore()

    # ================= 3. 黑白边牧犬（蓝围兜+吐舌） =================
    def draw_border_collie(self, p: QPainter):
        breathe = math.sin(self.t * 2.4) * 2.0
        bounce = math.sin(self.t * 18.0) * 5.0 * self.typing_energy
        y_off = -abs(bounce)

        p.save()
        p.translate(130, 152 + y_off)

        # 蓬松白胸毛身体
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#26282C"))
        p.drawEllipse(QRectF(-58, -20 + breathe * 0.3, 116, 98))
        # 白胸围兜
        p.setBrush(QColor("#F9F9F7"))
        p.drawEllipse(QRectF(-42, -14, 84, 88))

        # 蓝色围兜/三角巾
        p.setBrush(QColor("#2B56B5"))
        bib = QPainterPath()
        bib.moveTo(-34, 8)
        bib.lineTo(34, 8)
        bib.lineTo(12, 64)
        bib.lineTo(-12, 64)
        bib.closeSubpath()
        p.drawPath(bib)

        # 前爪
        left_paw = math.sin(self.t * 22.0) * 5.5 * self.typing_energy
        right_paw = -math.sin(self.t * 22.0) * 5.5 * self.typing_energy
        p.setBrush(QColor("#F9F9F7"))
        p.drawEllipse(QRectF(-40, 54 + left_paw, 32, 22))
        p.drawEllipse(QRectF(8, 54 + right_paw, 32, 22))

        # 头（黑色底）
        head_y = -58 + breathe * 0.5
        p.setBrush(QColor("#26282C"))
        p.drawEllipse(QRectF(-52, head_y - 40, 104, 86))

        # 白色鼻梁中线 + 白嘴套
        p.setBrush(QColor("#F9F9F7"))
        p.drawEllipse(QRectF(-28, head_y + 2, 56, 38))
        stripe = QPainterPath()
        stripe.moveTo(-7, head_y - 40)
        stripe.lineTo(7, head_y - 40)
        stripe.lineTo(5, head_y + 6)
        stripe.lineTo(-5, head_y + 6)
        stripe.closeSubpath()
        p.drawPath(stripe)

        # 半垂耳朵（黑带棕）
        p.setBrush(QColor("#242529"))
        p.drawEllipse(QRectF(-64, head_y - 34, 28, 36))
        p.drawEllipse(QRectF(36, head_y - 34, 28, 36))
        p.setBrush(QColor("#5C3B28"))
        p.drawEllipse(QRectF(-60, head_y - 22, 16, 20))
        p.drawEllipse(QRectF(44, head_y - 22, 16, 20))

        # 琥珀棕眼睛
        eye_y = head_y - 8
        blink = (math.sin(self.t * 2.0) > 0.96)
        for ex in (-20, 20):
            if blink:
                p.setPen(QPen(QColor("#111111"), 3))
                p.drawLine(QPointF(ex - 9, eye_y), QPointF(ex + 9, eye_y))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#6E4220"))
                p.drawEllipse(QPointF(ex, eye_y), 9, 9)
                px = ex + self.look_dir.x() * 3
                py = eye_y + self.look_dir.y() * 3
                p.setBrush(QColor("#150F0A"))
                p.drawEllipse(QPointF(px, py), 5, 5)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(px - 2, py - 2), 2, 2)

        # 黑鼻头
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1A1A1D"))
        p.drawEllipse(QRectF(-9, head_y + 8, 18, 14))

        # 开心吐粉舌头
        tongue_bob = math.sin(self.t * 6.0) * 2.0
        p.setBrush(QColor("#EC8291"))
        p.drawRoundedRect(QRectF(-9, head_y + 18 + tongue_bob * 0.3, 18, 26 + tongue_bob), 9, 9)
        p.setPen(QPen(QColor("#C96372"), 1.5))
        p.drawLine(QPointF(0, head_y + 22), QPointF(0, head_y + 36))

        p.restore()

    # ================= 4. 灰白长毛布偶猫 =================
    def draw_ragdoll(self, p: QPainter):
        breathe = math.sin(self.t * 2.0) * 2.2
        bounce = math.sin(self.t * 18.0) * 4.5 * self.typing_energy
        y_off = -abs(bounce)

        p.save()
        p.translate(130, 150 + y_off)

        # 超大蓬松灰尾巴
        tail_wag = math.sin(self.t * 2.6) * 14
        p.save()
        p.translate(45, 20)
        p.rotate(tail_wag)
        for r, col in [(30, "#9A9DA4"), (24, "#B4B7BE"), (16, "#D0D2D6")]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QRectF(-10, -r * 1.3, r * 2.2, r * 1.8))
        p.restore()

        # 蓬松身体（灰白长毛）
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#9D9FA6"))
        p.drawEllipse(QRectF(-62, -24 + breathe * 0.3, 124, 104))
        # 白色大围脖胸毛
        p.setBrush(QColor("#FCFBF9"))
        p.drawEllipse(QRectF(-52, -20, 104, 80))
        p.drawEllipse(QRectF(-42, 20, 84, 54))

        # 前爪
        left_paw = math.sin(self.t * 22.0) * 5.0 * self.typing_energy
        right_paw = -math.sin(self.t * 22.0) * 5.0 * self.typing_energy
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(-36, 54 + left_paw, 26, 22), 10, 10)
        p.drawRoundedRect(QRectF(10, 54 + right_paw, 26, 22), 10, 10)

        # 头
        head_y = -56 + breathe * 0.5
        p.setBrush(QColor("#FCFBF9"))
        p.drawEllipse(QRectF(-52, head_y - 40, 104, 86))

        # 双色灰面罩 + 倒V白脸
        p.setBrush(QColor("#8B8E96"))
        p.drawEllipse(QRectF(-50, head_y - 34, 42, 38))
        p.drawEllipse(QRectF(8, head_y - 34, 42, 38))
        # 白色倒V鼻梁
        p.setBrush(QColor("#FCFBF9"))
        v_path = QPainterPath()
        v_path.moveTo(0, head_y - 34)
        v_path.lineTo(24, head_y - 8)
        v_path.lineTo(10, head_y + 28)
        v_path.lineTo(-10, head_y + 28)
        v_path.lineTo(-24, head_y - 8)
        v_path.closeSubpath()
        p.drawPath(v_path)

        # 耳朵
        p.setBrush(QColor("#7A7D85"))
        p.drawPolygon([QPointF(-40, head_y - 24), QPointF(-48, head_y - 54), QPointF(-18, head_y - 34)])
        p.drawPolygon([QPointF(40, head_y - 24), QPointF(48, head_y - 54), QPointF(18, head_y - 34)])
        p.setBrush(QColor("#D9B4B9"))
        p.drawPolygon([QPointF(-38, head_y - 28), QPointF(-43, head_y - 46), QPointF(-24, head_y - 34)])
        p.drawPolygon([QPointF(38, head_y - 28), QPointF(43, head_y - 46), QPointF(24, head_y - 34)])

        # 蓝眼睛
        eye_y = head_y - 4
        blink = (math.sin(self.t * 1.8 + 2.0) > 0.96)
        for ex in (-20, 20):
            if blink:
                p.setPen(QPen(QColor("#4A4D55"), 3))
                p.drawLine(QPointF(ex - 10, eye_y), QPointF(ex + 10, eye_y))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#5D92D9"))
                p.drawEllipse(QPointF(ex, eye_y), 11, 12)
                px = ex + self.look_dir.x() * 3.5
                py = eye_y + self.look_dir.y() * 3.5
                p.setBrush(QColor("#162130"))
                p.drawEllipse(QPointF(px, py), 5.5, 6.5)
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QPointF(px - 2, py - 2), 2.2, 2.2)

        # 粉鼻子
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E3A0A8"))
        p.drawPolygon([QPointF(-5, head_y + 13), QPointF(5, head_y + 13), QPointF(0, head_y + 19)])
        p.setPen(QPen(QColor("#7D696C"), 2))
        p.drawArc(QRectF(-9, head_y + 20, 9, 7), 180 * 16, 180 * 16)
        p.drawArc(QRectF(0, head_y + 20, 9, 7), 180 * 16, 180 * 16)

        p.restore()

    # ================= 鼠标交互 & 右键菜单 =================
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
            QMenu { background: #FFFDF9; border: 1px solid #D8D2C7; border-radius: 8px; padding: 6px; color: #333; }
            QMenu::item { padding: 6px 18px; border-radius: 5px; }
            QMenu::item:selected { background: #FFE7A8; }
        """)

        skin_menu = menu.addMenu("🎨 切换皮肤")
        s1 = skin_menu.addAction("1. 灰白英短猫（黄绒球）")
        s2 = skin_menu.addAction("2. 橘色虎斑猫")
        s3 = skin_menu.addAction("3. 黑白边牧犬（蓝围兜）")
        s4 = skin_menu.addAction("4. 灰白长毛布偶猫")

        s1.triggered.connect(lambda: self.set_skin(0))
        s2.triggered.connect(lambda: self.set_skin(1))
        s3.triggered.connect(lambda: self.set_skin(2))
        s4.triggered.connect(lambda: self.set_skin(3))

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

    def set_skin(self, idx):
        self.skin = idx
        self.update()

    def set_size(self, factor):
        self.scale_factor = factor
        self.resize(int(self.base_size * factor), int(self.base_size * factor))
        self.update()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = DesktopPet()
    pet.show()
    sys.exit(app.exec())
