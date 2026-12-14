from farma_licenses.domain import License, LicenseCollection, Spec
from farma_licenses.interfaces import LicenseReader, LicenseReporter, LicenseWriter


class InMemoryLicenseRepository(LicenseReader, LicenseWriter):
    """Реалізація сховища в пам'яті (1 рівень наслідування від вузьких ABC)."""

    def __init__(self) -> None:
        self._storage = LicenseCollection()

    def register(self, item: License) -> None:
        self._storage.add(item)

    def get_by_id(self, license_id: str) -> License | None:
        for item in self._storage:
            if item.license_id == license_id:
                return item
        return None

    def list_all(self) -> list[License]:
        return list(self._storage)

    def find(self, spec: Spec) -> list[License]:
        return self._storage.filter(spec)


class TextLicenseReporter(LicenseReporter):
    """Реалізація текстового генератора фінансових звітів (1 рівень наслідування)."""

    def format_report(self, licenses: list[License]) -> str:
        lines: list[str] = []
        total_cost = 0.0

        for item in licenses:
            price = item.total_price_with_vat()
            total_cost += price
            lines.append(f"{item.license_id} | {item.vendor_name}: {price:.2f} UAH")

        lines.append(f"РАЗОМ: {total_cost:.2f} UAH")
        return "\n".join(lines)