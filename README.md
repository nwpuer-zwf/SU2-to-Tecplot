# SU2 to Tecplot

Convert a single-zone ASCII SU2 mesh to Tecplot ASCII DAT or binary PLT.
The converter writes mesh geometry and connectivity only. It does not require SU2, MMG or a flow solution.

## Quick start

Use Python 3.10+ and NumPy. From the project directory run

~~~sh
python -m pip install -r requirements.txt
python su2_to_tecplot.py examples/mixed2d.su2 demo.dat
python su2_to_tecplot.py examples/mixed2d.su2 demo.plt
~~~

DAT works without Tecplot installed. PLT requires a separately installed Tecplot Preplot executable on PATH or supplied with --preplot "/path/to/preplot". No proprietary tools are bundled.

Omitting the output writes a .dat beside the input. Existing files are protected unless you pass --force. The output directory must exist and have space for a temporary ASCII file. Conversion uses in-memory NumPy arrays.

In Tecplot, enable Mesh and choose zones in Zone Style. Hide the far-field surface to inspect the interior. Use a slice through the volume for a cross section.

## Mesh representation

| SU2 type | Tecplot zone |
| --- | --- |
| 3 line | FELINESEG |
| 5 triangle | FETRIANGLE |
| 9 quad | FEQUADRILATERAL |
| 10 tetrahedron | FETETRAHEDRON |
| 12 hex | FEBRICK |
| 13 prism | FEBRICK with local vertices 1 2 3 3 4 5 6 6 |
| 14 pyramid | FEBRICK with local vertices 1 2 3 4 5 5 5 5 |

Each element type has a separate zone. Each nonempty boundary marker becomes one zone per face type. Mixed markers have the type appended to the name. Each zone has independent coordinates and one-based connectivity. Shared vertices are duplicated across zones. Original global IDs and element IDs are not exported. Repeated brick vertices are a visualization convention. Do not use this output for solver input or element quality metrics.

## Input limits

Standard NDIME, NELEM, NPOIN and NMARK sections are required. NPOIN may precede NELEM. Blank lines and percent comments are accepted. Connectivity uses zero-based point indices. Optional point IDs must match row order. Optional trailing integer element IDs are ignored. Use simple marker names without quotes or backslashes. Empty markers are skipped.

The parser rejects unsupported elements, non-finite coordinates, out-of-range indices and extra sections. Partitioned meshes, multizone files, high-order elements and periodic transforms are unsupported. It does not validate cell orientation, mesh quality or manifold topology.

## Tests

~~~sh
python -m unittest -v
~~~

The optional binary integration test is skipped if Preplot is unavailable. The example is a synthetic mesh. The mixed 3D test fixture checks connectivity and is not a CFD case.
