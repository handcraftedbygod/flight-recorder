"""Allow `python -m flightrec`."""

from flightrec.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
