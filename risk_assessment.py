import random
import threading
import time
from contextlib import nullcontext


class Warehouse:
    def __init__(self, name: str, meds: int, price_per_unit: int):
        self.name = name
        self.initial_meds = meds 
        self.meds = meds
        self.stolen = 0
        self.price_per_unit = price_per_unit
        self.lock = threading.Lock()

    def steal(self, amount: int, use_lock: bool = True, inject_bug_pause: bool = False) -> int:

        # Можливі результати: повний успіх, часткова втрата або спіймали (0).
        
        guard = self.lock if use_lock else nullcontext()

        with guard:
            if self.meds <= 0:
                return 0

            # Запам'ятовуємо залишок на момент перевірки
            available_at_check = self.meds

            # Штучна пауза для провокації Race Condition при тестуванні без Lock
            if inject_bug_pause:
                time.sleep(0.001)

            # Розігруємо подію під час пограбування
            outcome = random.choice(["success", "partial", "caught"])

            if outcome == "caught":
                return 0

            max_take = min(amount, available_at_check)

            if outcome == "partial":
                stolen_now = random.randint(1, max_take)
            else:
                stolen_now = max_take

            self.meds -= stolen_now
            self.stolen += stolen_now
            return stolen_now


class Runner(threading.Thread):
    def __init__(
        self,
        name: str,
        warehouses: list[Warehouse],
        progress: dict[str, int],
        attempts: int = 10,
        fast_mode: bool = False,
        use_lock: bool = True,
        inject_bug_pause: bool = False,
    ):
        super().__init__(name=name)
        self.warehouses = warehouses
        self.progress = progress
        self.attempts = attempts
        self.fast_mode = fast_mode
        self.use_lock = use_lock
        self.inject_bug_pause = inject_bug_pause
        self.profit = 0

    def run(self):
        for attempt in range(1, self.attempts + 1):
            # обр. рандомний склад і ціль
            target_warehouse = random.choice(self.warehouses)
            desired_amount = random.randint(10, 30)

            stolen = target_warehouse.steal(
                desired_amount,
                use_lock=self.use_lock,
                inject_bug_pause=self.inject_bug_pause,
            )
            self.profit += stolen * target_warehouse.price_per_unit

            # тільки свій ключ
            self.progress[self.name] = attempt

            if not self.fast_mode:
                time.sleep(random.uniform(0.1, 0.5))


# прогресбар
def render_progress(progress: dict[str, int], total_attempts: int):
    bars = []
    for name, done in progress.items():
        filled = "█" * done
        empty = "░" * (total_attempts - done)
        bars.append(f"{name}: [{filled}{empty}] {done}/{total_attempts}")
    print("\r" + " | ".join(bars), end="", flush=True)


# інваріанти
def check_invariants(warehouses: list[Warehouse], runners: list[Runner]):
    for w in warehouses:
        # I1: На жодному складі не менше нуля медикаментів
        assert w.meds >= 0, f"[I1 Порушено] {w.name}: від'ємний залишок ({w.meds})"

        # I2: Було == Залишилось + Вкрали
        assert w.initial_meds == w.meds + w.stolen, (
            f"[I2 Порушено] {w.name}: було {w.initial_meds} != "
            f"залишилось {w.meds} + вкрали {w.stolen}"
        )

    # I3: Загальний прибуток == Усе вкрадене * price_per_unit
    total_runners_profit = sum(r.profit for r in runners)
    expected_profit = sum(w.stolen * w.price_per_unit for w in warehouses)
    assert total_runners_profit == expected_profit, (
        f"[I3 Порушено] Прибуток бігунів ({total_runners_profit}) != "
        f"вартість вкраденого ({expected_profit})"
    )


def run_simulation(
    num_warehouses: int = 4,
    num_runners: int = 5,
    attempts: int = 10,
    show_progress: bool = True,
    fast_mode: bool = False,
    use_lock: bool = True,
    inject_bug_pause: bool = False,
):
    warehouses = [
        Warehouse(
            name=f"Склад-{i+1}",
            meds=random.randint(100, 300),
            price_per_unit=random.randint(10, 50),
        )
        for i in range(num_warehouses)
    ]

    progress = {f"Бігун-{i+1}": 0 for i in range(num_runners)}
    runners = [
        Runner(
            name=f"Бігун-{i+1}",
            warehouses=warehouses,
            progress=progress,
            attempts=attempts,
            fast_mode=fast_mode,
            use_lock=use_lock,
            inject_bug_pause=inject_bug_pause,
        )
        for i in range(num_runners)
    ]

    for r in runners:
        r.start()

    if show_progress:
        while any(r.is_alive() for r in runners):
            render_progress(progress, attempts)
            time.sleep(0.05)
        render_progress(progress, attempts)
        print() 

    for r in runners:
        r.join()

    # перевіряємо інваріанти
    check_invariants(warehouses, runners)
    return warehouses, runners


if __name__ == "__main__":
    print("=== 1. ОДИНОЧНИЙ ЗАПУСК З ВІЗУАЛІЗАЦІЄЮ ===")
    warehouses, runners = run_simulation(show_progress=True, fast_mode=False, use_lock=True)

    print("\nЗвіт по складах:")
    for w in warehouses:
        print(f"  {w.name}: було {w.initial_meds}, залишилось {w.meds}, вкрали {w.stolen} (ціна {w.price_per_unit})")
    print(f"Загальний заробіток: {sum(r.profit for r in runners)} грн\n")

    print("=== 2. СТРЕС-ТЕСТ: 100 ПРОГОНІВ ІЗ LOCK ===")
    for run_idx in range(1, 101):
        run_simulation(show_progress=False, fast_mode=True, use_lock=True, inject_bug_pause=True)
    print("Усі 100 прогонів із Lock пройшли успішно! Інваріанти непорушні.\n")

    print("=== 3. САБОТАЖ: ПРИБИРАЄМО LOCK І ДОДАЄМО ПАУЗУ 0.001 С ===")
    for run_idx in range(1, 101):
        try:
            run_simulation(show_progress=False, fast_mode=True, use_lock=False, inject_bug_pause=True)
        except AssertionError as e:
            print(f"Баг спіймано на прогоні #{run_idx}!")
            print(f"Деталі: {e}")
            break