"""Backward-compatible command entry point for packaged batch search."""

from thelawala_search.batch import main, run

if __name__ == "__main__":
    raise SystemExit(main())
