from farma_licenses.domain import License, Spec
from farma_licenses.interfaces import LicenseReader, LicenseReporter, LicenseWriter


class LicenseAccountingService:
    """
    Сервіс обліку ліцензій.
    Залежить виключно від вузьких абстракцій (DIP + ISP), які передаються через конструктор.
    """

    def __init__(
        self,
        reader: LicenseReader,
        writer: LicenseWriter,
        reporter: LicenseReporter,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._reporter = reporter

    def add_license(self, item: License) -> None:
        self._writer.register(item)

    def calculate_total_budget(self, spec: Spec | None = None) -> float:
        items = self._reader.find(spec) if spec is not None else self._reader.list_all()
        return round(sum(item.total_price_with_vat() for item in items), 2)

    def build_financial_report(self) -> str:
        return self._reporter.format_report(self._reader.list_all())