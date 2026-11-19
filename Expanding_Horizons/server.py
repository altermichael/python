import csv
from dataclasses import asdict, dataclass
from datetime import datetime
import os
import uuid
from abc import ABC, abstractmethod
from flask import Flask, jsonify, request, send_file


class ValidationError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


class NotFoundError(LookupError):
    pass


@dataclass
class Item:
    id: str
    name: str
    category: str
    quantity: int
    price: float
    location: str
    created_at: str


def validate_item_data(data: dict) -> Item:
    if not isinstance(data, dict):
        raise ValidationError("body", "Очікувався JSON-об'єкт")

    item_id = str(data.get("id") or "").strip()
    if not item_id:
        item_id = str(uuid.uuid4())[:8]

    name = str(data.get("name") or "").strip()
    if not name:
        raise ValidationError("name", "Назва не може бути порожньою")

    category = str(data.get("category") or "").strip()
    if not category:
        raise ValidationError("category", "Категорія не може бути порожньою")

    raw_quantity = data.get("quantity", 0)
    if isinstance(raw_quantity, bool):
        raise ValidationError("quantity", "Кількість має бути цілим числом ≥ 0")
    try:
        quantity = int(raw_quantity)
        if quantity < 0:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValidationError("quantity", "Кількість має бути цілим числом ≥ 0")

    raw_price = data.get("price", 0)
    if isinstance(raw_price, bool):
        raise ValidationError("price", "Ціна має бути числом ≥ 0")
    try:
        price_str = str(raw_price).replace(",", ".")
        price = float(price_str)
        if price < 0:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValidationError("price", "Ціна має бути числом ≥ 0")

    location = str(data.get("location") or "").strip()
    created_at = str(data.get("created_at") or "").strip()
    if not created_at:
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return Item(item_id, name, category, quantity, price, location, created_at)


class ItemRepository(ABC):
    @abstractmethod
    def all(self) -> list[Item]:
        pass

    @abstractmethod
    def get(self, item_id: str) -> Item | None:
        pass

    @abstractmethod
    def add(self, item: Item) -> None:
        pass

    @abstractmethod
    def update(self, item: Item) -> None:
        pass

    @abstractmethod
    def remove(self, item_id: str) -> None:
        pass


class CsvItemRepository(ItemRepository):
    FIELDS = ["id", "name", "category", "quantity", "price", "location", "created_at"]

    def __init__(self, file_path: str = "data/inventory.csv"):
        self._items: dict[str, Item] = {}
        self.file_path = file_path
        folder = os.path.dirname(file_path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        if os.path.exists(file_path):
            self.load_from_file(file_path)
        else:
            self.save_to_file(file_path)

    def all(self) -> list[Item]:
        return list(self._items.values())

    def get(self, item_id: str) -> Item | None:
        return self._items.get(item_id)

    def add(self, item: Item) -> None:
        self._items[item.id] = item
        self.save_to_file(self.file_path)

    def update(self, item: Item) -> None:
        self._items[item.id] = item
        self.save_to_file(self.file_path)

    def remove(self, item_id: str) -> None:
        if item_id in self._items:
            del self._items[item_id]
            self.save_to_file(self.file_path)

    def load_from_file(self, path: str) -> None:
        self._items.clear()
        with open(path, encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                item = validate_item_data(row)
                self._items[item.id] = item

    def save_to_file(self, path: str) -> None:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=self.FIELDS)
            writer.writeheader()
            for item in self.all():
                writer.writerow(asdict(item))


class InventoryService:
    def __init__(self, repo: ItemRepository):
        self._repo = repo

    def get_all(self) -> list[Item]:
        return self._repo.all()

    def get_one(self, item_id: str) -> Item:
        item = self._repo.get(item_id)
        if not item:
            raise NotFoundError(f"Товар '{item_id}' не знайдено")
        return item

    def add_item(self, form_data: dict) -> Item:
        item = validate_item_data(form_data)
        if self._repo.get(item.id):
            raise ValidationError("id", f"Товар з ID '{item.id}' вже існує")
        self._repo.add(item)
        return item

    def update_item(self, form_data: dict) -> Item:
        item = validate_item_data(form_data)
        existing = self._repo.get(item.id)
        if not existing:
            raise NotFoundError(f"Товар '{item.id}' не знайдено для оновлення")
        item.created_at = existing.created_at
        self._repo.update(item)
        return item

    def delete_item(self, item_id: str) -> None:
        if not self._repo.get(item_id):
            raise NotFoundError(f"Товар '{item_id}' не знайдено для видалення")
        self._repo.remove(item_id)


def create_app(repo: ItemRepository, csv_path: str = "data/inventory.csv") -> Flask:
    service = InventoryService(repo)
    app = Flask(__name__)
    app.json.ensure_ascii = False

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        return jsonify({"field": error.field, "error": str(error)}), 400

    @app.errorhandler(NotFoundError)
    def handle_not_found_error(error: NotFoundError):
        return jsonify({"error": str(error)}), 404

    @app.get("/items")
    def list_items():
        return jsonify([asdict(item) for item in service.get_all()]), 200

    @app.get("/items/<item_id>")
    def get_item(item_id: str):
        return jsonify(asdict(service.get_one(item_id))), 200

    @app.post("/items")
    def create_item():
        payload = request.get_json()
        item = service.add_item(payload)
        return jsonify(asdict(item)), 201

    @app.put("/items/<item_id>")
    def update_item(item_id: str):
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValidationError("body", "Очікувався JSON-об'єкт")
        item = service.update_item({**payload, "id": item_id})
        return jsonify(asdict(item)), 200

    @app.delete("/items/<item_id>")
    def delete_item(item_id: str):
        service.delete_item(item_id)
        return "", 204

    @app.get("/items/export")
    def export_csv():
        return send_file(
            csv_path,
            mimetype="text/csv",
            as_attachment=True,
            download_name="inventory.csv",
        )

    return app


if __name__ == "__main__":
    inventory_path = "data/inventory.csv"
    repository = CsvItemRepository(inventory_path)
    flask_app = create_app(repository, csv_path=inventory_path)
    flask_app.run(host="127.0.0.1", port=5001, debug=True)