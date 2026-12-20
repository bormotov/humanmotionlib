# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction
import unittest
from unittest.mock import patch

from humanmotionlib.posture_preflight import event_grid, preflight_posture
from humanmotionlib.consumer_motion import SourceValidationError


class PosturePreflightTests(unittest.TestCase):
    def definition(self):
        return {'id': 'test', 'duration_beats': 1, 'tracks': [],
                'posture': {'constraints': [{'easing': 'ease_in_out', 'keys': [
                    {'beat': 0, 'value': 0}, {'beat': 1, 'value': 10}]}]}}

    def test_grid_and_budget(self):
        points = event_grid(self.definition(), (60,))
        self.assertIn(Fraction(1, 100), points)
        self.assertIn(Fraction(1, 10), points)
        with self.assertRaises(SourceValidationError):
            event_grid(self.definition(), (60,), limit=5)

    def test_dense_and_native_midpoints_use_actual_delivery(self):
        from humanmotionlib.character_midpoints import expected_midpoint_inventory
        from humanmotionlib.dense_verification import dense_beats
        from humanmotionlib.sampling import delivered_beats, rational

        fixture = self.definition() | {"kind": "skeleton-posture-motion"}
        delivered = delivered_beats(1, (48,))
        prepared = {"sources": {"diagnostics": [fixture]},
                    "samples": [{"fixture": "test", "beat": rational(b)} for b in delivered]}
        expected = [(a+b)/2 for a, b in zip(delivered, delivered[1:])]
        self.assertEqual(expected_midpoint_inventory(prepared), [("test", float(b)) for b in expected])
        dense = dense_beats(fixture, (48,))
        for beat in delivered + expected:
            self.assertIn(float(beat), dense)
        self.assertNotEqual(dense, dense_beats(fixture, (60,)))

    def test_interior_failure(self):
        class Evaluator:
            def evaluate(self, identifier, beat):
                if 0 < beat < 1:
                    raise ValueError('contact loss')
                return {'frames': {}, 'posture_constraints': []}
        with self.assertRaises(SourceValidationError) as caught:
            preflight_posture(Evaluator(), self.definition(), (60,), {'validation': {}})
        self.assertEqual(caught.exception.consumer_details['exact_beat'],
                         {'numerator': 1, 'denominator': 100})

    def test_contact_and_support_rejected_with_valid_target_records(self):
        from humanmotionlib.diagnostics import DiagnosticEvaluator
        from humanmotionlib.posture import PostureSolver
        from humanmotionlib.validate import load_sources
        from test_posture_source import ROOT, example_source

        sources, _ = load_sources('adult-reference-v1', ROOT)
        evaluator = DiagnosticEvaluator(sources)
        solver = PostureSolver(evaluator.model, example_source()['motion'])
        solved = solver.solve(0)
        evidence = solved['posture_constraints']
        with patch('humanmotionlib.posture.contact_checks', return_value=[{'id': 'pin', 'status': 'fail'}]):
            with self.assertRaisesRegex(ValueError, 'Contact failed') as caught:
                solver.validate(solved, evidence, 0, solver.root)
            self.assertEqual(caught.exception.consumer_details['reason'], 'required-contact-loss')
        with patch('humanmotionlib.posture.static_balance', return_value={
            'variants': {'reference': {'margin_h': 0}}, 'perturbation_lower_bound_h': 0
        }):
            with self.assertRaisesRegex(ValueError, 'Static support margin failed'):
                solver.validate(solved, evidence, 0, solver.root)

    def test_solver_failure_details_survive_preflight(self):
        from humanmotionlib.diagnostics import DiagnosticEvaluator
        from humanmotionlib.posture import PostureSolver, PostureFailure
        from humanmotionlib.validate import load_sources
        from test_posture_source import ROOT, example_source

        sources, _ = load_sources('adult-reference-v1', ROOT)
        evaluator = DiagnosticEvaluator(sources)
        solver = PostureSolver(evaluator.model, example_source()['motion'])
        with self.assertRaises(PostureFailure) as caught:
            solver.knee_action('L', 999)
        self.assertEqual(caught.exception.consumer_details['reason'], 'unreachable-target')
        self.assertIsNone(caught.exception.consumer_details['measured'])
        self.assertEqual(caught.exception.consumer_details['value_unit'], 'degrees')
        for reason in ('unreachable-target', 'solver-exhausted', 'unresolved-reference',
                       'unsupported-combination', 'required-contact-loss'):
            with self.subTest(reason=reason), patch.object(evaluator, 'evaluate', side_effect=PostureFailure(
                    'failed', reason, constraint='target', body_groups=['leg_L'], requested=999)):
                with self.assertRaises(SourceValidationError) as failure:
                    preflight_posture(evaluator, self.definition(), (60,), {'validation': {}})
                details = failure.exception.consumer_details
                self.assertEqual(details['reason'], reason)
                self.assertEqual(details['constraint'], 'target')
                self.assertEqual(details['exact_beat'], {'numerator': 0, 'denominator': 1})

    def test_missing_reference_is_reported_before_resolution(self):
        from humanmotionlib.consumer_motion import resolve_consumer_document
        from test_posture_source import ROOT, example_source
        from humanmotionlib.validate import load_sources
        from humanmotionlib.source_validation import validate_document

        sources, _ = load_sources('adult-reference-v1', ROOT)
        document = example_source()
        del document['motion']['posture']['constraints'][0]['frame']
        with patch('humanmotionlib.consumer_motion.validate_document',
                   side_effect=lambda doc, name: validate_document(doc, name, ROOT)):
            with self.assertRaises(SourceValidationError) as caught:
                resolve_consumer_document(document, 'adult-reference-v1', sources, {},
                                          stature_m=1.7, bpms=(48,))
        self.assertEqual(caught.exception.consumer_details['reason'], 'unresolved-reference')
