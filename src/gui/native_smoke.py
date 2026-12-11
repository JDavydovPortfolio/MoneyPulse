"""Explicit, isolated frozen-app acceptance test using fictional data only."""
import csv
import json
import logging
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def create_source(path):
    image = Image.new("RGB", (1000, 1400), "white")
    draw = ImageDraw.Draw(image)
    font_path = Path("C:/Windows/Fonts/arial.ttf")
    def font(size):
        return ImageFont.truetype(str(font_path), size) if font_path.exists() else ImageFont.load_default(size=size)
    draw.text((65, 65), "MERCHANT APPLICATION", font=font(44), fill="black")
    draw.text((65, 135), "FICTIONAL UI TEST / NOT REAL DATA", font=font(29), fill="black")
    lines = [
        "BUSINESS INFORMATION",
        "Business Name: Example Harbor Coffee LLC",
        "EIN: 99-9999999",
        "Business Type: Coffee Shop",
        "Years in Business: 4",
        "",
        "BUSINESS ADDRESS & CONTACT",
        "Address: 123 Example Avenue",
        "City: New York, NY 10001",
        "Phone: 212-555-0100",
        "Email: finance@example.com",
        "",
        "FUNDING INFORMATION",
        "Requested Funding Amount: $75,000",
        "Annual Revenue: $525,000",
        "Processing Volume: $48,000",
        "",
        "Synthetic fixture for desktop acceptance only.",
    ]
    for i, line in enumerate(lines):
        draw.text((65, 230 + 58*i), line, font=font(28), fill="black")
    image.save(path)
    return "\n".join(lines)


def schedule_native_smoke(app, window, evidence_dir):
    evidence_dir = Path(evidence_dir)
    deadline = time.monotonic() + 35
    fixture = evidence_dir / "synthetic_merchant_application.png"

    def fail(exc):
        logging.exception("Native UI acceptance failed: %s", exc)
        (evidence_dir / "native-smoke.json").write_text(json.dumps({
            "status": "failed", "error": str(exc), "platform": app.platformName()
        }, indent=2), encoding="utf-8")
        app.exit(1)

    def start():
        try:
            require(sys.platform == "win32" and getattr(sys, "frozen", False),
                    "Acceptance must run the frozen Windows executable")
            require(app.platformName() == "windows", "Native Windows Qt platform plugin is not active")
            require(window.isVisible() and window.winId(), "Native application window not created")
            ocr_text = create_source(fixture)
            # This intentionally supplies a synthetic pipeline result to test UI wiring,
            # not the accuracy of OCR or a live model. The deterministic pipeline suite
            # separately exercises real OCR and validation.
            result = {
                "schema_version": "1.0",
                "source_file": fixture.name,
                "processing_status": "completed",
                "validation_status": "passed",
                "review_state": "ready_for_review",
                "review_approved": False,
                "requires_human_review": False,
                "flagged_issues": [],
                "merchant_name": "Example Harbor Coffee LLC",
                "ein_or_ssn": "99-9999999",
                "document_type": "application",
                "requested_amount": "$75000",
                "address": {"street": "123 Example Avenue", "city": "New York", "state": "NY", "zip": "10001"},
                "contact_info": {"phone": "2125550100", "email": "finance@example.com"},
                "business_info": {"business_type": "Coffee Shop", "annual_revenue": "$525000", "processing_volume": "$48000", "years_in_business": "4"},
                "extracted_text": ocr_text,
            }
            window.files_selected([str(fixture)])
            require(window.process_btn.isEnabled(), "File selection failed to enable processing")
            window.processing_completed([result])
            window.set_processing_active(False)
            window.status_bar.showMessage("Synthetic acceptance fixture loaded — no live inference")
            window.status_text.setPlainText("Synthetic UI test\nLive provider checks not run")
            QTimer.singleShot(50, poll_preview)
        except Exception as exc:
            fail(exc)

    def poll_preview():
        try:
            if window.source_viewer.image.isNull():
                require(time.monotonic() < deadline, "Source preview timed out")
                QTimer.singleShot(50, poll_preview)
                return
            require(window.source_viewer.page_label.text() == "1 / 1", "Image page count is incorrect")
            require(window.cards["funding"].value.text() == "$75,000", "Funding card mismatch")
            require(window.cards["revenue"].value.text() == "$525,000", "Revenue card mismatch")
            require(window.cards["volume"].value.text() == "$48,000", "Volume card mismatch")
            require(window.cards["validation"].value.text() == "Passed", "Validation card mismatch")
            require(window.cards["review"].value.text() == "Ready For Review", "Review card mismatch")
            require(window.data_tree.topLevelItemCount() == 5, "Extracted field groups missing")
            require("FICTIONAL" not in window.cards["funding"].value.text(), "Unexpected card content")
            window.source_viewer.actual.click()
            window.source_viewer.plus.click()
            require(window.source_viewer.zoom == 1.25, "Zoom action failed")
            window.source_viewer.fit.click()
            require(window.source_viewer.zoom is None, "Fit action failed")
            require(window.sidebar_export.isEnabled() and window.export_csv_btn.isEnabled(), "Export buttons not enabled")
            # Exercise actual CSV handler while dismissing only the success modal.
            original = QMessageBox.information
            QMessageBox.information = lambda *args, **kwargs: QMessageBox.Ok
            try:
                window.sidebar_export.click()
            finally:
                QMessageBox.information = original
            files = list(window.output_dir.glob("submission_summary_*.csv"))
            require(len(files) == 1, "CSV export did not produce one local file")
            with files[0].open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            require(len(rows) == 1 and rows[0]["merchant_name"] == "Example Harbor Coffee LLC",
                    "CSV export content mismatch")
            window.tab_widget.setCurrentWidget(window.data_tree)
            window.status_bar.showMessage("Synthetic acceptance fixture — local CSV export verified")
            QTimer.singleShot(250, capture)
        except Exception as exc:
            fail(exc)

    def capture():
        try:
            screenshot = window.grab()
            require(not screenshot.isNull() and screenshot.width() >= 1020,
                    "Native window capture is missing or unexpectedly small")
            require(screenshot.save(str(evidence_dir / "native-window.png")), "Could not save native window capture")
            (evidence_dir / "native-smoke.json").write_text(json.dumps({
                "status": "passed",
                "platform": app.platformName(),
                "frozen": bool(getattr(sys, "frozen", False)),
                "fixture": "synthetic UI data (no live inference)",
                "checked": ["native window creation", "source image rendering", "page count",
                            "zoom and fit", "financial cards", "validation and review states",
                            "field hierarchy", "local CSV export"],
                "window_pixels": [screenshot.width(), screenshot.height()],
            }, indent=2), encoding="utf-8")
            app.exit(0)
        except Exception as exc:
            fail(exc)

    QTimer.singleShot(0, start)
