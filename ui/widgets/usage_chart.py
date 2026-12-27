"""Compact 7-day Download/Upload bar chart widget for the Usage Counter dashboard."""

from __future__ import annotations

from typing import Sequence

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QWidget

from core.formatter import SpeedFormatter


class UsageBarChart(QWidget):
    """Draws a clean 7-day grouped bar chart for Download and Upload bytes."""

    def __init__(self, formatter: SpeedFormatter, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._formatter = formatter
        self._days: list[tuple[str, int, int]] = []
        self.setMinimumHeight(170)

    def set_formatter(self, formatter: SpeedFormatter) -> None:
        self._formatter = formatter
        self.update()

    def set_data(self, days: Sequence[tuple[str, int, int]]) -> None:
        """Update chart data with (label, bytes_recv, bytes_sent) tuples."""
        self._days = list(days)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        pad_left = 14
        pad_right = 14
        pad_top = 24
        pad_bottom = 28

        chart_w = max(1, w - pad_left - pad_right)
        chart_h = max(1, h - pad_top - pad_bottom)

        # Subtle baseline and mid-grid lines
        grid_pen = QPen(QColor("#262934"), 1)
        painter.setPen(grid_pen)
        for frac in (0.0, 0.5, 1.0):
            y = int(pad_top + chart_h * frac)
            painter.drawLine(pad_left, y, w - pad_right, y)

        if not self._days:
            painter.setPen(QColor("#64748B"))
            painter.setFont(QFont("Segoe UI", 9))
            painter.drawText(
                QRectF(pad_left, pad_top, chart_w, chart_h),
                Qt.AlignmentFlag.AlignCenter,
                "No usage data yet",
            )
            return

        max_val = max((max(recv, sent) for _, recv, sent in self._days), default=0)
        scale_max = max(max_val, 1)

        # Peak label at top-left
        painter.setPen(QColor("#64748B"))
        painter.setFont(QFont("Segoe UI", 8))
        peak_text = f"Peak: {self._formatter.format_bytes_total(max_val)}" if max_val > 0 else "Peak: 0 B"
        painter.drawText(pad_left, 14, peak_text)

        # Legend at top-right
        painter.setFont(QFont("Segoe UI", 8))
        painter.setBrush(QColor("#00E676"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(w - 150, 6, 8, 8, 2, 2)
        painter.setPen(QColor("#94A3B8"))
        painter.drawText(w - 138, 14, "Download")

        painter.setBrush(QColor("#007AFF"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(w - 72, 6, 8, 8, 2, 2)
        painter.setPen(QColor("#94A3B8"))
        painter.drawText(w - 60, 14, "Upload")

        n = len(self._days)
        group_w = chart_w / n
        bar_w = min(18.0, max(6.0, group_w * 0.24))
        gap = max(3.0, bar_w * 0.25)

        label_font = QFont("Segoe UI", 8)
        for i, (label, recv, sent) in enumerate(self._days):
            cx = pad_left + group_w * (i + 0.5)
            base_y = pad_top + chart_h

            # Download bar
            if recv > 0:
                bh = max(3.0, (recv / scale_max) * (chart_h - 4))
                painter.setBrush(QColor("#00E676"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(
                    QRectF(cx - bar_w - gap / 2, base_y - bh, bar_w, bh),
                    3.0,
                    3.0,
                )

            # Upload bar
            if sent > 0:
                bh = max(3.0, (sent / scale_max) * (chart_h - 4))
                painter.setBrush(QColor("#007AFF"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(
                    QRectF(cx + gap / 2, base_y - bh, bar_w, bh),
                    3.0,
                    3.0,
                )

            # Day label
            painter.setPen(QColor("#94A3B8"))
            painter.setFont(label_font)
            painter.drawText(
                QRectF(cx - group_w / 2, base_y + 4, group_w, 20),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
