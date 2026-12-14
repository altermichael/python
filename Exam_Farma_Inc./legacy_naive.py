"""
Наївна реалізація модуля обліку ліцензій Farma Inc.
Містить типові code smells: Global data, God Object, Copy-paste, Magic numbers, Primitive obsession.
"""

# Code smell: Global data — спільний список на весь модуль (повторний запуск дублює дані)
GLOBAL_LICENSES: list[tuple[str, str, str, int, float]] = []


def process_and_report_licenses(
    raw_records: list[tuple[str, str, str, int, float]],
) -> str:
    """Code smell: God Object / Long function — робить валідацію, розрахунки, збереження і звіт разом."""
    total_cost = 0.0
    lines: list[str] = []

    for rec in raw_records:
        # Code smell: Primitive obsession — робота з кортежем за індексами rec[0]..rec[4]
        lic_id, name, lic_type, seats, base_price = rec
        GLOBAL_LICENSES.append(rec)

        if lic_type == "per_seat":
            # Code smell: Magic numbers (50, 0.15, 0.2) та Copy-paste формули ПДВ (* 1.2)
            subtotal = seats * base_price
            if seats >= 50:
                subtotal = subtotal * (1 - 0.15)
            final_price = round(subtotal * 1.2, 2)
        elif lic_type == "flat":
            subtotal = base_price
            # Code smell: Copy-paste — та сама формула нарахування 20% податку продубльована
            final_price = round(subtotal * 1.2, 2)
        else:
            raise ValueError(f"Невідомий тип ліцензії: {lic_type}")

        total_cost += final_price
        lines.append(f"{lic_id} | {name}: {final_price:.2f} UAH")

    lines.append(f"РАЗОМ: {total_cost:.2f} UAH")
    return "\n".join(lines)