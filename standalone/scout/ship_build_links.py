"""Bounded, offline readers for supported planner link formats.

Explicit engineering intent is extracted from native planner codes. Pinned
provider IDs qualify exact journal identity only where the crosswalk is
unambiguous. No URL is opened, fetched, redirected, or retained.
"""
import base64
import binascii
import re
import string
import zlib
from urllib.parse import parse_qsl, unquote, urlsplit

from ship_build_link_ids import (CORIOLIS_BLUEPRINTS, CORIOLIS_EFFECTS,
    CORIOLIS_MODULES, CORIOLIS_SHIPS, CORIOLIS_UNVERIFIED, EDSY_MODULES, EDSY_RECIPES, EDSY_SHIPS)

from ship_build_exact_ids import (EDSY_JOURNAL_SHIPS, EDSY_JOURNAL_ITEMS,
    CORIOLIS_JOURNAL_SHIPS, CORIOLIS_JOURNAL_ITEMS, CORIOLIS_TRAILING_PAS)

MAX_BYTES = 256 * 1024
MAX_CODE = 16 * 1024
MAX_SLOTS = 96
_ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-'
_DIGITS = {c: i for i, c in enumerate(_ALPHABET)}
_FALLBACK = 'Export one build as SLEF JSON instead.'


def _invalid(provider):
    return ValueError(f'Unsupported or invalid {provider} build link. {_FALLBACK}')


def _query(raw):
    if re.search(r'%(?![0-9A-Fa-f]{2})', raw):
        raise ValueError('Malformed build link encoding')
    parts = parse_qsl(raw, keep_blank_values=True, strict_parsing=True,
                      encoding='utf-8', errors='strict', max_num_fields=8)
    if len({key for key, _ in parts}) != len(parts):
        raise ValueError('Duplicate parameters in build link')
    return dict(parts)


def _inflate(payload, *, native_coriolis=False, limit=MAX_BYTES):
    # Coriolis native codes use a different URL-safe alphabet than EDMC
    # interchange payloads. Never retry with another alphabet on failure.
    if not re.fullmatch(r'[A-Za-z0-9+/_-]+={0,2}', payload):
        raise ValueError('Invalid compressed build data')
    if native_coriolis:
        payload = payload.translate(str.maketrans('-_', '/+'))
    else:
        payload = payload.translate(str.maketrans('-_', '+/'))
    if '=' in payload and len(payload) % 4:
        raise ValueError('Invalid compressed build padding')
    try:
        blob = base64.b64decode(payload + '=' * (-len(payload) % 4), validate=True)
        stream = zlib.decompressobj(31 if native_coriolis else 47)
        result = stream.decompress(blob, limit + 1)
        if len(result) > limit or stream.unconsumed_tail or stream.unused_data or not stream.eof:
            raise ValueError('Truncated, oversized or concatenated build data')
        return result
    except (binascii.Error, zlib.error) as exc:
        raise ValueError('Invalid compressed build data') from exc


def _interchange(payload):
    if payload.lstrip().startswith(('{', '[')):
        if len(payload.encode('utf-8')) > MAX_BYTES:
            raise ValueError('Build export exceeds 256 KB')
        return payload
    return _inflate(payload).decode('utf-8', errors='strict')


class _HashReader:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        if any(c not in _DIGITS for c in data):
            raise _invalid('EDSY')

    def take(self, width):
        end = self.pos + width
        if end > len(self.data):
            raise _invalid('EDSY')
        value = 0
        for char in self.data[self.pos:end]:
            value = value * 64 + _DIGITS[char]
        self.pos = end
        return value

    def done(self):
        return self.pos == len(self.data)


def _edsy_name(encoded):
    reader = _HashReader(encoded)
    name = []
    punctuation = ' ' + string.punctuation
    while not reader.done():
        tag = reader.take(1)
        if tag < 62:
            name.append(_ALPHABET[tag])
        elif tag == 62:
            index = reader.take(1)
            if index >= len(punctuation):
                raise _invalid('EDSY')
            name.append(punctuation[index])
        else:
            name.append(chr(127 + reader.take(2)))
    return ''.join(name)


def _edsy_module(reader, module_id, slot, exact_slot=None, exact_item=None):
    flags = reader.take(1)
    cost = reader.take(1)
    if flags & 32:
        reader.take(2 + (cost >> 4))
    if not flags & 16:
        return None
    engineering = reader.take(2)
    quality = reader.take(2)
    count = reader.take(1)
    if quality > 4000 or count > 31:
        raise _invalid('EDSY')
    reader.take(count * 4)
    group, family = EDSY_MODULES.get(module_id, (None, None))
    recipes, effects = EDSY_RECIPES.get(family, ([], []))
    recipe_index = (engineering >> 7) & 15
    effect_index = engineering & 15
    grade = (engineering >> 4) & 7
    recipe = recipes[recipe_index - 1] if 0 < recipe_index <= len(recipes) else None
    effect = effects[effect_index - 1] if 0 < effect_index <= len(effects) else None
    issue = None
    if engineering & 2048 or count:
        issue = 'Pre-engineered or custom EDSY modifiers require review'
    elif not group:
        issue = 'EDSY module identity not in supported catalogue'
    return (slot, f'EDSY module {module_id}', group,
            {'BlueprintName': recipe or 'unidentified_blueprint', 'Level': grade,
             'ExperimentalEffect': (effect or 'unidentified_effect') if effect_index else None,
             'Quality': quality / 4000}, issue, exact_slot, exact_item)


def _edsy_native(code):
    if len(code) > MAX_CODE or not code.startswith('K'):
        raise ValueError(f'Only current EDSY v20 share links are supported. {_FALLBACK}')
    chunks = code[1:].split(',')
    if not 6 <= len(chunks) <= 8:
        raise _invalid('EDSY')
    header = _HashReader(chunks[0])
    ship_id = header.take(1)
    ship = EDSY_SHIPS.get(ship_id)
    if not ship:
        raise _invalid('EDSY')
    hull, limits = ship
    # This identity is based on the exact ship ID and its published
    # journal-slot layout, never on the translated/display hull name.
    journal = EDSY_JOURNAL_SHIPS.get(ship_id)
    journal_hull, journal_slots, armour = journal or (None, [[], [], [], [], []], {})
    if [len(x) for x in journal_slots] != limits:
        journal_hull, journal_slots, armour = None, [[], [], [], [], []], {}
    header.take(1)  # hull discount
    header.take(2 + (header.take(1) >> 4))  # optional recorded hull cost
    header.take(3)  # crew/power distribution
    if header.take(3) != 49180:  # cargo hatch identity
        raise _invalid('EDSY')
    rows = []
    hatch = _edsy_module(header, 49180, 'hatch', 'cargohatch', EDSY_JOURNAL_ITEMS.get(49180))
    if hatch:
        rows.append(hatch)
    if not header.done():
        raise _invalid('EDSY')
    groups = ('hardpoint', 'utility', 'core', 'military', 'internal')
    for group, capacity, chunk, identities in zip(groups, limits, chunks[1:6], journal_slots):
        reader = _HashReader(chunk)
        position = 0
        while not reader.done():
            module_id = reader.take(3)
            if module_id >= 199900:
                gap = module_id - 199900
                if gap == 0 or position + gap >= capacity or reader.done():
                    raise _invalid('EDSY')
                position += gap
                continue
            if position >= capacity or not 0 < module_id <= 131071:
                raise _invalid('EDSY')
            exact_slot = identities[position] if position < len(identities) else None
            exact_item = (armour.get(module_id) if group == 'core' and position == 0
                          else EDSY_JOURNAL_ITEMS.get(module_id))
            position += 1
            row = _edsy_module(reader, module_id, f'{group}{position}', exact_slot, exact_item)
            if row:
                rows.append(row)
    name = _edsy_name(chunks[6]) if len(chunks) > 6 else ''
    if len(chunks) > 7:
        _edsy_name(chunks[7])  # validate name tag, but don't persist it
    return name or hull, hull, rows, journal_hull


def _coriolis_native(slug, code, name):
    ship = CORIOLIS_SHIPS.get(slug)
    if not ship or len(code) > MAX_CODE:
        raise _invalid('Coriolis')
    parts = code.split('.')
    # Older public Coriolis URLs can append LZString ship-settings data
    # after the four ship fields. Recognize the observed settings prefix;
    # this tail has no engineering authority and is never decoded.
    if len(parts) == 5 and re.fullmatch(r'Ew[A-Za-z0-9+/_-]*={0,2}', parts[4]):
        parts = parts[:4]
    if len(parts) != 4 or not re.fullmatch(r'A[0-9][A-Za-z0-9-]*', parts[0]):
        raise ValueError(f'Only current Coriolis A-format structured links are supported. {_FALLBACK}')
    hull, sizes = ship
    journal = CORIOLIS_JOURNAL_SHIPS.get(slug)
    journal_hull, journal_slots, armour = journal or (None, [[], [], []], [])
    if [len(x) for x in journal_slots] != sizes:
        journal_hull, journal_slots = None, [[], [], []]
    bulkhead = int(parts[0][1])
    if bulkhead >= (len(armour) or 5):
        raise _invalid('Coriolis')
    # Remaining segments configure power settings, which are not engineering.
    if any(not re.fullmatch(r'[A-Za-z0-9+/_=-]*', p) for p in parts[1:3]):
        raise _invalid('Coriolis')
    fitted = [('bulkheads', 'bulkhead', f'Bulkhead {bulkhead + 1}', 'armour', armour[bulkhead] if armour else None)]
    unverified = set()
    pos = 2
    for category, count, identities in zip(('standard', 'hardpoints', 'internal'), sizes, journal_slots):
        for i in range(1, count + 1):
            if pos >= len(parts[0]):
                if category=='internal' and i==count and slug in CORIOLIS_TRAILING_PAS:
                    fitted.append(None)
                    continue
                raise _invalid('Coriolis')
            if parts[0][pos] == '-':
                pos += 1
                fitted.append(None)
                continue
            token = parts[0][pos:pos + 2]
            if not re.fullmatch(r'[A-Za-z0-9]{2}', token):
                raise _invalid('Coriolis')
            pos += 2
            if token in CORIOLIS_UNVERIFIED[category]:
                unverified.add(len(fitted))
            fitted.append((CORIOLIS_MODULES[category].get(token), f'{category}{i}', f'Coriolis module {token}',
                           identities[i-1] if i<=len(identities) else None, CORIOLIS_JOURNAL_ITEMS[category].get(token)))
    if pos != len(parts[0]) or len(fitted) > MAX_SLOTS:
        raise _invalid('Coriolis')
    def unverified_row(index):
        group, label, item, exact_slot, exact_item = fitted[index]
        return (label, item, group, {}, 'Provider-only or pre-engineered module requires review', exact_slot, exact_item)
    if not parts[3]:
        return name or hull, hull, [unverified_row(i) for i in sorted(unverified)], journal_hull
    # Old textual modifications lack the required explicit recipe IDs.
    if ':' in parts[3]:
        raise ValueError(f'Legacy Coriolis modifiers need an exported SLEF JSON build. {_FALLBACK}')
    data = _inflate(parts[3], native_coriolis=True, limit=MAX_CODE)
    pos = 0
    rows = []
    seen_slots = set()
    def take(width):
        nonlocal pos
        if pos + width > len(data):
            raise _invalid('Coriolis')
        value = int.from_bytes(data[pos:pos + width], 'little', signed=True)
        pos += width
        return value
    while True:
        slot = take(1)
        if slot == -1:
            break
        if slot in seen_slots or not 0 <= slot < len(fitted) or fitted[slot] is None:
            raise _invalid('Coriolis')
        seen_slots.add(slot)
        group, label, item, exact_slot, exact_item = fitted[slot]
        fields = {}
        while True:
            tag = take(1)
            if tag == -1:
                break
            if tag < -4 or tag in fields:
                raise _invalid('Coriolis')
            fields[tag] = take(4)
        if not fields:
            raise _invalid('Coriolis')
        recipe = CORIOLIS_BLUEPRINTS.get(fields.get(-2))
        effect_id = fields.get(-4, -1)
        effect = CORIOLIS_EFFECTS.get(effect_id)
        issue = None
        if slot in unverified:
            issue = 'Provider-only or pre-engineered module requires review'
        elif not group:
            issue = 'Coriolis module identity not in supported catalogue'
        elif -2 not in fields or fields[-2] == 0:
            issue = 'Modified stats have no explicit blueprint'
        rows.append((label, item, group, {'BlueprintName': recipe or 'unidentified_blueprint',
                        'Level': fields.get(-3), 'ExperimentalEffect': (effect or 'unidentified_effect') if effect_id != -1 else None}, issue, exact_slot, exact_item))
    # The A-format writer can leave one unused zero byte per record.
    if len(data) - pos > len(seen_slots) or any(data[pos:]):
        raise _invalid('Coriolis')
    rows.extend(unverified_row(i) for i in sorted(unverified - seen_slots))
    return name or hull, hull, rows, journal_hull


_ED_ITEMS = frozenset(EDSY_JOURNAL_ITEMS.values())
_COR_ITEMS = {category:frozenset(items.values()) for category,items in CORIOLIS_JOURNAL_ITEMS.items()}

def validate_mapped_identity(source, hull, rows):
    """Recheck a saved mapped target against the pinned identifier tables.
    The persisted target is intent rather than a claim of completed work.
    """
    if source == 'EDSY share link (mapped)':
        identity = next((v for v in EDSY_JOURNAL_SHIPS.values() if v[0]==hull),None)
        if identity is None:return False
        slots={slot for group in identity[1] for slot in group}
        return all((r['slot']=='armour' and r['item'] in identity[2].values())
                   or (r['slot']=='cargohatch' and r['item']=='modularcargobaydoor')
                   or (r['slot'] in slots and r['slot']!='armour' and r['item'] in _ED_ITEMS)
                   for r in rows)
    if source == 'Coriolis share link (mapped)':
        identity = next((v for v in CORIOLIS_JOURNAL_SHIPS.values() if v[0]==hull),None)
        if identity is None:return False
        categories = dict(zip(('standard','hardpoints','internal'), identity[1]))
        return all((r['slot']=='armour' and r['item'] in identity[2])
                   or any(r['slot'] in slots and r['item'] in _COR_ITEMS[category]
                          for category,slots in categories.items()) for r in rows)
    return False


def read_link(value):
    """Return (source, exported JSON or native engineering tuple, is_native)."""
    if any(ord(c) <= 32 or ord(c) == 127 for c in value) or '\\' in value:
        raise ValueError('Copy a single complete HTTPS build link')
    url = urlsplit(value)
    if url.scheme != 'https' or url.username is not None or url.password is not None or url.port is not None:
        raise ValueError('Only official HTTPS EDSY and Coriolis build links are supported')
    host = url.hostname
    if host == 's.orbis.zone':
        raise ValueError('Short Coriolis links need expanding in the browser. Copy the full address or SLEF JSON export.')
    if host in ('edsy.org', 'www.edsy.org'):
        if url.path in ('', '/', '/beta/', '/dev/') and not url.query and url.fragment.startswith('/I='):
            if re.search(r'%(?![0-9A-Fa-f]{2})', url.fragment):
                raise _invalid('EDSY')
            return 'EDSY import link', _interchange(unquote(url.fragment[3:], errors='strict')), False
        if url.path in ('', '/') and not url.query and url.fragment.startswith('/L='):
            if re.search(r'%(?![0-9A-Fa-f]{2})', url.fragment):
                raise _invalid('EDSY')
            return 'EDSY share link', _edsy_native(unquote(url.fragment[3:], errors='strict')), True
        if url.path in ('/import', '/import/', '/dev/import', '/beta/import') and not url.fragment:
            params = _query(url.query)
            if set(params) == {'import'}:
                return 'EDSY import link', _interchange(params['import']), False
        raise _invalid('EDSY')
    if host in ('coriolis.io', 'www.coriolis.io', 'beta.coriolis.io', 'coriolis.edcd.io') and not url.fragment:
        params = _query(url.query)
        if url.path in ('/import', '/import/') and 'data' in params and set(params) <= {'data', 'bn'}:
            return 'Coriolis import link', _interchange(params['data']), False
        match = re.fullmatch(r'/outfit/([a-z0-9_]+)/?', url.path)
        if host != 'beta.coriolis.io' and match and 'code' in params and set(params) <= {'code', 'bn'}:
            return 'Coriolis share link', _coriolis_native(match[1], params['code'], params.get('bn')), True
        raise _invalid('Coriolis')
    raise ValueError('Only official HTTPS EDSY and Coriolis build links are supported')
