"""Convert a single-zone ASCII SU2 mesh to Tecplot DAT or PLT."""
import argparse
from array import array
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np


# SU2 / VTK code -> vertex count, zone label, Tecplot type, brick mapping.
TYPES = {
    3: (2, "Lines", "FELINESEG", None),
    5: (3, "Triangles", "FETRIANGLE", None),
    9: (4, "Quadrilaterals", "FEQUADRILATERAL", None),
    10: (4, "Tetrahedra", "FETETRAHEDRON", None),
    12: (8, "Hexahedra", "FEBRICK", None),
    13: (6, "Prisms", "FEBRICK", (0, 1, 2, 2, 3, 4, 5, 5)),
    14: (5, "Pyramids", "FEBRICK", (0, 1, 2, 3, 4, 4, 4, 4)),
}
ALLOWED = {1: (3,), 2: (5, 9), 3: (10, 12, 13, 14)}


def read_mesh(path):
    """Return coordinates and compact arrays of zero-based SU2 connectivity."""
    with open(path, encoding="utf-8-sig") as stream:
        lines = ((i, s.partition("%")[0].strip()) for i, s in enumerate(stream, 1))
        records = ((i, s) for i, s in lines if s)
        line = 0

        def take():
            nonlocal line
            line, value = next(records, (line, None))
            if value is None:
                raise ValueError("unexpected end of file")
            return value

        def parse_header(s):
            key, sep, val = s.partition("=")
            if not sep or not val.strip():
                raise ValueError(f"invalid header {s!r}")
            return key.strip().upper(), val.strip()

        def header(expected):
            key, val = parse_header(take())
            if key != expected:
                raise ValueError(f"expected {expected}, found {key}")
            return val

        def count(value, minimum=1):
            n = int(value)
            if n < minimum:
                raise ValueError(f"invalid count {n}")
            return n

        def elements(n, dimension, marker=None):
            grouped = {}
            for _ in range(n):
                fields = take().split()
                code = int(fields[0])
                if code not in ALLOWED[dimension]:
                    raise ValueError(f"unsupported {dimension}D element {code}")
                width = TYPES[code][0]
                if len(fields) not in (width + 1, width + 2):
                    raise ValueError(f"wrong element width for type {code}")
                if len(fields) == width + 2:
                    int(fields[-1])
                if code not in grouped:
                    grouped[code] = array("q")
                grouped[code].extend(map(int, fields[1:width + 1]))
            for code, raw in grouped.items():
                width, label, _, _ = TYPES[code]
                if marker is not None:
                    label = marker if len(grouped) == 1 else f"{marker} / {label}"
                zones.append((label, code, np.frombuffer(raw, np.int64).reshape(-1, width)))

        zones = []
        points = None
        try:
            dim = int(header("NDIME"))
            if dim not in (2, 3):
                raise ValueError("NDIME must be 2 or 3")
            seen = set()
            for _ in range(2):
                key, val = parse_header(take())
                if key not in ("NPOIN", "NELEM") or key in seen:
                    raise ValueError(f"unexpected section {key}")
                seen.add(key)
                n = count(val)
                if key == "NELEM":
                    elements(n, dim)
                    continue
                points = np.empty((n, dim))
                for i in range(n):
                    row = take().split()
                    if len(row) not in (dim, dim + 1):
                        raise ValueError("wrong coordinate width")
                    if len(row) > dim and int(row[-1]) != i:
                        raise ValueError("point IDs must follow zero-based row order")
                    points[i] = row[:dim]
                if not np.isfinite(points).all():
                    raise ValueError("non-finite coordinates")
            for _ in range(count(header("NMARK"), 0)):
                name = header("MARKER_TAG")
                if any(c in name for c in ('"', '\\', '\t')):
                    raise ValueError("unsupported character in marker name")
                elements(count(header("MARKER_ELEMS"), 0), dim - 1, name)
            for line, extra in records:
                if extra.replace(" ", "").upper() != "NPERIODIC=0":
                    raise ValueError(f"unsupported trailing record {extra!r}")
            for name, _, cells in zones:
                if cells.min() < 0 or cells.max() >= len(points):
                    raise ValueError(f"{name}: point index out of range")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"{path}, line {line}: {exc}") from exc
    return points, zones


def write_dat(mesh, path):
    points, zones = mesh
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        print('VARIABLES=' + ' '.join(f'"{x}"' for x in 'XYZ'[:points.shape[1]]), file=out)
        for name, code, cells in zones:
            _, _, kind, mapping = TYPES[code]
            ids, inverse = np.unique(cells, return_inverse=True)
            local = inverse.reshape(cells.shape) + 1
            print(f'ZONE T="{name}", N={len(ids)}, E={len(cells)}, '
                  f'DATAPACKING=POINT, ZONETYPE={kind}', file=out)
            np.savetxt(out, points[ids], fmt="%.17g")
            if mapping is not None:
                local = local[:, mapping]
            np.savetxt(out, local, fmt="%d")


def convert(source, target, *, force=False, preplot="preplot"):
    source, target = Path(source), Path(target)
    ext = target.suffix.lower()
    if ext not in (".dat", ".plt"):
        raise ValueError("output must end in .dat or .plt")
    if target.exists():
        if source.samefile(target):
            raise ValueError("input and output refer to the same file")
        if not force:
            raise FileExistsError(f"{target} exists (use --force to replace)")
    exe = shutil.which(preplot) if ext == ".plt" else None
    if ext == ".plt" and not exe:
        raise ValueError("Preplot not found. Use --preplot PATH or write .dat instead.")
    mesh = read_mesh(source)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        dat = Path(tmp) / "mesh.dat"
        write_dat(mesh, dat)
        result = dat
        if exe:
            result = dat.with_suffix(".plt")
            subprocess.run([str(Path(exe).resolve()), dat.name, result.name],
                           cwd=tmp, check=True)
            if not result.is_file() or not result.stat().st_size:
                raise ValueError("Preplot produced no output")
        result.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", nargs="?", type=Path, help="default: INPUT.dat")
    parser.add_argument("--preplot", default="preplot", help="Preplot executable")
    parser.add_argument("--force", action="store_true", help="replace existing output")
    args = parser.parse_args()
    try:
        convert(args.input, args.output or args.input.with_suffix(".dat"),
                force=args.force, preplot=args.preplot)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

