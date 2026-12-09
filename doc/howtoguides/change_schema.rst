Modify the Ewoks schema specification
=====================================

When changing the Ewoks schema specification, a new schema version needs to be added to the dictionary returned by ``get_versions`` in ``src/ewokscore/graph/schema/__init__.py``.

The dictionary contains the schema version metadata (more on this below) indexed by versions in increasing order.

.. code-block:: python

    def get_versions() -> Dict[Version, SchemaMetadata]:
        [...]

        return {
            parse_version("0.0"): SchemaMetadata(("0.0", "0.0.1"), v0_update),
            parse_version("1.0"): SchemaMetadata(("0.1.0-rc", None), from_v1_0_to_v1_1),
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
- a function that converts this schema version to the next version. The function can be defined in the ``update`` submodule. If the version is the latest one, put ``None`` since there is no next version.
  The function receives the workflow as a dictionary (``{"graph": ..., "nodes": [...], "links": [...]}``) and changes it in place.
  ``load_graph`` and the ``EwoksGraph`` model use the same functions.

Save the JSON schema
--------------------

The JSON schema of the workflow model (``EwoksGraph``) of each schema version is saved in ``src/ewokscore/tests/graph_schemas``.
A test compares the JSON schema of the model with the saved JSON schema of the latest schema version.
After a final ewokscore release, the workflows that a schema version accepts must not change.
Such a change goes into a new schema version, with a conversion function from the previous version.
For a new schema version, do all the steps below.
For other changes, for example a change of a description, do step 1 only.

1. In the ewokscore source tree, with ewokscore installed in development mode, save the JSON schema of the latest schema version:

   .. code-block:: bash

       python -m ewokscore.tests.graph_schemas

   Commit the file that the command saves.

2. Merge the pull request that contains the schema change and the saved JSON schema. Release ewokscore. A pre-release is sufficient.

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
