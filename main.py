# main.py
import argparse
from find_changeset import find_in_replication


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search in OpenHistoricalMap minute replication"
    )

    parser.add_argument(
        "--start", type=int, required=True,
        help="Initial sequence number (inclusive)"
    )
    parser.add_argument(
        "--end", type=int, required=True,
        help="Final sequence number (inclusive)"
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--changeset", type=int, help="Changeset ID")
    group.add_argument("--user", help="Username")
    group.add_argument("--node-id", type=int, help="Node ID")
    group.add_argument("--way-id", type=int, help="Way ID")
    group.add_argument("--rel-id", type=int, help="Relation ID")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    criteria = {
        "changeset": args.changeset,
        "user": args.user,
        "node_id": args.node_id,
        "way_id": args.way_id,
        "rel_id": args.rel_id,
    }
    criteria = {k: v for k, v in criteria.items() if v is not None}

    results = find_in_replication(start=args.start, end=args.end, **criteria)
    
    if results:
        print(f"\n📋 Results found: {len(results)} file(s)")
        for seq in results:
            subdir = f"{seq:09d}"
            parts = [subdir[:3], subdir[3:6], subdir[6:]]
            url = f"https://planet.openhistoricalmap.org/replication/minute/{'/'.join(parts)}.osc.gz"
            print(f"  - Sequence {seq:09d}: {url}")
    else:
        print("\n❌ No results found")


if __name__ == "__main__":
    main()
