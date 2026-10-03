from pathlib import Path
from chopstick.geometry import write_review


def main():
    output = Path("artifacts/stage1")
    write_review(output)
    print(f"Review: {output / 'geometry.html'}")


if __name__ == "__main__":
    main()
