"""Models of the workflow schema versions, one module per schema version. A module
imports the models that do not change from the module of the previous schema version.
`ewokscore.graph.schema.model.EwoksGraph` derives from the model of the latest schema
version and also accepts workflows of older schema versions."""

from typing import Dict
from typing import Type

from packaging.version import Version
from pydantic import BaseModel

from . import v1_0
from . import v1_1
from . import v1_2
from . import v1_3
from . import v1_4

MODELS: Dict[Version, Type[BaseModel]] = {
    Version("1.0"): v1_0.EwoksGraph,
    Version("1.1"): v1_1.EwoksGraph,
    Version("1.2"): v1_2.EwoksGraph,
    Version("1.3"): v1_3.EwoksGraph,
    Version("1.4"): v1_4.EwoksGraph,
}
