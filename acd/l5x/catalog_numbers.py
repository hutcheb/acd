# Maps (vendor, product_type, product_code) → CatalogNumber string.
# Built from Logix-exported L5X files; not stored in the ACD binary.
# Logix controller (product_type 14) entries also come from the firmware catalog
# shipped with FactoryTalk Logix Echo.
import json
from typing import Dict, Optional, Tuple


class CatalogError(ValueError):
    """Raised when an external catalog file is malformed.

    A catalog that fails to validate is a data error the caller can fix, so it
    is surfaced loudly (not swallowed) rather than silently producing wrong
    catalog numbers.
    """

CATALOG_NUMBERS: Dict[Tuple[int, int, int], str] = {
    (1, 0, 18): "ETHERNET-MODULE",
    (1, 0, 28): "RHINOBP-DRIVE-PERIPHERAL-MODULE",
    (1, 0, 29): "DSI-DRIVE-PERIPHERAL-MODULE",
    (1, 7, 11): "1756-IB16",
    (1, 7, 30): "1756-OW16I",
    (1, 7, 34): "1794-IB16/A",
    (1, 7, 35): "1794-OB16/A",
    (1, 7, 37): "1794-OW8/A",
    (1, 7, 67): "1769-IQ16/A",
    (1, 7, 68): "1769-IQ32/A",
    (1, 7, 71): "1769-OB16/B",
    (1, 7, 85): "1769-OW16/A",
    (1, 7, 156): "1794-IB32/A",
    (1, 7, 397): "5094-IB16/A",
    (1, 7, 399): "5094-OB16/A",
    (1, 10, 7): "1756-IF8/A",
    (1, 10, 25): "1794-IE8/B",
    (1, 10, 26): "1794-OE4/B",
    (1, 10, 32): "1769-OF2/B",
    (1, 10, 35): "1769-IF4/B",
    (1, 10, 43): "1769-IF4FXOF2F/A",
    (1, 10, 153): "1794-IF8IH/A",
    (1, 10, 154): "1794-OF8IH/A",
    (1, 12, 90): "1794-AENT",
    (1, 12, 166): "1756-EN2T",
    (1, 12, 169): "1756-EN2F",
    (1, 12, 258): "1756-EN4TR",
    (1, 12, 261): "1794-AENTR",
    (1, 12, 322): "5094-AEN2TR/A",
    (1, 14, 72): "1769-L33ERM",
    (1, 14, 93): "1756-L72",
    (1, 14, 94): "1756-L73",
    (1, 14, 106): "1769-L30ER",
    (1, 14, 164): "1756-L81E",
    (1, 14, 165): "1756-L82E",
    (1, 14, 166): "1756-L83E",
    (1, 14, 167): "1756-L84E",
    (1, 14, 168): "1756-L85E",
    (1, 14, 188): "5069-L310ER-NSE",
    (1, 14, 189): "5069-L306ERM",
    (1, 14, 190): "5069-L310ERM",
    (1, 14, 192): "5069-L320ERM",
    (1, 14, 193): "5069-L330ERM",
    (1, 14, 194): "5069-L340ERM",
    (1, 14, 195): "5069-L350ERM",
    (1, 14, 196): "5069-L306ER",
    (1, 14, 201): "1756-L81E-NSE",
    (1, 14, 202): "1756-L82E-NSE",
    (1, 14, 203): "1756-L83E-NSE",
    (1, 14, 204): "1756-L84E-NSE",
    (1, 14, 205): "1756-L85E-NSE",
    (1, 14, 211): "1756-L81ES",
    (1, 14, 212): "1756-L82ES",
    (1, 14, 213): "1756-L83ES",
    (1, 14, 214): "1756-L84ES",
    (1, 14, 215): "1756-L85ES",
    (1, 14, 216): "5069-L310ER",
    (1, 14, 217): "5069-L320ER",
    (1, 14, 218): "5069-L330ER",
    (1, 14, 219): "5069-L340ER",
    (1, 14, 220): "5069-L350ER",
    (1, 14, 221): "5069-L310ERMS2",
    (1, 14, 222): "5069-L320ERMS2",
    (1, 14, 223): "5069-L330ERMS2",
    (1, 14, 224): "5069-L340ERMS2",
    (1, 14, 225): "5069-L350ERMS2",
    (1, 14, 226): "5069-L306ERMS2",
    (1, 14, 228): "5069-L380ERM",
    (1, 14, 229): "5069-L380ERMS2",
    (1, 14, 230): "5069-L3100ERM",
    (1, 14, 231): "5069-L3100ERMS2",
    (1, 14, 235): "5069-L306ERS2",
    (1, 14, 236): "5069-L310ERS2",
    (1, 14, 237): "5069-L320ERS2",
    (1, 14, 238): "5069-L330ERS2",
    (1, 14, 239): "5069-L340ERS2",
    (1, 14, 240): "5069-L350ERS2",
    (1, 14, 241): "5069-L380ERS2",
    (1, 14, 242): "5069-L3100ERS2",
    (1, 14, 243): "5069-L306ERMS3",
    (1, 14, 244): "5069-L310ERMS3",
    (1, 14, 245): "5069-L320ERMS3",
    (1, 14, 246): "5069-L330ERMS3",
    (1, 14, 247): "5069-L340ERMS3",
    (1, 14, 248): "5069-L350ERMS3",
    (1, 14, 249): "5069-L380ERMS3",
    (1, 14, 250): "5069-L3100ERMS3",
    (1, 14, 282): "1756-L81EP",
    (1, 14, 283): "1756-L83EP",
    (1, 14, 284): "1756-L85EP",
    (1, 14, 285): "5069-L320ERP",
    (1, 14, 286): "5069-L340ERP",
    (1, 14, 309): "1756-L980TS",
    (1, 14, 316): "1756-L902TS",
    (1, 14, 317): "1756-L905TS",
    (1, 14, 318): "1756-L905TPS",
    (1, 14, 319): "1756-L908TS",
    (1, 14, 320): "1756-L915TS",
    (1, 14, 321): "1756-L915TPS",
    (1, 14, 322): "1756-L925TS",
    (1, 14, 323): "1756-L950TS",
    (1, 14, 324): "1756-L950TPS",
    (1, 14, 326): "1756-L980TPS",
    (1, 14, 328): "1756-L902TSXT",
    (1, 14, 329): "1756-L905TSXT",
    (1, 14, 330): "1756-L905TPSXT",
    (1, 14, 331): "1756-L908TSXT",
    (1, 14, 332): "1756-L915TSXT",
    (1, 14, 333): "1756-L915TPSXT",
    (1, 14, 334): "1756-L925TSXT",
    (1, 14, 335): "1756-L950TSXT",
    (1, 14, 336): "1756-L950TPSXT",
    (1, 14, 337): "1756-L980TSXT",
    (1, 14, 338): "1756-L980TPSXT",
    (1, 109, 6): "1794-IP4/B",
    (1, 109, 19): "1769-HSC/B",
    (1, 115, 323): "5094-IF8IH/A",
    (1, 115, 324): "5094-OF8IH/A",
    (1, 123, 1168): "PowerFlex 753-NET-E",
    (1, 127, 40): "PowerFlex 40-E",
    (1, 142, 1168): "PowerFlex 753-ENETR",
    (1, 143, 2192): "PowerFlex 755-EENET",
    (7, 27, 156): "EX260-SEN1/A",
    (1182, 0, 4162): "Promag_53/A",
    (1182, 0, 4177): "Promass_83/A",
    (1182, 43, 4154): "Promag_100",
    (1182, 43, 4155): "Promass_300_500",
    (1182, 43, 4156): "Promass_300_500",
    (1182, 43, 4170): "Promass_100",
}


def _identity_key_from_any(raw: object) -> Optional[Tuple[int, ...]]:
    """Coerce a catalog key into an identity tuple, or None.

    Accepts the two natural JSON shapes: a 3- or 4-element array/tuple
    ``[vendor, product_type, product_code]`` (or with major_revision as 4th)
    or an object ``{"vendor": v, "product_type": t, "product_code": c}``
    (optionally with ``"major_revision": m``). Returns None when the shape is
    unrecognised so the caller can raise a clear error.
    """
    if isinstance(raw, (list, tuple)) and len(raw) in (3, 4):
        try:
            return tuple(int(x) for x in raw)
        except (TypeError, ValueError):
            return None
    if isinstance(raw, dict):
        try:
            v = int(raw["vendor"])
            t = int(raw["product_type"])
            c = int(raw["product_code"])
            m = raw.get("major_revision")
            if m is not None:
                return (v, t, c, int(m))
            return (v, t, c)
        except (KeyError, TypeError, ValueError):
            return None
    return None



def load_external_catalog(path: str) -> Dict[Tuple[int, ...], str]:
    """Load and validate a JSON catalog of CIP identity → catalog number.

    The file is a mapping from an identity key to a catalog-number string.
    Two key shapes are accepted (per entry, or as a single wrapper):
      * array:  ``{"1:12:166": "1756-EN2T"}`` or ``{"entries": {"1:12:166": ...}}``
      * object: ``{"1:12:166": "1756-EN2T"}`` where the key is
                ``"vendor:product_type:product_code"`` (e.g. ``"1:12:166"``)

    4-part keys ``"vendor:product_type:product_code:major_revision"`` (e.g.
    ``"1:12:196:5"``) are also accepted and take priority over 3-part keys
    during lookup, enabling revision-letter disambiguation.

    The colon-joined string form is chosen deliberately: identity keys are
    stable, sortable, and unambiguous when written as ``v:t:c`` or
    ``v:t:c:major``. Every value must be a non-empty string; every key must
    parse as three or four non-negative integers. The result is a plain dict
    keyed by the identity tuple, ready to be passed to
    ``catalog_number_for_identity(table=...)`` or merged over
    ``CATALOG_NUMBERS``.

    This is the extension point for a shared, richer catalog (Rockwell's own
    data, or the module templates aei-logix5000 extracts) so that adding a
    part number is a data change, not a code change.
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not isinstance(data, dict):
        raise CatalogError(f"external catalog root must be a JSON object: {path}")
    if "entries" in data and isinstance(data.get("entries"), dict):
        data = data["entries"]

    out: Dict[Tuple[int, ...], str] = {}
    for key, value in data.items():
        # Allow "_"-prefixed metadata keys (e.g. "_comment") for documentation
        # inside the JSON; they are skipped, not validated, so a file can carry
        # a human-readable note and still load.
        if isinstance(key, str) and key.startswith("_"):
            continue
        identity = _identity_key_from_any(key)
        if identity is None:
            # Try the "v:t:c" or "v:t:c:major" string form.
            identity = _parse_colon_key(key)
        if identity is None:
            raise CatalogError(
                f"unrecognised catalog identity key {key!r} in {path}"
            )
        if not isinstance(value, str) or not value.strip():
            raise CatalogError(
                f"catalog value for identity {identity} must be a non-empty "
                f"string in {path}"
            )
        if any(x < 0 for x in identity):
            raise CatalogError(f"identity {identity} has a negative component in {path}")
        out[identity] = value.strip()
    return out



def _parse_colon_key(key: object) -> Optional[Tuple[int, ...]]:
    """Parse a ``"v:t:c"`` or ``"v:t:c:major"`` string key."""
    if not isinstance(key, str):
        return None
    parts = key.split(":")
    if len(parts) not in (3, 4):
        return None
    try:
        return tuple(int(p) for p in parts)
    except ValueError:
        return None



def merge_catalog(
    base: Optional[Dict[Tuple[int, ...], str]] = None,
    overrides: Optional[Dict[Tuple[int, ...], str]] = None,
) -> Dict[Tuple[int, ...], str]:
    """Return a new table = ``base`` with ``overrides`` applied on top.

    ``base`` defaults to the built-in ``CATALOG_NUMBERS``. ``overrides``
    (typically from ``load_external_catalog``) win on any conflicting
    identity. Neither input is mutated.
    """
    base = CATALOG_NUMBERS if base is None else base
    if not overrides:
        return dict(base)
    merged = dict(base)
    merged.update(overrides)
    return merged



def _fallback_catalog_number(identity: Tuple[int, int, int]) -> str:
    """Derive a structured CatalogNumber for a CIP identity not in the table.

    The ACD binary stores hardware identity only as (vendor, product_type,
    product_code) -- the human-readable catalog number is NOT present in the
    file (that is the whole reason this table exists). When the identity is
    unknown we must not emit an empty CatalogNumber: Studio 5000 will reject
    or mis-resolve a module whose CatalogNumber attribute is blank, while the
    raw identity is always known and unambiguous.

    The fallback is a deterministic, self-describing placeholder in the form
    ``CIP-<vendor>-<product_type>-<product_code>``. It is a stable key that
    (a) always round-trips the module's true hardware identity into the L5X,
    (b) is trivially greppable so a missing table entry is obvious, and (c)
    can be matched against the CIP registry (vendor/product type/product code
    are the canonical CIP identity fields) to recover the real catalog number
    offline. Callers that have a richer catalog (e.g. Rockwell's own) should
    override ``CATALOG_NUMBERS`` or call this helper with their own table.
    """
    vendor, product_type, product_code = identity
    return f"CIP-{vendor}-{product_type}-{product_code}"


def catalog_number_for_identity(
    identity: Tuple[int, int, int],
    table: Optional[Dict[Tuple[int, ...], str]] = None,
    major_revision: Optional[int] = None,
) -> str:
    """Resolve the CatalogNumber string for a CIP identity triple.

    Resolution order:
      1. ``(vendor, product_type, product_code, major_revision)`` 4-tuple in
         ``table`` (only when ``major_revision`` is provided) — revision-specific
         match enabling /B vs /C disambiguation;
      2. ``(vendor, product_type, product_code)`` 3-tuple in ``table`` — base
         match (default: the built-in ``CATALOG_NUMBERS``);
      3. a structured ``CIP-<vendor>-<type>-<code>`` placeholder.

    To use a richer/shared catalog (Rockwell's own data, or the module
    templates aei-logix5000 extracts), load it with
    :func:`load_external_catalog`, combine it with :func:`merge_catalog`
    (external entries win), and pass the result as ``table=``::

        from acd.l5x.catalog_numbers import (
            load_external_catalog, merge_catalog,
        )
        table = merge_catalog(None, load_external_catalog("shared_catalog.json"))
        number = catalog_number_for_identity((1, 14, 216), table=table)

    A zero identity ``(0, 0, 0)`` means the module record did not carry a
    CIP identity at all (e.g. an unparseable record); for that case an empty
    string is returned rather than a fabricated identity, so the caller can
    distinguish "no identity present" from "identity present but unknown".

    This is the single choke point for catalog resolution: ``ModuleBuilder``
    calls it instead of indexing ``CATALOG_NUMBERS`` directly, so adding a
    better catalog (or a CIP-registry lookup) is a one-line change here and
    every module benefits.
    """
    if table is None:
        table = CATALOG_NUMBERS
    if identity == (0, 0, 0):
        return ""
    # Try revision-specific 4-tuple first (e.g. for /B vs /C disambiguation)
    if major_revision is not None:
        specific = (*identity, major_revision)
        if specific in table:
            return table[specific]
    if identity in table:
        return table[identity]
    return _fallback_catalog_number(identity)
