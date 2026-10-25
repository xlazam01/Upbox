"""python -m schcheck <project dir | .kicad_pro> ...   exits 1 when any rule is violated."""
import sys

from . import model, rules


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    failed = False
    for path in argv:
        project = model.load(path)
        found = rules.run(project)
        for line in rules.report_library_origin(project):
            print(f"INFO  {line}")
        for v in found:
            print(v)
        print(f"{project.name}: {len(found)} violation(s)")
        failed |= bool(found)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
