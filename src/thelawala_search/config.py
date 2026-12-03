"""Project paths and required data schemas."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
DEMO_DATA_DIR = DATA_ROOT / "demo"
ORIGINAL_DATA_DIR = DATA_ROOT / "original"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

CATALOG_COLUMNS = (
    "sku_id",
    "name",
    "brand",
    "category",
    "size",
    "price",
    "supplier",
    "description",
)
INVENTORY_COLUMNS = ("sku_id", "stock_qty", "status", "restock_eta", "updated_at")
LOG_COLUMNS = ("ts", "session_id", "query", "results_count", "events")
EVENT_COLUMNS = ("sku_id", "action", "source", "position", "sponsored")


class DataValidationError(ValueError):
    """Raised when a dataset cannot be safely used for customer-facing search."""
