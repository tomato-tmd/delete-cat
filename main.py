"""E01 desktop entry point; Finder/CLI arguments are actual paths."""
import sys

if __name__ == "__main__":
    if "--legacy" in sys.argv:
        if sys.platform != "win32":
            raise SystemExit("--legacy is supported only on Windows")
        sys.argv.remove("--legacy")
        import runpy
        runpy.run_module("legacy_windows_main", run_name="__main__")
    else:
        from e01.app import main
        raise SystemExit(main())
