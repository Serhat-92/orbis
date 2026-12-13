"""orbis plugin SDK (Faz 6; ``plugin_api`` 1).

Plugin'ler **yalnızca bu modülü** içe aktarmalıdır. Buradaki adlar ``plugin_api`` sürümüyle
korunur: kırıcı bir değişiklik yeni bir ``plugin_api`` demektir. ``orbis.core``, ``orbis.storage``
gibi iç modüller SDK'nın parçası değildir ve haber vermeden değişebilir; ``orbis plugin test``
iç modül içe aktaran plugin'i reddeder.

Hızlı başlangıç::

    from orbis.sdk import BaseAdapter, BaseParser, ParseContext, ParseResult

Sözleşme testleri: ``orbis plugin test <dizin>`` veya ``pytest -p orbis.sdk.pytest_plugin``.
"""

from orbis.adapters.base import (
    CommandSpec,
    CoverageClaim,
    OutputFile,
    ParamExplanation,
    ScanRequest,
)
from orbis.core.exceptions import InputError, InvalidTargetError, OrbisError
from orbis.core.models.enums import ParseStatus, Risk, TestType
from orbis.core.models.observation import (
    OBS_DNS,
    OBS_ENDPOINT,
    OBS_FINDING,
    OBS_HOST,
    OBS_HOSTNAME,
    OBS_SERVICE,
    OBS_TECHNOLOGY,
    Observation,
    service_key,
    technology_key,
)
from orbis.normalize import (
    Target,
    TargetKind,
    classify_target,
    normalize_hostname,
    normalize_ip,
    normalize_url,
)
from orbis.parsers._web import as_int, clip, endpoint_observation, technology_observation
from orbis.parsers.base import ParseContext, ParseResult
from orbis.plugins.api import PLUGIN_API
from orbis.sdk.adapter import BaseAdapter
from orbis.sdk.observations import (
    SEVERITIES,
    SIGNALS,
    finding_observation,
    hostname_observation,
)
from orbis.sdk.parser import BaseParser

SDK_VERSION = PLUGIN_API

__all__ = [
    "OBS_DNS",
    "OBS_ENDPOINT",
    "OBS_FINDING",
    "OBS_HOST",
    "OBS_HOSTNAME",
    "OBS_SERVICE",
    "OBS_TECHNOLOGY",
    "PLUGIN_API",
    "SDK_VERSION",
    "SEVERITIES",
    "SIGNALS",
    "BaseAdapter",
    "BaseParser",
    "CommandSpec",
    "CoverageClaim",
    "InputError",
    "InvalidTargetError",
    "Observation",
    "OrbisError",
    "OutputFile",
    "ParamExplanation",
    "ParseContext",
    "ParseResult",
    "ParseStatus",
    "Risk",
    "ScanRequest",
    "Target",
    "TargetKind",
    "TestType",
    "as_int",
    "classify_target",
    "clip",
    "endpoint_observation",
    "finding_observation",
    "hostname_observation",
    "normalize_hostname",
    "normalize_ip",
    "normalize_url",
    "service_key",
    "technology_key",
    "technology_observation",
]
