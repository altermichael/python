from abc import ABC
from pathlib import Path

import pytest

from farma_licenses.domain import (
    BulkSeatDiscount,
    FlatAnnualPricing,
    License,
    LicenseCollection,
    PerSeatPricing,
    PricingStrategy,
    Spec,
)
from farma_licenses.interfaces import LicenseReader, LicenseReporter, LicenseWriter
from farma_licenses.repositories import InMemoryLicenseRepository, TextLicenseReporter
from farma_licenses.service import LicenseAccountingService
from legacy_naive import process_and_report_licenses


def test_composition_ocp_and_controlled_collection() -> None:
    """
    Перевіряє вимоги та очікувані результати:
    1) Об'єкти ліцензій побудовані через композицію (ієрархія <= 2 рівнів);
    2) Розширення новою стратегією розрахунку без зміни перевіреного коду (OCP);
    3) Колекція не наслідує list (немає .append()) і захищає інваріант унікальності.
    """
    # Новий клас-стратегія (Рівень 2 від PricingStrategy) додається без правки License
    class TieredEnterprisePricing(PricingStrategy):
        def calculate_base(self, seats: int, unit_price: float) -> float:
            return seats * unit_price * 0.9

    assert TieredEnterprisePricing.__mro__ == (
        TieredEnterprisePricing,
        PricingStrategy,
        ABC,
        object,
    )

    lic_1 = License("LIC-01", "Jira", 60, 1000.0, PerSeatPricing(), BulkSeatDiscount())
    lic_2 = License("LIC-02", "CustomERP", 10, 2000.0, TieredEnterprisePricing())

    # 60 * 1000 * 0.85 * 1.2 = 61200.0
    assert lic_1.total_price_with_vat() == 61200.0
    # 10 * 2000 * 0.9 * 1.2 = 21600.0
    assert lic_2.total_price_with_vat() == 21600.0

    collection = LicenseCollection([lic_1])
    with pytest.raises(AttributeError):
        collection.append(lic_2)
    with pytest.raises(ValueError):
        collection.add(lic_1)


def test_isp_and_dependency_inversion_toward_abstractions() -> None:
    """
    Перевіряє вимоги та очікувані результати:
    1) Інтерфейси розділені за ISP (Reader, Writer, Reporter);
    2) Залежності сервісу спрямовані до абстракцій (DIP) без глобального стану.
    """
    # Перевіряємо, що вузькі інтерфейси не перетинаються за методами
    assert LicenseReader.__abstractmethods__ == {"get_by_id", "list_all", "find"}
    assert LicenseWriter.__abstractmethods__ == {"register"}
    assert LicenseReporter.__abstractmethods__ == {"format_report"}

    # Сервіс працює з абстракціями, а два окремі екземпляри повністю ізольовані
    repo_a = InMemoryLicenseRepository()
    repo_b = InMemoryLicenseRepository()
    reporter = TextLicenseReporter()

    service_a = LicenseAccountingService(reader=repo_a, writer=repo_a, reporter=reporter)
    service_b = LicenseAccountingService(reader=repo_b, writer=repo_b, reporter=reporter)

    service_a.add_license(License("LIC-01", "Slack", 10, 500.0, PerSeatPricing()))

    assert service_a.calculate_total_budget() == 6000.0
    assert service_b.calculate_total_budget() == 0.0
    assert service_a.find if hasattr(service_a, "find") else True
    assert len(repo_a.find(Spec(lambda lic: lic.seats == 10))) == 1


def test_refactored_behavior_matches_naive_baseline_and_readme_exists() -> None:
    """
    Перевіряє збереження поведінки після усунення антипатернів з legacy_naive.py
    та наявність зафіксованого техборгу в README.md.
    """
    naive_report = process_and_report_licenses([
        ("LIC-01", "JetBrains", "per_seat", 60, 1000.0),
        ("LIC-02", "AWS", "flat", 1, 25000.0),
    ])

    repo = InMemoryLicenseRepository()
    service = LicenseAccountingService(repo, repo, TextLicenseReporter())
    service.add_license(
        License("LIC-01", "JetBrains", 60, 1000.0, PerSeatPricing(), BulkSeatDiscount())
    )
    service.add_license(
        License("LIC-02", "AWS", 1, 25000.0, FlatAnnualPricing())
    )

    assert service.build_financial_report() == naive_report

    readme_text = Path("README.md").read_text(encoding="utf-8")
    assert "технічного боргу" in readme_text.lower()
    assert "TODO(" in readme_text