from abc import ABC, abstractmethod

from farma_licenses.domain import License, Spec


# Принцип ISP (Interface Segregation Principle):
# Замість одного широкого інтерфейсу обліку виділено 3 вузькі контракти.

class LicenseReader(ABC):
    """Вузький інтерфейс лише для читання та пошуку ліцензій."""

    @abstractmethod
    def get_by_id(self, license_id: str) -> License | None:
        """Повертає ліцензію за ідентифікатором або None."""

    @abstractmethod
    def list_all(self) -> list[License]:
        """Повертає всі ліцензії."""

    @abstractmethod
    def find(self, spec: Spec) -> list[License]:
        """Повертає ліцензії, що задовольняють специфікацію."""


class LicenseWriter(ABC):
    """Вузький інтерфейс лише для додавання нових ліцензій."""

    @abstractmethod
    def register(self, item: License) -> None:
        """Реєструє нову ліцензію."""


class LicenseReporter(ABC):
    """Вузький інтерфейс лише для формування фінансового звіту."""

    @abstractmethod
    def format_report(self, licenses: list[License]) -> str:
        """Формує текстовий звіт за переданим переліком ліцензій."""