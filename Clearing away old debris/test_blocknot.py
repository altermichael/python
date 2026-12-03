from contextlib import redirect_stdout
from pathlib import Path
import io
import pytest

from blocknot import Condition, Inventory, Item, load, zvit
import legacy_blocknot

GOLDEN_PATH = Path("zvit.golden.txt")
DATA_PATH = Path("barakhlo.csv")


def capture_stdout(func, path: Path) -> str:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        func(str(path))
    return buffer.getvalue()


def test_create_and_verify_golden_master() -> None:
    legacy_blocknot.rich.clear()
    legacy_output = capture_stdout(legacy_blocknot.zvit, DATA_PATH)
    if not GOLDEN_PATH.exists():
        GOLDEN_PATH.write_text(legacy_output, encoding="utf-8")

    golden = GOLDEN_PATH.read_text(encoding="utf-8")
    assert legacy_output == golden
    assert capture_stdout(zvit, DATA_PATH) == golden
    assert capture_stdout(zvit, DATA_PATH) == golden


def test_item_formatting_and_validation() -> None:
    item = Item("Гаечний ключ", "інструменти", 3, 15.0, Condition.USED, "гараж")
    assert str(item) == "[інструменти] Гаечний ключ (3 шт.) - 15.0 грн/шт, стан: уживаний"
    assert item.total_value() == pytest.approx(31.5)

    with pytest.raises(ValueError):
        Item("Брак", "інструменти", -1, 10.0, Condition.NEW, "гараж")


def test_inventory_operations_and_new_features(tmp_path: Path) -> None:
    inv = load(DATA_PATH)
    assert len(inv) == 7
    assert inv.total_inventory_value() == pytest.approx(1563.7)

    with pytest.raises(ValueError):
        inv.add_item(Item("Викрутка", "інструменти", 1, 25.0, Condition.NEW, "гараж"))

    sorted_items = inv.sort_items()
    assert [(i.category, i.value) for i in sorted_items] == [
        ("електроніка", 150.0),
        ("електроніка", 1200.0),
        ("металобрухт", 45.5),
        ("металобрухт", 900.0),
        ("інструменти", 15.0),
        ("інструменти", 25.0),
        ("інструменти", 80.0),
    ]

    filtered = inv.filter(lambda i: i.location == "гараж" and i.condition is Condition.NEW)
    assert [i.name for i in filtered] == ["Плоскогубці", "Викрутка"]
    assert inv.export_summary() == {"інструменти": 3, "електроніка": 2, "металобрухт": 2}

    csv_copy = tmp_path / "copy.csv"
    inv.save_to_csv(csv_copy)
    reloaded = Inventory.load_from_csv(csv_copy)
    assert reloaded == inv