from farma_licenses.domain import (
    BulkSeatDiscount,
    FlatAnnualPricing,
    License,
    PerSeatPricing,
    Spec,
)
from farma_licenses.repositories import InMemoryLicenseRepository, TextLicenseReporter
from farma_licenses.service import LicenseAccountingService


def main() -> None:
    repo = InMemoryLicenseRepository()
    reporter = TextLicenseReporter()
    service = LicenseAccountingService(reader=repo, writer=repo, reporter=reporter)

    service.add_license(
        License(
            license_id="LIC-01",
            vendor_name="JetBrains All Products",
            seats=60,
            unit_price=1000.0,
            pricing=PerSeatPricing(),
            discount=BulkSeatDiscount(min_seats=50, discount_rate=0.15),
        )
    )
    service.add_license(
        License(
            license_id="LIC-02",
            vendor_name="AWS Enterprise Support",
            seats=1,
            unit_price=25000.0,
            pricing=FlatAnnualPricing(),
        )
    )

    print(service.build_financial_report())

    enterprise_spec = Spec(lambda lic: lic.seats >= 50)
    print(f"Бюджет корпоративних ліцензій (>=50 місць): {service.calculate_total_budget(enterprise_spec):.2f} UAH")


if __name__ == "__main__":
    main()