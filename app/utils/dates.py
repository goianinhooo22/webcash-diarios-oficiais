from datetime import datetime


def parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%d/%m/%Y")


def format_date(value: datetime) -> str:
    return value.strftime("%d/%m/%Y")
