"""Regression coverage for the Python payload of PointHTMLTooltip."""
import json

import matplotlib.pyplot as plt

from .. import plugins
from ..utils import get_id


def test_point_html_tooltip_default_targets():
    fig, ax = plt.subplots()
    try:
        points, = ax.plot([0, 1], [1, 0], 'o')
        labels = ['<b>first</b>', '<b>second</b>']
        tooltip = plugins.PointHTMLTooltip(points, labels)
        payload = json.loads(json.dumps(tooltip.get_dict()))
        assert payload['targets'] is None
        assert payload['labels'] == labels
        assert payload['id'] == get_id(points, 'pts')
        assert payload['type'] == 'htmltooltip'
    finally:
        plt.close(fig)


def test_point_html_tooltip_explicit_targets():
    fig, ax = plt.subplots()
    try:
        points = ax.scatter([0, 1, 2], [1, 0, 2])
        labels = ['<b>first</b>', '<b>second</b>', '<b>third</b>']
        for targets in (None, [], ['https://example.com/first'],
                        ['https://example.com/first', None,
                         'https://example.com/third']):
            tooltip = plugins.PointHTMLTooltip(points, labels, targets,
                                                hoffset=4, voffset=8)
            payload = json.loads(json.dumps(tooltip.get_dict()))
            assert payload['targets'] == targets
            assert payload['labels'] == labels
            assert payload['id'] == get_id(points)
            assert payload['hoffset'] == 4
            assert payload['voffset'] == 8
    finally:
        plt.close(fig)
