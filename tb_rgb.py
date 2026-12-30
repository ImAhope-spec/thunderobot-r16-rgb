
#!/usr/bin/env python3

import json
import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


LED = "/sys/kernel/thunderobot/led"

ZONES = {
    "LEFT": 5,
    "CENTER": 4,
    "RIGHT": 3,
    "LOGO": 8,
}

MODE_STATIC = 1
HW_BRIGHTNESS = 15

STATE_DIR = Path.home() / ".config" / "thunderobot-rgb"
STATE_FILE = STATE_DIR / "state.json"


def hsv_color(h, s, v):
    return QColor.fromHsvF(
        h % 1.0,
        max(0.0, min(1.0, s)),
        max(0.0, min(1.0, v)),
    )


class ColorWheel(QWidget):
    changed = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(260, 260)
        self.h = 0.83
        self.s = 1.0
        self.v = 1.0

    def set_hsv(self, h, s, v):
        self.h = h
        self.s = s
        self.v = v
        self.update()

    def wheel_geometry(self):
        center = QPointF(
            self.width() / 2,
            self.height() / 2,
        )

        radius = (
            min(self.width(), self.height()) / 2
            - 12
        )

        return center, radius

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        center, radius = self.wheel_geometry()

        gradient = QConicalGradient(center, 0)

        for i in range(361):
            gradient.setColorAt(
                i / 360,
                QColor.fromHsvF(
                    i / 360,
                    1.0,
                    1.0,
                ),
            )

        p.setPen(Qt.NoPen)
        p.setBrush(gradient)

        p.drawEllipse(
            center,
            radius,
            radius,
        )

        radial = QRadialGradient(
            center,
            radius,
        )

        radial.setColorAt(
            0,
            QColor(255, 255, 255, 255),
        )

        radial.setColorAt(
            1,
            QColor(255, 255, 255, 0),
        )

        p.setBrush(radial)

        p.drawEllipse(
            center,
            radius,
            radius,
        )

        if self.v < 1.0:
            p.setBrush(
                QColor(
                    0,
                    0,
                    0,
                    int(255 * (1.0 - self.v)),
                )
            )

            p.drawEllipse(
                center,
                radius,
                radius,
            )

        angle = self.h * math.tau

        marker = QPointF(
            center.x()
            + self.s * radius * math.cos(angle),
            center.y()
            - self.s * radius * math.sin(angle),
        )

        p.setBrush(Qt.NoBrush)

        p.setPen(
            QPen(
                Qt.black,
                4,
            )
        )

        p.drawEllipse(
            marker,
            8,
            8,
        )

        p.setPen(
            QPen(
                Qt.white,
                2,
            )
        )

        p.drawEllipse(
            marker,
            8,
            8,
        )

    def pick(self, pos):
        center, radius = self.wheel_geometry()

        dx = pos.x() - center.x()
        dy = center.y() - pos.y()

        distance = math.hypot(dx, dy)

        self.s = min(
            distance / radius,
            1.0,
        )

        self.h = (
            math.degrees(
                math.atan2(dy, dx)
            )
            % 360
        ) / 360

        self.update()

        self.changed.emit(
            self.h,
            self.s,
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pick(event.position())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.pick(event.position())


class KeyboardPreview(QWidget):
    selected = Signal(str)

    def __init__(self, colors):
        super().__init__()

        self.colors = colors
        self.selected_zone = "CENTER"

        self.setMinimumSize(
            850,
            470,
        )

    def keyboard_rect(self):
        return QRectF(
            18,
            self.height() * 0.20,
            self.width() - 36,
            self.height() * 0.75,
        )

    def logo_rect(self):
        keyboard = self.keyboard_rect()

        size = 96

        return QRectF(
            keyboard.center().x() - size / 2,
            12,
            size,
            size,
        )

    def make_key(
        self,
        x,
        y,
        width,
        height=27,
    ):
        return QRectF(
            x,
            y,
            width,
            height,
        )

    def zone_for_x(self, x, keyboard):
        main_left = keyboard.x() + 14
        unit = (keyboard.width() - 28) / 20.5

        left_boundary = main_left + unit * 5.0
        right_boundary = main_left + unit * 12.0

        if x < left_boundary:
            return "LEFT"

        if x < right_boundary:
            return "CENTER"

        return "RIGHT"

    def keyboard_keys(self):
        k = self.keyboard_rect()
        keys = []

        usable_width = k.width() - 28
        unit = usable_width / 20.5
        gap = max(2.0, unit * 0.10)

        main_x = k.x() + 14
        top_y = k.y() + 18

        key_h = unit * 0.82
        row_step = unit * 0.93

        def add(name, x, y, width=1.0, height=1.0):
            rect = QRectF(
                x + gap / 2,
                y + gap / 2,
                unit * width - gap,
                key_h * height
                + (key_h - unit) * (height - 1)
                - gap,
            )

            zone = self.zone_for_x(
                rect.center().x(),
                k,
            )

            keys.append(
                (
                    name,
                    zone,
                    rect,
                )
            )

        # ========================================================
        # F ROW
        # ========================================================

        y0 = top_y
        x = main_x

        add("Esc", x, y0)
        x += unit * 1.35

        for i in range(1, 5):
            add(f"F{i}", x, y0)
            x += unit

        x += unit * 0.30

        for i in range(5, 9):
            add(f"F{i}", x, y0)
            x += unit

        x += unit * 0.30

        for i in range(9, 13):
            add(f"F{i}", x, y0)
            x += unit

        # ========================================================
        # NAVIGATION
        # ========================================================

        nav_x = main_x + unit * 15.25

        for name in (
            "Insert",
            "PrtSc",
            "Delete",
            "Home",
            "End",
            "PgUp",
            "PgDn",
        ):
            add(name, nav_x, y0)
            nav_x += unit

        # ========================================================
        # MAIN ROWS
        # ========================================================

        y1 = top_y + row_step
        y2 = y1 + row_step
        y3 = y2 + row_step
        y4 = y3 + row_step
        y5 = y4 + row_step

        # ========================================================
        # NUMBER ROW
        # ========================================================

        x = main_x

        for name, width in [
            ("`", 1.0),
            ("1", 1.0),
            ("2", 1.0),
            ("3", 1.0),
            ("4", 1.0),
            ("5", 1.0),
            ("6", 1.0),
            ("7", 1.0),
            ("8", 1.0),
            ("9", 1.0),
            ("0", 1.0),
            ("-", 1.0),
            ("=", 1.0),
            ("Backspace", 2.25),
        ]:
            add(name, x, y1, width)
            x += unit * width

        # ========================================================
        # QWERTY
        # ========================================================

        x = main_x

        for name, width in [
            ("Tab", 1.5),
            ("Q", 1.0),
            ("W", 1.0),
            ("E", 1.0),
            ("R", 1.0),
            ("T", 1.0),
            ("Y", 1.0),
            ("U", 1.0),
            ("I", 1.0),
            ("O", 1.0),
            ("P", 1.0),
            ("[", 1.0),
            ("]", 1.0),
            ("\\", 1.5),
        ]:
            add(name, x, y2, width)
            x += unit * width

        # ========================================================
        # ASDF
        # ========================================================

        x = main_x

        for name, width in [
            ("Caps", 1.75),
            ("A", 1.0),
            ("S", 1.0),
            ("D", 1.0),
            ("F", 1.0),
            ("G", 1.0),
            ("H", 1.0),
            ("J", 1.0),
            ("K", 1.0),
            ("L", 1.0),
            (";", 1.0),
            ("'", 1.0),
            ("Enter", 2.25),
        ]:
            add(name, x, y3, width)
            x += unit * width

        # ========================================================
        # ZXCV
        # ========================================================

        x = main_x

        for name, width in [
            ("Shift", 2.25),
            ("Z", 1.0),
            ("X", 1.0),
            ("C", 1.0),
            ("V", 1.0),
            ("B", 1.0),
            ("N", 1.0),
            ("M", 1.0),
            (",", 1.0),
            (".", 1.0),
            ("/", 1.0),
            ("Shift", 2.75),
        ]:
            add(name, x, y4, width)
            x += unit * width

        # ========================================================
        # BOTTOM ROW
        # ========================================================

        x = main_x

        for name, width in [
            ("Ctrl", 1.5),
            ("Fn", 1.0),
            ("Win", 1.25),
            ("Alt", 1.25),
            ("Space", 6.25),
            ("Alt", 1.25),
        ]:
            add(name, x, y5, width)
            x += unit * width

        # ========================================================
        # ARROWS
        # ========================================================

        arrow_x = main_x + unit * 12.0

        add("↑", arrow_x + unit, y5)
        add("←", arrow_x, y5 + row_step)
        add("↓", arrow_x + unit, y5 + row_step)
        add("→", arrow_x + unit * 2, y5 + row_step)

        # ========================================================
        # NUMPAD
        # ========================================================

        num_x = main_x + unit * 16.5

        add("Num", num_x, y1)
        add("/", num_x + unit, y1)
        add("*", num_x + unit * 2, y1)
        add("-", num_x + unit * 3, y1)

        add("7", num_x, y2)
        add("8", num_x + unit, y2)
        add("9", num_x + unit * 2, y2)
        add("+", num_x + unit * 3, y2, height=2)

        add("4", num_x, y3)
        add("5", num_x + unit, y3)
        add("6", num_x + unit * 2, y3)

        add("1", num_x, y4)
        add("2", num_x + unit, y4)
        add("3", num_x + unit * 2, y4)
        add("Enter", num_x + unit * 3, y4, height=2)

        add("0", num_x, y5, width=2)
        add(".", num_x + unit * 2, y5)

        return keys

    def paint_logo(self, p, rect, color):
        """
        Thunderobot helmet/T logo.

        Чёрная цельная форма шлема с RGB-контуром:
        - верхняя дуга;
        - прямые нижние щёки;
        - внутренний T;
        - центральная ножка выходит вниз.
        """

        from PySide6.QtGui import QPainterPath

        c = rect.center()

        # Масштаб относительно ширины логотипа.
        sx = rect.width() / 500.0
        sy = rect.height() / 500.0

        def pt(x, y):
            return QPointF(
                rect.left() + x * sx,
                rect.top() + y * sy,
            )

        # --------------------------------------------------------
        # Полный внешний/внутренний силуэт.
        # --------------------------------------------------------

        helmet = QPainterPath()

        helmet.moveTo(pt(250, 58))

        helmet.cubicTo(
            pt(207, 58),
            pt(172, 78),
            pt(151, 107),
        )

        helmet.cubicTo(
            pt(132, 134),
            pt(123, 169),
            pt(124, 211),
        )

        helmet.cubicTo(
            pt(125, 263),
            pt(136, 309),
            pt(158, 344),
        )

        helmet.lineTo(pt(226, 398))
        helmet.lineTo(pt(226, 218))
        helmet.lineTo(pt(148, 207))
        helmet.lineTo(pt(145, 181))

        helmet.cubicTo(
            pt(174, 187),
            pt(201, 191),
            pt(226, 192),
        )

        helmet.lineTo(pt(274, 192))

        helmet.cubicTo(
            pt(299, 191),
            pt(326, 187),
            pt(355, 181),
        )

        helmet.lineTo(pt(352, 207))
        helmet.lineTo(pt(274, 218))
        helmet.lineTo(pt(274, 398))
        helmet.lineTo(pt(342, 344))

        helmet.cubicTo(
            pt(364, 309),
            pt(375, 263),
            pt(376, 211),
        )

        helmet.cubicTo(
            pt(377, 169),
            pt(368, 134),
            pt(349, 107),
        )

        helmet.cubicTo(
            pt(328, 78),
            pt(293, 58),
            pt(250, 58),
        )

        helmet.closeSubpath()

        # --------------------------------------------------------
        # Чёрная внутренняя форма.
        # --------------------------------------------------------

        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#050607"))

        p.drawPath(helmet)

        # --------------------------------------------------------
        # RGB-контур.
        # --------------------------------------------------------

        contour = QPainterPath()

        contour.moveTo(pt(158, 344))
        contour.lineTo(pt(226, 398))
        contour.lineTo(pt(226, 218))
        contour.lineTo(pt(148, 207))
        contour.lineTo(pt(145, 181))

        contour.cubicTo(
            pt(174, 187),
            pt(201, 191),
            pt(226, 192),
        )

        contour.lineTo(pt(274, 192))

        contour.cubicTo(
            pt(299, 191),
            pt(326, 187),
            pt(355, 181),
        )

        contour.lineTo(pt(352, 207))
        contour.lineTo(pt(274, 218))
        contour.lineTo(pt(274, 398))
        contour.lineTo(pt(342, 344))

        contour.cubicTo(
            pt(364, 309),
            pt(375, 263),
            pt(376, 211),
        )

        contour.cubicTo(
            pt(377, 169),
            pt(368, 134),
            pt(349, 107),
        )

        contour.cubicTo(
            pt(328, 78),
            pt(293, 58),
            pt(250, 58),
        )

        contour.cubicTo(
            pt(207, 58),
            pt(172, 78),
            pt(151, 107),
        )

        contour.cubicTo(
            pt(132, 134),
            pt(123, 169),
            pt(124, 211),
        )

        contour.cubicTo(
            pt(125, 263),
            pt(136, 309),
            pt(158, 344),
        )

        # --------------------------------------------------------
        # Мягкое RGB-свечение.
        # --------------------------------------------------------

        glow_pen = QPen(
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                110,
            ),
            max(7.0, rect.width() * 0.045),
            Qt.SolidLine,
            Qt.RoundCap,
            Qt.RoundJoin,
        )

        p.setPen(glow_pen)
        p.setBrush(Qt.NoBrush)

        # Несколько слоёв вместо огромного radial glow,
        # чтобы логотип выглядел именно подсвеченным.
        for width, alpha in (
            (18, 28),
            (12, 45),
        ):
            p.setPen(
                QPen(
                    QColor(
                        color.red(),
                        color.green(),
                        color.blue(),
                        alpha,
                    ),
                    width * sx,
                    Qt.SolidLine,
                    Qt.RoundCap,
                    Qt.RoundJoin,
                )
            )

            p.drawPath(contour)

        # --------------------------------------------------------
        # Основная яркая линия.
        # --------------------------------------------------------

        p.setPen(
            QPen(
                color,
                max(3.0, rect.width() * 0.018),
                Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
        )

        p.drawPath(contour)

        # --------------------------------------------------------
        # Небольшой яркий акцент на горизонтальной перекладине T.
        # --------------------------------------------------------

        p.setPen(
            QPen(
                color.lighter(125),
                max(2.0, rect.width() * 0.012),
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )

        p.drawLine(
            pt(226, 192),
            pt(274, 192),
        )

    def paint_key(
        self,
        p,
        rect,
        color,
        selected,
    ):
        # ---------------------------------------------------------
        # ВНЕШНЕЕ СВЕЧЕНИЕ
        # ---------------------------------------------------------

        glow = QRadialGradient(
            rect.center(),
            max(
                rect.width(),
                rect.height(),
            ) * 1.45,
        )

        glow.setColorAt(
            0.0,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                150,
            ),
        )

        glow.setColorAt(
            0.45,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                55,
            ),
        )

        glow.setColorAt(
            1.0,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                0,
            ),
        )

        p.setPen(Qt.NoPen)
        p.setBrush(glow)

        p.drawRoundedRect(
            rect.adjusted(
                -5,
                -5,
                5,
                5,
            ),
            7,
            7,
        )

        # ---------------------------------------------------------
        # ЧЁРНАЯ КЛАВИША
        # ---------------------------------------------------------

        p.setBrush(
            QColor("#08090b")
        )

        p.setPen(
            QPen(
                QColor("#292d34"),
                1,
            )
        )

        p.drawRoundedRect(
            rect,
            4,
            4,
        )

        # ---------------------------------------------------------
        # СВЕЧЕНИЕ ВНУТРИ
        # ---------------------------------------------------------

        inner = rect.adjusted(
            3,
            3,
            -3,
            -3,
        )

        inner_gradient = QRadialGradient(
            inner.center(),
            max(
                inner.width(),
                inner.height(),
            ) * 0.72,
        )

        inner_gradient.setColorAt(
            0.0,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                85,
            ),
        )

        inner_gradient.setColorAt(
            0.55,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                25,
            ),
        )

        inner_gradient.setColorAt(
            1.0,
            QColor(
                color.red(),
                color.green(),
                color.blue(),
                0,
            ),
        )

        p.setPen(Qt.NoPen)
        p.setBrush(inner_gradient)

        p.drawRoundedRect(
            inner,
            3,
            3,
        )

        # ---------------------------------------------------------
        # НИЖНЯЯ RGB-ГРАНЬ
        # ---------------------------------------------------------

        p.setPen(
            QPen(
                QColor(
                    color.red(),
                    color.green(),
                    color.blue(),
                    90,
                ),
                1,
            )
        )

        p.drawLine(
            QPointF(
                rect.left() + 5,
                rect.bottom() - 1,
            ),
            QPointF(
                rect.right() - 5,
                rect.bottom() - 1,
            ),
        )

        # ---------------------------------------------------------
        # ВЫБРАННАЯ ЗОНА
        # ---------------------------------------------------------

        if selected:
            p.setBrush(Qt.NoBrush)

            p.setPen(
                QPen(
                    color.lighter(150),
                    1.5,
                )
            )

            p.drawRoundedRect(
                rect.adjusted(
                    -2,
                    -2,
                    2,
                    2,
                ),
                5,
                5,
            )

    def paintEvent(self, _):
        p = QPainter(self)

        p.setRenderHint(
            QPainter.Antialiasing
        )

        p.fillRect(
            self.rect(),
            QColor("#0b0d10"),
        )

        keyboard = self.keyboard_rect()

        # ---------------------------------------------------------
        # КОРПУС
        # ---------------------------------------------------------

        p.setPen(
            QPen(
                QColor("#292d34"),
                2,
            )
        )

        p.setBrush(
            QColor("#15181c"),
        )

        p.drawRoundedRect(
            keyboard,
            16,
            16,
        )

        p.setPen(
            QPen(
                QColor("#20242a"),
                1,
            )
        )

        p.drawLine(
            keyboard.left() + 15,
            keyboard.top() + 4,
            keyboard.right() - 15,
            keyboard.top() + 4,
        )

        # ---------------------------------------------------------
        # LOGO
        # ---------------------------------------------------------

        logo = self.logo_rect()

        self.paint_logo(
            p,
            logo,
            self.colors["LOGO"],
        )

        if self.selected_zone == "LOGO":
            p.setBrush(Qt.NoBrush)

            p.setPen(
                QPen(
                    self.colors["LOGO"].lighter(150),
                    2,
                )
            )

            p.drawRoundedRect(
                logo.adjusted(
                    -8,
                    -8,
                    8,
                    8,
                ),
                12,
                12,
            )

        # ---------------------------------------------------------
        # KEYS
        # ---------------------------------------------------------

        for name, zone, rect in self.keyboard_keys():
            color = self.colors[zone]

            self.paint_key(
                p,
                rect,
                color,
                zone == self.selected_zone,
            )

            p.setPen(
                QColor(
                    235,
                    238,
                    242,
                    210,
                )
            )

            if rect.width() >= 28:
                p.drawText(
                    rect,
                    Qt.AlignCenter,
                    name,
                )

        # ---------------------------------------------------------
        # LABELS
        # ---------------------------------------------------------

        y = keyboard.bottom() + 12

        zone_positions = [
            ("LEFT", 0.16),
            ("CENTER", 0.48),
            ("RIGHT", 0.79),
        ]

        for zone, position in zone_positions:
            if zone == self.selected_zone:
                p.setPen(
                    self.colors[zone].lighter(150)
                )
            else:
                p.setPen(
                    QColor("#707782")
                )

            p.drawText(
                int(
                    keyboard.x()
                    + keyboard.width()
                    * position
                ),
                int(y),
                zone,
            )

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return

        pos = event.position()

        # LOGO
        if self.logo_rect().contains(pos):
            self.selected_zone = "LOGO"

            self.selected.emit(
                "LOGO"
            )

            self.update()

            return

        # Реальная клавиша
        for name, zone, rect in self.keyboard_keys():
            if rect.contains(pos):
                self.selected_zone = zone

                self.selected.emit(
                    zone
                )

                self.update()

                return


class Window(QWidget):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(
            "Thunderobot RGB"
        )

        self.resize(
            1120,
            590,
        )

        self.setMinimumSize(
            1050,
            560,
        )

        self.hsv = {
            key: [
                0.83,
                1.0,
                1.0,
            ]
            for key in ZONES
        }

        self.colors = {
            key: hsv_color(
                *self.hsv[key]
            )
            for key in ZONES
        }

        self.load_profile()

        self.preview = KeyboardPreview(
            self.colors
        )

        self.wheel = ColorWheel()

        self.selected_label = QLabel()

        self.selected_label.setAlignment(
            Qt.AlignCenter
        )

        self.brightness_label = QLabel()

        self.brightness_label.setAlignment(
            Qt.AlignCenter
        )

        self.brightness = QSlider(
            Qt.Horizontal
        )

        self.brightness.setRange(
            0,
            100,
        )

        self.brightness.setValue(
            100,
        )

        self.apply_button = QPushButton(
            "APPLY"
        )

        self.apply_button.setMinimumHeight(
            44
        )

        right = QVBoxLayout()

        right.setSpacing(
            12
        )

        right.addWidget(
            self.selected_label
        )

        right.addWidget(
            self.wheel,
            1,
        )

        right.addWidget(
            self.brightness_label
        )

        right.addWidget(
            self.brightness
        )

        right.addSpacing(
            8
        )

        right.addWidget(
            self.apply_button
        )

        layout = QHBoxLayout(
            self
        )

        layout.setContentsMargins(
            18,
            18,
            18,
            18,
        )

        layout.setSpacing(
            24
        )

        layout.addWidget(
            self.preview,
            3,
        )

        layout.addLayout(
            right,
            1,
        )

        self.preview.selected.connect(
            self.select_zone
        )

        self.wheel.changed.connect(
            self.color_changed
        )

        self.brightness.valueChanged.connect(
            self.brightness_changed
        )

        self.apply_button.clicked.connect(
            self.apply
        )

        self.update_controls()

    def load_profile(self):
        if not STATE_FILE.exists():
            return

        try:
            data = json.loads(
                STATE_FILE.read_text()
            )

            saved = data.get("hsv", {})

            for zone in ZONES:
                value = saved.get(zone)

                if (
                    isinstance(value, list)
                    and len(value) == 3
                ):
                    h, s, v = value

                    self.hsv[zone] = [
                        float(h) % 1.0,
                        max(0.0, min(1.0, float(s))),
                        max(0.0, min(1.0, float(v))),
                    ]

            self.colors = {
                zone: hsv_color(
                    *self.hsv[zone]
                )
                for zone in ZONES
            }

        except (
            OSError,
            ValueError,
            TypeError,
            json.JSONDecodeError,
        ):
            # Повреждённый профиль не должен ломать GUI.
            return

    def save_profile(self):
        try:
            STATE_DIR.mkdir(
                parents=True,
                exist_ok=True,
            )

            data = {
                "version": 1,
                "hsv": {
                    zone: [
                        float(self.hsv[zone][0]),
                        float(self.hsv[zone][1]),
                        float(self.hsv[zone][2]),
                    ]
                    for zone in ZONES
                },
                "colors": {
                    zone: self.colors[zone].name()
                    for zone in ZONES
                },
            }

            temporary = STATE_FILE.with_suffix(".tmp")

            temporary.write_text(
                json.dumps(
                    data,
                    indent=2,
                )
            )

            temporary.replace(
                STATE_FILE
            )

        except OSError as e:
            QMessageBox.warning(
                self,
                "Профиль",
                f"Не удалось сохранить профиль:\n{e}",
            )

    def update_controls(self):
        zone = self.preview.selected_zone

        h, s, v = self.hsv[zone]

        self.wheel.set_hsv(
            h,
            s,
            v,
        )

        self.brightness.blockSignals(
            True
        )

        self.brightness.setValue(
            round(v * 100)
        )

        self.brightness.blockSignals(
            False
        )

        self.selected_label.setText(
            f"●  {zone}"
        )

        self.brightness_label.setText(
            f"BRIGHTNESS  {round(v * 100)}%"
        )

    def select_zone(self, zone):
        self.update_controls()

    def color_changed(self, h, s):
        zone = self.preview.selected_zone

        self.hsv[zone][0] = h
        self.hsv[zone][1] = s

        self.update_color(zone)

    def brightness_changed(self, value):
        zone = self.preview.selected_zone

        self.hsv[zone][2] = (
            value / 100.0
        )

        self.update_color(zone)
        self.update_wheel()

    def update_color(self, zone):
        self.colors[zone] = hsv_color(
            *self.hsv[zone]
        )

        self.preview.update()

    def update_wheel(self):
        zone = self.preview.selected_zone

        h, s, v = self.hsv[zone]

        self.wheel.blockSignals(
            True
        )

        self.wheel.set_hsv(
            h,
            s,
            v,
        )

        self.wheel.blockSignals(
            False
        )

        self.brightness_label.setText(
            f"BRIGHTNESS  {round(v * 100)}%"
        )

    def apply(self):
        try:
            for zone_name, zone_id in ZONES.items():
                h, s, v = self.hsv[zone_name]

                color = hsv_color(
                    h,
                    s,
                    v,
                )

                rgb = color.name()[1:]

                commands = (
                    (
                        "zone",
                        zone_id,
                    ),
                    (
                        "mode",
                        MODE_STATIC,
                    ),
                    (
                        "color",
                        rgb,
                    ),
                    (
                        "brightness",
                        HW_BRIGHTNESS,
                    ),
                    (
                        "apply",
                        1,
                    ),
                )

                for name, value in commands:
                    with open(
                        f"{LED}/{name}",
                        "w",
                    ) as f:
                        f.write(
                            str(value)
                        )

            self.save_profile()

        except PermissionError:
            QMessageBox.warning(
                self,
                "Нет прав",
                f"Нет прав на запись в {LED}.",
            )

        except OSError as e:
            QMessageBox.warning(
                self,
                "Ошибка",
                f"{e}\n\n"
                "Загружен ли модуль thunderobot?",
            )


if __name__ == "__main__":
    app = QApplication(sys.argv)

    app.setStyleSheet(
        """
        QWidget {
            background: #0f1115;
            color: #e5e7eb;
            font-family: Sans;
        }

        QLabel {
            color: #aeb4bf;
        }

        QSlider::groove:horizontal {
            height: 5px;
            background: #30343d;
            border-radius: 2px;
        }

        QSlider::handle:horizontal {
            width: 16px;
            margin: -6px 0;
            border-radius: 8px;
            background: #eeeeee;
        }

        QPushButton {
            background: #20242c;
            border: 1px solid #3a404b;
            border-radius: 8px;
            color: #eeeeee;
            font-weight: bold;
            letter-spacing: 2px;
        }

        QPushButton:hover {
            background: #2a3039;
        }

        QPushButton:pressed {
            background: #15181e;
        }
        """
    )

    window = Window()
    window.show()

    sys.exit(app.exec())

