from app.database import init_db


def main() -> None:
    init_db()
    print("Database tables have been initialized.")


if __name__ == "__main__":
    main()
