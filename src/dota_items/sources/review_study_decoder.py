"""Build-6999 schema selection, without modifying Gem or decoded entity values.

The caller must isolate and verify the pinned Gem implementation. The receipt
identifies the exact SendTables handler payload and the first ServerInfo's
deterministic protobuf serialization, not raw packet bytes. It is published only
after schema construction succeeds. Replaying pending ServerInfo does not replace
that first source. Later same-build ServerInfo retains the base parser's behavior.
"""

import hashlib
import re

VERSION = "review-study-decoder/1"
STRATEGY = "server_info_build_before_send_tables/1"
SUPPORTED_BUILD = 6999
_FIELDS = frozenset(("strategy", "schema_game_build", "send_tables_sha256", "server_info_sha256"))
_HASH = re.compile(r"[a-f0-9]{64}\Z")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _supported(value):
    return type(value) is int and value == SUPPORTED_BUILD


def _server_info(message):
    directory = getattr(message, "game_dir", None)
    matches = re.findall(r"/dota_v([0-9]+)/", directory) if type(directory) is str else []
    _require(len(matches) == 1, "Missing or ambiguous ServerInfo game build")
    _require(int(matches[0]) == SUPPORTED_BUILD, "Unaudited ServerInfo game build")
    serialize = getattr(message, "SerializeToString", None)
    _require(callable(serialize), "ServerInfo requires deterministic protobuf serialization")
    data = serialize(deterministic=True)
    _require(type(data) is bytes and data, "ServerInfo serialization is not nonempty bytes")
    return hashlib.sha256(data).hexdigest()


def validate_decoder_evidence(value):
    """Validate the exact receipt shape and return an independent shallow copy."""
    _require(type(value) is dict and set(value) == _FIELDS, "Invalid decoder evidence fields")
    _require(
        type(value["strategy"]) is str and value["strategy"] == STRATEGY,
        "Unsupported decoder strategy",
    )
    _require(_supported(value["schema_game_build"]), "Unsupported decoder schema game build")
    for name in ("send_tables_sha256", "server_info_sha256"):
        _require(
            type(value[name]) is str and _HASH.fullmatch(value[name]) is not None,
            f"Invalid decoder {name}",
        )
    return value.copy()


def decoder_evidence(parser):
    """Require successful schema construction and unchanged terminal build identity."""
    _require(
        getattr(parser, "_review_study_decoder_failed", False) is False
        and _supported(getattr(parser, "schema_game_build", None))
        and _supported(getattr(parser, "game_build", None))
        and getattr(parser, "entity_manager", None) is not None,
        "Decoder schema is incomplete or parser build drifted",
    )
    return validate_decoder_evidence(getattr(parser, "review_study_decoder_evidence", None))


def build_first_parser(base):
    """Compose a local subclass: only an observed build-6999 ServerInfo can select schema.

    No build is inferred from filenames, metadata or final parser state. The
    first source must survive unchanged until the pending-message replay during
    schema construction. Any handler failure invalidates this parser instance;
    catching an exception cannot turn its partial schema into an admitted receipt.
    """

    class BuildFirstParser(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.schema_game_build = None
            self.review_study_decoder_evidence = None
            self._review_study_server_info_sha256 = None
            self._review_study_constructing_schema = False
            self._review_study_schema_attempted = False
            self._review_study_decoder_failed = False

        def _on_server_info(self, message):
            try:
                _require(not self._review_study_decoder_failed, "Decoder previously failed")
                digest = _server_info(message)
                first = self._review_study_server_info_sha256
                if first is None:
                    _require(
                        self.entity_manager is None and not self._review_study_schema_attempted,
                        "Expected initial ServerInfo before schema construction",
                    )
                    _require(
                        type(self.game_build) is int and self.game_build in (0, SUPPORTED_BUILD),
                        "Parser build drift before initial ServerInfo",
                    )
                    self._review_study_server_info_sha256 = digest
                else:
                    _require(_supported(self.game_build), "Parser build drift before ServerInfo")
                    if self.entity_manager is None or self._review_study_constructing_schema:
                        _require(digest == first, "Initial ServerInfo source changed before schema")
                self.game_build = SUPPORTED_BUILD
                super()._on_server_info(message)
                _require(_supported(self.game_build), "Parser and ServerInfo build mismatch")
            except BaseException:
                self._review_study_decoder_failed = True
                self.review_study_decoder_evidence = None
                raise

        def _on_send_tables(self, data):
            try:
                _require(not self._review_study_decoder_failed, "Decoder previously failed")
                pending = getattr(self, "_pending_server_info", None)
                _require(
                    pending is not None
                    and self.entity_manager is None
                    and not self._review_study_schema_attempted,
                    "Expected one initial schema after pending ServerInfo",
                )
                _require(
                    _supported(self.game_build)
                    and self._review_study_server_info_sha256 is not None
                    and _server_info(pending) == self._review_study_server_info_sha256,
                    "Schema requires unchanged ServerInfo and verified build before construction",
                )
                _require(type(data) is bytes and data, "SendTables payload is not nonempty bytes")
                self._review_study_schema_attempted = True
                self._review_study_constructing_schema = True
                self.schema_game_build = SUPPORTED_BUILD
                try:
                    super()._on_send_tables(data)
                finally:
                    self._review_study_constructing_schema = False
                _require(
                    _supported(self.game_build)
                    and _supported(self.schema_game_build)
                    and self.entity_manager is not None
                    and self._pending_server_info is None,
                    "Incomplete schema or build drift during schema construction",
                )
                self.review_study_decoder_evidence = dict(
                    strategy=STRATEGY,
                    schema_game_build=SUPPORTED_BUILD,
                    send_tables_sha256=hashlib.sha256(data).hexdigest(),
                    server_info_sha256=self._review_study_server_info_sha256,
                )
            except BaseException:
                self._review_study_decoder_failed = True
                self.review_study_decoder_evidence = None
                raise

    return BuildFirstParser
