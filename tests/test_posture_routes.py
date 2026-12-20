# SPDX-License-Identifier: Apache-2.0
"""Public render mode and command delegation contracts."""

import unittest
from unittest.mock import patch

from humanmotionlib import api, cli, prepare_skeleton


class PostureRouteTests(unittest.TestCase):
    def test_render_modes_delegate(self):
        for images, render_only in ((False, False), (True, False), (True, True)):
            with self.subTest(images=images, render_only=render_only):
                with patch.object(api, '_render_operation', return_value='result') as operation:
                    result = api.render('prepared.json', workspace='/workspace', output='output',
                                        images=images, render_only=render_only, characters=('male',))
                self.assertEqual(result, 'result')
                self.assertEqual(operation.call_args.kwargs['images'], images)
                self.assertEqual(operation.call_args.kwargs['render_only'], render_only)
                self.assertEqual(operation.call_args.kwargs['characters'], ('male',))

    def test_prepare_command_delegates_to_public_api(self):
        with patch.object(api, 'prepare') as prepare:
            prepare.return_value.prepared_path = 'input.json'
            code = cli.main(['--workspace', '/workspace', 'prepare-skeleton', '--profile',
                             'adult-reference-v1', '--output', 'build/test/input.json'])
        self.assertEqual(code, 0)
        self.assertEqual(prepare.call_args.kwargs['workspace'], '/workspace')
        self.assertEqual(prepare.call_args.kwargs['profile'], 'adult-reference-v1')
