from app.db.session import SessionLocal
from app.matching.matcher import match_description

DESCRIPTIONS = [
    "hex screw M8 x 50 zinc plated",
    "hex nut M8",
    "M8 screws",
    "ball bearing 6204-2RS",
    "hydraulic pump HP-300",
]


def main() -> None:
    with SessionLocal() as db:
        for description in DESCRIPTIONS:
            result = match_description(db, description)
            print(f"{description!r}")
            print(f"  -> {result.status.value}: {result.reason}\n")


if __name__ == "__main__":
    main()