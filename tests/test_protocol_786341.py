"""786341 revision gates and wire parity with the 782063/785335 protocol layouts.

Static evidence (evidence/protocol/compare-layouts-786341.json,
compare-rpc-786341.json, compare-codecs-786341.json) shows the 782063->786341
reflected UHT diff is identical to 782063->785335 and all 1011 RPC field trees
plus the selected RPC codecs are unchanged. 786341 therefore accepts exactly the
same wire schemas as 785335; these tests pin the revision gates and strict
packet boundaries that must not silently fall back to legacy layouts.
"""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = Path(os.environ.get('TFD_TEST_BACKEND', str(ROOT / 'backend'))).resolve()
sys.path.insert(0, str(BACKEND))

import instance_matching
import matching_schemas
import mission_protocol
import multiplayer_rpc
import network_expansion_schemas
import observed_rpc_schemas
from protocol import ProtocolError, Reader
from wire_schemas import (
    PRIVATE_WORLD_RESPONSE_782063,
    PRIVATE_WORLD_RESPONSE_785335,
    defaults,
    encode,
    parse,
    private_world_response_schema,
)

OLD_SHA = 'afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919'
PREVIOUS_SHA = 'f1a9fa4b17c133f404cbaffa8f9499e343104472e08186ede3aa023e27509b43'
NEW_SHA = 'efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'


class Client786341ParityTests(unittest.TestCase):
    def test_private_world_schema_pins_only_the_786341_digest(self):
        current = private_world_response_schema(protocol_revision=786341, client_sha256=NEW_SHA)
        self.assertEqual(current, PRIVATE_WORLD_RESPONSE_785335)
        self.assertEqual(current, PRIVATE_WORLD_RESPONSE_782063)
        for revision, digest in (
            (786341, OLD_SHA), (786341, PREVIOUS_SHA), (786341, None),
            (785335, NEW_SHA), (782063, NEW_SHA),
            (999999, NEW_SHA), (786341.0, NEW_SHA), ('786341', NEW_SHA), (True, NEW_SHA),
        ):
            with self.subTest(revision=revision, digest=digest):
                with self.assertRaises(ProtocolError):
                    private_world_response_schema(protocol_revision=revision, client_sha256=digest)

        snapshot = defaults(current)
        wire = encode(current, snapshot)
        self.assertEqual(encode(PRIVATE_WORLD_RESPONSE_785335, snapshot), wire)
        self.assertEqual(parse(current, wire), snapshot)
        for malformed in (wire[:-1], wire + b'\0'):
            with self.assertRaises(ProtocolError):
                parse(current, malformed)

    def test_mission_request_schema_is_shared_with_782063_and_785335(self):
        current = mission_protocol.request_schema(protocol_revision=786341)
        self.assertEqual(current, mission_protocol.request_schema(protocol_revision=785335))
        self.assertEqual(current, mission_protocol.request_schema(protocol_revision=782063))
        self.assertEqual(current, mission_protocol.SUCCESS_REQUEST_782063)
        self.assertNotEqual(current, mission_protocol.SUCCESS_REQUEST)
        for unsupported in (786341.0, '786341', True, 999999):
            with self.assertRaises(ValueError):
                mission_protocol.request_schema(protocol_revision=unsupported)

    def test_matching_requires_the_complete_layout_for_786341(self):
        for proc in (1310, 3300):
            current = instance_matching.request_schema(proc, protocol_revision=786341)
            self.assertEqual(current, instance_matching.request_schema(proc, protocol_revision=785335))
            self.assertEqual(current, instance_matching.request_schema(proc, protocol_revision=782063))
            payload = self.packet(proc, 786341)
            reader = Reader(payload, (91234,))
            decoded = instance_matching._parse_request(proc, reader, 786341)
            self.assertTrue(decoded['IsPrivateMatching'])
            self.assertEqual(decoded['AccountUids']['Auids'], [{'Value': 91234}])
            reader.finish()
            # 786341, like 785335, has no legacy downgrade.
            for malformed in (payload[:-1], payload + b'\0', self.packet(proc, None)):
                reader = Reader(malformed, (91234,))
                with self.assertRaises(ProtocolError):
                    instance_matching._parse_request(proc, reader, 786341)
                self.assertEqual(reader.pos, 0)
        cancel = encode(instance_matching.request_schema(1311), {'AccountUid': 42})
        self.assertEqual(instance_matching._parse_request(1311, cancel, 786341), {'AccountUid': 42})
        for unsupported in (786341.0, '786341', True, 999999):
            with self.assertRaises(ValueError):
                matching_schemas.request_schema(1310, protocol_revision=unsupported)

    @staticmethod
    def packet(proc, revision):
        layout = instance_matching.request_schema(proc, protocol_revision=revision)
        req = defaults(layout)
        req['IsPrivateMatching'] = True
        req['AccountUids']['Auids'] = [{'Value': 91234}]
        return encode(layout, req, (91234,))

    def test_multiplayer_contracts_are_revision_invariant(self):
        current = multiplayer_rpc.contracts(786341)
        self.assertEqual(current, multiplayer_rpc.contracts(785335))
        self.assertEqual(current, multiplayer_rpc.contracts(782063))
        for proc in (10802, 11313, 1310, 1311, 3300, 2900, 1328):
            with self.subTest(proc=proc):
                self.assertEqual(
                    multiplayer_rpc.layout(proc, protocol_revision=786341),
                    multiplayer_rpc.layout(proc, protocol_revision=785335),
                )
        for proc in (10802, 11313, 1310, 1311, 3300):
            layout = multiplayer_rpc.layout(proc, protocol_revision=786341)
            wire = encode(layout, defaults(layout))
            for malformed in (wire[:-1], wire + b'\0'):
                with self.assertRaises(ProtocolError):
                    multiplayer_rpc.decode(proc, malformed, protocol_revision=786341)
        for unsupported in (786341.0, '786341', True, 999999):
            with self.assertRaises(ValueError):
                multiplayer_rpc.layout(10802, protocol_revision=unsupported)

    def test_11313_team_rank_layout_for_786341(self):
        real_bytes = bytes.fromhex('0202080effffffff0ffe080000000000')
        current = observed_rpc_schemas.request_schema(11313, protocol_revision=786341)
        self.assertEqual(current, observed_rpc_schemas.request_schema(11313, protocol_revision=785335))
        self.assertEqual(current, observed_rpc_schemas.request_schema(11313, protocol_revision=782063))
        self.assertEqual(
            multiplayer_rpc.decode(11313, real_bytes, protocol_revision=786341),
            multiplayer_rpc.decode(11313, real_bytes, protocol_revision=782063),
        )
        decoded = parse(current, real_bytes)
        self.assertEqual(decoded['Req_2']['teamRankAttributes'], [])
        with self.assertRaises(ProtocolError):
            parse(current, real_bytes[:-1])
        with self.assertRaises(ProtocolError):
            parse(current, real_bytes + b'\0')
        with self.assertRaisesRegex(ProtocolError, '1 trailing bytes'):
            parse(observed_rpc_schemas.request_schema(11313, protocol_revision=773919), real_bytes)
        with self.assertRaises(ProtocolError):
            parse(observed_rpc_schemas.request_schema(11313, protocol_revision=786341), real_bytes[:-1])
        ranked = defaults(current)
        ranked['Req_2']['teamRankAttributes'] = [{'teamNo': 1, 'victory': True}]
        wire = encode(current, ranked)
        self.assertEqual(parse(current, wire)['Req_2']['teamRankAttributes'],
                         ranked['Req_2']['teamRankAttributes'])
        for unsupported in (786341.0, '786341', True, 999999):
            with self.assertRaises(ValueError):
                observed_rpc_schemas.request_schema(11313, protocol_revision=unsupported)

    def test_season_and_trial_response_tails_for_786341(self):
        for proc in (2900, 1328):
            with self.subTest(proc=proc):
                self.assertEqual(network_expansion_schemas.response_schema(proc, 786341),
                                 network_expansion_schemas.response_schema(proc, 785335))
                self.assertEqual(network_expansion_schemas.response_schema(proc, 786341),
                                 network_expansion_schemas.response_schema(proc, 782063))
                self.assertEqual(network_expansion_schemas.response_tail(proc, 786341),
                                 network_expansion_schemas.response_tail(proc, 785335))
        season = network_expansion_schemas.response_schema(2900, 786341)
        self.assertEqual(season[0][0], 'Notification')
        self.assertEqual(season[0][1][-1], ('SeasonTrackInfos', ('array', network_expansion_schemas.SEASON_TRACK_INFO)))
        trial = network_expansion_schemas.response_schema(1328, 786341)
        self.assertEqual(trial[0][1][-2], ('TrialPresetRemainTimeSec', 'i32'))
        self.assertEqual(trial[0][1][-1], ('TrialPrestGroupTid', [('Id', 'raw32')]))
        sample = defaults(season)
        wire = encode(season, sample)
        self.assertEqual(parse(season, wire), sample)
        for malformed in (wire[:-1], wire + b'\0'):
            with self.assertRaises(ProtocolError):
                parse(season, malformed)
        for unsupported in (786341.0, '786341', True, 999999):
            with self.assertRaises(ValueError):
                network_expansion_schemas.response_schema(2900, unsupported)

    def test_world_compat_786341_profile_identity(self):
        from world_compat_786341 import FreshWorldProfile786341
        self.assertEqual(FreshWorldProfile786341.protocol_revision, 786341)
        self.assertEqual(FreshWorldProfile786341.client_sha256, NEW_SHA)
        self.assertEqual(FreshWorldProfile786341.manifest_name, 'world-profile-786341.json')


if __name__ == '__main__':
    unittest.main()
