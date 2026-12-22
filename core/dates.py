"""Dates as written in the saved files."""
from datetime import datetime


def parse_date(text):
    """A 'dd/mm/yyyy' date as datetime, None if it is not valid."""
    try:
        return datetime.strptime(text or "", "%d/%m/%Y")
    except ValueError:
        return None
