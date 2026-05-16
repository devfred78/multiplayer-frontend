from datetime import datetime
from babel.dates import format_datetime

def test_date_formatting_locales():
    # Test date: 2026-05-16 17:00:00
    dt = datetime(2026, 5, 16, 17, 0, 0)
    
    # English format
    en_date = format_datetime(dt, format="medium", locale="en")
    # Example output: May 16, 2026, 5:00:00 PM
    assert "May 16, 2026" in en_date
    assert "5:00:00" in en_date
    
    # French format
    fr_date = format_datetime(dt, format="medium", locale="fr")
    # Example output: 16 mai 2026, 17:00:00
    assert "16 mai 2026" in fr_date
    assert "17:00:00" in fr_date
    
    # Spanish format
    es_date = format_datetime(dt, format="medium", locale="es")
    # Example output: 16 may 2026, 17:00:00
    assert "16 may 2026" in es_date
    assert "17:00:00" in es_date
