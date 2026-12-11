Setup and deployment
======================

Install Python 3.10 or newer, then from the project directory::

   uv venv --allow-existing
   source .venv/bin/activate
   uv pip install -r requirements.txt
   uv pip install -e .
   streamlit run app.py --server.headless false

If the browser does not open, visit http://localhost:8501. On Windows activate
with ``.venv\Scripts\activate``. With standard pip, create an environment using
``python -m venv .venv``, activate it and use ``python -m pip install -e .``.

Benchmark mode requires standardized data in ``data/``. Use ``--data-dir`` in
the CLI for another location. Upload mode works without benchmark files.
ResNet18 weights download once on first use; molecular views require no download.

For Streamlit Community Cloud, deliberately publish application source to a
GitHub repository, connect it at https://share.streamlit.io and select ``app.py``.
The host installs ``requirements.txt``. Local datasets are excluded by the
existing Git ignore rules and are not automatically deployed. Upload mode is
available without them. Supply standardized benchmark files separately if needed.
Image processing may exceed small hosting resource limits; use saved views.

All implementation files remain untracked in this workspace. The reference
directory and local outputs are not runtime dependencies of a published app.
No automatic publication or Git operations are performed.

Build this documentation::

   uv pip install -r requirements.txt sphinx
   sphinx-build -W -b html docs outputs_local/docs_html
