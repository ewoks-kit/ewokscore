Modify the Ewoks schema specification
=====================================

When changing the Ewoks schema specification, a new schema version needs to be added to the dictionary returned by ``get_versions`` in ``src/ewokscore/graph/schema/__init__.py``.

The dictionary contains the schema version metadata (more on this below) indexed by versions in increasing order.

.. code-block:: python

    def get_versions() -> Dict[Version, SchemaMetadata]:
        [...]

        return {
            parse_version("0.0"): SchemaMetadata(("0.0", "0.0.1"), None),
            parse_version("1.0"): SchemaMetadata(("0.1.0-rc", None), v1_1.from_previous),
            parse_version("1.1"): SchemaMetadata(("0.1.0-rc", None), None),
        }


The latest version is defined by the last entry in the dictionary

Define the new version number
-----------------------------

When adding a new schema version, the schema version must be incremented with respect to the last ``get_versions`` entry depending on the change:

- When adding a **backward-compatible change** (e.g. a new `optional` field), the minor part of the version should be incremented (e.g. go from `1.0` to `1.1`)
- When adding a **breaking change** (e.g. a new `required` field or a change in structure), the major part of the version should be incremented (e.g. go from `1.1` to `2.0`).

Add the new version number
--------------------------

To add a new version, add an entry in the dictionary returned by ``get_versions`` with:

- the version number as the key (stored as `Version`_)
- an instance of ``SchemaMetadata`` as value. 

The ``SchemaMetadata`` creation needs two arguments:

- ``ewokscore`` version bounds (stored as a 2-tuple of `Version`_): the first tuple value is the lowest ``ewokscore`` version that supports this schema, the second is the highest version that supports this schema (put ``None`` if there is no upper bound).
- the function that converts this schema version to the next version: ``from_previous`` of the module of the next schema version (see below). If the version is the latest one, put ``None`` since there is no next version.
  The function receives the workflow as a dictionary (``{"graph": ..., "nodes": [...], "links": [...]}``) and changes it in place.
  ``load_graph`` and the models use the same functions.

Keep a model of each schema version
-----------------------------------

``ewokscore.graph.schema.models`` has one module per schema version, for example ``v1_4.py``. It contains the model of that schema version.
``ewokscore.graph.schema.model.EwoksGraph`` derives from the model of the latest schema version.
It validates a workflow of an older schema version with the model of that version.
Then it converts the workflow to the next schema version with ``from_previous`` of the next module, until the latest schema version.

After a final ewokscore release, do not change the module of a schema version: workflows of that schema version exist.
A change goes into a new schema version.
A test compares a fingerprint of the JSON schema of each model with ``_FINGERPRINTS`` in ``tests/test_graph_schemas.py``. Descriptions are not part of the fingerprint.
For a new schema version, do all the steps below.

1. Add a module for the new schema version, for example ``models/v1_5.py``.
   Import the models that do not change from the module of the previous schema version.
   Define the models that change, and every model that contains them (see ``models/v1_3.py``).
   Set the default of ``schema_version`` to the new version.
   Add the new module to ``MODELS`` in ``models/__init__.py``.
   In ``model.py``, derive ``EwoksGraph`` from the new model.
   Add ``from_previous`` to the new module: it converts a workflow of the previous schema version to the new schema version (see ``models/v1_3.py``).
   In ``get_versions``, put it as the conversion function of the previous schema version.
   Add the fingerprint of the new model to ``_FINGERPRINTS``: the failing test gives it.
   Before the final ewokscore release, update the fingerprint when you change the model of the new schema version.
   A test fails when a schema version has no module, or when ``EwoksGraph`` does not derive from the model of the latest schema version.

2. Merge the pull request. Release ewokscore. A pre-release is sufficient.

3. In ewoks, run the `Save workflows <https://github.com/ewoks-kit/ewoks/actions/workflows/save-workflows.yml>`_ GitHub workflow on the ``main`` branch.
   For ewokscore, type the version that you released in step 2.
   For ewoks and ewoksorange, type versions on PyPI that accept this ewokscore version.
   The ewoks version must be 7.0.0 or later.
   The GitHub workflow saves the Ewoks workflow as JSON, YAML and OWS files for each package manager: ``pip-venv``, ``uv``, ``poetry``, ``conda`` and ``pixi``.

4. Download the ``saved-workflows`` artifact of the workflow run.
   It contains the files of the new schema version only.
   Extract them in ``src/ewoks/tests/requirements/saved_workflows`` of ewoks and open a pull request.

5. When you typed an ewoks pre-release in step 3, do steps 3 and 4 again after the final release of that ewoks version.
   For example, ewoks 7.0.0rc2 saved the workflows: do steps 3 and 4 again with ewoks 7.0.0.

Update the schema version changelog
-----------------------------------

Once all the steps above are done, update the :doc:`../reference/specs` page with the new version changes.

.. _Version: https://packaging.pypa.io/en/stable/version.html#packaging.version.Version
