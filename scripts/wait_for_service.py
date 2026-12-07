import argparse
import time
from urllib.error import URLError
from urllib.request import urlopen


def wait_for_service(url: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print(f"Readiness budget exceeded: {url}", flush=True)
            return False

        try:
            with urlopen(url, timeout=min(2.0, remaining)) as response:
                if response.status == 200:
                    print(f"Service ready: {url}", flush=True)
                    return True
        except (URLError, TimeoutError, OSError):
            pass

        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(0.5, remaining))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    return 0 if wait_for_service(args.url, args.timeout) else 1


if __name__ == "__main__":
    raise SystemExit(main())