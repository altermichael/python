from abc import ABC, abstractmethod
import csv
from dataclasses import asdict, dataclass
from datetime import datetime
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import uuid
import requests


class ValidationError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


class NotFoundError(LookupError):
    pass


class OfflineError(ConnectionError):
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

    def __init__(self, file_path: str = "cache.csv"):
        self._items: dict[str, Item] = {}
        self.file_path = file_path
        if os.path.exists(file_path):
            self.load_from_file(file_path)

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

    def clear(self) -> None:
        self._items.clear()

    def load_from_file(self, path: str) -> None:
        self.clear()
        with open(path, encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                item = validate_item_data(row)
                self._items[item.id] = item

    def save_to_file(self, path: str) -> None:
        with open(path, "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=self.FIELDS)
            writer.writeheader()
            for item in self.all():
                writer.writerow(asdict(item))


class HttpItemRepository(ItemRepository):
    def __init__(self, base_url: str, timeout: float = 3.0):
        self._url = base_url.rstrip("/") + "/items"
        self._timeout = timeout

    def _check(self, response: requests.Response) -> None:
        if response.status_code == 400:
            body = response.json()
            raise ValidationError(body.get("field", "id"), body.get("error", "Помилка валідації"))
        if response.status_code == 404:
            body = response.json() if response.content else {}
            raise NotFoundError(body.get("error", "Товар не знайдено"))
        response.raise_for_status()

    def all(self) -> list[Item]:
        response = requests.get(self._url, timeout=self._timeout)
        self._check(response)
        return [validate_item_data(raw) for raw in response.json()]

    def get(self, item_id: str) -> Item | None:
        response = requests.get(f"{self._url}/{item_id}", timeout=self._timeout)
        if response.status_code == 404:
            return None
        self._check(response)
        return validate_item_data(response.json())

    def add(self, item: Item) -> None:
        response = requests.post(self._url, json=asdict(item), timeout=self._timeout)
        self._check(response)

    def update(self, item: Item) -> None:
        response = requests.put(f"{self._url}/{item.id}", json=asdict(item), timeout=self._timeout)
        self._check(response)

    def remove(self, item_id: str) -> None:
        response = requests.delete(f"{self._url}/{item_id}", timeout=self._timeout)
        self._check(response)

    def export_csv(self) -> bytes:
        response = requests.get(f"{self._url}/export", timeout=self._timeout)
        self._check(response)
        return response.content


class OfflineRepository(ItemRepository):
    NETWORK_ERRORS = (requests.ConnectionError, requests.Timeout)

    def __init__(self, remote: HttpItemRepository, cache: CsvItemRepository):
        self.remote = remote
        self.cache = cache
        self.pending: list[tuple[str, Item | str]] = []
        self.online = True

    def all(self) -> list[Item]:
        return self.cache.all()

    def get(self, item_id: str) -> Item | None:
        return self.cache.get(item_id)

    def add(self, item: Item) -> None:
        self.cache.add(item)
        self._send("add", item)

    def update(self, item: Item) -> None:
        self.cache.update(item)
        self._send("update", item)

    def remove(self, item_id: str) -> None:
        self.cache.remove(item_id)
        self._send("remove", item_id)

    def _send(self, operation: str, payload: Item | str) -> None:
        if self.online:
            try:
                getattr(self.remote, operation)(payload)
                return
            except self.NETWORK_ERRORS:
                self.online = False
        self.pending.append((operation, payload))

    def sync(self) -> None:
        try:
            while self.pending:
                operation, payload = self.pending[0]
                getattr(self.remote, operation)(payload)
                self.pending.pop(0)
            fresh_items = self.remote.all()
        except self.NETWORK_ERRORS:
            self.online = False
            raise OfflineError("Сервер недоступний, працюємо офлайн")

        self.cache.clear()
        for item in fresh_items:
            self.cache.add(item)
        if not fresh_items:
            self.cache.save_to_file(self.cache.file_path)
        self.online = True


class InventoryService:
    def __init__(self, repo: ItemRepository):
        self._repo = repo

    def get_all(self) -> list[Item]:
        return self._repo.all()

    def search(self, text: str) -> list[Item]:
        query = text.strip().lower()
        if not query:
            return self.get_all()
        return [
            item for item in self._repo.all()
            if query in item.name.lower() or query in item.category.lower()
        ]

    def add_item(self, form_data: dict) -> Item:
        item = validate_item_data(form_data)
        if self._repo.get(item.id):
            raise ValidationError("id", "Товар з таким ID вже існує")
        self._repo.add(item)
        return item

    def update_item(self, form_data: dict) -> Item:
        item = validate_item_data(form_data)
        existing = self._repo.get(item.id)
        if not existing:
            raise ValidationError("id", "Товар не знайдено для оновлення")
        item.created_at = existing.created_at
        self._repo.update(item)
        return item

    def delete_item(self, item_id: str) -> None:
        self._repo.remove(item_id)


class TkinterApp:
    def __init__(self, root: tk.Tk, service: InventoryService, sync_fn, export_fn, repo: OfflineRepository):
        self.root = root
        self.service = service
        self.sync_fn = sync_fn
        self.export_fn = export_fn
        self.repo = repo

        self.root.title("Система обліку товарів")
        self.root.geometry("1000x600")

        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.style.configure("Error.TEntry", fieldbackground="#ffd6d6")

        self.fields = ["id", "name", "category", "quantity", "price", "location"]
        self.form_vars = {field: tk.StringVar() for field in self.fields}
        self.form_vars["created_at"] = tk.StringVar()

        self._build_menu()
        self._build_ui()
        self.on_sync()

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Синхронізувати зараз", command=self.on_sync)
        file_menu.add_command(label="Експорт CSV...", command=self.on_export)
        menubar.add_cascade(label="Файл", menu=file_menu)
        self.root.config(menu=menubar)

    def _build_ui(self):
        self.root.rowconfigure(1, weight=1)
        self.root.columnconfigure(0, weight=1)

        search_frame = ttk.Frame(self.root, padding=10)
        search_frame.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(search_frame, text="Пошук:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *args: self._refresh_table())
        ttk.Entry(search_frame, textvariable=self.search_var, width=40).pack(side="left", padx=10)

        cols = ("id", "name", "category", "quantity", "price", "location")
        self.tree = ttk.Treeview(self.root, columns=cols, show="headings", selectmode="browse")
        for col in cols:
            self.tree.heading(col, text=col.capitalize(), command=lambda c=col: self._sort_table(c))
            self.tree.column(col, width=100)
        self.tree.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=10)

        form_frame = ttk.Frame(self.root, padding=10)
        form_frame.grid(row=1, column=2, sticky="n")

        self.entries = {}
        for idx, field in enumerate(self.fields):
            ttk.Label(form_frame, text=field.capitalize()).grid(row=idx, column=0, sticky="w", pady=5)
            entry = ttk.Entry(form_frame, textvariable=self.form_vars[field])
            entry.grid(row=idx, column=1, sticky="ew", pady=5, padx=5)
            self.entries[field] = entry

        btn_frame = ttk.Frame(form_frame)
        btn_frame.grid(row=len(self.fields), column=0, columnspan=2, pady=15)
        ttk.Button(btn_frame, text="Додати", command=self.on_add).grid(row=0, column=0, padx=2, pady=2)
        ttk.Button(btn_frame, text="Оновити", command=self.on_update).grid(row=0, column=1, padx=2, pady=2)
        ttk.Button(btn_frame, text="Видалити", command=self.on_delete).grid(row=1, column=0, padx=2, pady=2)
        ttk.Button(btn_frame, text="Очистити", command=self.on_clear).grid(row=1, column=1, padx=2, pady=2)

        self.status_var = tk.StringVar(value="Готово")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w", padding=(8, 4))
        status_bar.grid(row=2, column=0, columnspan=3, sticky="ew")

    def _reset_styles(self):
        for entry in self.entries.values():
            entry.configure(style="TEntry")

    def _get_form_data(self) -> dict:
        return {field: var.get() for field, var in self.form_vars.items()}

    def _refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        items = self.service.search(self.search_var.get())
        for item in items:
            self.tree.insert("", "end", iid=item.id, values=(
                item.id, item.name, item.category, item.quantity, item.price, item.location
            ))

    def _sort_table(self, col: str, reverse: bool = False):
        rows = [(self.tree.set(iid, col), iid) for iid in self.tree.get_children()]
        if col in ("quantity", "price"):
            rows.sort(key=lambda r: float(r[0]), reverse=reverse)
        else:
            rows.sort(key=lambda r: r[0].lower(), reverse=reverse)

        for pos, (_, iid) in enumerate(rows):
            self.tree.move(iid, "", pos)
        self.tree.heading(col, command=lambda: self._sort_table(col, not reverse))

    def _format_status(self, message: str) -> str:
        if not self.repo.online:
            return f"{message} [ОФЛАЙН • у черзі змін: {len(self.repo.pending)}]"
        return f"{message} [Онлайн]"

    def on_select(self, event):
        self._reset_styles()
        selected = self.tree.selection()
        if not selected:
            return
        item_id = selected[0]
        item = self.repo.get(item_id)
        if item:
            self.form_vars["id"].set(item.id)
            self.form_vars["name"].set(item.name)
            self.form_vars["category"].set(item.category)
            self.form_vars["quantity"].set(str(item.quantity))
            self.form_vars["price"].set(str(item.price))
            self.form_vars["location"].set(item.location)
            self.form_vars["created_at"].set(item.created_at)

    def on_add(self):
        self._reset_styles()
        try:
            item = self.service.add_item(self._get_form_data())
            self._refresh_table()
            self.on_clear()
            self.status_var.set(self._format_status(f"Додано товар: {item.name}"))
        except ValidationError as error:
            if error.field in self.entries:
                self.entries[error.field].configure(style="Error.TEntry")
            self.status_var.set(f"Помилка: {error}")

    def on_update(self):
        self._reset_styles()
        try:
            item = self.service.update_item(self._get_form_data())
            self._refresh_table()
            self.status_var.set(self._format_status(f"Оновлено товар: {item.name}"))
        except (ValidationError, NotFoundError) as error:
            if isinstance(error, ValidationError) and error.field in self.entries:
                self.entries[error.field].configure(style="Error.TEntry")
            self.status_var.set(f"Помилка: {error}")

    def on_delete(self):
        item_id = self.form_vars["id"].get()
        if not item_id:
            self.status_var.set("Оберіть товар для видалення")
            return
        if messagebox.askyesno("Підтвердження", f"Видалити товар {item_id}?"):
            self.service.delete_item(item_id)
            self._refresh_table()
            self.on_clear()
            self.status_var.set(self._format_status("Товар видалено"))

    def on_clear(self):
        self._reset_styles()
        for var in self.form_vars.values():
            var.set("")
        self.tree.selection_remove(self.tree.selection())

    def on_sync(self):
        try:
            self.sync_fn()
            self._refresh_table()
            self.status_var.set("Синхронізовано із сервером [Онлайн]")
        except OfflineError as error:
            self._refresh_table()
            self.status_var.set(f"{error} [у черзі змін: {len(self.repo.pending)}]")
        except (ValidationError, NotFoundError) as error:
            self._refresh_table()
            self.status_var.set(f"Конфлікт при синхронізації: {error}")

    def on_export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            csv_bytes = self.export_fn()
            Path(path).write_bytes(csv_bytes)
            self.status_var.set(f"Експортовано у {os.path.basename(path)}")
        except (requests.ConnectionError, requests.Timeout):
            self.status_var.set("Помилка експорту: сервер недоступний")
        except Exception as error:
            self.status_var.set(f"Помилка експорту: {error}")


if __name__ == "__main__":
    remote_repo = HttpItemRepository("http://127.0.0.1:5001", timeout=3.0)
    cache_repo = CsvItemRepository("cache.csv")
    offline_repo = OfflineRepository(remote_repo, cache_repo)
    service = InventoryService(offline_repo)

    root = tk.Tk()
    app = TkinterApp(
        root=root,
        service=service,
        sync_fn=offline_repo.sync,
        export_fn=remote_repo.export_csv,
        repo=offline_repo,
    )
    root.mainloop()