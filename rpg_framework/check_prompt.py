"""Report how well a model is holding the two-part prompt contract.

Reads the debug log the engine writes each turn and summarises, per turn,
whether the ---JSON--- delimiter appeared exactly once, whether a JSON object
parsed, and which fields came back.

Usage: python3 rpg_framework/check_prompt.py [--log PATH] [--last N]
"""
import argparse
import collections
import json
import os

DELIM = "---JSON---"
SEPARATOR = "=" * 80


def load_blocks(path: str):
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    for block in raw.split(SEPARATOR):
        if "[RAW LLM OUTPUT]" not in block or "[EXTRACTED JSON]" not in block:
            continue
        body = block.split("[RAW LLM OUTPUT]")[1]
        output, extracted = body.split("[EXTRACTED JSON]")
        model = ""
        for line in block.splitlines():
            if line.startswith("[MODEL]"):
                model = line[len("[MODEL]"):].strip()
        yield model, output, extracted.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=os.path.expanduser("~/.aetherloom_debug.log"))
    ap.add_argument("--last", type=int, default=0, help="only the last N turns")
    args = ap.parse_args()

    blocks = list(load_blocks(args.log))
    if args.last:
        blocks = blocks[-args.last:]
    if not blocks:
        print(f"No turns recorded in {args.log}")
        return

    field_counts = collections.Counter()
    delim_ok = parsed_ok = 0

    print(f"{'turn':>4}  {'delim':>5}  {'json':>5}  fields")
    for i, (model, output, extracted) in enumerate(blocks, 1):
        count = output.count(DELIM)
        good_delim = count == 1
        delim_ok += good_delim
        try:
            data = json.loads(extracted)
        except json.JSONDecodeError:
            data = {}
        if data:
            parsed_ok += 1
        field_counts.update(data.keys())
        print(f"{i:>4}  {('ok' if good_delim else f'x{count}'):>5}  "
              f"{('ok' if data else '--'):>5}  {', '.join(sorted(data)) or '(none)'}")

    n = len(blocks)
    print(f"\n{n} turns")
    print(f"  delimiter exactly once : {delim_ok}/{n}")
    print(f"  JSON object parsed     : {parsed_ok}/{n}")
    print(f"  returned actions       : {field_counts['actions']}/{n}")
    if blocks[-1][0]:
        print(f"  last model             : {blocks[-1][0]}")
    if field_counts:
        print("\nfields seen:")
        for field, count in field_counts.most_common():
            print(f"  {count:>3}  {field}")


if __name__ == "__main__":
    main()
