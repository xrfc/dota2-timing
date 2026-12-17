"""Build the offline after-answer review with the same controls as live practice."""

from .decision_report_html import asset, literal, page_bytes
from .decision_wave_audit import verify_report


def render(report):
    verify_report(report)
    script = "\n".join(
        (
            asset("match-wave.js"),
            asset("match-wave-scene.js"),
            asset("match-wave-view.js"),
            "const WaveReport=" + literal(report) + ";",
            asset("wave-report.js"),
        )
    )
    css = asset("wave-report.css") + "\n" + asset("match-wave.css")
    return page_bytes("wave-report.html", script, css)
