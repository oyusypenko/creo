"""doctor: whether PDF copies of the reports can be printed here."""

from __future__ import annotations

from .. import report_print
from ..doctor import Check


def checks(resolved, options: dict) -> list[Check]:
    found = report_print.candidates()
    if found:
        message = f"PDF reports are printed with {found[0]}"
    else:
        message = (f"no Chromium-family browser found ({report_print.BROWSER_ENV} names one): "
                   "`report pdf` keeps an HTML copy to print by hand")
    return [Check("reports.pdf", "info", message)]
