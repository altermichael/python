from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

VAT_RATE: float = 0.20  # Заміна magic number 0.2 на іменовану константу


# --- Рівень 1 (Абстрактні контракти стратегій) -> Рівень 2 (Конкретні реалізації) ---
# Ієрархія строго не перевищує 2 рівнів.

class PricingStrategy(ABC):
    """Абстрактна стратегія розрахунку базової вартості ліцензії (Рівень 1)."""

    @abstractmethod
    def calculate_base(self, seats: int, unit_price: float) -> float:
        """Повертає базову вартість до знижок та податків."""


class PerSeatPricing(PricingStrategy):
    """Оплата за кількість робочих місць (Рівень 2)."""

    def calculate_base(self, seats: int, unit_price: float) -> float:
        return seats * unit_price


class FlatAnnualPricing(PricingStrategy):
    """Фіксована річна вартість незалежно від кількості місць (Рівень 2)."""

    def calculate_base(self, seats: int, unit_price: float) -> float:
        return unit_price


class DiscountPolicy(ABC):
    """Абстрактна політика знижок (Рівень 1)."""

    @abstractmethod
    def apply(self, amount: float, seats: int) -> float:
        """Застосовує знижку до базової суми."""


class NoDiscount(DiscountPolicy):
    """Без знижки (Рівень 2)."""

    def apply(self, amount: float, seats: int) -> float:
        return amount


class BulkSeatDiscount(DiscountPolicy):
    """Оптова знижка при досягненні порогу робочих місць (Рівень 2)."""

    def __init__(self, min_seats: int = 50, discount_rate: float = 0.15) -> None:
        self.min_seats = min_seats
        self.discount_rate = discount_rate

    def apply(self, amount: float, seats: int) -> float:
        if seats >= self.min_seats:
            return amount * (1.0 - self.discount_rate)
        return amount


# --- Композиція замість глибокого наслідування ---

@dataclass(frozen=True)
class License:
    """
    Доменна сутність ліцензії, побудована через композицію:
    замість підкласів на кшталт DiscountedPerSeatLicense містить компоненти pricing та discount.
    """
    license_id: str
    vendor_name: str
    seats: int
    unit_price: float
    pricing: PricingStrategy
    discount: DiscountPolicy = field(default_factory=NoDiscount)

    def __post_init__(self) -> None:
        if not self.license_id.strip():
            raise ValueError("Ідентифікатор ліцензії не може бути порожнім.")
        if self.seats <= 0:
            raise ValueError("Кількість місць має бути більшою за нуль.")
        if self.unit_price < 0:
            raise ValueError("Ціна не може бути від'ємною.")

    def total_price_with_vat(self) -> float:
        """Єдине джерело істини (DRY) для розрахунку фінальної вартості з ПДВ."""
        base = self.pricing.calculate_base(self.seats, self.unit_price)
        discounted = self.discount.apply(base, self.seats)
        return round(discounted * (1.0 + VAT_RATE), 2)


# --- Патерн Specification для гнучкої фільтрації ---

@dataclass(frozen=True)
class Spec:
    predicate: Callable[[License], bool]

    def __call__(self, item: License) -> bool:
        return self.predicate(item)

    def __and__(self, other: "Spec") -> "Spec":
        return Spec(lambda item: self(item) and other(item))

    def __or__(self, other: "Spec") -> "Spec":
        return Spec(lambda item: self(item) or other(item))

    def __invert__(self) -> "Spec":
        return Spec(lambda item: not self(item))


# --- Композиція замість наслідування від list ---

class LicenseCollection:
    """
    Контрольований контейнер ліцензій.
    Тримає dict усередині як приватне поле, не відкриваючи .append() чи .clear().
    """

    def __init__(self, initial: list[License] | None = None) -> None:
        self._items: dict[str, License] = {}
        for item in initial or []:
            self.add(item)

    def add(self, item: License) -> None:
        if item.license_id in self._items:
            raise ValueError(f"Ліцензія '{item.license_id}' вже існує в колекції.")
        self._items[item.license_id] = item

    def filter(self, spec: Spec) -> list[License]:
        return [item for item in self._items.values() if spec(item)]

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[License]:
        return iter(self._items.values())