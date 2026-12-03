from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from operator import attrgetter
from pathlib import Path
from typing import Any, Callable, Sequence
import csv


class Condition(Enum):
    NEW = "новий"
    USED = "уживаний"
    BROKEN = "зламаний"


NEW_RATE = 1.0
USED_RATE = 0.7
BROKEN_RATE = 0.2

CONDITION_RATES: dict[Condition, float] = {
    Condition.NEW: NEW_RATE,
    Condition.USED: USED_RATE,
    Condition.BROKEN: BROKEN_RATE,
}


@dataclass(order=True)
class Item:
    sort_index: tuple[str, float] = field(init=False, repr=False)
    name: str
    category: str
    quantity: int
    value: float
    condition: Condition
    location: str
    added_at: datetime = field(default_factory=datetime.now, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.quantity < 0:
            raise ValueError(f"{self.name}: кількість не може бути від'ємною")
        if self.value < 0:
            raise ValueError(f"{self.name}: ціна не може бути від'ємною")
        self.condition = Condition(self.condition)
        self.sort_index = (self.category, self.value)

    def total_value(self) -> float:
        return self.quantity * self.value * CONDITION_RATES[self.condition]

    def __str__(self) -> str:
        return (
            f"[{self.category}] {self.name} ({self.quantity} шт.) - "
            f"{self.value} грн/шт, стан: {self.condition.value}"
        )

    def to_row(self) -> list[str]:
        return [
            self.name,
            self.category,
            str(self.quantity),
            str(self.value),
            self.condition.value,
            self.location,
        ]

    @classmethod
    def from_row(cls, row: Sequence[str]) -> "Item":
        return cls(
            name=row[0],
            category=row[1],
            quantity=int(row[2]),
            value=float(row[3]),
            condition=Condition(row[4]),
            location=row[5],
        )


@dataclass
class Inventory:
    items: list[Item] = field(default_factory=list)

    def add_item(self, item: Item) -> None:
        if any(existing.name == item.name for existing in self.items):
            raise ValueError(f"Предмет '{item.name}' вже існує на складі")
        self.items.append(item)

    def remove_item(self, name: str) -> Item:
        for idx, item in enumerate(self.items):
            if item.name == name:
                return self.items.pop(idx)
        raise KeyError(f"Предмет '{name}' не знайдено на складі")

    def find_by_category(self, category: str) -> list[Item]:
        return [item for item in self.items if item.category == category]

    def total_inventory_value(self) -> float:
        return sum(item.total_value() for item in self.items)

    def filter(self, predicate: Callable[[Item], bool]) -> list[Item]:
        return [item for item in self.items if predicate(item)]

    def sort_items(
        self,
        key: Callable[[Item], Any] | None = None,
        reverse: bool = False,
    ) -> list[Item]:
        return sorted(self.items, key=key, reverse=reverse)

    def export_summary(self) -> dict[str, int]:
        summary: dict[str, int] = {}
        for item in self.items:
            summary[item.category] = summary.get(item.category, 0) + 1
        return summary

    def save_to_csv(self, path: str | Path) -> None:
        with open(path, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, delimiter=";")
            for item in self.items:
                writer.writerow(item.to_row())

    @classmethod
    def load_from_csv(cls, path: str | Path) -> "Inventory":
        inventory = cls()
        with open(path, "r", encoding="utf-8", newline="") as file:
            reader = csv.reader(file, delimiter=";")
            for row in reader:
                if row:
                    inventory.add_item(Item.from_row(row))
        return inventory

    def __len__(self) -> int:
        return len(self.items)

    def __iter__(self):
        return iter(self.items)


def load(path: str | Path) -> Inventory:
    return Inventory.load_from_csv(path)


def zvit(path: str | Path = "barakhlo.csv") -> None:
    inventory = load(path)
    print("Барахла:", len(inventory))
    for item in inventory.sort_items(key=attrgetter("location")):
        print(
            item.location,
            "|",
            item.name,
            "|",
            item.quantity,
            "шт |",
            round(item.total_value(), 2),
        )
    print("Разом:", round(inventory.total_inventory_value(), 2))


if __name__ == "__main__":
    zvit("barakhlo.csv")